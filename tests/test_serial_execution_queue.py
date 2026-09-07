"""Contract tests for the serial, one-process execution queue."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import textwrap
import time

import pytest

from src.core.execution_contracts import AnalysisEvent, AnalysisRequest, AnalysisResult
from src.core.execution_state import ErrorCategory, ExecutionState
from src.core.serial_execution_queue import (
    DuplicateRequestError,
    QueueClosedError,
    SerialExecutionQueue,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)
TIMESTAMP = "2026-09-07T12:00:00Z"


CONTROLLED_WORKER = textwrap.dedent(
    r'''
    import json
    import os
    from pathlib import Path
    import sys
    import time

    arguments = list(sys.argv[1:])
    if "--events-path" in arguments:
        event_index = arguments.index("--events-path") + 1
        if event_index >= len(arguments):
            raise SystemExit(3)
        Path(arguments[event_index]).write_text("", encoding="utf-8")

    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    parameters = request.get("parameters") or {}
    request_id = request["request_id"]
    trace_path = parameters.get("trace_path")

    def trace(label):
        if trace_path:
            with open(trace_path, "a", encoding="utf-8") as stream:
                stream.write(label + ":" + request_id + "\n")
                stream.flush()

    trace("start")
    time.sleep(float(parameters.get("delay", 0)))
    mode = parameters.get("mode", "success")
    if mode == "stderr":
        sys.stderr.buffer.write(b"log-line\n" * 50000)
        sys.stderr.flush()
    if mode == "crash":
        os._exit(17)
    if mode == "hang":
        time.sleep(float(parameters.get("hang_seconds", 0.6)))
    if mode == "oversized":
        sys.stdout.buffer.write(b"x" * 70000)
        sys.stdout.buffer.flush()
        raise SystemExit(0)

    result_id = "result-" + request_id.replace("/", "_")
    result_status = "failed" if mode == "failed" else "succeeded"
    metrics = {}
    if result_status == "failed":
        metrics["error"] = {
            "category": "scientific",
            "code": "CONTROLLED_FAILURE",
            "message": "failure from controlled worker",
            "retryable": False,
            "details": {},
        }
    result = {
        "schema_version": 1,
        "result_id": result_id,
        "request_id": request_id if mode != "wrong_id" else "wrong-request",
        "created_at": "2026-09-07T12:00:00Z",
        "status": result_status,
        "artifacts": [],
        "metrics": metrics,
    }
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if mode == "noise":
        sys.stdout.buffer.write(b"noise\n")
    sys.stdout.buffer.write(encoded)
    sys.stdout.buffer.write(b"\n")
    if mode == "multiple":
        sys.stdout.buffer.write(encoded + b"\n")
    sys.stdout.buffer.flush()
    trace("end")
    '''
).strip()


def _request(request_id: str, **parameters: object) -> AnalysisRequest:
    return AnalysisRequest(
        operation="controlled",
        parameters=parameters,
        request_id=request_id,
        created_at=TIMESTAMP,
    )


def _queue(tmp_path: Path, *, worker_args: tuple[str, ...] | None = None) -> SerialExecutionQueue:
    return SerialExecutionQueue(
        queue_root=tmp_path / "queue-root",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=worker_args or ("-c", CONTROLLED_WORKER),
    )


def _wait_for_terminal(
    queue: SerialExecutionQueue,
    request_id: str,
    *,
    timeout: float = 12.0,
):
    terminal = {
        ExecutionState.SUCCEEDED,
        ExecutionState.FAILED,
        ExecutionState.CANCELLED,
        ExecutionState.INTERRUPTED,
    }
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snapshot = queue.get(request_id)
        if snapshot is not None and snapshot.state in terminal:
            return snapshot
        time.sleep(0.01)
    pytest.fail(f"task did not reach a terminal state: {request_id!r}, {queue.get(request_id)!r}")


def test_fifo_uses_one_process_and_failure_does_not_block_following_tasks(tmp_path: Path) -> None:
    trace_path = tmp_path / "execution-order.log"
    queue = _queue(tmp_path)
    try:
        tasks = [
            queue.submit(_request("first", mode="failed", delay=0.08, trace_path=str(trace_path))),
            queue.submit(_request("second", mode="success", delay=0.08, trace_path=str(trace_path))),
            queue.submit(_request("third", mode="success", delay=0.08, trace_path=str(trace_path))),
        ]

        final = [_wait_for_terminal(queue, task.request_id) for task in tasks]
        assert [snapshot.state for snapshot in final] == [
            ExecutionState.FAILED,
            ExecutionState.SUCCEEDED,
            ExecutionState.SUCCEEDED,
        ]
        assert queue.read_result("first").status == "failed"
        assert queue.read_result("second").status == "succeeded"

        active = 0
        maximum = 0
        events = []
        for line in trace_path.read_text(encoding="utf-8").splitlines():
            phase, request_id = line.split(":", 1)
            events.append((phase, request_id))
            active += 1 if phase == "start" else -1
            maximum = max(maximum, active)
        assert events == [
            ("start", "first"),
            ("end", "first"),
            ("start", "second"),
            ("end", "second"),
            ("start", "third"),
            ("end", "third"),
        ]
        assert maximum == 1
        assert all(snapshot.events_path.exists() for snapshot in final)
    finally:
        queue.shutdown(wait=True, timeout=5)


def test_process_crash_isolated_and_next_task_still_runs(tmp_path: Path) -> None:
    trace_path = tmp_path / "crash-order.log"
    queue = _queue(tmp_path)
    try:
        crashed = queue.submit(_request("crashed", mode="crash", trace_path=str(trace_path)))
        following = queue.submit(_request("following", mode="success", trace_path=str(trace_path)))

        crashed_final = _wait_for_terminal(queue, crashed.request_id)
        following_final = _wait_for_terminal(queue, following.request_id)

        assert crashed_final.state is ExecutionState.FAILED
        assert following_final.state is ExecutionState.SUCCEEDED
        assert queue.read_result("crashed").metrics["error"]["code"] == "WORKER_NO_RESULT"
    finally:
        queue.shutdown(wait=True, timeout=5)


def test_submit_round_trips_request_rejects_duplicate_and_keeps_unsafe_id_out_of_paths(
    tmp_path: Path,
) -> None:
    queue = _queue(tmp_path)
    try:
        trace_path = tmp_path / "snapshot.log"
        request = _request("../unsafe", mode="success", trace_path=str(trace_path))
        submitted = queue.submit(request)
        request.parameters["mode"] = "crash"
        request.parameters["trace_path"] = str(tmp_path / "wrong.log")

        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.SUCCEEDED
        assert queue.read_result("../unsafe").request_id == "../unsafe"
        assert final.job_dir.parent == (tmp_path / "queue-root").resolve()
        assert "unsafe" not in final.job_dir.name
        assert submitted.request_path.read_text(encoding="utf-8").find('"mode":"success"') >= 0

        with pytest.raises(DuplicateRequestError):
            queue.submit(_request("../unsafe", mode="success"))

        snapshot = queue.get("../unsafe")
        assert snapshot is not None
        with pytest.raises(AttributeError):
            snapshot.state = ExecutionState.FAILED
        assert snapshot == queue.get("../unsafe")
    finally:
        queue.shutdown(wait=True, timeout=5)


@pytest.mark.parametrize(
    ("mode", "error_code"),
    [
        ("noise", "WORKER_OUTPUT_INVALID"),
        ("multiple", "WORKER_OUTPUT_INVALID"),
        ("oversized", "WORKER_OUTPUT_TOO_LARGE"),
        ("wrong_id", "WORKER_REQUEST_ID_MISMATCH"),
    ],
)
def test_worker_output_is_strict_and_result_read_is_bounded(
    tmp_path: Path,
    mode: str,
    error_code: str,
) -> None:
    queue = _queue(tmp_path)
    try:
        submitted = queue.submit(_request("protocol", mode=mode))
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.FAILED
        result = queue.read_result(submitted.request_id)
        assert result.status == "failed"
        assert result.metrics["error"]["code"] == error_code
        assert final.stdout_path.stat().st_size >= 70000 if mode == "oversized" else final.stdout_path.stat().st_size > 0
    finally:
        queue.shutdown(wait=True, timeout=5)


def test_stderr_is_redirected_to_disk_without_blocking_result(tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    try:
        submitted = queue.submit(_request("large-stderr", mode="stderr"))
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.SUCCEEDED
        assert final.stderr_path.stat().st_size >= 400000
        assert queue.read_result(submitted.request_id).status == "succeeded"
    finally:
        queue.shutdown(wait=True, timeout=5)


def test_shutdown_interrupts_pending_without_killing_active_process(tmp_path: Path) -> None:
    trace_path = tmp_path / "shutdown.log"
    queue = _queue(tmp_path)
    active = queue.submit(
        _request("active", mode="hang", hang_seconds=0.65, trace_path=str(trace_path))
    )
    pending = queue.submit(_request("pending", mode="success", trace_path=str(trace_path)))
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if queue.get(active.request_id).state is ExecutionState.RUNNING:
                break
            time.sleep(0.01)
        else:
            pytest.fail("active task did not start")

        report = queue.shutdown(wait=True, timeout=0.03)
        assert report.closed is True
        assert report.stopped is False
        assert report.active_request_id == active.request_id
        assert report.active_state is ExecutionState.RUNNING
        assert queue.get(pending.request_id).state is ExecutionState.INTERRUPTED
        with pytest.raises(QueueClosedError):
            queue.submit(_request("after-shutdown", mode="success"))

        assert _wait_for_terminal(queue, active.request_id).state is ExecutionState.SUCCEEDED
        final_report = queue.shutdown(wait=True, timeout=5)
        assert final_report.stopped is True
    finally:
        queue.shutdown(wait=True, timeout=5)


def test_real_worker_probe_uses_events_file_and_stays_headless(tmp_path: Path) -> None:
    queue = SerialExecutionQueue(
        queue_root=tmp_path / "real-queue-root",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-m", "src.core.analysis_worker"),
    )
    try:
        submitted = queue.submit(
            AnalysisRequest(
                operation="__worker_probe__",
                request_id="real-probe",
                created_at=TIMESTAMP,
            )
        )
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.SUCCEEDED
        result = queue.read_result(submitted.request_id)
        assert result.status == "succeeded"
        assert result.metrics["headless"] is True
        assert result.metrics["loaded_gui_modules"] == []
        assert final.stderr_path.read_bytes() == b""

        events = [
            AnalysisEvent.from_json(line.decode("utf-8"))
            for line in final.events_path.read_bytes().splitlines()
        ]
        assert events
        assert all(event.request_id == submitted.request_id for event in events)
        assert events[0].event_type == "started"
        assert any(event.event_type == "progress" for event in events)
        assert events[-1].event_type == "completed"
        assert events[-1].payload["result_id"] == result.result_id
    finally:
        queue.shutdown(wait=True, timeout=5)
