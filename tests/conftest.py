"""Shared fixtures and deadlines for the LabiiaLex test suite.

The suite synchronizes several process-level features (cancellation,
supervisors, Windows Job objects). Their small sleeps are legitimate
synchronization, not padding, so no sleep is replaced blindly. Instead this
module provides a ``deadline`` helper: tests can wait for a condition with a
bounded, generous timeout instead of stacking fixed sleeps.
"""

from __future__ import annotations

import time
from typing import Callable, Optional, TypeVar

import pytest

T = TypeVar("T")


def wait_for(
    predicate: Callable[[], T],
    *,
    timeout: float = 5.0,
    interval: float = 0.01,
    description: str = "condicao",
) -> T:
    """Poll ``predicate`` until it is truthy or the deadline expires."""
    deadline = time.monotonic() + max(0.0, float(timeout))
    last_exc: Optional[BaseException] = None
    while True:
        try:
            value = predicate()
            if value:
                return value
        except BaseException as exc:  # noqa: BLE001 - re-raised after deadline
            last_exc = exc
        if time.monotonic() >= deadline:
            if last_exc is not None:
                raise AssertionError(
                    f"timeout aguardando {description} ({timeout}s): {last_exc}"
                ) from last_exc
            raise AssertionError(f"timeout aguardando {description} ({timeout}s)")
        time.sleep(interval)


@pytest.fixture
def deadline():
    """Return the bounded-wait helper for use inside tests."""
    return wait_for
