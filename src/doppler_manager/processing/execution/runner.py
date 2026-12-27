from __future__ import annotations

import codecs
import os
import subprocess
import time
from collections.abc import Callable, Sequence

from doppler_manager.processing.core.constants import PROGRESS_LOG_PREFIX
from doppler_manager.processing.core.models import JobResult, ProcessingJob
from doppler_manager.processing.runtimes import runtime_environment

from .process_tree import running_producer
from .outputs import (
    ProducerStopUnconfirmed,
    direct_output,
    install_angioeye_output,
    install_eyeflow_output,
    job_temp_root,
    prepare_processing_output,
)


class _ProducerFailed(Exception):
    """Trigger rollback without losing the child process exit code."""


def run_processing_jobs(
    jobs: Sequence[ProcessingJob],
    on_log: Callable[[str], None],
    on_job: Callable[[ProcessingJob], None] | None = None,
) -> list[JobResult]:
    results: list[JobResult] = []
    failed_acquisitions: set[str] = set()

    for job in jobs:
        if on_job is not None:
            on_job(job)
        if job.acquisition_id in failed_acquisitions or (
            job.stage == "ae_postprocess" and failed_acquisitions
        ):
            on_log(f"[SKIP] {job.description}: upstream stage failed.")
            continue

        on_log(f"[START] {job.description}")

        try:
            prepare_processing_output(job, on_log)
            on_log(f"[CMD] {format_command(job.command)}")
            with direct_output(job):
                result = run_single_job(job, on_log)
                if not result.succeeded:
                    raise _ProducerFailed
                if job.stage == "ef":
                    install_eyeflow_output(job, on_log)
                elif job.stage == "ae":
                    install_angioeye_output(job, on_log)
        except ProducerStopUnconfirmed:
            raise  # Abort the queue while a writer may still be active.
        except _ProducerFailed:
            pass  # The original result contains the exit code.
        except Exception as exc:
            on_log(f"[FAIL] Could not publish {job.description}: {exc}")
            result = JobResult(job=job, returncode=1)
        results.append(result)

        if result.succeeded:
            on_log(f"[OK] {job.description}")
        else:
            failed_acquisitions.add(job.acquisition_id)
            on_log(f"[FAIL] {job.description} exited with code {result.returncode}.")

    return results


def format_command(command: Sequence[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(list(command))
    return " ".join(quote(arg) for arg in command)


def run_single_job(job: ProcessingJob, on_log: Callable[[str], None]) -> JobResult:
    temp_root = job_temp_root(job)
    if temp_root is not None:
        temp_root.mkdir(parents=True, exist_ok=False)

    runtime_stage = "ae" if job.stage == "ae_postprocess" else job.stage
    env = runtime_environment(runtime_stage)
    env["PYTHONUNBUFFERED"] = "1"

    try:
        with running_producer(
            list(job.command),
            cwd=str(job.cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            bufsize=0,
            env=env,
        ) as process:
            return _read_process(job, process, on_log)
    except FileNotFoundError:
        on_log(f"[FAIL] Command not found: {job.command[0]}")
        return JobResult(job=job, returncode=127)


def _read_process(
    job: ProcessingJob, process: subprocess.Popen, on_log: Callable[[str], None]
) -> JobResult:
    assert process.stdout is not None
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    buffer = ""
    pending_carriage_return = False
    current_line_is_progress = False

    def emit_buffer(*, progress: bool) -> None:
        nonlocal buffer
        text = buffer.strip()
        if text:
            prefix = PROGRESS_LOG_PREFIX if progress else ""
            on_log(f"{prefix}{text}")
        buffer = ""

    def handle_output_char(char: str) -> None:
        nonlocal buffer, pending_carriage_return, current_line_is_progress
        if pending_carriage_return:
            if char == "\n":
                emit_buffer(progress=current_line_is_progress)
                current_line_is_progress = False
                pending_carriage_return = False
                return
            if char == "\r":
                return
            emit_buffer(progress=True)
            current_line_is_progress = True
            pending_carriage_return = False

        if char == "\r":
            pending_carriage_return = True
        elif char == "\n":
            emit_buffer(progress=current_line_is_progress)
            current_line_is_progress = False
        else:
            buffer += char

    while True:
        chunk = process.stdout.read(1)
        if chunk == b"" and process.poll() is not None:
            break
        if chunk == b"":
            time.sleep(0.05)
            continue
        for char in decoder.decode(chunk):
            handle_output_char(char)

    for char in decoder.decode(b"", final=True):
        handle_output_char(char)

    trailing = buffer.strip()
    if trailing:
        prefix = PROGRESS_LOG_PREFIX if current_line_is_progress else ""
        on_log(f"{prefix}{trailing}")

    return JobResult(job=job, returncode=process.wait())


def quote(value: str) -> str:
    if not value or any(char.isspace() for char in value):
        return "'" + value.replace("'", "'\"'\"'") + "'"
    return value
