"""Dense and sparse correspondence analysis helpers for Reinert CHD."""

from __future__ import annotations

from typing import Tuple

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import LinearOperator, svds


def correspondence_analysis(
    table: sparse.spmatrix | np.ndarray,
    n_components: int = 2,
    *,
    method: str = "auto",
    max_dense_cells: int = 250_000,
    random_state: int = 0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute CA coordinates without densifying large sparse tables."""
    method = str(method or "auto").strip().lower()
    if method not in {"auto", "dense", "sparse"}:
        raise ValueError("CA method must be 'auto', 'dense' or 'sparse'")
    if sparse.issparse(table):
        shape = tuple(int(value) for value in table.shape)
        dense_allowed = method == "dense" or (
            method == "auto" and shape[0] * shape[1] <= max(1, int(max_dense_cells))
        )
        if dense_allowed:
            return _dense_ca(np.asarray(table.toarray(), dtype=float), n_components)
        return _sparse_ca(table, n_components, random_state=random_state, max_dense_cells=max_dense_cells)
    return _dense_ca(np.asarray(table, dtype=float), n_components)


def _dense_ca(dense: np.ndarray, n_components: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    if dense.ndim != 2 or dense.size == 0:
        return _empty_result(dense.shape if dense.ndim == 2 else (0, 0))
    total = float(dense.sum())
    if total <= 0:
        return _empty_result(dense.shape)

    probability = dense / total
    row_mass = probability.sum(axis=1)
    col_mass = probability.sum(axis=0)
    valid_rows = row_mass > 0
    valid_cols = col_mass > 0
    if valid_rows.sum() == 0 or valid_cols.sum() == 0:
        return _empty_result(dense.shape)

    reduced = probability[np.ix_(valid_rows, valid_cols)]
    reduced_row_mass = row_mass[valid_rows]
    reduced_col_mass = col_mass[valid_cols]
    expected = np.outer(reduced_row_mass, reduced_col_mass)
    standardized = (reduced - expected) / np.sqrt(expected)
    u, singular_values, vt = np.linalg.svd(standardized, full_matrices=False)
    keep = _keep_components(n_components, reduced.shape, singular_values.shape[0])
    if keep == 0:
        return _empty_result(dense.shape)
    singular_values = singular_values[:keep]
    u = u[:, :keep]
    vt = vt[:keep, :]
    row_coords_reduced = (u * singular_values) / np.sqrt(reduced_row_mass[:, None])
    col_coords_reduced = (vt.T * singular_values) / np.sqrt(reduced_col_mass[:, None])
    row_coords = np.zeros((dense.shape[0], keep), dtype=float)
    col_coords = np.zeros((dense.shape[1], keep), dtype=float)
    row_coords[valid_rows, :] = row_coords_reduced
    col_coords[valid_cols, :] = col_coords_reduced
    return row_coords, col_coords, singular_values


def _sparse_ca(
    table: sparse.spmatrix,
    n_components: int,
    *,
    random_state: int,
    max_dense_cells: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    matrix = sparse.csr_matrix(table, dtype=float)
    original_shape = matrix.shape
    if matrix.nnz == 0:
        return _empty_result(original_shape)
    total = float(matrix.sum())
    if total <= 0:
        return _empty_result(original_shape)

    row_mass = np.asarray(matrix.sum(axis=1)).ravel() / total
    col_mass = np.asarray(matrix.sum(axis=0)).ravel() / total
    valid_rows = row_mass > 0
    valid_cols = col_mass > 0
    reduced = matrix[valid_rows][:, valid_cols].tocsr()
    reduced_row_mass = row_mass[valid_rows]
    reduced_col_mass = col_mass[valid_cols]
    keep = _keep_components(n_components, reduced.shape, min(reduced.shape))
    if keep == 0:
        return _empty_result(original_shape)

    probability = reduced / total
    row_scale = 1.0 / np.sqrt(reduced_row_mass)
    col_scale = 1.0 / np.sqrt(reduced_col_mass)
    sqrt_rows = np.sqrt(reduced_row_mass)
    sqrt_cols = np.sqrt(reduced_col_mass)

    def matvec(vector: np.ndarray) -> np.ndarray:
        # ``LinearOperator`` (and ``svds`` via ``_matmat``) may call us with a
        # 1-D vector or with 2-D column vectors. Flatten for the algebra and
        # restore the original trailing dimension on return.
        original = np.asarray(vector, dtype=float)
        flat = original.ravel()
        result = row_scale * np.asarray(probability.dot(col_scale * flat)).ravel() - sqrt_rows * float(sqrt_cols.dot(flat))
        return result.reshape(-1, 1) if original.ndim == 2 else result

    def rmatvec(vector: np.ndarray) -> np.ndarray:
        original = np.asarray(vector, dtype=float)
        flat = original.ravel()
        result = col_scale * np.asarray(probability.T.dot(row_scale * flat)).ravel() - sqrt_cols * float(sqrt_rows.dot(flat))
        return result.reshape(-1, 1) if original.ndim == 2 else result

    operator = LinearOperator(reduced.shape, matvec=matvec, rmatvec=rmatvec, dtype=float)
    # ``svds`` is deterministic when given a deterministic starting vector.
    # SciPy exige ``v0`` com tamanho min(M, N); usar sempre o numero de
    # colunas quebrava toda matriz com menos linhas que colunas.
    initial = np.linspace(1.0, 2.0, min(reduced.shape), dtype=float)
    initial /= np.linalg.norm(initial)
    try:
        u, singular_values, vt = svds(
            operator,
            k=keep,
            which="LM",
            v0=initial,
            return_singular_vectors=True,
            maxiter=max(1000, 20 * max(reduced.shape)),
        )
    except Exception as exc:
        if int(reduced.shape[0]) * int(reduced.shape[1]) <= max(1, int(max_dense_cells)):
            dense = np.zeros(original_shape, dtype=float)
            dense[np.ix_(valid_rows, valid_cols)] = np.asarray(reduced.toarray(), dtype=float)
            return _dense_ca(dense, n_components)
        raise RuntimeError("AFC esparsa não convergiu sem materializar a matriz") from exc

    order = np.argsort(singular_values)[::-1]
    singular_values = np.asarray(singular_values)[order]
    u = np.asarray(u)[:, order]
    vt = np.asarray(vt)[order, :]
    row_coords_reduced = (u * singular_values) / np.sqrt(reduced_row_mass[:, None])
    col_coords_reduced = (vt.T * singular_values) / np.sqrt(reduced_col_mass[:, None])
    _canonicalize_signs(row_coords_reduced, col_coords_reduced)
    row_coords = np.zeros((original_shape[0], keep), dtype=float)
    col_coords = np.zeros((original_shape[1], keep), dtype=float)
    row_coords[np.flatnonzero(valid_rows), :] = row_coords_reduced
    col_coords[np.flatnonzero(valid_cols), :] = col_coords_reduced
    return row_coords, col_coords, singular_values


def _keep_components(requested: int, shape: tuple[int, int], available: int) -> int:
    return min(
        max(1, int(requested)),
        int(available),
        max(0, int(shape[0]) - 1),
        max(0, int(shape[1]) - 1),
    )


def _empty_result(shape: tuple[int, int]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.zeros((int(shape[0]), 0), dtype=float),
        np.zeros((int(shape[1]), 0), dtype=float),
        np.zeros((0,), dtype=float),
    )


def _canonicalize_signs(row_coords: np.ndarray, col_coords: np.ndarray) -> None:
    for index in range(row_coords.shape[1]):
        values = np.concatenate((row_coords[:, index], col_coords[:, index]))
        pivot = int(np.argmax(np.abs(values))) if values.size else 0
        if values.size and values[pivot] < 0:
            row_coords[:, index] *= -1
            col_coords[:, index] *= -1


__all__ = ["correspondence_analysis"]
