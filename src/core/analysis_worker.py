"""One-shot, UI-free process entrypoint for analysis execution.

The worker accepts one small :class:`AnalysisRequest` on stdin and emits one
small :class:`AnalysisResult` on stdout.  The real analysis runners remain
gated until a persisted corpus loader exists; the private probe only checks
the process and envelope plumbing.

When ``--events-path`` is supplied, progress is written as one
``AnalysisEvent`` per JSONL line to a newly-created file.  The result channel
stays a single result envelope and diagnostic/library output stays on stderr;
neither channel is used as an event stream.
"""

from __future__ import annotations

from contextlib import contextmanager, redirect_stdout
import io
import json
import os
import sys
from pathlib import Path
from typing import BinaryIO, Callable, Iterator, Mapping, Sequence

from .execution_contracts import (
    MAX_ENVELOPE_BYTES,
    AnalysisEvent,
    AnalysisRequest,
    AnalysisResult,
    ContractError,
)
from .execution_state import (
    CancellationRequested,
    ErrorCategory,
    ExecutionError,
    classify_exception,
)


WORKER_PROBE_OPERATION = "__worker_probe__"
EXIT_SUCCESS = 0
EXIT_EXECUTION_FAILURE = 1
EXIT_PROTOCOL_FAILURE = 2
_MAX_ERROR_TEXT = 512
_MAX_DETAIL_TEXT = 128
EVENTS_PATH_ARGUMENT = "--events-path"
EVENT_STARTED = "started"
EVENT_PROGRESS = "progress"
EVENT_COMPLETED = "completed"
EVENT_FAILED = "failed"

ProgressCallback = Callable[[int, str], None]


class WorkerProtocolError(ValueError):
    """Raised when stdin does not contain one valid E009 request envelope."""

    def __init__(self, message: str, *, public_message: str = "request invalido") -> None:
        super().__init__(message)
        self.public_message = public_message


class EventStreamError(RuntimeError):
    """Raised when the optional structured event stream cannot be used."""

    def __init__(self, code: str, phase: str, message: str, *, cause: BaseException | None = None):
        super().__init__(message)
        self.code = code
        self.phase = phase
        self.public_message = message
        self.cause = cause


class OutputIsolationError(RuntimeError):
    """Raised when execution stdout cannot be isolated from the result wire."""


class EventStream:
    """Exclusive, bounded JSONL writer for :class:`AnalysisEvent` values.

    The file is opened with exclusive creation and is never overwritten.  A
    successful ``emit`` flushes its complete UTF-8 line before returning, so
    readers never need to parse stdout or stderr to find progress.
    """

    def __init__(self, path: str | os.PathLike[str], request_id: str) -> None:
        if not isinstance(path, (str, os.PathLike)):
            raise EventStreamError(
                "EVENTS_PATH_OPEN_FAILED",
                "open",
                "caminho de eventos invalido",
            )
        path_text = os.fspath(path)
        if not isinstance(path_text, str) or not path_text.strip() or "\x00" in path_text:
            raise EventStreamError(
                "EVENTS_PATH_OPEN_FAILED",
                "open",
                "caminho de eventos invalido",
            )
        try:
            resolved_path = Path(path_text)
            handle = resolved_path.open("xb")
        except FileExistsError as exc:
            raise EventStreamError(
                "EVENTS_PATH_EXISTS",
                "open",
                "o arquivo de eventos ja existe; sobrescrita recusada",
                cause=exc,
            ) from exc
        except (OSError, TypeError, ValueError) as exc:
            raise EventStreamError(
                "EVENTS_PATH_OPEN_FAILED",
                "open",
                "nao foi possivel criar o arquivo de eventos",
                cause=exc,
            ) from exc

        self.path = resolved_path
        self.request_id = request_id
        self._handle = handle
        self._sequence = 0
        self._closed = False

    @property
    def sequence(self) -> int:
        return self._sequence

    def emit(self, event_type: str, payload: Mapping[str, object] | None = None) -> AnalysisEvent:
        if self._closed:
            raise EventStreamError(
                "EVENTS_PATH_WRITE_FAILED",
                "write",
                "o arquivo de eventos ja foi fechado",
            )

        sequence = self._sequence + 1
        event_payload = dict(payload or {})
        # Sequence is reserved by the stream and cannot be spoofed by a
        # progress payload.
        event_payload["sequence"] = sequence
        try:
            event = AnalysisEvent(
                request_id=self.request_id,
                event_type=event_type,
                payload=event_payload,
            )
            encoded = event.to_json().encode("utf-8")
            if len(encoded) > MAX_ENVELOPE_BYTES:
                raise ContractError("event exceeds 64 KiB")
            line = encoded + b"\n"
            written = self._handle.write(line)
            if written != len(line):
                raise OSError("escrita parcial do evento")
            self._handle.flush()
        except EventStreamError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise EventStreamError(
                "EVENTS_PATH_WRITE_FAILED",
                "write",
                "nao foi possivel escrever o evento estruturado",
                cause=exc,
            ) from exc

        self._sequence = sequence
        return event

    def close(self) -> None:
        if self._closed:
            return
        close_error: EventStreamError | None = None
        try:
            self._handle.flush()
        except Exception as exc:  # noqa: BLE001
            close_error = EventStreamError(
                "EVENTS_PATH_CLOSE_FAILED",
                "close",
                "nao foi possivel fechar o arquivo de eventos",
                cause=exc,
            )
        try:
            self._handle.close()
        except Exception as exc:  # noqa: BLE001
            if close_error is None:
                close_error = EventStreamError(
                    "EVENTS_PATH_CLOSE_FAILED",
                    "close",
                    "nao foi possivel fechar o arquivo de eventos",
                    cause=exc,
                )
        self._closed = True
        if close_error is not None:
            raise close_error from close_error.cause


class _EventReporter:
    """Convert progress callbacks into bounded events and latch write errors."""

    def __init__(self, stream: EventStream):
        self.stream = stream
        self.last_progress: int | None = None
        self.error: EventStreamError | None = None

    @property
    def sequence(self) -> int:
        return self.stream.sequence

    def _emit(self, event_type: str, payload: Mapping[str, object] | None = None) -> bool:
        if self.error is not None:
            return False
        try:
            self.stream.emit(event_type, payload)
        except EventStreamError as exc:
            self.error = exc
            return False
        return True

    def started(self, request: AnalysisRequest) -> bool:
        return self._emit(
            EVENT_STARTED,
            {"operation": request.operation, "phase": "started"},
        )

    def progress(self, value: int, message: str) -> None:
        try:
            progress_value = max(0, min(100, int(value)))
        except (TypeError, ValueError, OverflowError):
            progress_value = 0
        if self._emit(
            EVENT_PROGRESS,
            {"progress": progress_value, "message": _bounded_text(message)},
        ):
            self.last_progress = progress_value

    def final(self, result: AnalysisResult) -> bool:
        payload: dict[str, object] = {
            "final": True,
            "result_id": result.result_id,
            "status": result.status,
        }
        if result.status == "failed":
            error = result.metrics.get("error")
            if isinstance(error, Mapping):
                payload["error"] = dict(error)
        return self._emit(
            EVENT_COMPLETED if result.status == "succeeded" else EVENT_FAILED,
            payload,
        )


def _event_error_result(
    request: AnalysisRequest,
    error: EventStreamError,
) -> AnalysisResult:
    category = classify_exception(error.cause) if error.cause is not None else ErrorCategory.INTERNAL
    return _error_result(
        request,
        category=category,
        code=error.code,
        message=error.public_message,
        details={
            "event_phase": error.phase,
            "exception_type": type(error.cause).__name__ if error.cause else "EventStreamError",
        },
    )


@contextmanager
def _capture_execution_output() -> Iterator[None]:
    """Route execution noise to stderr, including direct writes to fd 1.

    Python ``print`` and logging normally use the ``sys`` streams, while a
    native extension can write directly to file descriptor 1.  During runner
    execution both are redirected to stderr.  The result is emitted only
    after the original stdout descriptor has been restored.
    """

    original_stdout = sys.stdout
    saved_stdout_fd: int | None = None
    try:
        try:
            original_stdout.flush()
        except Exception:  # noqa: BLE001
            pass
        try:
            original_stdout.fileno()  # type: ignore[attr-defined]
        except AttributeError:
            # A narrow test double may not expose a native descriptor.
            saved_stdout_fd = None
        except (io.UnsupportedOperation, ValueError):
            # StringIO-like streams have no OS channel; Python-level
            # redirection below still keeps ordinary print calls separate.
            saved_stdout_fd = None
        except Exception as exc:  # noqa: BLE001
            raise OutputIsolationError(
                "nao foi possivel identificar stdout do resultado"
            ) from exc
        else:
            try:
                saved_stdout_fd = os.dup(1)
            except (OSError, ValueError) as exc:
                raise OutputIsolationError(
                    "nao foi possivel preservar stdout do resultado"
                ) from exc
            try:
                os.dup2(2, 1)
            except (OSError, ValueError) as exc:
                try:
                    os.close(saved_stdout_fd)
                finally:
                    saved_stdout_fd = None
                raise OutputIsolationError(
                    "nao foi possivel isolar stdout do resultado"
                ) from exc

        with redirect_stdout(sys.stderr):
            yield
    finally:
        try:
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass
        if saved_stdout_fd is not None:
            try:
                os.dup2(saved_stdout_fd, 1)
            finally:
                os.close(saved_stdout_fd)


def _bounded_text(value: object, limit: int = _MAX_ERROR_TEXT) -> str:
    """Keep untrusted exception text small and safe for a result envelope."""

    text = str(value).replace("\x00", " ").strip()
    if not text:
        return "erro sem mensagem"
    return text[:limit]


def _operation_detail(operation: str) -> str:
    return _bounded_text(operation, _MAX_DETAIL_TEXT)


def read_request(stream: BinaryIO | None = None) -> AnalysisRequest:
    """Read and validate one UTF-8 request, with the E009 byte limit."""

    source = sys.stdin.buffer if stream is None else stream
    try:
        raw = source.read(MAX_ENVELOPE_BYTES + 1)
    except Exception as exc:  # noqa: BLE001
        raise WorkerProtocolError(
            "request read failed", public_message="nao foi possivel ler o request"
        ) from exc

    if not isinstance(raw, (bytes, bytearray)):
        raise WorkerProtocolError(
            "request stream is not bytes",
            public_message="o request deve ser recebido como bytes UTF-8",
        )
    if len(raw) > MAX_ENVELOPE_BYTES:
        raise WorkerProtocolError(
            "request exceeds limit", public_message="request excede 64 KiB"
        )

    try:
        text = bytes(raw).decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise WorkerProtocolError(
            "request is not valid UTF-8", public_message="request deve ser UTF-8 valido"
        ) from exc

    if not text.strip():
        raise WorkerProtocolError("request is empty", public_message="request vazio")

    try:
        return AnalysisRequest.from_json(text)
    except ContractError as exc:
        raise WorkerProtocolError("request contract is invalid") from exc
    except Exception as exc:  # noqa: BLE001
        raise WorkerProtocolError("request contract could not be decoded") from exc


def _error_result(
    request: AnalysisRequest,
    *,
    category: ErrorCategory,
    code: str,
    message: str,
    retryable: bool = False,
    details: Mapping[str, object] | None = None,
) -> AnalysisResult:
    return _error_result_for_id(
        request.request_id,
        category=category,
        code=code,
        message=message,
        retryable=retryable,
        details=details,
    )


def _error_result_for_id(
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
        code=_bounded_text(code, _MAX_DETAIL_TEXT),
        message=_bounded_text(message),
        retryable=retryable,
        details=dict(details or {}),
    )
    return AnalysisResult(
        request_id=request_id,
        status="failed",
        metrics={"error": error.to_dict()},
    )


def _cancelled_result(request: AnalysisRequest) -> AnalysisResult:
    error = ExecutionError(
        category=ErrorCategory.CANCELLATION,
        code="CANCEL_REQUESTED",
        message="cancelamento solicitado pelo supervisor",
        retryable=False,
        details={"incomplete_artifacts": True},
    )
    return AnalysisResult(
        request_id=request.request_id,
        status="cancelled",
        metrics={"error": error.to_dict(), "incomplete_artifacts": True},
    )


def _registry() -> Mapping[str, object]:
    """Load E012's authoritative registry without loading any UI module."""

    from .analysis_dispatch import ANALYSIS_REGISTRY

    return ANALYSIS_REGISTRY


def _probe_result(
    request: AnalysisRequest,
    *,
    progress_callback: ProgressCallback | None = None,
) -> AnalysisResult:
    if request.parameters or request.input_artifacts:
        return _error_result(
            request,
            category=ErrorCategory.INTERNAL,
            code="PROBE_INPUT_NOT_ALLOWED",
            message="a operacao de diagnostico nao aceita parametros nem artefatos",
            details={
                "operation": WORKER_PROBE_OPERATION,
                "parameters_present": bool(request.parameters),
                "input_artifacts_count": len(request.input_artifacts),
            },
        )

    if progress_callback is not None:
        progress_callback(0, "Iniciando diagnostico do trabalhador...")
    registry = _registry()
    if progress_callback is not None:
        progress_callback(50, "Verificando isolamento sem interface...")
    loaded_gui_modules = sorted(
        name
        for name in sys.modules
        if name == "tkinter"
        or name == "customtkinter"
        or name.startswith("src.ui")
        or name.startswith("tkinter.")
        or name.startswith("customtkinter.")
    )
    if loaded_gui_modules:
        return _error_result(
            request,
            category=ErrorCategory.INTERNAL,
            code="GUI_MODULE_LOADED",
            message="o processo trabalhador carregou modulos graficos",
            details={"loaded_gui_modules": loaded_gui_modules[:8]},
        )

    result = AnalysisResult(
        request_id=request.request_id,
        status="succeeded",
        metrics={
            "probe": "worker",
            "headless": True,
            "loaded_gui_modules": [],
            "probe_registered": WORKER_PROBE_OPERATION in registry,
        },
    )
    if progress_callback is not None:
        progress_callback(100, "Diagnostico concluido!")
    return result


def execute_request(
    request: AnalysisRequest,
    *,
    progress_callback: ProgressCallback | None = None,
) -> AnalysisResult:
    """Return one result for a validated request without fabricating a corpus."""

    if not isinstance(request, AnalysisRequest):
        raise TypeError("request deve ser AnalysisRequest")

    operation = request.operation.strip().lower()
    if operation == WORKER_PROBE_OPERATION:
        return _probe_result(request, progress_callback=progress_callback)

    try:
        registry = _registry()
    except Exception as exc:  # noqa: BLE001
        return _error_result(
            request,
            category=classify_exception(exc),
            code="DISPATCH_UNAVAILABLE",
            message="dispatcher de analises indisponivel",
            retryable=True,
            details={"exception_type": type(exc).__name__},
        )

    if operation not in registry:
        return _error_result(
            request,
            category=ErrorCategory.INTERNAL,
            code="UNKNOWN_OPERATION",
            message=f"operacao desconhecida: {_operation_detail(operation)}",
            details={"operation": _operation_detail(operation)},
        )

    return _error_result(
        request,
        category=ErrorCategory.ENVIRONMENT,
        code="CORPUS_INPUT_UNAVAILABLE",
        message=(
            "a operacao registrada exige um Corpus persistido; "
            "o trabalhador ainda nao possui carregador de corpus"
        ),
        retryable=True,
        details={
            "operation": operation,
            "input_artifacts_count": len(request.input_artifacts),
        },
    )


def _protocol_error_wire(exc: BaseException) -> str:
    error = ExecutionError(
        category=ErrorCategory.INTERNAL,
        code="INVALID_REQUEST",
        message=_bounded_text(
            getattr(exc, "public_message", "request invalido")
        ),
        details={},
    )
    return json.dumps(
        {"error": error.to_dict()},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _result_wire(result: AnalysisResult) -> tuple[str, AnalysisResult]:
    """Serialize a bounded result and return the effective result envelope."""

    try:
        wire = result.to_json()
        if len(wire.encode("utf-8")) <= MAX_ENVELOPE_BYTES:
            return wire, result
    except Exception:  # noqa: BLE001
        pass

    fallback = _error_result_for_id(
        result.request_id,
        category=ErrorCategory.INTERNAL,
        code="RESULT_ENCODING_FAILED",
        message="resultado do trabalhador excedeu o limite de 64 KiB",
    )
    return fallback.to_json(), fallback


def _write_utf8(stream: object, text: str) -> None:
    """Write protocol bytes independently of the console's text encoding."""

    data = (text + "\n").encode("utf-8")
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
        return
    stream.write(text + "\n")  # type: ignore[attr-defined]


def _parse_arguments(arguments: Sequence[str]) -> tuple[str | None, str | None]:
    """Parse the deliberately small worker CLI without an argparse side channel."""

    events_path: str | None = None
    cancel_path: str | None = None
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument in {EVENTS_PATH_ARGUMENT, "--cancel-path"}:
            if index + 1 >= len(arguments) or not arguments[index + 1].strip():
                raise WorkerProtocolError("unsupported worker arguments", public_message="uso: --events-path CAMINHO e --cancel-path CAMINHO (opcionais)")
            value = arguments[index + 1]
            if argument == EVENTS_PATH_ARGUMENT:
                events_path = value
            else:
                cancel_path = value
            index += 2
            continue
        if argument.startswith(EVENTS_PATH_ARGUMENT + "="):
            events_path = argument[len(EVENTS_PATH_ARGUMENT) + 1 :]
        elif argument.startswith("--cancel-path="):
            cancel_path = argument[len("--cancel-path=") :]
        else:
            raise WorkerProtocolError(
                "unsupported worker arguments",
                public_message="uso: --events-path CAMINHO e --cancel-path CAMINHO (opcionais)",
            )
        if not (events_path if argument.startswith(EVENTS_PATH_ARGUMENT) else cancel_path):
            raise WorkerProtocolError("unsupported worker arguments", public_message="caminho de argumento vazio")
        index += 1
    return events_path, cancel_path


def _event_stream_diagnostic(error: EventStreamError) -> str:
    """Return short stderr text without copying untrusted exception details."""

    return f"{error.code}: {error.public_message}"


def main(argv: Sequence[str] | None = None) -> int:
    """Run one request from stdin and emit one result, without initializing UI."""

    arguments = tuple(sys.argv[1:] if argv is None else argv)
    try:
        events_path, cancel_path = _parse_arguments(arguments)
    except WorkerProtocolError as exc:
        _write_utf8(
            sys.stderr,
            _protocol_error_wire(exc),
        )
        return EXIT_PROTOCOL_FAILURE

    try:
        request = read_request()
    except WorkerProtocolError as exc:
        _write_utf8(sys.stderr, _protocol_error_wire(exc))
        return EXIT_PROTOCOL_FAILURE

    event_stream: EventStream | None = None
    reporter: _EventReporter | None = None
    result: AnalysisResult | None = None

    def check_cancel() -> None:
        if cancel_path is not None:
            try:
                if Path(cancel_path).is_file():
                    raise CancellationRequested("cancelamento solicitado")
            except OSError as exc:
                raise CancellationRequested("não foi possível consultar o cancelamento") from exc

    if events_path is not None:
        try:
            event_stream = EventStream(events_path, request.request_id)
            reporter = _EventReporter(event_stream)
            if not reporter.started(request):
                result = _event_error_result(request, reporter.error)  # type: ignore[arg-type]
        except EventStreamError as exc:
            _write_utf8(sys.stderr, _event_stream_diagnostic(exc))
            result = _event_error_result(request, exc)

    if result is None:
        try:
            check_cancel()
            progress_callback = None
            if reporter is not None or cancel_path is not None:
                def progress_callback(value: int, message: str) -> None:
                    check_cancel()
                    if reporter is not None:
                        reporter.progress(value, message)
            with _capture_execution_output():
                if progress_callback is None:
                    result = execute_request(request)
                else:
                    result = execute_request(
                        request,
                        progress_callback=progress_callback,
                    )
        except CancellationRequested:
            result = _cancelled_result(request)
        except BaseException as exc:  # noqa: BLE001
            result = _error_result(
                request,
                category=classify_exception(exc),
                code="WORKER_EXECUTION_FAILED",
                message="falha inesperada no processo trabalhador",
                details={"exception_type": type(exc).__name__},
            )

    assert result is not None

    if reporter is not None and reporter.error is not None:
        _write_utf8(sys.stderr, _event_stream_diagnostic(reporter.error))
        result = _event_error_result(request, reporter.error)

    wire, effective_result = _result_wire(result)

    if reporter is not None and reporter.error is None:
        if effective_result.status == "succeeded" and reporter.last_progress != 100:
            reporter.progress(100, "Análise concluída!")
        if reporter.error is None:
            reporter.final(effective_result)
        if reporter.error is not None:
            _write_utf8(sys.stderr, _event_stream_diagnostic(reporter.error))
            result = _event_error_result(request, reporter.error)
            wire, effective_result = _result_wire(result)

    if event_stream is not None:
        try:
            event_stream.close()
        except EventStreamError as exc:
            _write_utf8(sys.stderr, _event_stream_diagnostic(exc))
            result = _event_error_result(request, exc)
            wire, effective_result = _result_wire(result)

    _write_utf8(sys.stdout, wire)
    return (
        EXIT_SUCCESS
        if effective_result.status == "succeeded"
        else EXIT_EXECUTION_FAILURE
    )


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "EVENTS_PATH_ARGUMENT",
    "EVENT_STARTED",
    "EVENT_PROGRESS",
    "EVENT_COMPLETED",
    "EVENT_FAILED",
    "EXIT_EXECUTION_FAILURE",
    "EXIT_PROTOCOL_FAILURE",
    "EXIT_SUCCESS",
    "EventStream",
    "EventStreamError",
    "OutputIsolationError",
    "WORKER_PROBE_OPERATION",
    "WorkerProtocolError",
    "execute_request",
    "main",
    "read_request",
]
