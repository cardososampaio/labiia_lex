"""Lifecycle and failure vocabulary shared by future workers and supervisors."""

from __future__ import annotations

from dataclasses import dataclass
import errno
from enum import Enum
from typing import Any, ClassVar, Mapping


class ExecutionState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    CANCELLING = "cancelling"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


class ErrorCategory(str, Enum):
    SCIENTIFIC = "scientific"
    ENVIRONMENT = "environment"
    RESOURCES = "resources"
    CANCELLATION = "cancel"
    INTERRUPTION = "interruption"
    INTERNAL = "internal"


class ExecutionTransitionError(ValueError):
    """Raised when a lifecycle transition is not legal."""


class CancellationRequested(RuntimeError):
    """Raised by a cooperative worker when cancellation was requested."""


class ScientificExecutionError(RuntimeError):
    """Raised when the caller explicitly identifies a scientific failure."""


_TRANSITIONS: dict[ExecutionState, frozenset[ExecutionState]] = {
    ExecutionState.QUEUED: frozenset({ExecutionState.RUNNING, ExecutionState.CANCELLING, ExecutionState.INTERRUPTED}),
    ExecutionState.RUNNING: frozenset({ExecutionState.SUCCEEDED, ExecutionState.FAILED, ExecutionState.CANCELLING, ExecutionState.INTERRUPTED}),
    ExecutionState.CANCELLING: frozenset({ExecutionState.CANCELLED, ExecutionState.FAILED, ExecutionState.INTERRUPTED}),
    ExecutionState.SUCCEEDED: frozenset(),
    ExecutionState.FAILED: frozenset(),
    ExecutionState.CANCELLED: frozenset(),
    ExecutionState.INTERRUPTED: frozenset(),
}


def transition(current: ExecutionState, target: ExecutionState) -> ExecutionState:
    """Validate and return a lifecycle transition; terminal states are immutable."""
    try:
        current = ExecutionState(current)
        target = ExecutionState(target)
    except (TypeError, ValueError) as exc:
        raise ExecutionTransitionError("unknown execution state") from exc
    if target not in _TRANSITIONS[current]:
        raise ExecutionTransitionError(f"illegal transition: {current.value} -> {target.value}")
    return target


@dataclass(frozen=True)
class ExecutionError:
    category: ErrorCategory
    code: str
    message: str
    retryable: bool = False
    details: Mapping[str, Any] | None = None

    _fields: ClassVar[frozenset[str]] = frozenset({"category", "code", "message", "retryable", "details"})

    def __post_init__(self) -> None:
        try:
            category = ErrorCategory(self.category)
        except (TypeError, ValueError) as exc:
            raise ValueError("error category is invalid") from exc
        if not isinstance(self.code, str) or not self.code.strip():
            raise ValueError("error code must be a non-empty string")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("error message must be a non-empty string")
        if type(self.retryable) is not bool:
            raise ValueError("retryable must be a bool")

        from .execution_contracts import _json_object

        details = _json_object({} if self.details is None else self.details, "details")
        object.__setattr__(self, "category", category)
        object.__setattr__(self, "details", details)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category.value,
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": dict(self.details or {}),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ExecutionError":
        from .execution_contracts import _reject_unknown, _required

        data = _reject_unknown(value, cls._fields, "error")
        return cls(
            category=_required(data, "category", "error"),
            code=_required(data, "code", "error"),
            message=_required(data, "message", "error"),
            retryable=_required(data, "retryable", "error"),
            details=_required(data, "details", "error"),
        )


def _classify_os_error(exc: OSError) -> ErrorCategory:
    """Classify operating-system failures using stable error numbers only."""
    if getattr(exc, "errno", None) in {errno.ENOSPC, errno.ENOMEM}:
        return ErrorCategory.RESOURCES
    if getattr(exc, "winerror", None) in {39, 112}:
        return ErrorCategory.RESOURCES
    return ErrorCategory.ENVIRONMENT


def classify_exception(exc: BaseException) -> ErrorCategory:
    """Map explicit exception families without guessing from message text."""
    from .corpus import CorpusError
    from .r_executor import RExecutionError, RNotFoundError, RTimeoutError

    if isinstance(exc, (KeyboardInterrupt, SystemExit)):
        return ErrorCategory.INTERRUPTION
    if isinstance(exc, CancellationRequested):
        return ErrorCategory.CANCELLATION
    if isinstance(exc, (ScientificExecutionError, CorpusError)):
        return ErrorCategory.SCIENTIFIC
    if isinstance(exc, RNotFoundError):
        return ErrorCategory.ENVIRONMENT
    if isinstance(exc, RTimeoutError):
        return ErrorCategory.RESOURCES
    if isinstance(exc, RExecutionError):
        cause = exc.__cause__
        if isinstance(cause, RNotFoundError):
            return ErrorCategory.ENVIRONMENT
        if isinstance(cause, (RTimeoutError, TimeoutError, MemoryError)):
            return ErrorCategory.RESOURCES
        if isinstance(cause, OSError):
            return _classify_os_error(cause)
        return ErrorCategory.INTERNAL
    if isinstance(exc, (TimeoutError, MemoryError)):
        return ErrorCategory.RESOURCES
    if isinstance(exc, OSError):
        return _classify_os_error(exc)
    return ErrorCategory.INTERNAL


__all__ = [
    "ExecutionState",
    "ErrorCategory",
    "ExecutionTransitionError",
    "CancellationRequested",
    "ScientificExecutionError",
    "ExecutionError",
    "transition",
    "classify_exception",
]
