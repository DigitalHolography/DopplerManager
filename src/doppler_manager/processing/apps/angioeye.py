from __future__ import annotations

import time
from collections.abc import Sequence
from pathlib import Path
from tempfile import mkdtemp

from doppler_manager.exports import match_cohort_entries
from doppler_manager.models import AcquisitionResult
from doppler_manager.processing.core.commands import command_prefix_for_stage
from doppler_manager.processing.core.models import AngioEyeCohortInput, ProcessingJob
from doppler_manager.processing.core.paths import safe_resolve


def resolve_angioeye_cohorts(acquisitions: list[AcquisitionResult], text: str) -> dict[str, str]:
    assignments: dict[str, str] = {}
    for cohort, entries in match_cohort_entries(acquisitions, text).items():
        for _entry, index in entries:
            if index is None:
                continue
            file_id = acquisitions[index].acquisition_id
            if assignments.setdefault(file_id, cohort) != cohort:
                raise ValueError(f"{file_id} is assigned to more than one cohort.")
    missing = [item.acquisition_id for item in acquisitions if item.acquisition_id not in assignments]
    if missing:
        details = ", ".join(missing[:5])
        if len(missing) > 5:
            details += f" and {len(missing) - 5} more"
        raise ValueError(f"The cohort list is missing assignments for {details}.")
    return assignments


def build_angioeye_call(
    holo_path: Path,
    pipeline_file: Path | None,
    output_root: Path,
    postprocess_file: Path | None = None,
) -> tuple[str, ...]:
    command = (*command_prefix_for_stage("ae"), "--data", str(holo_path))
    if pipeline_file is not None:
        command += ("--pipelines", str(pipeline_file))
    command += ("--output", str(output_root))
    if postprocess_file is not None:
        command += ("--postprocesses", str(postprocess_file))
    return command


def build_angioeye_job(
    acquisition_id: str,
    holo_path: Path,
    pipeline_file: Path | None,
    temp_root: Path,
    destination: Path,
    postprocess_file: Path | None = None,
) -> ProcessingJob:
    return ProcessingJob(
        acquisition_id=acquisition_id,
        stage="ae",
        command=build_angioeye_call(
            holo_path,
            pipeline_file,
            temp_root,
            postprocess_file,
        ),
        cwd=holo_path.parent,
        description=f"{acquisition_id}: AngioEye",
        ae_temp_root=temp_root,
        ae_destination=destination,
        # Settings-driven runs replace previous results at installation.
        stage_destination=destination if pipeline_file is not None else None,
    )


def build_angioeye_cohort_job(
    inputs: Sequence[AngioEyeCohortInput], pipeline_file: Path | None, cache_dir: Path,
) -> ProcessingJob:
    parent = cache_dir / "processing" / "angioeye_cohorts"
    parent.mkdir(parents=True, exist_ok=True)
    run_dir = Path(mkdtemp(prefix="cohorts-", dir=parent))
    output = run_dir / "output"
    return ProcessingJob(
        acquisition_id="__angioeye_cohort__",
        stage="ae",
        command=build_angioeye_call(run_dir / "input", pipeline_file, output),
        cwd=run_dir,
        description="AngioEye cohort analysis",
        ae_temp_root=output,
        ae_cohort_inputs=tuple(inputs),
    )


def angioeye_temp_root(cache_dir: Path, acquisition_id: str) -> Path:
    token = time.strftime("%Y%m%d_%H%M%S")
    safe_id = "".join(
        char if char.isalnum() or char in {"-", "_"} else "_" for char in acquisition_id
    )
    return (
        safe_resolve(cache_dir) / "processing" / "angioeye_runs" / f"{safe_id}_{token}"
    )
