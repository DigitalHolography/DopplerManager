"""Structural checks shared by scanning, dependency checks and publication.

No image stacks are materialized. A usable structure is not a scientific QC pass.
"""
from __future__ import annotations

import json
from numbers import Integral
from pathlib import Path

import h5py


def expected_h5_name(acquisition_id: str, stage: str) -> str:
    suffix = "HD_output" if stage == "hd" else stage.upper()
    return f"{acquisition_id}_{suffix}.h5"


def transaction_path(destination: Path) -> Path:
    return destination.with_name(f".dm-{destination.name}.pending")


def _array(handle: h5py.File, name: str, rank: int, *, kinds: str = "biuf") -> tuple[int, ...]:
    data = handle.get(name)
    if not isinstance(data, h5py.Dataset) or not data.size or data.ndim != rank:
        raise ValueError(f"Expected a non-empty {rank}-D dataset at /{name}")
    if data.dtype.kind not in kinds:
        raise ValueError(f"Expected numeric data at /{name}")
    return data.shape


def _check_hd(handle: h5py.File) -> None:
    # These are DopplerView's required input volumes, including legacy names.
    shapes = {
        _array(handle, f"moment{i}" if f"moment{i}" in handle else f"M{i}", 3, kinds="iuf")
        for i in range(3)
    }
    if len(shapes) != 1:
        raise ValueError("HD moments have inconsistent shapes")
    frames = shapes.pop()[0]
    for key in ("expected_batches", "written_batches"):
        if key in handle.attrs:
            value = handle.attrs[key]
            if not isinstance(value, Integral) or value != frames:
                raise ValueError(f"{key}={value!r} disagrees with {frames} HD frames")


def _check_dv(handle: h5py.File) -> None:
    report = handle.get("metadata/run_report")
    if report is not None:
        if not isinstance(report, h5py.Dataset) or report.shape != ():
            raise ValueError("Invalid DV run report")
        data = json.loads(report[()])
        if not isinstance(data, dict) or data.get("status") != "success":
            raise ValueError("DV run report does not indicate success")
        steps = data.get("steps", {})
        targets = data.get("targets", [])
        if not isinstance(steps, dict) or not isinstance(targets, list):
            raise ValueError("Invalid DV run report targets or steps")
        for target in targets:
            if steps[target]["status"] not in {"succeeded", "cached"}:
                raise ValueError(f"DV target {target} did not finish")
    shapes = {
        _array(handle, f"segmentation/Retina/{vessel}_mask", 2)
        for vessel in ("artery", "vein")
    }
    if len(shapes) != 1:
        raise ValueError("DV retinal masks have inconsistent shapes")


def _has_data(group: h5py.Group) -> bool:
    def numeric(_name, node):
        if isinstance(node, h5py.Dataset) and node.size and node.dtype.kind in "biufc":
            return True
        return None

    return group.visititems(numeric) is True


def _check_ef(handle: h5py.File) -> None:
    for key in ("pipeline_failures", "execution_variant_failures"):
        if key in handle.attrs and json.loads(handle.attrs[key]) != {}:
            raise ValueError(f"EyeFlow reports {key}")
    if "pipeline_status" in handle.attrs:
        status = json.loads(handle.attrs["pipeline_status"])
        outcomes = [status["shared"], *status["variants"].values()]
        if not any(outcomes) or any(
            value != "succeeded" for group in outcomes for value in group.values()
        ):
            raise ValueError("EyeFlow pipelines did not all succeed")
    roots = (
        "ProcessingMoments", "ProcessingBandRatio", "ProcessingWidth",
        "ProcessingSpectrograms", "Processing", "ProcessingAlt", "Metrics",
    )
    for root in roots:
        group = handle.get(root)
        if isinstance(group, h5py.Group) and _has_data(group):
            return
    raise ValueError("No EF analysis data found")


def validate_h5(path: Path, stage: str) -> None:
    """Raise ValueError on an unreadable, incomplete or incompatible result."""
    try:
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Unexpected symbolic link")
        with h5py.File(path, "r") as handle:
            if "run_status" in handle.attrs:
                status = handle.attrs["run_status"]
                if isinstance(status, bytes):
                    status = status.decode()
                valid = {"hd": {"complete"}, "dv": {"success"}}.get(stage, {"success", "complete"})
                if status not in valid:
                    raise ValueError(f"run_status={status!r}")
            if stage == "hd":
                _check_hd(handle)
            elif stage == "dv":
                _check_dv(handle)
            elif stage == "ef":
                _check_ef(handle)
            else:
                raise ValueError(f"Unknown validation stage {stage}")
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ValueError(f"Invalid {stage.upper()} output {path.name}: {exc}") from exc
