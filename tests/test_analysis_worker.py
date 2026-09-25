"""Subprocess contract tests for the one-shot headless analysis worker."""

from __future__ import annotations

import json
import io
import errno
import os
from pathlib import Path
import subprocess
import sys

import pytest

from src.core.execution_contracts import (
    MAX_ENVELOPE_BYTES,
    AnalysisEvent,
    AnalysisRequest,
    AnalysisResult,
    ArtifactRef,
)
from src.core import analysis_worker


REPO_ROOT = Path(__file__).resolve().parents[1]

NOISY_EXECUTION_SCRIPT = """
import logging
import os
from src.core import analysis_worker as worker

_original = worker.execute_request

def _noisy(request, *, progress_callback=None):
    print('{\"fake\":\"python stdout\"}')
    logging.getLogger('e014-test').warning('{\"fake\":\"logging\"}')
    os.write(1, b'{\"fake\":\"native stdout\"}\\n')
    return _original(request, progress_callback=progress_callback)

worker.execute_request = _noisy
raise SystemExit(worker.main())
"""


def _guarded_pythonpath(tmp_path: Path) -> str:
    guard_dir = tmp_path / "import_guard"
    guard_dir.mkdir()
    guard = """
import builtins
import importlib.abc
import sys

_blocked = ("src.ui", "tkinter", "customtkinter")


class _BlockGuiImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in _blocked or any(fullname.startswith(prefix + ".") for prefix in _blocked):
            raise ImportError("GUI import blocked by worker subprocess test: " + fullname)
        return None


sys.meta_path.insert(0, _BlockGuiImports())
"""
    (guard_dir / "sitecustomize.py").write_text(guard, encoding="utf-8")
    return os.pathsep.join((str(guard_dir), str(REPO_ROOT)))


def _run_worker(
    tmp_path: Path,
    payload: bytes,
    *,
    pythonioencoding: str | None = None,
    args: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[bytes]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = _guarded_pythonpath(tmp_path)
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    if pythonioencoding is not None:
        environment["PYTHONIOENCODING"] = pythonioencoding
    return subprocess.run(
        [sys.executable, "-m", "src.core.analysis_worker", *args],
        cwd=REPO_ROOT,
        env=environment,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )


def _run_worker_script(
    tmp_path: Path,
    payload: bytes,
    script: str,
    *,
    args: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[bytes]:
    """Run the real worker process with a narrow in-process noise shim."""

    environment = os.environ.copy()
    environment["PYTHONPATH"] = _guarded_pythonpath(tmp_path)
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return subprocess.run(
        [sys.executable, "-c", script, *args],
        cwd=REPO_ROOT,
        env=environment,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=15,
        check=False,
    )


def _result(process: subprocess.CompletedProcess[bytes]) -> AnalysisResult:
    assert process.stdout, process.stderr.decode("utf-8", errors="replace")
    assert process.stdout.count(b"\n") == 1
    return AnalysisResult.from_json(process.stdout.decode("utf-8"))


def _error(result: AnalysisResult) -> dict[str, object]:
    value = result.metrics.get("error")
    assert isinstance(value, dict)
    return value


def test_protocol_error_wire_uses_fixed_message_without_exception_text() -> None:
    wire = analysis_worker._protocol_error_wire(
        analysis_worker.WorkerProtocolError("secret-request-id")
    )

    assert "secret-request-id" not in wire
    assert json.loads(wire)["error"]["code"] == "INVALID_REQUEST"


def test_worker_probe_runs_as_python_module_without_gui_imports(tmp_path: Path) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="probe-request",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker(tmp_path, request.to_json().encode("utf-8"))

    assert process.returncode == 0, process.stderr.decode("utf-8", errors="replace")
    assert process.stderr == b""
    result = _result(process)
    assert result.request_id == request.request_id
    assert result.status == "succeeded"
    assert result.metrics["probe"] == "worker"
    assert result.metrics["headless"] is True
    assert result.metrics["loaded_gui_modules"] == []
    assert result.metrics["probe_registered"] is False


def test_worker_result_is_utf8_even_when_console_encoding_is_legacy(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="requisição-漢字",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker(
        tmp_path,
        request.to_json().encode("utf-8"),
        pythonioencoding="cp1252",
    )

    assert process.returncode == 0, process.stderr.decode("utf-8", errors="replace")
    result = _result(process)
    assert result.request_id == request.request_id


def test_worker_probe_events_are_bounded_correlated_and_separate_from_result(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="requisição-eventos-漢字",
        created_at="2026-09-07T12:00:00Z",
    )
    events_path = tmp_path / "events.jsonl"

    process = _run_worker(
        tmp_path,
        request.to_json().encode("utf-8"),
        pythonioencoding="cp1252",
        args=("--events-path", str(events_path)),
    )

    assert process.returncode == 0, process.stderr.decode("utf-8", errors="replace")
    result = _result(process)
    assert result.request_id == request.request_id
    assert process.stderr == b""
    lines = events_path.read_bytes().splitlines()
    assert lines
    events = [AnalysisEvent.from_json(line.decode("utf-8")) for line in lines]
    assert [event.request_id for event in events] == [request.request_id] * len(events)
    assert [event.payload["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert len({event.event_id for event in events}) == len(events)
    assert events[0].event_type == "started"
    assert any(event.event_type == "progress" for event in events)
    assert events[-1].event_type == "completed"
    assert events[-1].payload["result_id"] == result.result_id
    assert all(len(line) <= MAX_ENVELOPE_BYTES for line in lines)
    assert process.stdout.count(b"\n") == 1


def test_worker_events_path_refuses_existing_file_without_overwriting(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="existing-events",
        created_at="2026-09-07T12:00:00Z",
    )
    events_path = tmp_path / "events.jsonl"
    original = b"existing bytes\n"
    events_path.write_bytes(original)

    process = _run_worker(
        tmp_path,
        request.to_json().encode("utf-8"),
        args=("--events-path", str(events_path)),
    )

    assert process.returncode == 1
    result = _result(process)
    assert result.request_id == request.request_id
    assert _error(result)["code"] == "EVENTS_PATH_EXISTS"
    assert b"EVENTS_PATH_EXISTS" in process.stderr
    assert events_path.read_bytes() == original


def test_worker_invalid_events_parent_returns_bounded_result_failure(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="invalid-events-parent",
        created_at="2026-09-07T12:00:00Z",
    )
    events_path = tmp_path / "missing" / "events.jsonl"

    process = _run_worker(
        tmp_path,
        request.to_json().encode("utf-8"),
        args=("--events-path", str(events_path)),
    )

    assert process.returncode == 1
    result = _result(process)
    assert _error(result)["code"] == "EVENTS_PATH_OPEN_FAILED"
    assert b"EVENTS_PATH_OPEN_FAILED" in process.stderr
    assert not events_path.exists()


def test_worker_invalid_request_with_events_path_does_not_create_event_stream(
    tmp_path: Path,
) -> None:
    events_path = tmp_path / "events.jsonl"

    process = _run_worker(
        tmp_path,
        b"not-json",
        args=("--events-path", str(events_path)),
    )

    assert process.returncode == 2
    assert process.stdout == b""
    assert b"INVALID_REQUEST" in process.stderr
    assert not events_path.exists()


def test_worker_redirects_python_and_native_stdout_noise_to_stderr(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="noise-request",
        created_at="2026-09-07T12:00:00Z",
    )
    events_path = tmp_path / "noise-events.jsonl"

    process = _run_worker_script(
        tmp_path,
        request.to_json().encode("utf-8"),
        NOISY_EXECUTION_SCRIPT,
        args=("--events-path", str(events_path)),
    )

    assert process.returncode == 0, process.stderr.decode("utf-8", errors="replace")
    result = _result(process)
    assert result.request_id == request.request_id
    stderr = process.stderr.decode("utf-8")
    assert "python stdout" in stderr
    assert "native stdout" in stderr
    assert "logging" in stderr
    assert process.stdout.count(b"\n") == 1
    events = [AnalysisEvent.from_json(line.decode("utf-8")) for line in events_path.read_bytes().splitlines()]
    assert all("fake" not in event.to_json() for event in events)
    assert events[-1].payload["result_id"] == result.result_id


def test_worker_redirects_noise_to_stderr_without_events_path(tmp_path: Path) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="noise-without-events",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker_script(
        tmp_path,
        request.to_json().encode("utf-8"),
        NOISY_EXECUTION_SCRIPT,
    )

    assert process.returncode == 0, process.stderr.decode("utf-8", errors="replace")
    result = _result(process)
    assert result.request_id == request.request_id
    assert b"python stdout" in process.stderr
    assert b"native stdout" in process.stderr
    assert b"logging" in process.stderr


def _binary_stream(target: io.BytesIO):
    class _BinaryStream:
        def __init__(self, value: io.BytesIO) -> None:
            self.buffer = value

    return _BinaryStream(target)


def test_main_event_write_failure_is_latched_as_failed_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="event-write-failure",
        created_at="2026-09-07T12:00:00Z",
    )
    output = io.BytesIO()
    diagnostics = io.BytesIO()
    event_path = tmp_path / "events.jsonl"
    original_emit = analysis_worker.EventStream.emit

    def fail_progress(self, event_type, payload=None):
        if event_type == analysis_worker.EVENT_PROGRESS:
            raise analysis_worker.EventStreamError(
                "EVENTS_PATH_WRITE_FAILED", "write", "falha simulada"
            )
        return original_emit(self, event_type, payload)

    monkeypatch.setattr(analysis_worker, "read_request", lambda: request)
    monkeypatch.setattr(analysis_worker.EventStream, "emit", fail_progress)
    monkeypatch.setattr(analysis_worker.sys, "stdout", _binary_stream(output))
    monkeypatch.setattr(analysis_worker.sys, "stderr", _binary_stream(diagnostics))

    exit_code = analysis_worker.main(["--events-path", str(event_path)])

    result = AnalysisResult.from_json(output.getvalue().decode("utf-8"))
    assert exit_code == 1
    assert result.status == "failed"
    assert _error(result)["code"] == "EVENTS_PATH_WRITE_FAILED"
    assert b"EVENTS_PATH_WRITE_FAILED" in diagnostics.getvalue()
    events = [AnalysisEvent.from_json(line.decode("utf-8")) for line in event_path.read_bytes().splitlines()]
    assert [event.event_type for event in events] == ["started"]


def test_main_close_failure_cannot_leave_succeeded_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="event-close-failure",
        created_at="2026-09-07T12:00:00Z",
    )
    output = io.BytesIO()
    diagnostics = io.BytesIO()
    event_path = tmp_path / "events.jsonl"
    original_close = analysis_worker.EventStream.close
    successful = AnalysisResult(
        request_id=request.request_id,
        status="succeeded",
        metrics={"probe": "test"},
    )

    def close_then_fail(self):
        original_close(self)
        raise analysis_worker.EventStreamError(
            "EVENTS_PATH_CLOSE_FAILED", "close", "falha simulada"
        )

    monkeypatch.setattr(analysis_worker, "read_request", lambda: request)
    monkeypatch.setattr(
        analysis_worker,
        "execute_request",
        lambda _request, *, progress_callback=None: successful,
    )
    monkeypatch.setattr(analysis_worker.EventStream, "close", close_then_fail)
    monkeypatch.setattr(analysis_worker.sys, "stdout", _binary_stream(output))
    monkeypatch.setattr(analysis_worker.sys, "stderr", _binary_stream(diagnostics))

    exit_code = analysis_worker.main(["--events-path", str(event_path)])

    result = AnalysisResult.from_json(output.getvalue().decode("utf-8"))
    assert exit_code == 1
    assert result.status == "failed"
    assert _error(result)["code"] == "EVENTS_PATH_CLOSE_FAILED"
    assert b"EVENTS_PATH_CLOSE_FAILED" in diagnostics.getvalue()
    events = [AnalysisEvent.from_json(line.decode("utf-8")) for line in event_path.read_bytes().splitlines()]
    assert events[-1].event_type == "completed"
    assert events[-1].payload["result_id"] == successful.result_id


def test_event_stream_resource_failure_keeps_e010_category() -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="event-resource-failure",
        created_at="2026-09-07T12:00:00Z",
    )
    error = analysis_worker.EventStreamError(
        "EVENTS_PATH_WRITE_FAILED",
        "write",
        "disco cheio",
        cause=OSError(errno.ENOSPC, "disk full"),
    )

    result = analysis_worker._event_error_result(request, error)

    assert result.status == "failed"
    assert _error(result)["category"] == "resources"


@pytest.mark.parametrize(
    ("parameters", "input_artifacts"),
    [
        ({"unexpected": True}, ()),
        ({}, (ArtifactRef("corpus.db", "sqlite"),)),
    ],
)
def test_worker_probe_rejects_unexpected_parameters_and_artifacts(
    tmp_path: Path,
    parameters: dict[str, object],
    input_artifacts: tuple[ArtifactRef, ...],
) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        parameters=parameters,
        input_artifacts=input_artifacts,
        request_id="probe-invalid",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker(tmp_path, request.to_json().encode("utf-8"))

    assert process.returncode == 1
    result = _result(process)
    assert result.request_id == request.request_id
    assert result.status == "failed"
    assert _error(result)["code"] == "PROBE_INPUT_NOT_ALLOWED"
    assert len(process.stdout) <= MAX_ENVELOPE_BYTES


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not-json",
        b"{\"schema_version\":1}",
        b"{\"schema_version\":1,\"request_id\":\"r\",\"created_at\":\"2026-09-07T12:00:00Z\",\"operation\":\"x\",\"parameters\":{},\"input_artifacts\":[],\"future\":true}",
        b"{\"schema_version\":1,\"request_id\":\"r\",\"created_at\":\"2026-09-07T12:00:00Z\",\"operation\":\"x\",\"parameters\":{\"x\":1,\"x\":2},\"input_artifacts\":[]}",
        b"{\"schema_version\":1,\"request_id\":\"secret-request-id\",\"created_at\":\"2026-09-07T12:00:00Z\",\"operation\":",
        b"\xff\xfe\xfd",
    ],
)
def test_worker_rejects_invalid_input_without_inventing_result_id(
    tmp_path: Path, payload: bytes
) -> None:
    process = _run_worker(tmp_path, payload)

    assert process.returncode == 2
    assert process.stdout == b""
    assert 0 < len(process.stderr) < 4096
    assert b"INVALID_REQUEST" in process.stderr
    assert b"request_id" not in process.stderr


def test_worker_rejects_request_larger_than_e009_limit_without_result(tmp_path: Path) -> None:
    payload = b"{" + b"x" * MAX_ENVELOPE_BYTES + b"}"

    process = _run_worker(tmp_path, payload)

    assert process.returncode == 2
    assert process.stdout == b""
    assert len(process.stderr) < 4096
    assert b"64 KiB" in process.stderr


def test_worker_reports_known_analysis_as_unavailable_without_corpus_loader(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="chd",
        request_id="known-request",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker(tmp_path, request.to_json().encode("utf-8"))

    assert process.returncode == 1, process.stderr.decode("utf-8", errors="replace")
    result = _result(process)
    assert result.request_id == request.request_id
    assert result.status == "failed"
    error = _error(result)
    assert error["code"] == "CORPUS_INPUT_UNAVAILABLE"
    assert error["category"] == "environment"
    assert len(process.stdout) <= MAX_ENVELOPE_BYTES


def test_worker_distinguishes_unknown_operation_from_known_without_corpus(
    tmp_path: Path,
) -> None:
    request = AnalysisRequest(
        operation="not_registered",
        request_id="unknown-request",
        created_at="2026-09-07T12:00:00Z",
    )

    process = _run_worker(tmp_path, request.to_json().encode("utf-8"))

    assert process.returncode == 1
    result = _result(process)
    assert result.request_id == request.request_id
    error = _error(result)
    assert error["code"] == "UNKNOWN_OPERATION"
    assert error["category"] == "internal"


def test_worker_bounds_failed_result_for_large_but_valid_request(tmp_path: Path) -> None:
    request = AnalysisRequest(
        operation="chd",
        parameters={"blob": "x" * 62_000},
        request_id="large-parameters",
        created_at="2026-09-07T12:00:00Z",
    )
    request_wire = request.to_json().encode("utf-8")
    assert len(request_wire) <= MAX_ENVELOPE_BYTES

    process = _run_worker(tmp_path, request_wire)

    assert process.returncode == 1
    result = _result(process)
    assert result.request_id == request.request_id
    assert _error(result)["code"] == "CORPUS_INPUT_UNAVAILABLE"
    assert len(process.stdout) <= MAX_ENVELOPE_BYTES


def test_result_wire_returns_failed_fallback_when_success_result_is_oversized() -> None:
    result = AnalysisResult(
        request_id="fallback-request",
        status="succeeded",
        metrics={"blob": "x" * 70_000},
    )

    wire, effective_result = analysis_worker._result_wire(result)

    restored = AnalysisResult.from_json(wire)
    assert effective_result.status == "failed"
    assert restored.status == "failed"
    assert restored.request_id == result.request_id
    assert _error(restored)["code"] == "RESULT_ENCODING_FAILED"
    assert len(wire.encode("utf-8")) <= MAX_ENVELOPE_BYTES


def test_main_returns_failure_for_oversized_success_result(monkeypatch: pytest.MonkeyPatch) -> None:
    request = AnalysisRequest(
        operation="__worker_probe__",
        request_id="main-fallback-request",
        created_at="2026-09-07T12:00:00Z",
    )
    oversized = AnalysisResult(
        request_id=request.request_id,
        status="succeeded",
        metrics={"blob": "x" * 70_000},
    )
    stdout = io.BytesIO()
    stderr = io.BytesIO()

    class _BinaryStream:
        def __init__(self, target: io.BytesIO) -> None:
            self.buffer = target

    monkeypatch.setattr(analysis_worker, "read_request", lambda: request)
    monkeypatch.setattr(analysis_worker, "execute_request", lambda _request: oversized)
    monkeypatch.setattr(analysis_worker.sys, "stdout", _BinaryStream(stdout))
    monkeypatch.setattr(analysis_worker.sys, "stderr", _BinaryStream(stderr))

    exit_code = analysis_worker.main([])

    effective = AnalysisResult.from_json(stdout.getvalue().decode("utf-8"))
    assert exit_code == 1
    assert effective.status == "failed"
    assert effective.request_id == request.request_id
    assert _error(effective)["code"] == "RESULT_ENCODING_FAILED"
    assert len(stdout.getvalue()) <= MAX_ENVELOPE_BYTES + 1
    assert stderr.getvalue() == b""
