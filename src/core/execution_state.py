"""Lifecycle and failure vocabulary shared by future workers and supervisors."""

from __future__ import annotations

from dataclasses import dataclass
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
    except ValueError as exc:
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
        if not self.code or not self.message:
            raise ValueError("error code and message are required")
        object.__setattr__(self, "category", ErrorCategory(self.category))

    def to_dict(self) -> dict[str, Any]:
        return {"category": self.category.value, "code": self.code, "message": self.message, "retryable": self.retryable, "details": dict(self.details or {})}


def classify_exception(exc: BaseException) -> ErrorCategory:
    """Map explicit exception families without guessing from message text."""
    from .corpus import CorpusError
    from .r_executor import RExecutionError

    if isinstance(exc, (KeyboardInterrupt, SystemExit)):
        return ErrorCategory.INTERRUPTION
    if isinstance(exc, (TimeoutError, MemoryError, OSError)):
        return ErrorCategory.RESOURCES if isinstance(exc, (TimeoutError, MemoryError)) else ErrorCategory.ENVIRONMENT
    if isinstance(exc, (CorpusError, RExecutionError)):
        return ErrorCategory.SCIENTIFIC
    if isinstance(exc, CancellationRequested):
        return ErrorCategory.CANCELLATION
    return ErrorCategory.INTERNAL


__all__ = ["ExecutionState", "ErrorCategory", "ExecutionTransitionError", "CancellationRequested", "ExecutionError", "transition", "classify_exception"]
