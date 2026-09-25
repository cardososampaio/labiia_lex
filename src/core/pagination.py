"""Bounded, UI-independent pagination for large result collections."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Iterable, Iterator, Sequence, TypeVar


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    items: tuple[T, ...]
    offset: int
    total: int
    limit: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total


def page(iterable: Iterable[T], *, offset: int = 0, limit: int = 100) -> Page[T]:
    """Read only one bounded page while retaining a total count."""

    start = max(0, int(offset))
    size = max(1, int(limit))
    values: list[T] = []
    total = 0
    for value in iterable:
        if total >= start and len(values) < size:
            values.append(value)
        total += 1
    return Page(tuple(values), start, total, size)


def iter_pages(iterable: Iterable[T], *, page_size: int = 100) -> Iterator[Page[T]]:
    """Yield bounded pages from a one-pass iterable."""

    size = max(1, int(page_size))
    buffer: list[T] = []
    offset = 0
    for value in iterable:
        buffer.append(value)
        if len(buffer) == size:
            yield Page(tuple(buffer), offset, offset + len(buffer), size)
            offset += len(buffer)
            buffer = []
    if buffer:
        yield Page(tuple(buffer), offset, offset + len(buffer), size)


__all__ = ["Page", "iter_pages", "page"]
