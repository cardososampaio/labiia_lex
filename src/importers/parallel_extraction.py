"""Bounded, deterministic helpers for collection extraction."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
import operator
from typing import Callable, List, TypeVar


T = TypeVar("T")
MAX_EXTRACTORS = 2


def validate_max_workers(value: int) -> int:
    """Validate the collection concurrency budget."""
    if isinstance(value, bool):
        raise TypeError("max_workers deve ser inteiro")
    try:
        workers = operator.index(value)
    except TypeError as exc:
        raise TypeError("max_workers deve ser inteiro") from exc
    if workers < 1 or workers > MAX_EXTRACTORS:
        raise ValueError(f"max_workers deve estar entre 1 e {MAX_EXTRACTORS}")
    return workers


def run_bounded(
    tasks: list[Callable[[], T]],
    *,
    max_workers: int = MAX_EXTRACTORS,
    on_complete: Callable[[int], None] | None = None,
) -> List[T]:
    """Run tasks with at most two active extractors and return input order.

    Futures are allowed to complete in any order, but the returned list is
    indexed by the original task order.  This keeps collection output stable
    while the active worker count remains bounded.
    """
    workers = validate_max_workers(max_workers)
    if not tasks:
        return []
    results: list[T | None] = [None] * len(tasks)
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="labiialex-extract") as executor:
        # Keep only ``workers`` futures submitted at once.  This limits both
        # active extraction and the executor queue for very large folders.
        pending: dict[Future[T], int] = {}
        next_index = 0

        def submit_next() -> None:
            nonlocal next_index
            if next_index >= len(tasks):
                return
            future = executor.submit(tasks[next_index])
            pending[future] = next_index
            next_index += 1

        for _ in range(min(workers, len(tasks))):
            submit_next()

        while pending:
            done, _ = wait(tuple(pending), return_when=FIRST_COMPLETED)
            for future in done:
                index = pending.pop(future)
                results[index] = future.result()
                if on_complete is not None:
                    try:
                        on_complete(index)
                    except Exception:
                        # Progress/UI observers never change extraction outcome.
                        pass
                submit_next()
    return [result for result in results]  # type: ignore[list-item]


__all__ = ["MAX_EXTRACTORS", "run_bounded", "validate_max_workers"]
