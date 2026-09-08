"""Tests for the private Windows Job Object process launcher."""

from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from src.core.windows_job_process import (
    CREATE_BREAKAWAY_FROM_JOB,
    CREATE_SUSPENDED,
    EXTENDED_STARTUPINFO_PRESENT,
    STILL_ACTIVE,
    WindowsJobProcess,
    WindowsJobProcessError,
)


class _FakeStdin(io.BytesIO):
    def __init__(self) -> None:
        super().__init__()
        self.flush_calls = 0

    def flush(self) -> None:
        self.flush_calls += 1
        super().flush()


class _FakeStartup:
    def __init__(self, handles) -> None:
        self.handles = handles
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _FakeApi:
    WAIT_OBJECT_0 = 0
    WAIT_TIMEOUT = 258
    WAIT_FAILED = 0xFFFFFFFF

    def __init__(
        self,
        *,
        assign=True,
        resume=1,
        terminate=True,
        wait=WAIT_OBJECT_0,
        query_error: BaseException | None = None,
        query_ids_error: BaseException | None = None,
        create_error: BaseException | None = None,
        close_error_handles: set[object] | None = None,
    ) -> None:
        self.calls: list[tuple[str, object]] = []
        self.assign_result = assign
        self.resume_result = resume
        self.terminate_result = terminate
        self.wait_result = wait
        self.active_counts = [1, 0]
        self.exit_code = 0
        self.stdin = _FakeStdin()
        self.startup: _FakeStartup | None = None
        self.process_info = (1201, "process-handle", "thread-handle")
        self.query_error = query_error
        self.query_ids_error = query_ids_error
        self.create_error = create_error
        self.close_error_handles = set(close_error_handles or ())

    def create_job(self):
        self.calls.append(("create_job", None))
        return "job-handle"

    def create_pipe(self):
        self.calls.append(("create_pipe", None))
        return "child-stdin", "parent-stdin"

    def open_pipe_writer(self, handle):
        self.calls.append(("open_pipe_writer", handle))
        return self.stdin

    def duplicate_handle(self, handle, inherit=True):
        duplicate = f"duplicate-{handle}-{len(self.calls)}"
        self.calls.append(("duplicate_handle", (handle, inherit, duplicate)))
        return duplicate

    def get_os_handle(self, stream):
        self.calls.append(("get_os_handle", stream))
        return stream.fileno()

    def set_handle_inherit(self, handle, inherit):
        self.calls.append(("set_handle_inherit", (handle, inherit)))

    def prepare_startup(self, handles, startupinfo=None):
        self.calls.append(("prepare_startup", handles))
        self.startup = _FakeStartup(handles)
        return self.startup

    def create_process(self, command, cwd, flags, startup, env=None):
        self.calls.append(("create_process", (tuple(command), cwd, flags)))
        if self.create_error is not None:
            raise self.create_error
        return self.process_info

    def assign_process(self, job, process):
        self.calls.append(("assign_process", (job, process)))
        return self.assign_result

    def resume_thread(self, thread):
        self.calls.append(("resume_thread", thread))
        return self.resume_result

    def terminate_process(self, process, exit_code):
        self.calls.append(("terminate_process", (process, exit_code)))
        return self.terminate_result

    def wait_handle(self, handle, timeout_ms):
        self.calls.append(("wait_handle", (handle, timeout_ms)))
        return self.wait_result

    def query_job_active(self, job):
        self.calls.append(("query_job_active", job))
        if self.query_error is not None:
            raise self.query_error
        if not self.active_counts:
            return self.active_counts[-1] if self.active_counts else 0
        return self.active_counts.pop(0)

    def query_job_process_ids(self, job):
        self.calls.append(("query_job_process_ids", job))
        if self.query_ids_error is not None:
            raise self.query_ids_error
        return (self.process_info[0],)

    def get_exit_code(self, process):
        self.calls.append(("get_exit_code", process))
        return self.exit_code

    def close_handle(self, handle):
        self.calls.append(("close_handle", handle))
        if handle in self.close_error_handles:
            raise OSError("injected CloseHandle failure")


def _streams(tmp_path: Path):
    stdout = (tmp_path / "stdout.bin").open("w+b")
    stderr = (tmp_path / "stderr.bin").open("w+b")
    return stdout, stderr


def test_launcher_assigns_before_resuming_and_releases_handles(tmp_path: Path) -> None:
    api = _FakeApi()
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )

        names = [name for name, _ in api.calls]
        assert names.index("create_process") < names.index("assign_process")
        assert names.index("assign_process") < names.index("resume_thread")
        flags = next(value for name, value in api.calls if name == "create_process")[2]
        assert flags & CREATE_SUSPENDED
        assert flags & EXTENDED_STARTUPINFO_PRESENT
        assert process.pid == 1201
        assert process.snapshot().root_pid == 1201

        assert process.communicate(b"request") == 0
        assert process.returncode == 0
        assert process.snapshot().tree_complete is True
        assert api.startup is not None and api.startup.closed is True
        assert ("close_handle", "thread-handle") in api.calls
        assert ("close_handle", "process-handle") in api.calls
        assert ("close_handle", "job-handle") in api.calls
    finally:
        stdout.close()
        stderr.close()


def test_launcher_passes_only_owned_inheritable_stdio_handles(tmp_path: Path) -> None:
    api = _FakeApi()
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )

        assert process.pid == 1201
        assert api.startup is not None
        handles = api.startup.handles
        assert len(handles) == 3
        assert handles[0] == "child-stdin"
        assert handles[1] != stdout.fileno()
        assert handles[2] != stderr.fileno()
        inherit_calls = [value for name, value in api.calls if name == "set_handle_inherit"]
        assert ("child-stdin", True) in inherit_calls
        assert ("parent-stdin", False) in inherit_calls
        assert (stdout.fileno(), True) not in inherit_calls
        assert (stderr.fileno(), True) not in inherit_calls
    finally:
        stdout.close()
        stderr.close()


@pytest.mark.parametrize("failure", ["assign", "resume"])
def test_launcher_terminates_suspended_worker_on_startup_failure(
    tmp_path: Path, failure: str
) -> None:
    api = _FakeApi(
        assign=failure != "assign",
        resume=1 if failure != "resume" else 0xFFFFFFFF,
    )
    stdout, stderr = _streams(tmp_path)
    try:
        with pytest.raises(WindowsJobProcessError) as exc_info:
            WindowsJobProcess(
                ["python.exe", "-c", "pass"],
                cwd=str(tmp_path),
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                api=api,
            )

        assert exc_info.value.process is None
        names = [name for name, _ in api.calls]
        assert "resume_thread" not in names if failure == "assign" else True
        assert names.index("terminate_process") < names.index("wait_handle")
        assert ("close_handle", "process-handle") in api.calls
        assert ("close_handle", "thread-handle") in api.calls
        assert ("close_handle", "job-handle") in api.calls
    finally:
        stdout.close()
        stderr.close()


@pytest.mark.parametrize("resume_result", [0, True, 0xFFFFFFFF])
def test_launcher_rejects_unexpected_resume_count(tmp_path: Path, resume_result: object) -> None:
    api = _FakeApi(resume=resume_result)
    stdout, stderr = _streams(tmp_path)
    try:
        with pytest.raises(WindowsJobProcessError) as exc_info:
            WindowsJobProcess(
                ["python.exe", "-c", "pass"],
                cwd=str(tmp_path),
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                api=api,
            )
        assert exc_info.value.process is None
        assert [name for name, _ in api.calls].count("resume_thread") == 1
    finally:
        stdout.close()
        stderr.close()


def test_launcher_closes_owned_handles_when_create_process_fails(tmp_path: Path) -> None:
    api = _FakeApi(create_error=OSError("injected CreateProcessW failure"))
    stdout, stderr = _streams(tmp_path)
    try:
        with pytest.raises(WindowsJobProcessError) as exc_info:
            WindowsJobProcess(
                ["python.exe", "-c", "pass"],
                cwd=str(tmp_path),
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                api=api,
            )
        assert exc_info.value.process is None
        names = [name for name, _ in api.calls]
        assert "create_process" in names
        assert "job-handle" in [value for name, value in api.calls if name == "close_handle"]
        assert "child-stdin" in [value for name, value in api.calls if name == "close_handle"]
        assert any(name == "duplicate_handle" for name, _ in api.calls)
    finally:
        stdout.close()
        stderr.close()


def test_unconfirmed_startup_cleanup_exports_private_process_for_queue_blocking(
    tmp_path: Path,
) -> None:
    api = _FakeApi(assign=False, terminate=False, wait=False)
    stdout, stderr = _streams(tmp_path)
    try:
        with pytest.raises(WindowsJobProcessError) as exc_info:
            WindowsJobProcess(
                ["python.exe", "-c", "pass"],
                cwd=str(tmp_path),
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                api=api,
            )

        orphan = exc_info.value.process
        assert orphan is not None
        assert orphan.pid == 1201
        assert ("close_handle", "process-handle") not in api.calls
        assert ("close_handle", "job-handle") not in api.calls
    finally:
        stdout.close()
        stderr.close()


def test_query_failure_does_not_treat_root_exit_as_tree_completion(tmp_path: Path) -> None:
    api = _FakeApi(query_error=OSError("injected QueryInformationJobObject failure"))
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )
        assert process.poll() is None
        snapshot = process.snapshot()
        assert snapshot.membership_confirmed is False
        assert snapshot.active_processes is None
        assert snapshot.tree_complete is False
    finally:
        stdout.close()
        stderr.close()


def test_process_id_query_failure_does_not_report_membership_as_empty(tmp_path: Path) -> None:
    api = _FakeApi(query_ids_error=OSError("injected process ID query failure"))
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )
        snapshot = process.snapshot()
        assert snapshot.membership_confirmed is False
        assert snapshot.active_processes is None
        assert snapshot.active_process_ids == ()
        assert process.poll() is None
    finally:
        stdout.close()
        stderr.close()


def test_still_active_numeric_exit_code_is_preserved_after_tree_completion(tmp_path: Path) -> None:
    api = _FakeApi()
    api.exit_code = STILL_ACTIVE
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )
        assert process.communicate(b"request") == STILL_ACTIVE
        assert process.returncode == STILL_ACTIVE
    finally:
        stdout.close()
        stderr.close()


def test_close_handle_failure_is_reported_and_keeps_owned_process_handle(tmp_path: Path) -> None:
    api = _FakeApi(close_error_handles={"process-handle"})
    stdout, stderr = _streams(tmp_path)
    try:
        process = WindowsJobProcess(
            ["python.exe", "-c", "pass"],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            api=api,
        )
        with pytest.raises(WindowsJobProcessError, match="limpeza") as exc_info:
            process.communicate(b"request")
        assert exc_info.value.process is process
        assert process.cleanup_confirmed is False
        assert process.cleanup_error is not None
        assert process._process_handle == "process-handle"
        # The tree is already confirmed; a queue reaping this wrapper can
        # establish seriality without another blocking wait.
        assert process.wait() == 0
    finally:
        stdout.close()
        stderr.close()


def test_breakaway_creation_is_rejected_before_launch(tmp_path: Path) -> None:
    api = _FakeApi()
    stdout, stderr = _streams(tmp_path)
    try:
        with pytest.raises(ValueError, match="(?i)breakaway"):
            WindowsJobProcess(
                ["python.exe"],
                cwd=str(tmp_path),
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                creationflags=CREATE_BREAKAWAY_FROM_JOB,
                api=api,
            )
        assert not any(name == "create_process" for name, _ in api.calls)
    finally:
        stdout.close()
        stderr.close()


@pytest.mark.skipif(os.name != "nt", reason="teste de árvore real requer Windows")
def test_real_worker_and_child_are_job_members_without_waiting_external_sentinel(
    tmp_path: Path,
) -> None:
    pytest.importorskip("msvcrt")
    child_pid_path = tmp_path / "child.pid"
    sentinel = subprocess.Popen(
        [str(Path(sys.executable)), "-c", "import time; time.sleep(2)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    worker = (
        "import os, pathlib, subprocess, sys, time; "
        f"p=pathlib.Path({str(child_pid_path)!r}); "
        "child=subprocess.Popen([sys.executable,'-c',"
        "'import os,time,pathlib,sys; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(0.45)',"
        "str(p)]); "
        "print('{\"schema_version\":1,\"result_id\":\"r\",\"request_id\":\"r\",\"created_at\":\"2026-09-07T12:00:00Z\",\"status\":\"succeeded\",\"artifacts\":[],\"metrics\":{}}', flush=True)"
    )
    stdout = (tmp_path / "stdout.bin").open("w+b")
    stderr = (tmp_path / "stderr.bin").open("w+b")
    try:
        process = WindowsJobProcess(
            [str(Path(sys.executable)), "-c", worker],
            cwd=str(tmp_path),
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
        )
        process.stdin.close()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not child_pid_path.exists():
            time.sleep(0.01)
        assert child_pid_path.exists()
        child_pid = int(child_pid_path.read_text())
        snapshot = process.snapshot()
        assert snapshot.membership_confirmed is True
        assert child_pid in snapshot.active_process_ids
        assert process.pid in snapshot.active_process_ids or snapshot.root_running is False
        started = time.monotonic()
        assert process.wait() == 0
        assert time.monotonic() - started >= 0.25
        assert sentinel.poll() is None
        assert process.snapshot().tree_complete is True
    finally:
        stdout.close()
        stderr.close()
        sentinel.terminate()
        sentinel.wait(timeout=5)
