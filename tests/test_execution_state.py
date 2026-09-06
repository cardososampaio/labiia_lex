import errno

import pytest

from src.core.corpus import CorpusError
from src.core import execution_state
from src.core.execution_contracts import AnalysisEvent, AnalysisResult, MAX_ENVELOPE_BYTES
from src.core.execution_state import (
    CancellationRequested,
    ErrorCategory,
    ExecutionError,
    ExecutionState,
    ExecutionTransitionError,
    classify_exception,
    transition,
)
from src.core.r_executor import RExecutionError, RNotFoundError, RTimeoutError


def test_lifecycle_transition_matrix_preserves_terminals() -> None:
    expected = {
        ExecutionState.QUEUED: {
            ExecutionState.RUNNING,
            ExecutionState.CANCELLING,
            ExecutionState.INTERRUPTED,
        },
        ExecutionState.RUNNING: {
            ExecutionState.SUCCEEDED,
            ExecutionState.FAILED,
            ExecutionState.CANCELLING,
            ExecutionState.INTERRUPTED,
        },
        ExecutionState.CANCELLING: {
            ExecutionState.CANCELLED,
            ExecutionState.FAILED,
            ExecutionState.INTERRUPTED,
        },
        ExecutionState.SUCCEEDED: set(),
        ExecutionState.FAILED: set(),
        ExecutionState.CANCELLED: set(),
        ExecutionState.INTERRUPTED: set(),
    }

    for current in ExecutionState:
        for target in ExecutionState:
            if target in expected[current]:
                assert transition(current, target) is target
            else:
                with pytest.raises(ExecutionTransitionError):
                    transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (None, ExecutionState.RUNNING),
        (ExecutionState.QUEUED, None),
        ("unknown", ExecutionState.RUNNING),
        (ExecutionState.QUEUED, "unknown"),
        ([], ExecutionState.RUNNING),
        (ExecutionState.QUEUED, {}),
    ],
)
def test_invalid_transition_inputs_are_normalized(current, target) -> None:
    with pytest.raises(ExecutionTransitionError):
        transition(current, target)


def test_cancellation_path_is_explicit() -> None:
    assert transition(ExecutionState.RUNNING, ExecutionState.CANCELLING) is ExecutionState.CANCELLING
    assert transition(ExecutionState.CANCELLING, ExecutionState.CANCELLED) is ExecutionState.CANCELLED
    assert classify_exception(CancellationRequested()) is ErrorCategory.CANCELLATION


class _WindowsDiskFullError(OSError):
    pass


def _windows_disk_full_error(winerror: int) -> OSError:
    error = _WindowsDiskFullError(5, "disk full")
    error.winerror = winerror
    return error


@pytest.mark.parametrize(
    ("exc", "category"),
    [
        (CorpusError("invalid corpus", "fixture", "inspect corpus"), ErrorCategory.SCIENTIFIC),
        (RNotFoundError("Rscript missing"), ErrorCategory.ENVIRONMENT),
        (RTimeoutError("limit"), ErrorCategory.RESOURCES),
        (TimeoutError("limit"), ErrorCategory.RESOURCES),
        (MemoryError("allocation failed"), ErrorCategory.RESOURCES),
        (OSError(errno.ENOSPC, "no space left"), ErrorCategory.RESOURCES),
        (OSError(errno.ENOMEM, "not enough memory"), ErrorCategory.RESOURCES),
        (_windows_disk_full_error(39), ErrorCategory.RESOURCES),
        (_windows_disk_full_error(112), ErrorCategory.RESOURCES),
        (OSError(errno.ENOTEMPTY, "directory not empty"), ErrorCategory.ENVIRONMENT),
        (OSError(errno.EACCES, "permission denied"), ErrorCategory.ENVIRONMENT),
        (RExecutionError("R process failed"), ErrorCategory.INTERNAL),
        (CancellationRequested(), ErrorCategory.CANCELLATION),
        (KeyboardInterrupt(), ErrorCategory.INTERRUPTION),
        (SystemExit(), ErrorCategory.INTERRUPTION),
        (ValueError("unexpected"), ErrorCategory.INTERNAL),
    ],
)
def test_exception_categories_are_typed(exc: BaseException, category: ErrorCategory) -> None:
    assert classify_exception(exc) is category


def test_explicit_scientific_exception_is_scientific() -> None:
    scientific_error = getattr(execution_state, "ScientificExecutionError", None)
    assert scientific_error is not None
    assert classify_exception(scientific_error("invalid model input")) is ErrorCategory.SCIENTIFIC


@pytest.mark.parametrize(
    ("cause", "category"),
    [
        (OSError(errno.ENOSPC, "no space left"), ErrorCategory.RESOURCES),
        (OSError(errno.EACCES, "permission denied"), ErrorCategory.ENVIRONMENT),
    ],
)
def test_r_execution_error_uses_only_known_cause_categories(cause: OSError, category: ErrorCategory) -> None:
    try:
        raise RExecutionError("R process failed") from cause
    except RExecutionError as wrapped:
        assert classify_exception(wrapped) is category


def test_execution_error_round_trip_is_strict() -> None:
    error = ExecutionError(
        ErrorCategory.RESOURCES,
        "DISK_FULL",
        "workspace disk is full",
        retryable=True,
        details={"path": "workspace", "free_bytes": 0},
    )

    restored = ExecutionError.from_dict(error.to_dict())

    assert restored == error
    assert restored.to_dict() == error.to_dict()
    assert restored.to_dict()["category"] == "resources"

    with pytest.raises(ValueError):
        ExecutionError.from_dict({**error.to_dict(), "future": True})

    missing = error.to_dict()
    missing.pop("code")
    with pytest.raises(ValueError):
        ExecutionError.from_dict(missing)


@pytest.mark.parametrize(
    "factory",
    [
        lambda: ExecutionError("unknown", "CODE", "message"),
        lambda: ExecutionError(ErrorCategory.INTERNAL, 1, "message"),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "", "message"),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", 1),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", ""),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", "message", retryable=1),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", "message", details=[]),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", "message", details={1: "bad key"}),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", "message", details={"bad": object()}),
        lambda: ExecutionError(ErrorCategory.INTERNAL, "CODE", "message", details={"bad": float("nan")}),
    ],
)
def test_execution_error_rejects_invalid_fields(factory) -> None:
    with pytest.raises(ValueError):
        factory()


def test_execution_error_default_details_are_json_object() -> None:
    error = ExecutionError(ErrorCategory.INTERNAL, "INTERNAL", "unexpected failure")

    assert error.details == {}
    assert ExecutionError.from_dict(error.to_dict()) == error


def test_errors_round_trip_through_e009_envelopes_for_all_categories_within_limit() -> None:
    for category in ErrorCategory:
        error = ExecutionError(
            category,
            f"{category.name}_ERROR",
            f"failure in {category.value}",
            retryable=category is ErrorCategory.RESOURCES,
            details={"category": category.value},
        )
        event = AnalysisEvent("req-1", "failed", {"error": error.to_dict()}, event_id=f"evt-{category.value}")
        result = AnalysisResult("req-1", "failed", metrics={"error": error.to_dict()}, result_id=f"res-{category.value}")

        event_wire = event.to_json()
        result_wire = result.to_json()
        assert len(event_wire.encode("utf-8")) <= MAX_ENVELOPE_BYTES
        assert len(result_wire.encode("utf-8")) <= MAX_ENVELOPE_BYTES

        event_error = ExecutionError.from_dict(AnalysisEvent.from_json(event_wire).payload["error"])
        result_error = ExecutionError.from_dict(AnalysisResult.from_json(result_wire).metrics["error"])
        assert event_error == error
        assert result_error == error


def test_error_envelope_retains_e009_64_kibibyte_limit() -> None:
    error = ExecutionError(
        ErrorCategory.ENVIRONMENT,
        "ENVIRONMENT",
        "environment failure",
        details={"blob": "x" * 60_000},
    )
    event = AnalysisEvent("req-1", "failed", {"error": error.to_dict()}, event_id="evt-large")
    wire = event.to_json()

    assert len(wire.encode("utf-8")) < MAX_ENVELOPE_BYTES
    restored = AnalysisEvent.from_json(wire)
    assert ExecutionError.from_dict(restored.payload["error"]) == error


def test_error_envelopes_reject_payloads_over_e009_64_kibibytes() -> None:
    error = ExecutionError(
        ErrorCategory.ENVIRONMENT,
        "ENVIRONMENT",
        "environment failure",
        details={"blob": "é" * 33_000},
    )
    event = AnalysisEvent("req-1", "failed", {"error": error.to_dict()}, event_id="evt-too-large")
    result = AnalysisResult("req-1", "failed", metrics={"error": error.to_dict()}, result_id="res-too-large")

    with pytest.raises(ValueError):
        event.to_json()
    with pytest.raises(ValueError):
        result.to_json()
