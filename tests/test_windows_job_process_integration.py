"""Real Windows integration checks for the private Job Object launcher."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from src.core.windows_job_process import (
    CREATE_NO_WINDOW,
    WAIT_TIMEOUT,
    WindowsJobProcess,
)


pytestmark = pytest.mark.skipif(os.name != "nt", reason="integração real requer Windows")


_HANDLE_FLAG_INHERIT = 0x00000001


class _Kernel32:
    """Small test-only facade for the native handles used by these checks."""

    def __init__(self) -> None:
        self.dll = ctypes.WinDLL("kernel32", use_last_error=True)
        self.dll.CreateEventW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        self.dll.CreateEventW.restype = wintypes.HANDLE
        self.dll.SetHandleInformation.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
        ]
        self.dll.SetHandleInformation.restype = wintypes.BOOL
        self.dll.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.dll.WaitForSingleObject.restype = wintypes.DWORD
        self.dll.CloseHandle.argtypes = [wintypes.HANDLE]
        self.dll.CloseHandle.restype = wintypes.BOOL
        self.dll.GetCurrentProcess.argtypes = []
        self.dll.GetCurrentProcess.restype = wintypes.HANDLE
        self.dll.GetProcessHandleCount.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.dll.GetProcessHandleCount.restype = wintypes.BOOL

    @staticmethod
    def _raise_last_error() -> None:
        raise ctypes.WinError(ctypes.get_last_error())

    def create_inheritable_event(self) -> int:
        handle = self.dll.CreateEventW(None, True, False, None)
        if not handle:
            self._raise_last_error()
        return int(getattr(handle, "value", handle))

    def make_inheritable(self, handle: int) -> None:
        if not self.dll.SetHandleInformation(
            handle,
            _HANDLE_FLAG_INHERIT,
            _HANDLE_FLAG_INHERIT,
        ):
            self._raise_last_error()

    def wait_zero(self, handle: int) -> int:
        return int(self.dll.WaitForSingleObject(handle, 0))

    def close(self, handle: int) -> None:
        if handle and not self.dll.CloseHandle(handle):
            self._raise_last_error()

    def handle_count(self) -> int:
        value = wintypes.DWORD()
        if not self.dll.GetProcessHandleCount(
            self.dll.GetCurrentProcess(), ctypes.byref(value)
        ):
            self._raise_last_error()
        return int(value.value)


def _stdio_paths(run_dir: Path) -> tuple[Path, Path]:
    return (
        run_dir / "stdout com espaços.bin",
        run_dir / "stderr com espaços.bin",
    )


def _payload_worker_code() -> str:
    return (
        "import ctypes, json, sys\n"
        "from ctypes import wintypes\n"
        "kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)\n"
        "kernel32.SetEvent.argtypes = [wintypes.HANDLE]\n"
        "kernel32.SetEvent.restype = wintypes.BOOL\n"
        "kernel32.SetEvent(int(sys.argv[1]))\n"
        "payload = sys.stdin.buffer.read().decode('utf-8')\n"
        "value = {'payload': payload, 'argv': sys.argv[2]}\n"
        "sys.stdout.buffer.write(json.dumps(value, ensure_ascii=False).encode('utf-8'))\n"
        "sys.stdout.buffer.flush()\n"
    )


def _run_payload_case(root: Path, api: _Kernel32, ordinal: str) -> None:
    run_dir = root / f"payload run {ordinal}"
    run_dir.mkdir(parents=True, exist_ok=False)
    stdout_path, stderr_path = _stdio_paths(run_dir)
    event = api.create_inheritable_event()
    api.make_inheritable(event)
    process: WindowsJobProcess | None = None
    stdout = None
    stderr = None
    label = "ação com espaços"
    payload = "payload UTF-8: ação — 日本語"
    try:
        stdout = stdout_path.open("w+b")
        stderr = stderr_path.open("w+b")
        process = WindowsJobProcess(
            [
                sys.executable,
                "-c",
                _payload_worker_code(),
                str(event),
                label,
            ],
            cwd=run_dir,
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            creationflags=CREATE_NO_WINDOW,
        )
        assert process.communicate(payload.encode("utf-8"), timeout=5) == 0
        stdout.flush()
        stdout.seek(0)
        result = json.loads(stdout.read().decode("utf-8"))
        assert result == {"argv": label, "payload": payload}
        assert api.wait_zero(event) == WAIT_TIMEOUT
        assert process.snapshot().tree_complete is True
    finally:
        try:
            if process is not None:
                process.wait(timeout=5)
        finally:
            if stdout is not None:
                stdout.close()
            if stderr is not None:
                stderr.close()
            api.close(event)


def test_real_job_process_payload_handles_and_warmup(tmp_path: Path) -> None:
    """Exercise Unicode/stdin/argv and verify repeated launch cleanup."""

    api = _Kernel32()
    for ordinal in range(2):
        _run_payload_case(tmp_path, api, f"warmup {ordinal}")

    gc.collect()
    before = api.handle_count()
    for ordinal in range(8):
        _run_payload_case(tmp_path, api, f"measured {ordinal}")
    gc.collect()
    after = api.handle_count()

    assert after <= before, f"native handle count grew: before={before}, after={after}"


def _wait_for_file(path: Path, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while not path.exists():
        if time.monotonic() >= deadline:
            raise AssertionError(f"worker barrier was not created: {path}")
        time.sleep(0.01)


def test_snapshot_stays_responsive_while_worker_waits(tmp_path: Path) -> None:
    """A bounded snapshot observes a live worker before natural completion."""

    run_dir = tmp_path / "snapshot cwd com espaços"
    run_dir.mkdir()
    barrier = run_dir / "worker barrier.txt"
    release = run_dir / "worker release.txt"
    stdout_path, stderr_path = _stdio_paths(run_dir)
    process: WindowsJobProcess | None = None
    stdout = None
    stderr = None
    worker_code = (
        "import pathlib, sys, time\n"
        "barrier = pathlib.Path(sys.argv[1])\n"
        "release = pathlib.Path(sys.argv[2])\n"
        "barrier.write_text('ready', encoding='utf-8')\n"
        "deadline = time.monotonic() + 4.0\n"
        "while not release.exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.01)\n"
        "if not release.exists():\n"
        "    raise SystemExit(3)\n"
        "sys.stdout.buffer.write(b'natural completion')\n"
        "sys.stdout.buffer.flush()\n"
    )
    waiter: threading.Thread | None = None
    snapshot_thread: threading.Thread | None = None
    waiter_started = threading.Event()
    waiter_done = threading.Event()
    snapshot_done = threading.Event()
    waiter_result: list[int] = []
    waiter_errors: list[BaseException] = []
    snapshot_result: list[tuple[object, float]] = []
    snapshot_errors: list[BaseException] = []
    pending_error: BaseException | None = None
    try:
        stdout = stdout_path.open("w+b")
        stderr = stderr_path.open("w+b")
        process = WindowsJobProcess(
            [sys.executable, "-c", worker_code, str(barrier), str(release)],
            cwd=run_dir,
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            creationflags=CREATE_NO_WINDOW,
        )
        _wait_for_file(barrier, timeout=3)

        assert process is not None

        def wait_for_worker() -> None:
            waiter_started.set()
            try:
                waiter_result.append(process.wait(timeout=5))
            except BaseException as exc:  # noqa: BLE001
                waiter_errors.append(exc)
            finally:
                waiter_done.set()

        def take_snapshot() -> None:
            started = time.monotonic()
            try:
                snapshot_result.append((process.snapshot(), time.monotonic() - started))
            except BaseException as exc:  # noqa: BLE001
                snapshot_errors.append(exc)
            finally:
                snapshot_done.set()

        waiter = threading.Thread(target=wait_for_worker, name="e016-waiter")
        waiter.start()
        assert waiter_started.wait(timeout=1)
        # Give the waiter time to enter process.wait before competing for the
        # process lock; the release file keeps the root alive throughout.
        time.sleep(0.05)

        snapshot_thread = threading.Thread(target=take_snapshot, name="e016-snapshot")
        snapshot_thread.start()
        assert snapshot_done.wait(timeout=0.5), "snapshot did not return within 0.5s"
        assert not waiter_done.is_set(), "waiter finished before the release barrier"
        assert not snapshot_errors
        snapshot, elapsed = snapshot_result[0]
        assert elapsed < 0.5, f"snapshot took {elapsed:.3f}s"
        assert snapshot.root_running is True
        assert snapshot.membership_confirmed is True
        assert snapshot.active_processes is not None and snapshot.active_processes >= 1
        assert snapshot.tree_complete is False

        release.write_text("release", encoding="utf-8")
        waiter.join(timeout=5)
        assert not waiter.is_alive(), "waiter did not finish after release"
        if waiter_errors:
            raise waiter_errors[0]
        assert waiter_result == [0]
    except BaseException as exc:  # noqa: BLE001
        pending_error = exc
    finally:
        try:
            # Always release the worker so cleanup remains natural and bounded,
            # including when an assertion detects a lock regression.
            release.write_text("release", encoding="utf-8")
            if snapshot_thread is not None:
                snapshot_thread.join(timeout=5)
            if waiter is not None:
                waiter.join(timeout=5)
            if waiter is not None and waiter.is_alive() and pending_error is None:
                pending_error = AssertionError("waiter did not finish during cleanup")
            if waiter_errors and pending_error is None:
                pending_error = waiter_errors[0]
            if snapshot_errors and pending_error is None:
                pending_error = snapshot_errors[0]
            if process is not None:
                process.wait(timeout=5)
        finally:
            if stdout is not None:
                stdout.close()
            if stderr is not None:
                stderr.close()
    if pending_error is not None:
        raise pending_error


def test_real_job_process_preserves_exit_code_259(tmp_path: Path) -> None:
    """259 is a valid completed exit code, not the STILL_ACTIVE sentinel."""

    run_dir = tmp_path / "exit code cwd com espaços"
    run_dir.mkdir()
    stdout_path, stderr_path = _stdio_paths(run_dir)
    process: WindowsJobProcess | None = None
    stdout = None
    stderr = None
    try:
        stdout = stdout_path.open("w+b")
        stderr = stderr_path.open("w+b")
        process = WindowsJobProcess(
            [sys.executable, "-c", "import sys; sys.exit(259)"],
            cwd=run_dir,
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            creationflags=CREATE_NO_WINDOW,
        )
        assert process.communicate(b"", timeout=5) == 259
        assert process.returncode == 259
        snapshot = process.snapshot()
        assert snapshot.root_running is False
        assert snapshot.root_returncode == 259
        assert snapshot.tree_complete is True
    finally:
        try:
            if process is not None:
                process.wait(timeout=5)
        finally:
            if stdout is not None:
                stdout.close()
            if stderr is not None:
                stderr.close()
