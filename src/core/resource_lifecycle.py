"""Small lifecycle helpers for figures, workers and optional resources."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator


def close_quietly(resource: Any) -> None:
    """Close an optional resource without masking the analysis result."""

    close = getattr(resource, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            return


@contextmanager
def managed_resource(resource: Any) -> Iterator[Any]:
    """Yield a resource and always invoke its close method on exit."""

    try:
        yield resource
    finally:
        close_quietly(resource)


def close_matplotlib_figure(figure: Any) -> None:
    """Release a Matplotlib figure when plotting is optional."""

    if figure is None:
        return
    try:
        import matplotlib.pyplot as plt

        plt.close(figure)
    except Exception:
        return


__all__ = ["close_matplotlib_figure", "close_quietly", "managed_resource"]
