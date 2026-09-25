"""E017 cancellation contract tests using real queue workers."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

from src.core.execution_contracts import AnalysisRequest
from src.core.execution_state import ExecutionState
from src.core.serial_execution_queue import SerialExecutionQueue


REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)


WORKER = r'''
import json, pathlib, sys, time

args = list(sys.argv[1:])
cancel_path = None
if "--cancel-path" in args:
    cancel_path = pathlib.Path(args[args.index("--cancel-path") + 1])
request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
params = request.get("parameters") or {}
deadline = time.monotonic() + float(params.get("delay", 0.0))
while time.monotonic() < deadline:
    if cancel_path is not None and cancel_path.exists() and params.get("cooperative", False):
        result = {"schema_version": 1, "result_id": "cancelled-" + request["request_id"],
                  "request_id": request["request_id"], "created_at": request["created_at"],
                  "status": "cancelled", "artifacts": [],
                  "metrics": {"error": {"category": "cancel", "code": "CANCEL_REQUESTED",
                  "message": "cancelamento solicitado", "retryable": False, "details": {}}}}
        print(json.dumps(result), flush=True)
        raise SystemExit(1)
    time.sleep(0.01)
result = {"schema_version": 1, "result_id": "ok-" + request["request_id"],
          "request_id": request["request_id"], "created_at": request["created_at"],
          "status": "succeeded", "artifacts": [], "metrics": {}}
print(json.dumps(result), flush=True)
'''


def _request(request_id: str, *, delay: float = 0.0, cooperative: bool = False) -> AnalysisRequest:
    return AnalysisRequest(
        operation="controlled",
        request_id=request_id,
        parameters={"delay": delay, "cooperative": cooperative},
    )


def _wait_for_state(queue: SerialExecutionQueue, request_id: str, state: ExecutionState, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snapshot = queue.get(request_id)
        if snapshot is not None and snapshot.state is state:
            return snapshot
        time.sleep(0.01)
    raise AssertionError(f"estado {state.value} não alcançado: {queue.get(request_id)}")


def test_cancel_queued_task_never_launches_worker(tmp_path: Path) -> None:
    launches: list[tuple[str, ...]] = []

    def factory(*args, **kwargs):
        launches.append(tuple(args[0]))
        import subprocess
        return subprocess.Popen(*args, **kwargs)

    queue = SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", WORKER),
        popen_factory=factory,
    )
    first = queue.submit(_request("first", delay=0.4))
    second = queue.submit(_request("second", delay=0.0))
    try:
        _wait_for_state(queue, first.request_id, ExecutionState.RUNNING)
        cancelled = queue.cancel(second.request_id)
        assert cancelled.state is ExecutionState.CANCELLED
        assert queue.read_result(second.request_id).status == "cancelled"
        queue.shutdown(timeout=5)
        assert len(launches) == 1
    finally:
        queue.shutdown(timeout=5)


def test_cancel_cooperative_worker_returns_cancelled_without_escalation(tmp_path: Path) -> None:
    queue = SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", WORKER),
    )
    request = queue.submit(_request("cooperative", delay=4.0, cooperative=True))
    try:
        _wait_for_state(queue, request.request_id, ExecutionState.RUNNING)
        queue.cancel(request.request_id, grace_seconds=3.0)
        final = _wait_for_state(queue, request.request_id, ExecutionState.CANCELLED, timeout=10)
        result = queue.read_result(request.request_id)
        assert result is not None and result.status == "cancelled"
        assert final.error_code == "CANCEL_REQUESTED"
    finally:
        queue.shutdown(timeout=5)


def test_cancel_after_terminal_completion_is_idempotent(tmp_path: Path) -> None:
    queue = SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", WORKER),
    )
    request = queue.submit(_request("complete", delay=0.0))
    try:
        final = _wait_for_state(queue, request.request_id, ExecutionState.SUCCEEDED)
        again = queue.cancel(request.request_id)
        assert again.state is ExecutionState.SUCCEEDED
        assert queue.read_result(request.request_id).status == "succeeded"
        assert final.finished_at == again.finished_at
    finally:
        queue.shutdown(timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="escalada real usa Job Object Windows")
def test_cancel_noncooperative_worker_escalates_only_private_job(tmp_path: Path) -> None:
    queue = SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", WORKER),
    )
    sentinel = subprocess.Popen(
        [str(PYTHON), "-c", "import time; time.sleep(2)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=0x08000000,
    )
    request = queue.submit(_request("forced", delay=5.0, cooperative=False))
    try:
        _wait_for_state(queue, request.request_id, ExecutionState.RUNNING)
        queue.cancel(request.request_id, grace_seconds=0.1)
        final = _wait_for_state(queue, request.request_id, ExecutionState.CANCELLED, timeout=10)
        assert final.error_code == "CANCEL_FORCED"
        assert sentinel.poll() is None
    finally:
        queue.shutdown(timeout=5)
        sentinel.terminate()
        sentinel.wait(timeout=5)
