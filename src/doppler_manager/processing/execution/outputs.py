from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from doppler_manager.integrity import expected_h5_name, transaction_path, validate_h5
from doppler_manager.processing.core.models import ProcessingJob
from doppler_manager.processing.core.paths import (
    safe_resolve,
    select_angioeye_h5,
    validate_stage_destination,
)


class ProducerStopUnconfirmed(RuntimeError):
    """A producer may still write to its destination. Keep the reservation intact."""


def prepare_processing_output(job: ProcessingJob, on_log: Callable[[str], None]) -> None:
    """Preflight only. Never remove the previous result before a job starts."""
    for stage, path in job.input_products:
        folder = path.parent.parent if path.parent.name == "h5" else path.parent
        if folder.is_symlink() or transaction_path(folder).exists():
            raise ValueError(f"Unfinished publication or unexpected link: {folder}")
        validate_h5(path, stage)
    destination = job.stage_destination
    if destination is not None:
        _check_destination(job, destination)


def _check_destination(job: ProcessingJob, destination: Path) -> None:
    validate_stage_destination(job, destination)
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise RuntimeError(f"Expected a stage output directory: {destination}")
    if transaction_path(destination).exists():
        raise RuntimeError(f"Unfinished publication at {transaction_path(destination)}")


@contextmanager
def _publication(
    job: ProcessingJob,
    destination: Path,
    *,
    direct: bool,
) -> Iterator[Path]:
    """Stage next to the destination so all publication renames stay on one volume.

    HD/DV write to fixed locations. Their previous result stays in the reservation
    until the new producer exits successfully and passes validation. A hard crash
    leaves the reservation for explicit recovery instead of reusing partial data.
    """
    _check_destination(job, destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pending = transaction_path(destination)
    pending.mkdir()  # Exclusive reservation. Never clear a pre-existing directory.
    previous = pending / "previous"
    candidate = destination if direct else pending / "candidate"
    had_previous = destination.exists()
    try:
        if direct and had_previous:
            destination.rename(previous)
            if job.stage == "dv":
                # --config_mode local reads this per-acquisition input at launch.
                local = previous / "json" / "DV_params.json"
                if local.is_file():
                    (candidate / "json").mkdir(parents=True)
                    shutil.copy2(local, candidate / "json" / local.name)
        yield candidate
        if candidate.is_symlink():
            raise ValueError(f"Unexpected link at {candidate}")
        validate_h5(candidate / "h5" / expected_h5_name(job.acquisition_id, job.stage), job.stage)
        if not direct:
            if had_previous:
                destination.rename(previous)
            candidate.rename(destination)
    except ProducerStopUnconfirmed:
        # A late writer could corrupt the restored backup. Require manual recovery.
        raise
    except BaseException:
        # Keep the whole reservation if recovery itself fails (e.g. a NAS outage).
        if previous.exists() or not had_previous:
            if destination.exists() or destination.is_symlink():
                destination.rename(pending / "failed")
            if previous.exists():
                previous.rename(destination)
        shutil.rmtree(pending)
        raise
    else:
        shutil.rmtree(pending)


@contextmanager
def direct_output(job: ProcessingJob) -> Iterator[None]:
    if job.stage_destination is not None and job.stage in {"hd", "dv"}:
        with _publication(job, job.stage_destination, direct=True):
            yield
    else:
        yield


def install_eyeflow_output(job: ProcessingJob, on_log: Callable[[str], None]) -> None:
    if job.ef_temp_root is None or job.ef_destination is None:
        raise ValueError("Missing EyeFlow output paths")
    generated = job.ef_temp_root / job.acquisition_id / f"{job.acquisition_id}_EF"
    if not generated.is_dir() or generated.is_symlink():
        raise FileNotFoundError(f"Expected EyeFlow output folder was not created: {generated}")
    with _publication(job, job.ef_destination, direct=False) as candidate:
        shutil.move(str(generated), str(candidate))
    shutil.rmtree(job.ef_temp_root, ignore_errors=True)
    on_log(f"[OUTPUT] EyeFlow -> {job.ef_destination}")


def install_angioeye_output(job: ProcessingJob, on_log: Callable[[str], None]) -> None:
    if job.ae_temp_root is None or job.ae_destination is None:
        return

    generated_h5 = select_angioeye_h5(job.ae_temp_root, job.acquisition_id)

    destination = job.ae_destination
    acquisition_root = destination.parent
    expected_name = f"{job.acquisition_id}_AE"

    resolved_acquisition = safe_resolve(acquisition_root)
    resolved_destination = safe_resolve(destination)
    if destination.name != expected_name or resolved_destination.parent != resolved_acquisition:
        raise RuntimeError(f"Refusing to replace unexpected AngioEye output path: {destination}")

    acquisition_root.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)

    target_h5_dir = destination / "h5"
    target_h5_dir.mkdir(parents=True, exist_ok=True)
    target_h5 = target_h5_dir / f"{expected_name}.h5"
    shutil.move(str(generated_h5), str(target_h5))

    for child in job.ae_temp_root.iterdir():
        if child.exists():
            target = destination / child.name
            if target.exists():
                spillover_dir = destination / "raw_output"
                spillover_dir.mkdir(parents=True, exist_ok=True)
                target = spillover_dir / child.name
            shutil.move(str(child), str(target))

    shutil.rmtree(job.ae_temp_root, ignore_errors=True)
    on_log(f"[OUTPUT] AngioEye -> {target_h5}")


def job_temp_root(job: ProcessingJob) -> Optional[Path]:
    if job.stage == "ef":
        return job.ef_temp_root
    if job.stage == "ae":
        return job.ae_temp_root
    return None
