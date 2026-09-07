"""One-shot, UI-free process entrypoint for analysis execution.

The worker accepts one small :class:`AnalysisRequest` on stdin and emits one
small :class:`AnalysisResult` on stdout.  The real analysis runners remain
gated until a persisted corpus loader exists; the private probe only checks
the process and envelope plumbing.
"""

from __future__ import annotations

import json
import sys
from typing import BinaryIO, Mapping, Sequence

from .execution_contracts import (
    MAX_ENVELOPE_BYTES,
    AnalysisRequest,
    AnalysisResult,
    ContractError,
)
from .execution_state import ErrorCategory, ExecutionError, classify_exception


WORKER_PROBE_OPERATION = "__worker_probe__"
EXIT_SUCCESS = 0
EXIT_EXECUTION_FAILURE = 1
EXIT_PROTOCOL_FAILURE = 2
_MAX_ERROR_TEXT = 512
_MAX_DETAIL_TEXT = 128


class WorkerProtocolError(ValueError):
    """Raised when stdin does not contain one valid E009 request envelope."""

    def __init__(self, message: str, *, public_message: str = "request invalido") -> None:
        super().__init__(message)
        self.public_message = public_message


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


def _registry() -> Mapping[str, object]:
    """Load E012's authoritative registry without loading any UI module."""

    from .analysis_dispatch import ANALYSIS_REGISTRY

    return ANALYSIS_REGISTRY


def _probe_result(request: AnalysisRequest) -> AnalysisResult:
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

    registry = _registry()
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

    return AnalysisResult(
        request_id=request.request_id,
        status="succeeded",
        metrics={
            "probe": "worker",
            "headless": True,
            "loaded_gui_modules": [],
            "probe_registered": WORKER_PROBE_OPERATION in registry,
        },
    )


def execute_request(request: AnalysisRequest) -> AnalysisResult:
    """Return one result for a validated request without fabricating a corpus."""

    if not isinstance(request, AnalysisRequest):
        raise TypeError("request deve ser AnalysisRequest")

    operation = request.operation.strip().lower()
    if operation == WORKER_PROBE_OPERATION:
        return _probe_result(request)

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


def main(argv: Sequence[str] | None = None) -> int:
    """Run one request from stdin and emit one result, without initializing UI."""

    arguments = tuple(sys.argv[1:] if argv is None else argv)
    if arguments:
        _write_utf8(
            sys.stderr,
            _protocol_error_wire(
                WorkerProtocolError("o trabalhador recebe o request somente por stdin")
            )
        )
        return EXIT_PROTOCOL_FAILURE

    try:
        request = read_request()
    except WorkerProtocolError as exc:
        _write_utf8(sys.stderr, _protocol_error_wire(exc))
        return EXIT_PROTOCOL_FAILURE

    try:
        result = execute_request(request)
    except BaseException as exc:  # noqa: BLE001
        result = _error_result(
            request,
            category=classify_exception(exc),
            code="WORKER_EXECUTION_FAILED",
            message="falha inesperada no processo trabalhador",
            details={"exception_type": type(exc).__name__},
        )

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
    "EXIT_EXECUTION_FAILURE",
    "EXIT_PROTOCOL_FAILURE",
    "EXIT_SUCCESS",
    "WORKER_PROBE_OPERATION",
    "WorkerProtocolError",
    "execute_request",
    "main",
    "read_request",
]
