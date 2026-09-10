from __future__ import annotations

import numpy as np
from scipy import sparse

from src.analysis.reinert.correspondence import correspondence_analysis
from src.analysis.reinert.engine import ReinertEngine
from src.analysis.reinert.models import ReinertRunConfig


def test_large_sparse_ca_does_not_call_toarray(monkeypatch):
    rows = np.arange(600)
    cols = rows % 180
    matrix = sparse.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(600, 180))

    def fail_toarray(*args, **kwargs):
        raise AssertionError("large sparse CA must not densify")

    monkeypatch.setattr(sparse.csr_matrix, "toarray", fail_toarray)
    row_coords, col_coords, singular_values = correspondence_analysis(
        matrix,
        n_components=2,
        method="auto",
        max_dense_cells=1000,
        random_state=0,
    )
    assert row_coords.shape == (600, 2)
    assert col_coords.shape == (180, 2)
    assert singular_values.shape == (2,)


def test_sparse_ca_preserves_empty_rows_and_columns():
    matrix = sparse.csr_matrix(np.array([[1, 0, 0], [0, 0, 0], [0, 2, 0]], dtype=float))
    row_coords, col_coords, singular_values = correspondence_analysis(
        matrix, n_components=2, method="sparse", max_dense_cells=1
    )
    assert row_coords.shape[0] == 3 and np.all(row_coords[1] == 0)
    assert col_coords.shape[0] == 3 and np.all(col_coords[2, :] == 0)
    assert singular_values.size == 1


def test_engine_split_uses_sparse_ca_path():
    engine = ReinertEngine.__new__(ReinertEngine)
    engine.config = ReinertRunConfig(min_child_size=3, min_characteristic_terms=1, ca_max_dense_cells=10)
    engine._terms = ()
    matrix = sparse.csr_matrix(
        np.asarray([(i % 2, (i // 2) % 2, (i // 3) % 2, 1) for i in range(20)], dtype=np.int8)
    )
    result = engine._propose_split(matrix, list(range(matrix.shape[0])), ["a", "b", "c", "d"])
    assert result is not None
    assert len(result["left_rows"]) >= 3
    assert len(result["right_rows"]) >= 3
