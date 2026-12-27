"""Cancellation must account for workers spawned by the packaged launcher."""
import sys
import time

import pytest

from doppler_manager.integrity import transaction_path
from doppler_manager.processing import ProcessingJob
from doppler_manager.processing.execution import process_tree, runner
from doppler_manager.processing.execution.outputs import ProducerStopUnconfirmed


def _job(tmp_path, script):
    stage = tmp_path / "sample" / "sample_HD"
    stage.mkdir(parents=True)
    (stage / "old").write_text("intact")
    return ProcessingJob("sample", "hd", (sys.executable, "-c", script),
                         tmp_path, "sample HD", stage_destination=stage)


def _interrupt_when_ready(line):
    if line == "ready":
        raise KeyboardInterrupt


def test_cancellation_stops_launcher_and_delayed_writer_before_restoring(tmp_path):
    worker = """
from pathlib import Path
import time
stage = Path('sample/sample_HD')
stage.mkdir()
(stage / 'partial').touch()
print('ready', flush=True)
time.sleep(0.5)
(stage / 'late_write').touch()
"""
    job = _job(tmp_path, f"import subprocess,sys; subprocess.run([sys.executable, '-c', {worker!r}])")
    with pytest.raises(KeyboardInterrupt):
        runner.run_processing_jobs([job], _interrupt_when_ready)
    stage = job.stage_destination
    assert (stage / "old").read_text() == "intact"
    assert not transaction_path(stage).exists()
    time.sleep(0.7)
    assert sorted(p.name for p in stage.iterdir()) == ["old"]


def test_unconfirmed_stop_quarantines_previous_and_aborts_queue(tmp_path, monkeypatch):
    job = _job(tmp_path, """
from pathlib import Path
stage = Path('sample/sample_HD')
stage.mkdir()
(stage / 'partial').touch()
print('ready', flush=True)
""")
    started = []
    real_stop = process_tree._stop

    def uncertain_stop(process, job):
        real_stop(process, job)
        raise TimeoutError("could not verify stop")

    monkeypatch.setattr(process_tree, "_stop", uncertain_stop)
    with pytest.raises(ProducerStopUnconfirmed, match="manual recovery"):
        runner.run_processing_jobs([job, job], _interrupt_when_ready, started.append)
    assert started == [job]
    stage = job.stage_destination
    assert (stage / "partial").exists()
    assert not (stage / "old").exists()
    assert (transaction_path(stage) / "previous" / "old").read_text() == "intact"


def test_windows_stop_waits_for_workers_after_launcher_exits(monkeypatch):
    events = []

    class Job:
        assigned = True

        def terminate(self):
            events.append("terminate")

        def active(self):
            events.append("active")
            return events.count("active") < 2

    class Process:
        def wait(self, *, timeout):
            events.append("wait")

    monkeypatch.setattr(process_tree.time, "sleep", lambda _: None)
    process_tree._stop(Process(), Job())
    assert events == ["terminate", "wait", "active", "active"]
