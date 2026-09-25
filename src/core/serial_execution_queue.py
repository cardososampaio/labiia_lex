"""FIFO supervisor for one-shot, headless analysis workers.

The queue owns scheduling and lifecycle state.  It deliberately does not reuse
the legacy :class:`AnalysisExecutor`: the latter executes in-process and owns a
second queue.  Each accepted request is snapshotted as bounded JSON and runs in
its own worker process, with protocol output and diagnostics written to files.

Process-tree termination and cancellation are intentionally outside this
module.  E016/E017 will add those controls without changing the FIFO contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Sequence

from ..utils.subprocess_utils import no_console_kwargs
from .execution_contracts import (
    MAX_ENVELOPE_BYTES,
    AnalysisRequest,
    AnalysisResult,
    ContractError,
)
from .execution_state import (
    ErrorCategory,
    ExecutionError,
    ExecutionState,
    classify_exception,
    transition,
)
from .performance_meter import LimitResult, MeterLimits, PerformanceMeter
from .windows_job_process import WindowsJobProcess


_TERMINAL_STATES = frozenset(
    {
        ExecutionState.SUCCEEDED,
        ExecutionState.FAILED,
        ExecutionState.CANCELLED,
        ExecutionState.INTERRUPTED,
    }
)
_MAX_PROTOCOL_FILE_BYTES = MAX_ENVELOPE_BYTES + 2
_MAX_ERROR_TEXT = 512
_MAX_ERROR_CODE = 128


class _UnavailableProcessProvider:
    """Provider used when an injected process has no trustworthy PID."""

    def list_processes(self) -> tuple[object, ...]:
        return ()


class SerialExecutionQueueError(RuntimeError):
    """Base error for queue admission and lifecycle failures."""


class QueueClosedError(SerialExecutionQueueError):
    """Raised when a request is submitted after shutdown started."""


class QueueBlockedError(SerialExecutionQueueError):
    """Raised when a worker lifetime can no longer be confirmed safely."""


class DuplicateRequestError(SerialExecutionQueueError):
    """Raised when a request ID is already known by this queue."""


@dataclass(frozen=True)
class ExecutionSnapshot:
    """Immutable public view of one queued request."""

    request_id: str
    operation: str
    state: ExecutionState
    submitted_at: str
    started_at: str | None
    finished_at: str | None
    job_dir: Path
    request_path: Path
    stdout_path: Path
    stderr_path: Path
    events_path: Path
    result_path: Path | None
    error_category: ErrorCategory | None = None
    error_code: str | None = None
    error_message: str | None = None
    performance_path: Path | None = None


@dataclass(frozen=True)
class ShutdownReport:
    """Outcome of a queue close request.

    ``stopped=False`` with an active ``RUNNING`` task means the wait timeout
    elapsed.  The worker process remains untouched and may finish naturally.
    ``blocked=True`` means the process lifetime could not be confirmed; the
    active task remains ``RUNNING`` and no later task may start.
    """

    closed: bool
    stopped: bool
    interrupted_request_ids: tuple[str, ...]
    active_request_id: str | None
    active_state: ExecutionState | None
    blocked: bool = False
    block_reason: str | None = None


@dataclass
class _TaskRecord:
    request_id: str
    operation: str
    request_wire: bytes
    job_dir: Path
    request_path: Path
    stdout_path: Path
    stderr_path: Path
    events_path: Path
    cancel_path: Path
    performance_path: Path | None
    state: ExecutionState
    submitted_at: str
    started_at: str | None = None
    finished_at: str | None = None
    result_path: Path | None = None
    error_category: ErrorCategory | None = None
    error_code: str | None = None
    error_message: str | None = None
    process: Any | None = None
    meter: PerformanceMeter | None = None
    budget_result: LimitResult | None = None
    stop_category: ErrorCategory | None = None
    stop_code: str | None = None
    stop_message: str | None = None
    stop_details: dict[str, object] | None = None
    budget_monitor_stop: threading.Event | None = None
    budget_monitor_thread: threading.Thread | None = None
    finalizing: bool = False


@dataclass(frozen=True)
class _ReapOutcome:
    confirmed: bool
    return_code: int | None
    close_error: BaseException | None = None
    wait_error: BaseException | None = None
    poll_error: BaseException | None = None


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )


def _bounded_text(value: object, limit: int = _MAX_ERROR_TEXT) -> str:
    text = str(value).replace("\x00", " ").strip()
    return (text or "erro sem mensagem")[:limit]


def _error_result(
    request_id: str,
    *,
    category: ErrorCategory,
    code: str,
    message: str,
    retryable: bool = False,
    details: Mapping[str, object] | None = None,
) -> AnalysisResult:
    error = ExecutionError(
        category=category,
        code=_bounded_text(code, _MAX_ERROR_CODE),
        message=_bounded_text(message),
        retryable=retryable,
        details=dict(details or {}),
    )
    return AnalysisResult(
        request_id=request_id,
        status="failed",
        metrics={"error": error.to_dict()},
    )


def _cancelled_result(request_id: str, *, forced: bool = False) -> AnalysisResult:
    error = ExecutionError(
        category=ErrorCategory.CANCELLATION,
        code="CANCEL_FORCED" if forced else "CANCEL_REQUESTED",
        message="a execução foi cancelada",
        retryable=False,
        details={"forced": forced},
    )
    return AnalysisResult(
        request_id=request_id,
        status="cancelled",
        metrics={"error": error.to_dict(), "incomplete_artifacts": True},
    )


def _read_protocol_file(path: Path) -> bytes:
    """Read a worker result without loading arbitrary stdout into memory."""

    try:
        with path.open("rb") as stream:
            data = stream.read(_MAX_PROTOCOL_FILE_BYTES)
            extra = stream.read(1)
    except OSError as exc:
        raise SerialExecutionQueueError("não foi possível ler stdout do trabalhador") from exc

    if extra or len(data) > _MAX_PROTOCOL_FILE_BYTES:
        raise SerialExecutionQueueError("stdout do trabalhador excede 64 KiB")

    if data.endswith(b"\r\n"):
        data = data[:-2]
    elif data.endswith(b"\n"):
        data = data[:-1]

    if len(data) > MAX_ENVELOPE_BYTES:
        raise SerialExecutionQueueError("resultado do trabalhador excede 64 KiB")
    return data


def _decode_result(path: Path) -> AnalysisResult:
    raw = _read_protocol_file(path)
    if not raw:
        raise SerialExecutionQueueError("trabalhador não produziu resultado")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SerialExecutionQueueError("resultado do trabalhador não é UTF-8") from exc
    try:
        return AnalysisResult.from_json(text)
    except ContractError as exc:
        raise SerialExecutionQueueError("resultado do trabalhador não é um envelope válido") from exc


def _fsync_directory(path: Path) -> None:
    """Best-effort directory durability after an atomic replace."""

    if os.name == "nt":
        return
    try:
        descriptor = os.open(str(path), os.O_RDONLY)
    except (OSError, ValueError):
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def _atomic_publish_bytes(path: Path, data: bytes) -> None:
    """Publish one bounded file without exposing a partially written target."""

    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
        _fsync_directory(path.parent)
    finally:
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


class SerialExecutionQueue:
    """Run one E013 worker process at a time in FIFO order.

    ``queue_root``, ``python_executable`` and ``worker_cwd`` are deliberately
    required.  This makes the process boundary explicit for the desktop app,
    tests and packaged deployments.  ``worker_args`` defaults to the E013
    module entry point and can be replaced by a controlled process in tests.
    """

    def __init__(
        self,
        queue_root: str | Path,
        *,
        python_executable: str | Path,
        worker_cwd: str | Path,
        worker_args: Sequence[str] = ("-m", "src.core.analysis_worker"),
        popen_factory: Callable[..., Any] | None = None,
        limits: MeterLimits | None = None,
        budget_disk_path: str | Path | None = None,
        meter_interval_seconds: float = 0.1,
    ) -> None:
        root = Path(queue_root)
        root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise ValueError("queue_root deve ser um diretório")

        executable = Path(python_executable)
        if not executable.is_file():
            raise ValueError("python_executable deve apontar para um arquivo")

        cwd = Path(worker_cwd)
        if not cwd.is_dir():
            raise ValueError("worker_cwd deve ser um diretório existente")

        args = tuple(worker_args)
        if not args or any(not isinstance(item, str) or not item for item in args):
            raise ValueError("worker_args deve conter argumentos não vazios")
        if limits is not None and not isinstance(limits, MeterLimits):
            raise TypeError("limits deve ser MeterLimits ou None")
        interval = float(meter_interval_seconds)
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("meter_interval_seconds deve ser finito e positivo")

        self.queue_root = root.resolve()
        self.python_executable = executable.resolve()
        self.worker_cwd = cwd.resolve()
        self.worker_args = args
        self.limits = limits or MeterLimits()
        self.budget_disk_path = (
            Path(budget_disk_path).expanduser().resolve()
            if budget_disk_path is not None
            else None
        )
        self.meter_interval_seconds = interval
        if popen_factory is not None:
            self._popen = popen_factory
        elif os.name == "nt":
            self._popen = WindowsJobProcess
        else:
            self._popen = subprocess.Popen

        self._records: dict[str, _TaskRecord] = {}
        self._pending: Queue[str | None] = Queue()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._closed = False
        self._shutdown_signal_sent = False
        self._active_request_id: str | None = None
        self._blocked = False
        self._block_reason: str | None = None

    def start(self) -> None:
        """Start the single coordinator thread; repeated calls are harmless."""

        with self._lock:
            self._start_locked()

    def _start_locked(self) -> None:
        if self._closed:
            raise QueueClosedError("fila já foi encerrada")
        if self._blocked:
            raise QueueBlockedError(self._block_reason or "fila impedida")
        if self._thread is not None and self._thread.is_alive():
            return
        thread = threading.Thread(
            target=self._worker_loop,
            name="labiialex-serial-execution",
            daemon=True,
        )
        self._thread = thread
        thread.start()

    def submit(self, request: AnalysisRequest) -> ExecutionSnapshot:
        """Snapshot and enqueue one request, starting the coordinator lazily."""

        if not isinstance(request, AnalysisRequest):
            raise TypeError("request deve ser AnalysisRequest")

        # The round-trip fixes both the bounded wire representation and an
        # independent copy of nested parameter dictionaries before admission.
        request_copy = AnalysisRequest.from_json(request.to_json())
        request_wire = request_copy.to_json().encode("utf-8")

        with self._lock:
            if self._closed:
                raise QueueClosedError("fila já foi encerrada")
            if self._blocked:
                raise QueueBlockedError(self._block_reason or "fila impedida")
            if request_copy.request_id in self._records:
                raise DuplicateRequestError(
                    f"request_id já conhecido: {request_copy.request_id}"
                )

            # The contract permits slashes and ``..`` in IDs.  The directory is
            # therefore generated independently and the ID is metadata only.
            job_dir = Path(
                tempfile.mkdtemp(prefix="task-", dir=str(self.queue_root))
            ).resolve()
            request_path = job_dir / "request.json"
            request_path.write_bytes(request_wire)
            record = _TaskRecord(
                request_id=request_copy.request_id,
                operation=request_copy.operation,
                request_wire=request_wire,
                job_dir=job_dir,
                request_path=request_path,
                stdout_path=job_dir / "stdout.raw",
                stderr_path=job_dir / "stderr.log",
                events_path=job_dir / "events.jsonl",
                cancel_path=job_dir / "cancel.flag",
                performance_path=job_dir / "performance.json",
                state=ExecutionState.QUEUED,
                submitted_at=_timestamp(),
            )
            self._records[record.request_id] = record
            self._pending.put(record.request_id)
            self._start_locked()
            return self._snapshot_locked(record)

    def get(self, request_id: str) -> ExecutionSnapshot | None:
        """Return a fresh immutable snapshot for one known request."""

        with self._lock:
            record = self._records.get(request_id)
            return None if record is None else self._snapshot_locked(record)

    snapshot = get

    def snapshots(self) -> tuple[ExecutionSnapshot, ...]:
        """Return fresh snapshots in submission order."""

        with self._lock:
            return tuple(self._snapshot_locked(record) for record in self._records.values())

    @property
    def blocked(self) -> bool:
        """Whether an unconfirmed worker lifetime has stopped scheduling."""

        with self._lock:
            return self._blocked

    @property
    def block_reason(self) -> str | None:
        """Return the bounded diagnostic for a blocked queue, if any."""

        with self._lock:
            return self._block_reason

    def read_result(self, request_id: str) -> AnalysisResult | None:
        """Read a completed result as a new bounded envelope instance."""

        with self._lock:
            record = self._records.get(request_id)
            result_path = None if record is None else record.result_path
        if result_path is None:
            return None

        result = _decode_result(result_path)
        if result.request_id != request_id:
            raise SerialExecutionQueueError("resultado não corresponde ao request")
        return result

    def cancel(self, request_id: str, *, grace_seconds: float = 0.25) -> ExecutionSnapshot:
        """Request cooperative cancellation of one queued or active task.

        The marker is private to the task directory.  A later escalation can
        only use the task process' own ``terminate_tree`` operation.
        """
        if not isinstance(request_id, str) or not request_id:
            raise ValueError("request_id inválido")
        if grace_seconds < 0:
            raise ValueError("grace_seconds deve ser não negativo")
        with self._lock:
            record = self._records.get(request_id)
            if record is None:
                raise KeyError(request_id)
            if record.state in _TERMINAL_STATES:
                return self._snapshot_locked(record)
            if record.state is ExecutionState.QUEUED:
                self._transition_locked(record, ExecutionState.CANCELLING)
                queued = True
            elif record.state is ExecutionState.RUNNING:
                self._transition_locked(record, ExecutionState.CANCELLING)
                queued = False
            else:
                return self._snapshot_locked(record)

        if queued:
            self._finish_result(record, _cancelled_result(record.request_id), ExecutionState.CANCELLED,
                                category=ErrorCategory.CANCELLATION,
                                code="CANCEL_REQUESTED", message="a tarefa foi cancelada antes do início")
            return self.get(request_id)  # type: ignore[return-value]

        try:
            with record.cancel_path.open("xb") as marker:
                marker.write(b"cancel\n")
        except FileExistsError:
            pass
        except OSError as exc:
            with self._lock:
                if record.state is ExecutionState.CANCELLING:
                    record.error_category = ErrorCategory.CANCELLATION
                    record.error_code = "CANCEL_SIGNAL_FAILED"
                    record.error_message = _bounded_text(exc)
            raise SerialExecutionQueueError("não foi possível sinalizar cancelamento") from exc
        threading.Thread(
            target=self._cancel_watch,
            args=(request_id, float(grace_seconds)),
            name="labiialex-cancel-watch",
            daemon=True,
        ).start()
        return self.get(request_id)  # type: ignore[return-value]

    def _cancel_watch(self, request_id: str, grace_seconds: float) -> None:
        time.sleep(grace_seconds)
        with self._lock:
            record = self._records.get(request_id)
            if record is None or record.state is not ExecutionState.CANCELLING:
                return
            process = record.process
        if process is None:
            return
        terminate_tree = getattr(process, "terminate_tree", None)
        if not callable(terminate_tree):
            return
        try:
            terminate_tree()
            process.wait(timeout=5.0)
        except BaseException as exc:  # noqa: BLE001
            with self._lock:
                if record.state is ExecutionState.CANCELLING:
                    self._blocked = True
                    self._block_reason = _bounded_text(
                        f"cancelamento não confirmou término da árvore: {exc}"
                    )
            return
        with self._lock:
            still_cancelling = record.state is ExecutionState.CANCELLING
        if still_cancelling:
            if record.stop_category is not None:
                self._finish_budget(record)
            else:
                self._finish_result(
                    record,
                    _cancelled_result(request_id, forced=True),
                    ExecutionState.CANCELLED,
                    category=ErrorCategory.CANCELLATION,
                    code="CANCEL_FORCED",
                    message="a árvore da tarefa foi encerrada após o grace period",
                )

    def shutdown(
        self,
        *,
        wait: bool = True,
        timeout: float | None = None,
    ) -> ShutdownReport:
        """Close admission and interrupt queued work without killing the active process."""

        if timeout is not None and timeout < 0:
            raise ValueError("timeout deve ser não negativo")

        interrupted: list[str] = []
        with self._lock:
            if not self._closed:
                self._closed = True
                for record in self._records.values():
                    if record.state is ExecutionState.QUEUED:
                        self._transition_locked(record, ExecutionState.INTERRUPTED)
                        record.error_category = ErrorCategory.INTERRUPTION
                        record.error_code = "QUEUE_SHUTDOWN"
                        record.error_message = "tarefa não iniciada porque a fila foi encerrada"
                        record.finished_at = _timestamp()
                        interrupted.append(record.request_id)

                if (
                    self._thread is not None
                    and not self._shutdown_signal_sent
                    and not self._blocked
                ):
                    self._shutdown_signal_sent = True
                    self._pending.put(None)
            else:
                interrupted = [
                    record.request_id
                    for record in self._records.values()
                    if record.state is ExecutionState.INTERRUPTED
                    and record.error_code == "QUEUE_SHUTDOWN"
                ]
            thread = self._thread

        if wait and thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)

        with self._lock:
            active_id = self._active_request_id
            active_state = None
            if active_id is not None:
                active_record = self._records.get(active_id)
                active_state = None if active_record is None else active_record.state
            blocked = self._blocked
            stopped = not blocked and (thread is None or not thread.is_alive())
            return ShutdownReport(
                closed=True,
                stopped=stopped,
                interrupted_request_ids=tuple(interrupted),
                active_request_id=active_id,
                active_state=active_state,
                blocked=blocked,
                block_reason=self._block_reason,
            )

    def _snapshot_locked(self, record: _TaskRecord) -> ExecutionSnapshot:
        # Rebuild Path values so callers never receive an object stored in a
        # mutable internal record.  Paths themselves are immutable values.
        return ExecutionSnapshot(
            request_id=str(record.request_id),
            operation=str(record.operation),
            state=ExecutionState(record.state),
            submitted_at=str(record.submitted_at),
            started_at=None if record.started_at is None else str(record.started_at),
            finished_at=None if record.finished_at is None else str(record.finished_at),
            job_dir=Path(record.job_dir),
            request_path=Path(record.request_path),
            stdout_path=Path(record.stdout_path),
            stderr_path=Path(record.stderr_path),
            events_path=Path(record.events_path),
            result_path=None if record.result_path is None else Path(record.result_path),
            error_category=record.error_category,
            error_code=None if record.error_code is None else str(record.error_code),
            error_message=None
            if record.error_message is None
            else str(record.error_message),
            performance_path=Path(record.performance_path)
            if record.performance_path is not None
            and record.performance_path.is_file()
            else None,
        )

    def _transition_locked(self, record: _TaskRecord, target: ExecutionState) -> None:
        record.state = transition(record.state, target)

    def _worker_loop(self) -> None:
        while True:
            with self._lock:
                if self._blocked:
                    return
            try:
                request_id = self._pending.get()
            except BaseException:
                # Queue.get itself should not fail, but never let the
                # coordinator silently die while a task is pending.
                continue

            if request_id is None:
                self._pending.task_done()
                return

            try:
                self._run_one(request_id)
            except BaseException as exc:  # noqa: BLE001
                self._handle_unexpected(request_id, exc)
            finally:
                with self._lock:
                    if self._active_request_id == request_id and not self._blocked:
                        self._active_request_id = None
                self._pending.task_done()

    def _run_one(self, request_id: str) -> None:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or record.state is not ExecutionState.QUEUED:
                return
            if self._closed:
                self._transition_locked(record, ExecutionState.INTERRUPTED)
                record.error_category = ErrorCategory.INTERRUPTION
                record.error_code = "QUEUE_SHUTDOWN"
                record.error_message = "tarefa não iniciada porque a fila foi encerrada"
                record.finished_at = _timestamp()
                return

            # E010 has no QUEUED -> FAILED edge.  Mark the execution attempt as
            # RUNNING before Popen so launch failures can use RUNNING -> FAILED.
            self._transition_locked(record, ExecutionState.RUNNING)
            record.started_at = _timestamp()
            self._active_request_id = request_id

        process: Any | None = None
        try:
            command = [
                str(self.python_executable),
                *self.worker_args,
                "--events-path",
                str(record.events_path),
                "--cancel-path",
                str(record.cancel_path),
            ]
            with record.stdout_path.open("xb") as stdout, record.stderr_path.open("xb") as stderr:
                process = self._popen(
                    command,
                    cwd=str(self.worker_cwd),
                    stdin=subprocess.PIPE,
                    stdout=stdout,
                    stderr=stderr,
                    shell=False,
                    text=False,
                    **no_console_kwargs(),
                )
                with self._lock:
                    record.process = process
                self._start_budget_monitor(record, process)
                try:
                    process.communicate(input=record.request_wire)
                except BaseException as communicate_exc:  # noqa: BLE001
                    reap = self._reap_process(process)
                    if not reap.confirmed:
                        self._block_after_unconfirmed_reap(
                            record,
                            communicate_exc,
                            reap,
                        )
                        return
                    if record.stop_category is not None:
                        self._finish_budget(record)
                    else:
                        self._finish_error(
                            record,
                            category=(ErrorCategory.CANCELLATION
                                      if record.state is ExecutionState.CANCELLING
                                      else self._classify(communicate_exc)),
                            code="CANCEL_FORCED" if record.state is ExecutionState.CANCELLING else "WORKER_EXECUTION_FAILED",
                            message="não foi possível iniciar ou aguardar o trabalhador",
                            details=self._process_error_details(communicate_exc, reap),
                        )
                    return
                return_code = process.returncode
                if not self._valid_return_code(return_code):
                    reap = self._reap_process(process)
                    if not reap.confirmed:
                        self._block_after_unconfirmed_reap(
                            record,
                            SerialExecutionQueueError(
                                "o trabalhador não informou código de saída"
                            ),
                            reap,
                        )
                        return
                    return_code = reap.return_code
        except BaseException as exc:  # noqa: BLE001
            if process is None:
                # A Job launcher may have created a suspended worker and then
                # fail while assigning/resuming it.  Its exception retains the
                # wrapper when cleanup was not confirmed; treating that
                # object as the active process preserves E015's honest block.
                candidate = getattr(exc, "process", None)
                if candidate is not None:
                    process = candidate
                    with self._lock:
                        record.process = process
            if process is not None:
                reap = self._reap_process(process)
                if not reap.confirmed:
                    self._block_after_unconfirmed_reap(record, exc, reap)
                    return
                details = self._process_error_details(exc, reap)
            else:
                details = {"exception_type": type(exc).__name__}
            category = self._classify(exc)
            self._finish_error(
                record,
                category=category,
                code="WORKER_LAUNCH_FAILED" if isinstance(exc, OSError) else "WORKER_EXECUTION_FAILED",
                message="não foi possível iniciar ou aguardar o trabalhador",
                details=details,
            )
            return

        if return_code is None:
            if record.stop_category is not None:
                self._finish_budget(record)
                return
            self._finish_error(
                record,
                category=ErrorCategory.INTERNAL,
                code="WORKER_EXIT_UNKNOWN",
                message="o trabalhador não informou código de saída",
            )
            return

        try:
            result = _decode_result(record.stdout_path)
        except SerialExecutionQueueError as exc:
            if record.state is ExecutionState.CANCELLING:
                if record.stop_category is not None:
                    self._finish_budget(record)
                else:
                    self._finish_result(
                        record,
                        _cancelled_result(record.request_id, forced=True),
                        ExecutionState.CANCELLED,
                        category=ErrorCategory.CANCELLATION,
                        code="CANCEL_FORCED",
                        message="a árvore foi encerrada antes de produzir resultado",
                    )
                return
            self._finish_error(
                record,
                category=(ErrorCategory.CANCELLATION
                          if record.state is ExecutionState.CANCELLING
                          else ErrorCategory.INTERRUPTION if return_code < 0 else ErrorCategory.INTERNAL),
                code="WORKER_NO_RESULT"
                if "não produziu resultado" in str(exc)
                else "WORKER_OUTPUT_TOO_LARGE"
                if "excede 64 KiB" in str(exc)
                else "WORKER_OUTPUT_INVALID",
                message="resultado do trabalhador inválido ou ausente",
                target_state=(ExecutionState.CANCELLED
                              if record.state is ExecutionState.CANCELLING
                              else ExecutionState.INTERRUPTED if return_code < 0 else ExecutionState.FAILED),
                details={"return_code": return_code},
            )
            return

        if result.request_id != record.request_id:
            self._finish_error(
                record,
                category=ErrorCategory.INTERNAL,
                code="WORKER_REQUEST_ID_MISMATCH",
                message="resultado não corresponde ao request submetido",
                details={"return_code": return_code},
            )
            return

        if return_code < 0:
            if record.stop_category is not None:
                self._finish_budget(record)
                return
            self._finish_error(
                record,
                category=ErrorCategory.INTERRUPTION,
                code="WORKER_INTERRUPTED",
                message="o trabalhador foi interrompido antes de concluir",
                target_state=ExecutionState.INTERRUPTED,
                details={"return_code": return_code},
            )
            return

        if result.status == "cancelled":
            if record.state is ExecutionState.CANCELLING:
                if record.stop_category is not None:
                    self._finish_budget(record)
                else:
                    self._finish_result(
                        record, result, ExecutionState.CANCELLED,
                        category=ErrorCategory.CANCELLATION,
                        code="CANCEL_REQUESTED",
                        message="o trabalhador reconheceu o cancelamento",
                    )
            else:
                self._finish_error(
                    record,
                    category=ErrorCategory.INTERNAL,
                    code="WORKER_CANCELLED_UNEXPECTEDLY",
                    message="resultado cancelado sem pedido de cancelamento",
                    details={"return_code": return_code},
                )
            return

        expected_code = 0 if result.status == "succeeded" else 1
        if return_code != expected_code:
            self._finish_error(
                record,
                category=ErrorCategory.INTERNAL,
                code="WORKER_EXIT_STATUS_MISMATCH",
                message="código de saída não corresponde ao status do resultado",
                details={"return_code": return_code, "result_status": result.status},
            )
            return

        if result.status == "succeeded":
            if record.stop_category is not None:
                self._finish_budget(record)
                return
            self._finish_result(record, result, ExecutionState.SUCCEEDED)
        else:
            if record.stop_category is not None:
                self._finish_budget(record)
                return
            category, code, message = self._result_error_metadata(result)
            self._finish_result(
                record,
                result,
                ExecutionState.FAILED,
                category=category,
                code=code,
                message=message,
            )

    @staticmethod
    def _valid_return_code(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    def _budgets_configured(self) -> bool:
        return any(
            value is not None
            for value in (
                self.limits.max_wall_seconds,
                self.limits.max_memory_bytes,
                self.limits.max_disk_bytes,
            )
        )

    def _start_budget_monitor(self, record: _TaskRecord, process: Any) -> None:
        """Start one bounded sampler for a live worker when a budget is set."""

        if not self._budgets_configured():
            return
        try:
            root_pid = int(getattr(process, "pid"))
        except (AttributeError, TypeError, ValueError):
            root_pid = -1
        process_provider = None
        if root_pid <= 0:
            root_pid = 1
            process_provider = _UnavailableProcessProvider()
        meter = PerformanceMeter(
            task_id=record.request_id,
            root_pid=root_pid,
            limits=self.limits,
            disk_path=self.budget_disk_path or record.job_dir,
            process_provider=process_provider,
        )
        stop_event = threading.Event()
        thread = threading.Thread(
            target=self._budget_monitor_loop,
            args=(record, process, meter, stop_event),
            name=f"labiialex-budget-{record.request_id[:12]}",
            daemon=True,
        )
        with self._lock:
            record.budget_monitor_stop = stop_event
            record.budget_monitor_thread = thread
            record.meter = meter
        thread.start()

    def _budget_monitor_loop(
        self,
        record: _TaskRecord,
        process: Any,
        meter: PerformanceMeter,
        stop_event: threading.Event,
    ) -> None:
        budget_result: LimitResult | None = None
        try:
            while not stop_event.is_set():
                budget_result = meter.check_limits()
                if budget_result.should_stop:
                    with self._lock:
                        record.budget_result = budget_result
                    self._request_budget_stop(record, budget_result)
                    break
                try:
                    if process.poll() is not None:
                        break
                except BaseException:
                    break
                stop_event.wait(self.meter_interval_seconds)
        finally:
            status = "completed"
            if budget_result is not None and budget_result.violations:
                status = "limit_exceeded"
            elif budget_result is not None and budget_result.unavailable:
                status = "measurement_unavailable"
            try:
                meter.finish(status=status)
                meter.write_json(record.performance_path)
            except BaseException as exc:  # noqa: BLE001
                with self._lock:
                    record.performance_path = None  # type: ignore[assignment]
                    if record.stop_category is None:
                        record.stop_category = ErrorCategory.RESOURCES
                        record.stop_code = "RESOURCE_REPORT_FAILED"
                        record.stop_message = "não foi possível persistir o relatório de recursos"
                        record.stop_details = {"exception_type": type(exc).__name__}
            with self._lock:
                record.budget_monitor_stop = None
                record.budget_monitor_thread = None

    def _request_budget_stop(self, record: _TaskRecord, result: LimitResult) -> None:
        details = {
            "violations": [item.to_dict() for item in result.violations],
            "unavailable": list(result.unavailable),
            "memory_bytes": result.memory_bytes,
            "disk_bytes": result.disk_bytes,
        }
        with self._lock:
            if record.state in _TERMINAL_STATES or record.finalizing:
                return
            record.stop_category = ErrorCategory.RESOURCES
            record.stop_code = (
                "RESOURCE_LIMIT_EXCEEDED" if result.violations
                else "RESOURCE_MEASUREMENT_UNAVAILABLE"
            )
            record.stop_message = (
                "o orçamento de recursos da tarefa foi excedido"
                if result.violations
                else "não foi possível medir o recurso protegido da tarefa"
            )
            record.stop_details = details
        try:
            self.cancel(record.request_id, grace_seconds=0.25)
        except BaseException as exc:  # noqa: BLE001
            with self._lock:
                record.stop_details = {
                    **details,
                    "cancel_exception": type(exc).__name__,
                }

    def _finish_budget(self, record: _TaskRecord) -> None:
        with self._lock:
            details = dict(record.stop_details or {})
            code = record.stop_code or "RESOURCE_LIMIT_EXCEEDED"
            message = record.stop_message or "o orçamento de recursos da tarefa foi excedido"
        error = ExecutionError(
            category=ErrorCategory.RESOURCES,
            code=code,
            message=message,
            retryable=False,
            details=details,
        )
        result = AnalysisResult(
            request_id=record.request_id,
            status="failed",
            metrics={"error": error.to_dict(), "incomplete_artifacts": True},
        )
        self._finish_result(
            record,
            result,
            ExecutionState.FAILED,
            category=ErrorCategory.RESOURCES,
            code=code,
            message=message,
        )

    @classmethod
    def _close_process_stdin(cls, process: Any) -> BaseException | None:
        try:
            stream = getattr(process, "stdin", None)
        except BaseException as exc:  # noqa: BLE001
            return exc
        if stream is None:
            return None
        try:
            stream.close()
        except BaseException as exc:  # noqa: BLE001
            return exc
        return None

    @classmethod
    def _reap_process(cls, process: Any) -> _ReapOutcome:
        """Close stdin and confirm a process has ended, without holding the queue lock."""

        close_error = cls._close_process_stdin(process)
        if bool(getattr(process, "startup_cleanup_unconfirmed", False)):
            # A Windows launcher that failed during suspended startup already
            # attempted a bounded termination.  Calling wait() without a
            # timeout here could strand the coordinator forever when that
            # cleanup was inconclusive; one non-blocking poll is enough to
            # confirm a completed wrapper, otherwise E015 must block.
            poll_error: BaseException | None = None
            return_code: object = None
            try:
                return_code = process.poll()
            except BaseException as exc:  # noqa: BLE001
                poll_error = exc
            return _ReapOutcome(
                confirmed=cls._valid_return_code(return_code),
                return_code=return_code if cls._valid_return_code(return_code) else None,
                close_error=close_error,
                poll_error=poll_error,
            )
        wait_error: BaseException | None = None
        return_code: object = None
        try:
            return_code = process.wait()
        except BaseException as exc:  # noqa: BLE001
            wait_error = exc

        if cls._valid_return_code(return_code):
            return _ReapOutcome(
                confirmed=True,
                return_code=return_code,
                close_error=close_error,
                wait_error=wait_error,
            )

        poll_error: BaseException | None = None
        polled_code: object = None
        try:
            polled_code = process.poll()
        except BaseException as exc:  # noqa: BLE001
            poll_error = exc

        return _ReapOutcome(
            confirmed=cls._valid_return_code(polled_code),
            return_code=polled_code if cls._valid_return_code(polled_code) else None,
            close_error=close_error,
            wait_error=wait_error,
            poll_error=poll_error,
        )

    @classmethod
    def _process_error_details(
        cls,
        exception: BaseException,
        reap: _ReapOutcome,
    ) -> dict[str, object]:
        details: dict[str, object] = {"exception_type": type(exception).__name__}
        if reap.return_code is not None:
            details["return_code"] = reap.return_code
        if reap.close_error is not None:
            details["stdin_close_exception"] = type(reap.close_error).__name__
        if reap.wait_error is not None:
            details["wait_exception"] = type(reap.wait_error).__name__
        if reap.poll_error is not None:
            details["poll_exception"] = type(reap.poll_error).__name__
        return details

    def _block_after_unconfirmed_reap(
        self,
        record: _TaskRecord,
        exception: BaseException,
        reap: _ReapOutcome,
    ) -> None:
        details = self._process_error_details(exception, reap)
        self._stop_budget_monitor(record)
        reason = "não foi possível confirmar o término do trabalhador"
        diagnostic = "; ".join(
            f"{key}={value}" for key, value in details.items()
        )
        with self._lock:
            self._blocked = True
            self._block_reason = _bounded_text(
                f"{reason}: {diagnostic}" if diagnostic else reason
            )
            if record.state not in _TERMINAL_STATES:
                record.error_category = self._classify(
                    reap.wait_error
                    or reap.poll_error
                    or reap.close_error
                    or exception
                )
                record.error_code = "WORKER_REAP_FAILED"
                record.error_message = self._block_reason

    def _handle_unexpected(self, request_id: str, exc: BaseException) -> None:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or record.state in _TERMINAL_STATES:
                return
            if record.state is ExecutionState.QUEUED:
                # An internal coordinator fault cannot legally become FAILED
                # directly from QUEUED.  Keep the E010 matrix intact.
                self._transition_locked(record, ExecutionState.INTERRUPTED)
                target_state = ExecutionState.INTERRUPTED
            else:
                target_state = ExecutionState.FAILED
        self._finish_error(
            record,
            category=self._classify(exc),
            code="QUEUE_INTERNAL_FAILURE",
            message="falha interna na coordenação da fila",
            target_state=target_state,
            details={"exception_type": type(exc).__name__},
        )

    @staticmethod
    def _classify(exc: BaseException) -> ErrorCategory:
        seen: set[int] = set()
        current: BaseException | None = exc
        while current is not None and id(current) not in seen:
            seen.add(id(current))
            try:
                category = classify_exception(current)
            except BaseException:
                category = ErrorCategory.INTERNAL
            if category is not ErrorCategory.INTERNAL:
                return category
            cause = current.__cause__
            if cause is None and not current.__suppress_context__:
                cause = current.__context__
            current = cause
        return ErrorCategory.INTERNAL

    @staticmethod
    def _result_error_metadata(
        result: AnalysisResult,
    ) -> tuple[ErrorCategory, str, str]:
        value = result.metrics.get("error")
        if isinstance(value, Mapping):
            try:
                error = ExecutionError.from_dict(value)
                return error.category, error.code, error.message
            except (ContractError, ValueError, TypeError):
                pass
        return (
            ErrorCategory.INTERNAL,
            "WORKER_FAILED",
            "o trabalhador retornou uma falha sem erro tipado",
        )

    def _finish_result(
        self,
        record: _TaskRecord,
        result: AnalysisResult,
        target_state: ExecutionState,
        *,
        category: ErrorCategory | None = None,
        code: str | None = None,
        message: str | None = None,
    ) -> None:
        with self._lock:
            # Cancellation and worker completion may race.  The first terminal
            # finalizer owns both the result file and lifecycle state; a late
            # worker result must never overwrite a cancelled decision.
            if record.state in _TERMINAL_STATES:
                return
            record.finalizing = True

        # Do not expose a terminal snapshot before the sampler has attempted
        # to publish its report.  The monitor never calls this method itself,
        # so joining here cannot deadlock.  ``finalizing`` also prevents a
        # final sample from introducing a new budget cancellation race.
        self._stop_budget_monitor(record)

        with self._lock:
            if record.state in _TERMINAL_STATES:
                record.finalizing = False
                return
            if record.state is ExecutionState.CANCELLING and target_state is ExecutionState.SUCCEEDED:
                result = _cancelled_result(record.request_id)
                target_state = ExecutionState.CANCELLED
                category = ErrorCategory.CANCELLATION
                code = "CANCEL_REQUESTED"
                message = "o trabalhador concluiu depois de o cancelamento ser solicitado"
            result_path: Path | None = record.job_dir / "result.json"
            try:
                _atomic_publish_bytes(result_path, result.to_json().encode("utf-8"))
            except BaseException as exc:  # noqa: BLE001
                result_path = None
                category = self._classify(exc)
                code = "RESULT_PERSISTENCE_FAILED"
                message = "não foi possível persistir o resultado do trabalhador"
                target_state = ExecutionState.FAILED
            self._transition_locked(record, target_state)
            record.result_path = result_path
            record.error_category = category
            record.error_code = None if code is None else _bounded_text(code, _MAX_ERROR_CODE)
            record.error_message = None if message is None else _bounded_text(message)
            record.finished_at = _timestamp()
            record.finalizing = False

    def _stop_budget_monitor(self, record: _TaskRecord) -> None:
        with self._lock:
            stop_event = record.budget_monitor_stop
            thread = record.budget_monitor_thread
        if stop_event is None or thread is None or thread is threading.current_thread():
            return
        stop_event.set()
        thread.join(timeout=max(1.0, self.meter_interval_seconds * 10.0))

    def _finish_error(
        self,
        record: _TaskRecord,
        *,
        category: ErrorCategory,
        code: str,
        message: str,
        target_state: ExecutionState = ExecutionState.FAILED,
        details: Mapping[str, object] | None = None,
    ) -> None:
        result = _error_result(
            record.request_id,
            category=category,
            code=code,
            message=message,
            details=details,
        )
        self._finish_result(
            record,
            result,
            target_state,
            category=category,
            code=code,
            message=message,
        )


__all__ = [
    "DuplicateRequestError",
    "ExecutionSnapshot",
    "QueueBlockedError",
    "QueueClosedError",
    "SerialExecutionQueue",
    "SerialExecutionQueueError",
    "ShutdownReport",
]
