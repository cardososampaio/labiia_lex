"""Real-process supervisor gates for E020."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import textwrap
import time

from src.core.execution_contracts import AnalysisRequest
from src.core.execution_state import ErrorCategory, ExecutionState
from src.core.serial_execution_queue import SerialExecutionQueue


REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)


SUPERVISOR_WORKER = textwrap.dedent(
    r'''
    import json
    import os
    from pathlib import Path
    import sys
    import time

    args = list(sys.argv[1:])
    cancel_path = Path(args[args.index("--cancel-path") + 1])
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    mode = (request.get("parameters") or {}).get("mode", "success")
    request_id = request["request_id"]
    if mode == "death":
        os._exit(17)
    if mode == "error":
        result = {
            "schema_version": 1,
            "result_id": "error-" + request_id,
            "request_id": request_id,
            "created_at": request["created_at"],
            "status": "failed",
            "artifacts": [],
            "metrics": {"error": {"category": "scientific", "code": "E2E_FAILURE",
                        "message": "falha científica controlada", "retryable": False, "details": {}}},
        }
        print(json.dumps(result), flush=True)
        raise SystemExit(1)
    deadline = time.monotonic() + float((request.get("parameters") or {}).get("delay", 0.0))
    while time.monotonic() < deadline:
        if mode == "cancel" and cancel_path.is_file():
            result = {
                "schema_version": 1,
                "result_id": "cancel-" + request_id,
                "request_id": request_id,
                "created_at": request["created_at"],
                "status": "cancelled",
                "artifacts": [],
                "metrics": {},
            }
            print(json.dumps(result), flush=True)
            raise SystemExit(1)
        time.sleep(0.01)
    result = {
        "schema_version": 1,
        "result_id": "ok-" + request_id,
        "request_id": request_id,
        "created_at": request["created_at"],
        "status": "succeeded",
        "artifacts": [],
        "metrics": {},
    }
    print(json.dumps(result), flush=True)
    '''
).strip()


def _queue(tmp_path: Path) -> SerialExecutionQueue:
    return SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", SUPERVISOR_WORKER),
    )


def _request(request_id: str, **parameters: object) -> AnalysisRequest:
    return AnalysisRequest(
        operation="controlled",
        request_id=request_id,
        parameters=parameters,
    )


def _wait_for_state(queue: SerialExecutionQueue, request_id: str, state: ExecutionState):
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        snapshot = queue.get(request_id)
        if snapshot is not None and snapshot.state is state:
            return snapshot
        time.sleep(0.01)
    raise AssertionError(f"estado {state.value} não alcançado: {queue.get(request_id)!r}")


def test_supervisor_real_success_and_scientific_error(tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    success = queue.submit(_request("e2e-success"))
    failure = queue.submit(_request("e2e-error", mode="error"))
    try:
        assert _wait_for_state(queue, success.request_id, ExecutionState.SUCCEEDED).state is ExecutionState.SUCCEEDED
        failed = _wait_for_state(queue, failure.request_id, ExecutionState.FAILED)
        assert failed.error_category is ErrorCategory.SCIENTIFIC
        assert failed.error_code == "E2E_FAILURE"
        result = queue.read_result(failure.request_id)
        assert result is not None and result.status == "failed"
    finally:
        queue.shutdown(timeout=8)


def test_supervisor_real_cooperative_cancel(tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    submitted = queue.submit(_request("e2e-cancel", mode="cancel", delay=3.0))
    try:
        _wait_for_state(queue, submitted.request_id, ExecutionState.RUNNING)
        queue.cancel(submitted.request_id, grace_seconds=1.5)
        final = _wait_for_state(queue, submitted.request_id, ExecutionState.CANCELLED)
        assert final.error_category is ErrorCategory.CANCELLATION
        assert queue.read_result(submitted.request_id).status == "cancelled"
    finally:
        queue.shutdown(timeout=8)


def test_supervisor_real_worker_death_reaps_and_allows_next_task(tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    dead = queue.submit(_request("e2e-death", mode="death"))
    following = queue.submit(_request("e2e-after-death"))
    try:
        first = _wait_for_state(queue, dead.request_id, ExecutionState.FAILED)
        second = _wait_for_state(queue, following.request_id, ExecutionState.SUCCEEDED)
        assert first.error_code == "WORKER_NO_RESULT"
        assert second.state is ExecutionState.SUCCEEDED
    finally:
        queue.shutdown(timeout=8)
