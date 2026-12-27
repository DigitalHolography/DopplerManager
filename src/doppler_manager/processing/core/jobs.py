from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Optional

from doppler_manager.integrity import expected_h5_name
from doppler_manager.models import AcquisitionResult

from doppler_manager.processing.apps.angioeye import angioeye_temp_root, build_angioeye_job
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

from .constants import PROCESSING_STAGES
from .models import ProcessingJob
from .paths import (
    acquisition_dir,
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
) -> list[str]:
    needed = {
        stage
        for acquisition in acquisitions
        for stage in processing_stages_for_acquisition(
            acquisition,
            stages,
            only_incomplete=only_incomplete,
        )
    }
    return [stage for stage in PROCESSING_STAGES if stage in needed]


def processing_stages_for_acquisition(
    acquisition: AcquisitionResult,
    stages: Sequence[str],
    *,
    only_incomplete: bool = False,
) -> list[str]:
    if acquisition.ambiguous:
        return []
    selected_stage_set = set(stages)
    invalid_stages = selected_stage_set - set(PROCESSING_STAGES)
    if invalid_stages:
        raise ValueError(
            f"Unknown processing stage(s): {', '.join(sorted(invalid_stages))}"
        )

    # When a selected input must be rebuilt, selected consumers must be
    # refreshed too. A structurally valid old mask can describe a different render.
    needed: list[str] = []
    for stage in PROCESSING_STAGES:
        if stage not in selected_stage_set:
            continue
        upstream_changed = (
            (stage == "dv" and "hd" in needed)
            or (stage == "ef" and ("hd" in needed or "dv" in needed))
        )
        if not only_incomplete or upstream_changed or stage_needs_processing(acquisition, stage):
            needed.append(stage)
    return needed


def build_processing_jobs(
    acquisitions: Sequence[AcquisitionResult],
    selected_ids: Sequence[str],
    stages: Sequence[str],
    *,
    hd_settings_path: Optional[Path],
    cache_dir: Path,
    only_incomplete: bool = False,
    eyeflow_pipelines: Optional[Sequence[str]] = None,
    angioeye_pipelines: Optional[Sequence[str]] = None,
    angioeye_postprocesses: Optional[Sequence[str]] = None,
) -> list[ProcessingJob]:
    cache_dir = safe_resolve(cache_dir)
    selected_stage_set = set(stages)
    invalid_stages = selected_stage_set - set(PROCESSING_STAGES)
    if invalid_stages:
        raise ValueError(
            f"Unknown processing stage(s): {', '.join(sorted(invalid_stages))}"
        )

    by_id = {}
    selected = set(selected_ids)
    for acquisition in acquisitions:
        name = acquisition.acquisition_id
        if name in selected and (name in by_id or acquisition.ambiguous):
            raise ValueError(f"Ambiguous acquisition {name}. Select one source path.")
        by_id[name] = acquisition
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
        )
        for acquisition_id in selected_ids
    }
    needed_stage_set = {
        stage
        for acquisition_stages in stages_by_acquisition.values()
        for stage in acquisition_stages
    }

    selected_postprocesses = tuple(
        str(name).strip()
        for name in (angioeye_postprocesses or ())
        if str(name).strip()
    )
    postprocess_file = (
        ensure_angioeye_postprocess_file(cache_dir, selected_postprocesses)
        if selected_postprocesses
        else None
    )

    if "hd" in needed_stage_set:
        if hd_settings_path is None:
            raise ValueError("Select a HoloDoppler settings JSON file.")
        hd_settings_path = safe_resolve(hd_settings_path)
        if not hd_settings_path.is_file():
            raise FileNotFoundError(
                f"HoloDoppler settings file not found: {hd_settings_path}"
            )

    eyeflow_pipeline_file = (
        ensure_eyeflow_pipeline_file(cache_dir, eyeflow_pipelines)
        if "ef" in needed_stage_set
        else None
    )
    angioeye_pipeline_file = (
        ensure_angioeye_pipeline_file(cache_dir, angioeye_pipelines)
        if "ae" in needed_stage_set
        else None
    )

    def input_product(name: str, stage: str) -> tuple[str, Path]:
        acquisition = by_id[name]
        if stage in stages_by_acquisition[name]:
            parent = acquisition_dir(acquisition, source_holo_path(acquisition))
            folder = stage_output_dir(parent, name, stage)
            return stage, folder / "h5" / expected_h5_name(name, stage)
        return stage, preferred_stage_h5(acquisition, stage)

    jobs: list[ProcessingJob] = []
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
            destination = stage_output_dir(acquisition_root, acquisition_id, "dv")
            jobs.append(build_dopplerview_job(acquisition_id, holo_path, destination))

        if "ef" in acquisition_stage_set:
            require_file(holo_path, acquisition_id, "source .holo")
            assert eyeflow_pipeline_file is not None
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
            assert angioeye_pipeline_file is not None
            temp_root = angioeye_temp_root(cache_dir, acquisition_id)
            destination = stage_output_dir(acquisition_root, acquisition_id, "ae")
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
            if "ae" in acquisition_stage_set and len(selected_ids) == 1:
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

    # Record both cached and newly produced inputs for a final check at launch.
    dependencies = {"dv": ("hd",), "ef": ("hd", "dv")}
    for index, job in enumerate(jobs):
        if job.stage in dependencies:
            inputs = tuple(
                input_product(job.acquisition_id, stage) for stage in dependencies[job.stage]
            )
            jobs[index] = replace(job, input_products=inputs)
    return jobs
