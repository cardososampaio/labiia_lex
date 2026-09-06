import pytest

from src.core.corpus import CorpusError
from src.core.execution_state import (
    CancellationRequested,
    ErrorCategory,
    ExecutionError,
    ExecutionState,
    ExecutionTransitionError,
    classify_exception,
    transition,
)
from src.core.r_executor import RExecutionError


def test_valid_lifecycle_and_terminal_state() -> None:
    state = transition(ExecutionState.QUEUED, ExecutionState.RUNNING)
    state = transition(state, ExecutionState.SUCCEEDED)
    assert state is ExecutionState.SUCCEEDED
    with pytest.raises(ExecutionTransitionError):
        transition(state, ExecutionState.RUNNING)


def test_cancellation_path_is_explicit() -> None:
    assert transition(ExecutionState.RUNNING, ExecutionState.CANCELLING) is ExecutionState.CANCELLING
    assert transition(ExecutionState.CANCELLING, ExecutionState.CANCELLED) is ExecutionState.CANCELLED
    assert classify_exception(CancellationRequested()) is ErrorCategory.CANCELLATION


@pytest.mark.parametrize(
    ("exc", "category"),
    [
        (CorpusError("invalid corpus", "fixture", "inspect corpus"), ErrorCategory.SCIENTIFIC),
        (RExecutionError("R failed"), ErrorCategory.SCIENTIFIC),
        (TimeoutError("limit"), ErrorCategory.RESOURCES),
        (OSError("missing executable"), ErrorCategory.ENVIRONMENT),
        (KeyboardInterrupt(), ErrorCategory.INTERRUPTION),
        (ValueError("unexpected"), ErrorCategory.INTERNAL),
    ],
)
def test_exception_categories_are_typed(exc: BaseException, category: ErrorCategory) -> None:
    assert classify_exception(exc) is category


def test_error_serialization_is_small_and_typed() -> None:
    error = ExecutionError(ErrorCategory.ENVIRONMENT, "R_NOT_FOUND", "Rscript não encontrado", details={"path": "Rscript"})
    assert error.to_dict()["category"] == "environment"
    assert error.to_dict()["details"]["path"] == "Rscript"
