from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class AngioEyeCohortInput:
    acquisition_id: str
    cohort: str
    holo_path: Path
    eyeflow_h5: Path
    destination: Path


@dataclass(frozen=True)
class ProcessingJob:
    acquisition_id: str
    stage: str
    command: tuple[str, ...]
    cwd: Path
    description: str
    ef_temp_root: Optional[Path] = None
    ef_destination: Optional[Path] = None
    ae_temp_root: Optional[Path] = None
    ae_destination: Optional[Path] = None
    stage_destination: Optional[Path] = None
    appdata_dir: Optional[Path] = None
    ae_cohort_inputs: tuple[AngioEyeCohortInput, ...] = ()

    @property
    def acquisition_ids(self) -> tuple[str, ...]:
        return tuple(item.acquisition_id for item in self.ae_cohort_inputs) or (self.acquisition_id,)


@dataclass(frozen=True)
class JobResult:
    job: ProcessingJob
    returncode: int

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0

