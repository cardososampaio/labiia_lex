"""E018 resource-budget tests at the real worker boundary."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import subprocess
import textwrap
import time

from src.core.execution_contracts import AnalysisRequest
from src.core.execution_state import ErrorCategory, ExecutionState
from src.core.performance_meter import MeterLimits
from src.core.serial_execution_queue import SerialExecutionQueue


REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable)


BUDGET_WORKER = textwrap.dedent(
    r'''
    import json
    from pathlib import Path
    import sys
    import time

    arguments = list(sys.argv[1:])
    cancel_path = Path(arguments[arguments.index("--cancel-path") + 1])
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    parameters = request.get("parameters") or {}
    if parameters.get("mode") == "disk":
        target = Path(parameters["target"])
        target.mkdir(parents=True, exist_ok=True)
        (target / "payload.bin").write_bytes(b"x" * int(parameters.get("bytes", 8192)))
    if parameters.get("mode") == "memory":
        payload = bytearray(int(parameters.get("bytes", 32 * 1024 * 1024)))
        payload[0] = 1

    deadline = time.monotonic() + float(parameters.get("delay", 2.0))
    while time.monotonic() < deadline:
        if cancel_path.is_file():
            result = {
                "schema_version": 1,
                "result_id": "cancelled-" + request["request_id"],
                "request_id": request["request_id"],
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
        "result_id": "ok-" + request["request_id"],
        "request_id": request["request_id"],
        "created_at": request["created_at"],
        "status": "succeeded",
        "artifacts": [],
        "metrics": {},
    }
    print(json.dumps(result), flush=True)
    '''
).strip()


def _request(request_id: str, **parameters: object) -> AnalysisRequest:
    return AnalysisRequest(
        operation="controlled",
        request_id=request_id,
        parameters=parameters,
    )


def _wait_for_terminal(
    queue: SerialExecutionQueue,
    request_id: str,
    timeout: float = 8.0,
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
    raise AssertionError(f"tarefa não terminou: {queue.get(request_id)!r}")


def _queue(
    tmp_path: Path,
    limits: MeterLimits,
    disk_path: Path | None = None,
    popen_factory=None,
) -> SerialExecutionQueue:
    return SerialExecutionQueue(
        tmp_path / "queue",
        python_executable=PYTHON,
        worker_cwd=REPO_ROOT,
        worker_args=("-c", BUDGET_WORKER),
        limits=limits,
        budget_disk_path=disk_path,
        meter_interval_seconds=0.02,
        popen_factory=popen_factory,
    )


def test_memory_budget_becomes_bounded_resource_failure(tmp_path: Path) -> None:
    queue = _queue(tmp_path, MeterLimits(max_memory_bytes=1))
    submitted = queue.submit(_request("memory", mode="memory", bytes=32 * 1024 * 1024))
    try:
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.FAILED
        assert final.error_category is ErrorCategory.RESOURCES
        assert final.error_code == "RESOURCE_LIMIT_EXCEEDED"
        result = queue.read_result(submitted.request_id)
        assert result is not None and result.status == "failed"
        error = result.metrics["error"]
        assert error["category"] == "resources"
        assert error["details"]["violations"][0]["kind"] == "memory"
        assert final.performance_path is not None and final.performance_path.is_file()
        report = json.loads(final.performance_path.read_text(encoding="utf-8"))
        assert report["status"] == "limit_exceeded"
        assert report["limit_violations"][0]["kind"] == "memory"
    finally:
        queue.shutdown(timeout=8)


def test_disk_budget_measures_configured_artifact_tree(tmp_path: Path) -> None:
    measured = tmp_path / "artifacts"
    queue = _queue(tmp_path, MeterLimits(max_disk_bytes=1), measured)
    submitted = queue.submit(
        _request("disk", mode="disk", target=str(measured), bytes=8192)
    )
    try:
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.FAILED
        assert final.error_category is ErrorCategory.RESOURCES
        assert final.error_code == "RESOURCE_LIMIT_EXCEEDED"
        assert final.performance_path is not None
        report = json.loads(final.performance_path.read_text(encoding="utf-8"))
        assert report["limit_violations"][0]["kind"] == "disk"
        assert report["disk_peak_bytes"] >= 8192
    finally:
        queue.shutdown(timeout=8)


def test_measurement_unavailable_is_a_resource_failure(tmp_path: Path) -> None:
    class NoPidProcess:
        def __init__(self, *args, **kwargs):
            self._process = subprocess.Popen(*args, **kwargs)
            self.stdin = self._process.stdin

        @property
        def returncode(self):
            return self._process.returncode

        def communicate(self, input=None):
            return self._process.communicate(input=input)

        def wait(self, *args, **kwargs):
            return self._process.wait(*args, **kwargs)

        def poll(self):
            return self._process.poll()

    queue = _queue(
        tmp_path,
        MeterLimits(max_memory_bytes=1),
        popen_factory=NoPidProcess,
    )
    submitted = queue.submit(_request("unavailable", delay=1.0))
    try:
        final = _wait_for_terminal(queue, submitted.request_id)
        assert final.state is ExecutionState.FAILED
        assert final.error_category is ErrorCategory.RESOURCES
        assert final.error_code == "RESOURCE_MEASUREMENT_UNAVAILABLE"
        assert final.performance_path is not None
        report = json.loads(final.performance_path.read_text(encoding="utf-8"))
        assert report["status"] == "measurement_unavailable"
        assert report["measurement_unavailable"] == ["memory"]
    finally:
        queue.shutdown(timeout=8)


def test_queue_accepts_following_task_after_budget_stop(tmp_path: Path) -> None:
    # Leave enough startup margin for a full-suite Windows run while keeping
    # the first worker well above the configured wall budget.
    queue = _queue(tmp_path, MeterLimits(max_wall_seconds=3.0))
    limited = queue.submit(_request("limited", delay=8.0))
    following = queue.submit(_request("following", delay=0.0))
    try:
        first = _wait_for_terminal(queue, limited.request_id)
        second = _wait_for_terminal(queue, following.request_id)
        assert first.state is ExecutionState.FAILED
        assert first.error_category is ErrorCategory.RESOURCES
        assert first.error_code == "RESOURCE_LIMIT_EXCEEDED"
        assert second.state is ExecutionState.SUCCEEDED
    finally:
        queue.shutdown(timeout=8)
