from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from tempfile import mkdtemp
from typing import Optional

from doppler_manager.exports import valid_cohort_folder
from doppler_manager.models import AcquisitionResult

from doppler_manager.processing.apps.angioeye import (
    angioeye_temp_root,
    build_angioeye_cohort_job,
    build_angioeye_job,
)
from doppler_manager.processing.apps.angioeye_postprocess import (
    build_angioeye_postprocess_job,
)
from doppler_manager.processing.apps.dopplerview import build_dopplerview_job
from doppler_manager.processing.apps.eyeflow import build_eyeflow_job, eyeflow_temp_root
from doppler_manager.processing.apps.holodoppler import build_holodoppler_job
from doppler_manager.processing.config.pipelines import (
    ensure_angioeye_pipeline_file,
    ensure_eyeflow_pipeline_file,
)
from doppler_manager.processing.config.postprocesses import (
    ensure_angioeye_postprocess_pipeline_file,
    ensure_angioeye_postprocess_file,
)
from doppler_manager.processing.config.run_settings import DOPPLERVIEW_PARAMS, stage_run_settings

from .constants import PROCESSING_STAGES
from .models import AngioEyeCohortInput, ProcessingJob
from .paths import (
    acquisition_dir,
    expected_eyeflow_h5_path,
    preferred_stage_h5,
    require_file,
    require_stage_h5,
    safe_resolve,
    source_holo_path,
    stage_needs_processing,
    stage_output_dir,
)


def needed_processing_stages(
    acquisitions: Sequence[AcquisitionResult],
    stages: Sequence[str],
    *,
    only_incomplete: bool = False,
    only_incomplete_stages: Collection[str] = (),
) -> list[str]:
    needed = {
        stage
        for acquisition in acquisitions
        for stage in processing_stages_for_acquisition(
            acquisition,
            stages,
            only_incomplete=only_incomplete,
            only_incomplete_stages=only_incomplete_stages,
        )
    }
    return [stage for stage in PROCESSING_STAGES if stage in needed]


def processing_stages_for_acquisition(
    acquisition: AcquisitionResult,
    stages: Sequence[str],
    *,
    only_incomplete: bool = False,
    only_incomplete_stages: Collection[str] = (),
) -> list[str]:
    selected_stage_set = set(stages)
    invalid_stages = selected_stage_set - set(PROCESSING_STAGES)
    if invalid_stages:
        raise ValueError(
            f"Unknown processing stage(s): {', '.join(sorted(invalid_stages))}"
        )

    return [
        stage
        for stage in PROCESSING_STAGES
        if stage in selected_stage_set
        and (
            (not only_incomplete and stage not in only_incomplete_stages)
            or stage_needs_processing(acquisition, stage)
        )
    ]


def build_processing_jobs(
    acquisitions: Sequence[AcquisitionResult],
    selected_ids: Sequence[str],
    stages: Sequence[str],
    *,
    hd_settings_path: Optional[Path],
    cache_dir: Path,
    only_incomplete: bool = False,
    only_incomplete_stages: Collection[str] = (),
    eyeflow_pipelines: Optional[Sequence[str]] = None,
    angioeye_pipelines: Optional[Sequence[str]] = None,
    angioeye_postprocesses: Optional[Sequence[str]] = None,
    config_files: Mapping[str, Mapping[str, str]] | None = None,
    angioeye_cohorts: Mapping[str, str] | None = None,
) -> list[ProcessingJob]:
    cache_dir = safe_resolve(cache_dir)
    selected_stage_set = set(stages)
    invalid_stages = selected_stage_set - set(PROCESSING_STAGES)
    if invalid_stages:
        raise ValueError(
            f"Unknown processing stage(s): {', '.join(sorted(invalid_stages))}"
        )

    by_id = {acquisition.acquisition_id: acquisition for acquisition in acquisitions}
    missing_ids = [
        acquisition_id for acquisition_id in selected_ids if acquisition_id not in by_id
    ]
    if missing_ids:
        raise ValueError(f"Unknown acquisition(s): {', '.join(missing_ids)}")

    stages_by_acquisition = {
        acquisition_id: processing_stages_for_acquisition(
            by_id[acquisition_id],
            stages,
            only_incomplete=only_incomplete,
            only_incomplete_stages=only_incomplete_stages,
        )
        for acquisition_id in selected_ids
    }
    needed_stage_set = {
        stage
        for acquisition_stages in stages_by_acquisition.values()
        for stage in acquisition_stages
    }
    if angioeye_cohorts is not None:
        if any(not valid_cohort_folder(name) for name in angioeye_cohorts.values()):
            raise ValueError("Invalid AngioEye cohort folder name.")
        unassigned = [
            file_id for file_id, stages in stages_by_acquisition.items()
            if "ae" in stages and file_id not in angioeye_cohorts
        ]
        if unassigned:
            raise ValueError(f"Missing AngioEye cohort assignments for {', '.join(unassigned)}.")

    selected_postprocesses = tuple(
        str(name).strip()
        for name in (angioeye_postprocesses or ())
        if str(name).strip()
    )
    configured_apps: set[str] = set()
    settings: dict[str, Mapping[str, str]] = {}
    angioeye_args: tuple[str, ...] = ()
    if config_files is not None and (needed_stage_set or selected_postprocesses):
        runs_dir = cache_dir / "processing" / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        cache_dir = Path(mkdtemp(prefix="run-", dir=runs_dir))
        settings_stages = needed_stage_set | ({"ae"} if selected_postprocesses else set())
        settings = {
            stage: config_files[stage]
            for stage in settings_stages
            if config_files.get(stage)
        }
        staged_hd_settings, configured_apps = stage_run_settings(cache_dir, settings)
        if staged_hd_settings is not None:
            hd_settings_path = staged_hd_settings
        angioeye_settings = settings.get("ae", {}).get("settings.json")
        if angioeye_settings and json.loads(angioeye_settings).get("processing_branch") == "ProcessingAlt":
            angioeye_args = ("--processing-branch", "ProcessingAlt")

    postprocess_file = (
        ensure_angioeye_postprocess_file(cache_dir, selected_postprocesses)
        if selected_postprocesses
        else None
    )

    if "hd" in needed_stage_set:
        if hd_settings_path is None:
            raise ValueError("Select a HoloDoppler settings JSON file.")
        if not hd_settings_path.is_file():
            raise FileNotFoundError(
                f"HoloDoppler settings file not found: {hd_settings_path}"
            )

    # A configured stage reads its own settings unless the caller explicitly
    # supplies a pipeline list.
    configured_stages = config_files or {}
    eyeflow_pipeline_file = (
        ensure_eyeflow_pipeline_file(cache_dir, eyeflow_pipelines)
        if "ef" in needed_stage_set
        and ("ef" not in configured_stages or eyeflow_pipelines is not None)
        else None
    )
    angioeye_pipeline_file = (
        ensure_angioeye_pipeline_file(cache_dir, angioeye_pipelines)
        if "ae" in needed_stage_set
        and ("ae" not in configured_stages or angioeye_pipelines is not None)
        else None
    )

    jobs: list[ProcessingJob] = []
    cohort_inputs: list[AngioEyeCohortInput] = []
    for acquisition_id in selected_ids:
        acquisition = by_id[acquisition_id]
        acquisition_stage_set = set(stages_by_acquisition[acquisition_id])
        if not acquisition_stage_set:
            continue

        holo_path = source_holo_path(acquisition)
        acquisition_root = acquisition_dir(acquisition, holo_path)

        if "hd" in acquisition_stage_set:
            require_file(holo_path, acquisition_id, "source .holo")
            assert hd_settings_path is not None
            destination = stage_output_dir(acquisition_root, acquisition_id, "hd")
            jobs.append(
                build_holodoppler_job(
                    acquisition_id,
                    holo_path,
                    hd_settings_path,
                    destination,
                )
            )

        if "dv" in acquisition_stage_set:
            require_file(holo_path, acquisition_id, "source .holo")
            if "hd" not in acquisition_stage_set:
                require_stage_h5(acquisition, "hd")
            destination = stage_output_dir(acquisition_root, acquisition_id, "dv")
            jobs.append(build_dopplerview_job(
                acquisition_id,
                holo_path,
                destination,
                use_default_config=DOPPLERVIEW_PARAMS in settings.get("dv", {}),
            ))

        if "ef" in acquisition_stage_set:
            require_file(holo_path, acquisition_id, "source .holo")
            if "hd" not in acquisition_stage_set:
                require_stage_h5(acquisition, "hd")
            if "dv" not in acquisition_stage_set:
                require_stage_h5(acquisition, "dv")
            temp_root = eyeflow_temp_root(cache_dir, acquisition_id)
            destination = stage_output_dir(acquisition_root, acquisition_id, "ef")
            jobs.append(
                build_eyeflow_job(
                    acquisition_id,
                    holo_path,
                    eyeflow_pipeline_file,
                    temp_root,
                    destination,
                )
            )

        if "ae" in acquisition_stage_set:
            require_file(holo_path, acquisition_id, "source .holo")
            if "ef" not in acquisition_stage_set:
                require_stage_h5(acquisition, "ef")
            destination = stage_output_dir(acquisition_root, acquisition_id, "ae")
            if angioeye_cohorts is not None:
                eyeflow_h5 = (
                    expected_eyeflow_h5_path(acquisition_id, acquisition_root)
                    if "ef" in acquisition_stage_set
                    else preferred_stage_h5(acquisition, "ef")
                )
                cohort_inputs.append(AngioEyeCohortInput(
                    acquisition_id, angioeye_cohorts[acquisition_id], holo_path, eyeflow_h5, destination,
                ))
                continue

            temp_root = angioeye_temp_root(cache_dir, acquisition_id)
            jobs.append(
                build_angioeye_job(
                    acquisition_id,
                    holo_path,
                    angioeye_pipeline_file,
                    temp_root,
                    destination,
                    # A single selected acquisition can be processed and
                    # postprocessed in one AngioEye workflow invocation.
                    postprocess_file=(
                        postprocess_file
                        if len(selected_ids) == 1
                        else None
                    ),
                )
            )

    if cohort_inputs:
        jobs.append(build_angioeye_cohort_job(cohort_inputs, angioeye_pipeline_file, cache_dir))

    if selected_postprocesses:
        # Single-file postprocesses are already part of the AE pipeline job
        # above. For a batch selection, keep the input method truthful by
        # passing all source Holo paths to one filesystem call.
        postprocess_inputs: list[Path] = []
        needs_postprocess_only_job = True
        for acquisition_id in selected_ids:
            acquisition = by_id[acquisition_id]
            acquisition_stage_set = set(stages_by_acquisition[acquisition_id])
            holo_path = source_holo_path(acquisition)
            if "ae" not in acquisition_stage_set:
                require_stage_h5(acquisition, "ae")
            postprocess_inputs.append(holo_path)
            if "ae" in acquisition_stage_set and len(selected_ids) == 1 and not cohort_inputs:
                needs_postprocess_only_job = False

        if needs_postprocess_only_job:
            assert postprocess_file is not None
            jobs.append(
                build_angioeye_postprocess_job(
                    postprocess_inputs,
                    postprocess_file,
                    selected_postprocesses,
                    pipeline_file=ensure_angioeye_postprocess_pipeline_file(
                        cache_dir,
                    ),
                )
            )

    return [
        replace(
            job,
            appdata_dir=cache_dir / "roaming",
            command=job.command + (angioeye_args if job.stage in {"ae", "ae_postprocess"} else ()),
        )
        if ("ae" if job.stage == "ae_postprocess" else job.stage) in configured_apps
        else job
        for job in jobs
    ]
