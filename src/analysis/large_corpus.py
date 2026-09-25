"""Small, dependency-light helpers for bounded large-corpus workflows.

The analysis engines still own their scientific algorithms.  This module only
provides mechanical building blocks that keep data movement bounded and make
intermediate artifacts recoverable.  It deliberately has no UI imports.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Iterable, Iterator, Sequence, TypeVar

from scipy import sparse


T = TypeVar("T")


def iter_batches(items: Iterable[T], batch_size: int = 512) -> Iterator[list[T]]:
    """Yield bounded lists from any iterable, without materialising its tail."""
    size = max(1, int(batch_size))
    batch: list[T] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def atomic_write_json(path: str | Path, payload: Any) -> Path:
    """Write JSON atomically so an interrupted run cannot publish half a file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    temporary = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def write_sparse_bundle(
    matrix: sparse.spmatrix,
    path: str | Path,
    *,
    row_labels: Sequence[str] | None = None,
    col_labels: Sequence[str] | None = None,
) -> dict[str, Path]:
    """Persist a sparse matrix and labels as a small atomic bundle.

    ``scipy.sparse.save_npz`` is used instead of a dense CSV.  Labels are kept
    separately so consumers can read rows in chunks without rebuilding the
    matrix or loading a square contingency table.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    matrix_path = target if target.suffix == ".npz" else target.with_suffix(".npz")
    sparse.save_npz(matrix_path, matrix.tocsr())
    labels_path = matrix_path.with_suffix(".labels.json")
    atomic_write_json(
        labels_path,
        {
            "shape": list(matrix.shape),
            "row_labels": [str(v) for v in (row_labels or [])],
            "col_labels": [str(v) for v in (col_labels or [])],
        },
    )
    return {"matrix": matrix_path, "labels": labels_path}


def read_sparse_bundle(path: str | Path) -> tuple[sparse.csr_matrix, dict[str, Any]]:
    """Read a sparse bundle and validate its optional label metadata."""
    matrix_path = Path(path)
    if matrix_path.suffix != ".npz":
        matrix_path = matrix_path.with_suffix(".npz")
    matrix = sparse.load_npz(matrix_path).tocsr()
    labels_path = matrix_path.with_suffix(".labels.json")
    metadata: dict[str, Any] = {}
    if labels_path.exists():
        raw = json.loads(labels_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            metadata = raw
    shape = metadata.get("shape")
    if shape is not None and list(shape) != list(matrix.shape):
        raise ValueError("Metadados do bundle esparso não correspondem à matriz.")
    return matrix, metadata


def iter_sparse_rows(matrix: sparse.spmatrix, batch_size: int = 512) -> Iterator[tuple[int, sparse.csr_matrix]]:
    """Yield ``(start_row, batch)`` views converted to CSR only per batch."""
    csr = matrix.tocsr()
    size = max(1, int(batch_size))
    for start in range(0, csr.shape[0], size):
        yield start, csr[start : start + size]


@dataclass(frozen=True, slots=True)
class ArtifactCheck:
    """Compact evidence record for recovery and benchmark reports."""

    path: str
    exists: bool
    size_bytes: int = 0
    sha256: str = ""


def inspect_artifact(path: str | Path, *, hash_file: bool = False) -> ArtifactCheck:
    target = Path(path)
    if not target.is_file():
        return ArtifactCheck(path=str(target), exists=False)
    digest = ""
    if hash_file:
        hasher = hashlib.sha256()
        with target.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                hasher.update(block)
        digest = hasher.hexdigest()
    return ArtifactCheck(path=str(target), exists=True, size_bytes=target.stat().st_size, sha256=digest)


__all__ = [
    "ArtifactCheck",
    "atomic_write_json",
    "inspect_artifact",
    "iter_batches",
    "iter_sparse_rows",
    "read_sparse_bundle",
    "write_sparse_bundle",
]
