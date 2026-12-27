from __future__ import annotations

from pathlib import Path

from doppler_manager.integrity import expected_h5_name, transaction_path, validate_h5
from doppler_manager.models import AcquisitionResult

from .constants import STAGE_OUTPUT_SUFFIXES
from .models import ProcessingJob


def source_holo_path(acquisition: AcquisitionResult) -> Path:
    if acquisition.source_holo is None:
        raise FileNotFoundError(
            f"{acquisition.acquisition_id}: source .holo file was not indexed."
        )
    return Path(acquisition.source_holo.path)


def acquisition_dir(acquisition: AcquisitionResult, holo_path: Path) -> Path:
    root = holo_path.with_suffix("")
    if root.is_symlink() or (
        acquisition.acquisition_dir and Path(acquisition.acquisition_dir.path) != root
    ):
        raise ValueError(f"Acquisition directory does not match {holo_path}")
    return root


def require_file(path: Path, acquisition_id: str, label: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{acquisition_id}: {label} not found: {path}")


def require_stage_h5(acquisition: AcquisitionResult, stage: str) -> None:
    if stage == "ae":
        if not any(Path(file.path).is_file() for file in acquisition.stages[stage].h5_files):
            raise FileNotFoundError(
                f"{acquisition.acquisition_id}: AE .h5 file is required before running downstream stages."
            )
        return
    preferred_stage_h5(acquisition, stage)


def stage_needs_processing(acquisition: AcquisitionResult, stage: str) -> bool:
    result = acquisition.stages.get(stage)
    if result is None or result.status != "complete":
        return True
    if stage == "ae":
        return False
    try:
        preferred_stage_h5(acquisition, stage)
    except (OSError, ValueError):
        return True
    return False


def preferred_stage_h5(acquisition: AcquisitionResult, stage: str) -> Path:
    """Recheck the file immediately before reuse, including on cached scans."""
    name = expected_h5_name(acquisition.acquisition_id, stage)
    result = acquisition.stages[stage]
    candidates = [Path(file.path) for file in result.h5_files if file.name == name]
    if not candidates or not candidates[0].is_file():
        raise FileNotFoundError(
            f"{acquisition.acquisition_id}: {stage.upper()} .h5 file is required "
            "before running downstream stages."
        )
    if len(candidates) != 1 or acquisition.ambiguous or result.status == "error":
        raise ValueError(f"Unusable or ambiguous {stage.upper()} output for {acquisition.acquisition_id}")
    path = candidates[0]
    directory = stage_output_dir(
        acquisition_dir(acquisition, source_holo_path(acquisition)), acquisition.acquisition_id, stage
    )
    if path.parent != directory / "h5" and not (stage == "ae" and path.parent == directory):
        raise ValueError(f"Unexpected {stage.upper()} output location: {path}")
    if transaction_path(directory).exists() or directory.is_symlink() or path.is_symlink():
        raise ValueError(f"Unfinished publication or unexpected link: {directory}")
    if stage != "ae":
        validate_h5(path, stage)
    return path


def expected_eyeflow_h5_path(acquisition_id: str, acquisition_dir: Path) -> Path:
    return acquisition_dir / f"{acquisition_id}_EF" / "h5" / f"{acquisition_id}_EF.h5"


def stage_output_dir(acquisition_dir: Path, acquisition_id: str, stage: str) -> Path:
    return acquisition_dir / f"{acquisition_id}{STAGE_OUTPUT_SUFFIXES[stage]}"


def select_angioeye_h5(temp_root: Path, acquisition_id: str) -> Path:
    if not temp_root.is_dir():
        raise FileNotFoundError(f"Expected AngioEye output folder was not created: {temp_root}")

    h5_paths = sorted(temp_root.rglob("*.h5"), key=lambda path: str(path).lower())
    if not h5_paths:
        raise FileNotFoundError(f"No AngioEye .h5 output was created under: {temp_root}")

    preferred_names = (
        f"{acquisition_id}_EF_pipelines_result.h5",
        f"{acquisition_id}_pipelines_result.h5",
        f"{acquisition_id}_AE.h5",
    )
    by_name = {path.name: path for path in h5_paths}
    for name in preferred_names:
        if name in by_name:
            return by_name[name]
    return h5_paths[0]


def validate_stage_destination(job: ProcessingJob, destination: Path) -> None:
    suffix = STAGE_OUTPUT_SUFFIXES.get(job.stage)
    if suffix is None:
        raise RuntimeError(f"Unknown processing stage: {job.stage}")

    expected_name = f"{job.acquisition_id}{suffix}"
    resolved_parent = safe_resolve(destination.parent)
    resolved_destination = safe_resolve(destination)
    if (
        destination.name != expected_name or resolved_destination.parent != resolved_parent
        or destination.parent.name != job.acquisition_id or destination.parent.is_symlink()
        or resolved_parent != safe_resolve(job.cwd / job.acquisition_id)
    ):
        raise RuntimeError(f"Refusing unexpected stage output path: {destination}")


def safe_resolve(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path.absolute()
