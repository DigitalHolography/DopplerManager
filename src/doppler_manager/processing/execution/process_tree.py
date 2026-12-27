"""Contain the launcher and its writers until stage publication is safe."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from .outputs import ProducerStopUnconfirmed


_STOP_TIMEOUT = 10.0
_CREATE_SUSPENDED = 0x00000004


def _group_active(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    if not sys.platform.startswith("linux"):
        return True
    # In containers PID 1 may never reap orphaned zombies. They cannot write,
    # but killpg(..., 0) still sees their group. Fail closed on inspection errors.
    saw_zombie = False
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            fields = (entry / "stat").read_bytes().rsplit(b")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        if int(fields[2]) == pgid:
            if fields[0] != b"Z":
                return True
            saw_zombie = True
    return not saw_zombie


def _active(process: subprocess.Popen, job: _WindowsJob | None) -> bool:
    return job.active() if job is not None else _group_active(process.pid)


def _stop(process: subprocess.Popen, job: _WindowsJob | None) -> None:
    if job is not None:
        if job.assigned:
            job.terminate()
        else:
            # Assignment failed before the suspended process could start.
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=_STOP_TIMEOUT)
    deadline = time.monotonic() + _STOP_TIMEOUT
    while _active(process, job):
        if time.monotonic() >= deadline:
            raise TimeoutError("Producer workers have not exited")
        time.sleep(0.05)


@contextmanager
def running_producer(command, **options):
    """Stop the complete writer tree before the caller can roll back a stage."""
    job = _WindowsJob() if os.name == "nt" else None
    try:
        try:
            process = subprocess.Popen(
                command, **options,
                start_new_session=job is None,
                creationflags=(_CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW) if job else 0,
            )
        except OSError:
            raise  # The OS rejected process creation.
        except BaseException as exc:
            raise ProducerStopUnconfirmed("Interrupted during producer launch") from exc
        try:
            if job is not None:
                job.assign_and_resume(process)
            yield process
            if _active(process, job):
                raise RuntimeError("Producer exited with active workers")
        except BaseException:
            try:
                _stop(process, job)
            except BaseException as exc:
                raise ProducerStopUnconfirmed(
                    "Cannot confirm producer shutdown. Preserve pending outputs for manual recovery."
                ) from exc
            raise
        finally:
            # Pipe cleanup must never mask an unconfirmed stop.
            if process.stdout is not None:
                with suppress(OSError):
                    process.stdout.close()
    finally:
        if job is not None:
            job.close()


class _WindowsJob:
    """Keep the packaged Manager wrapper and isolated Python runtime in one job.

    Popen closes the primary thread handle, so find that thread with Toolhelp.
    The process is created suspended to prevent a worker escaping before assignment.
    """

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as w

        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.CreateJobObjectW.restype = w.HANDLE
        self.api.CreateToolhelp32Snapshot.restype = w.HANDLE
        self.api.OpenThread.restype = w.HANDLE
        self.handle = w.HANDLE(self.api.CreateJobObjectW(None, None))
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.assigned = False

    def assign_and_resume(self, process: subprocess.Popen) -> None:
        import ctypes
        from ctypes import wintypes as w

        class ThreadEntry(ctypes.Structure):
            _fields_ = [
                ("size", w.DWORD), ("usage", w.DWORD), ("tid", w.DWORD),
                ("owner_pid", w.DWORD), ("priority", w.LONG), ("delta", w.LONG),
                ("flags", w.DWORD),
            ]

        if not self.api.AssignProcessToJobObject(self.handle, w.HANDLE(int(process._handle))):
            raise ctypes.WinError(ctypes.get_last_error())
        self.assigned = True
        snapshot = w.HANDLE(self.api.CreateToolhelp32Snapshot(0x04, 0))  # TH32CS_SNAPTHREAD
        if snapshot.value == w.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            entry = ThreadEntry()
            entry.size = ctypes.sizeof(entry)
            found = self.api.Thread32First(snapshot, ctypes.byref(entry))
            while found:
                if entry.owner_pid == process.pid:
                    thread = w.HANDLE(self.api.OpenThread(0x02, False, entry.tid))  # THREAD_SUSPEND_RESUME
                    if not thread:
                        raise ctypes.WinError(ctypes.get_last_error())
                    try:
                        if self.api.ResumeThread(thread) != 1:
                            raise RuntimeError("Could not resume the suspended producer")
                    finally:
                        self.api.CloseHandle(thread)
                    return
                entry.size = ctypes.sizeof(entry)
                found = self.api.Thread32Next(snapshot, ctypes.byref(entry))
            raise RuntimeError("Could not find the suspended producer thread")
        finally:
            self.api.CloseHandle(snapshot)

    def terminate(self) -> None:
        import ctypes

        if not self.api.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def active(self) -> bool:
        import ctypes
        from ctypes import wintypes as w

        # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION, JobObjectBasicAccountingInformation = 1.
        class Accounting(ctypes.Structure):
            _fields_ = [
                ("times", ctypes.c_longlong * 4), ("page_faults", w.DWORD),
                ("total", w.DWORD), ("active", w.DWORD), ("terminated", w.DWORD),
            ]

        info = Accounting()
        if not self.api.QueryInformationJobObject(
            self.handle, 1, ctypes.byref(info), ctypes.sizeof(info), None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(info.active)

    def close(self) -> None:
        self.api.CloseHandle(self.handle)
