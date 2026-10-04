from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import LinearOperator

from src.analysis.reinert.correspondence import correspondence_analysis
from src.analysis.reinert.engine import ReinertEngine
from src.analysis.reinert.models import ReinertRunConfig


def _build_operator(matrix: sparse.csr_matrix):
    """Recreate the matvec/rmatvec closures exactly as ``_sparse_ca`` builds them."""
    from src.analysis.reinert.correspondence import _sparse_ca

    captured = {}
    original = LinearOperator

    def capture(shape, matvec=None, rmatvec=None, dtype=None):
        captured["matvec"] = matvec
        captured["rmatvec"] = rmatvec
        return LinearOperator(shape, matvec=matvec, rmatvec=rmatvec, dtype=dtype)

    import src.analysis.reinert.correspondence as correspondence_module

    correspondence_module.LinearOperator = capture
    try:
        try:
            _sparse_ca(matrix, 2, random_state=0, max_dense_cells=1)
        except Exception:
            pass
    finally:
        correspondence_module.LinearOperator = original
    return captured


def test_sparse_ca_operator_accepts_2d_vectors():
    """The LinearOperator contract sends 2-D column vectors through matmat."""
    rows = np.arange(600)
    cols = rows % 180
    matrix = sparse.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(600, 180))
    operator_input = np.linspace(1.0, 2.0, 180, dtype=float).reshape(-1, 1)

    closures = _build_operator(matrix)
    assert "matvec" in closures and "rmatvec" in closures

    matvec_result = closures["matvec"](operator_input)
    rmatvec_input = np.linspace(1.0, 2.0, 600, dtype=float).reshape(-1, 1)
    rmatvec_result = closures["rmatvec"](rmatvec_input)

    assert np.asarray(matvec_result).shape == (600, 1)
    assert np.asarray(rmatvec_result).shape == (180, 1)
    assert np.isfinite(np.asarray(matvec_result)).all()
    assert np.isfinite(np.asarray(rmatvec_result)).all()


def test_sparse_ca_matches_dense_ca_numerically():
    rng = np.random.default_rng(7)
    dense = rng.integers(0, 5, size=(40, 25)).astype(float)
    dense[0, :] = 0.0
    dense[:, 0] = 0.0
    matrix = sparse.csr_matrix(dense)

    row_sparse, col_sparse, values_sparse = correspondence_analysis(
        matrix, n_components=2, method="sparse", max_dense_cells=1, random_state=0
    )
    row_dense, col_dense, values_dense = correspondence_analysis(
        matrix, n_components=2, method="dense"
    )

    assert values_sparse.shape == values_dense.shape
    np.testing.assert_allclose(values_sparse, values_dense, atol=1e-8)
    np.testing.assert_allclose(np.abs(row_sparse), np.abs(row_dense), atol=1e-6)
    np.testing.assert_allclose(np.abs(col_sparse), np.abs(col_dense), atol=1e-6)


def test_sparse_ca_handles_more_columns_than_rows():
    """Corpora reais tem menos UCEs que formas; v0 deve ter tamanho min(M, N)."""
    rng = np.random.default_rng(11)
    dense = rng.integers(0, 4, size=(30, 70)).astype(float)
    matrix = sparse.csr_matrix(dense)

    row_sparse, col_sparse, values_sparse = correspondence_analysis(
        matrix, n_components=2, method="sparse", max_dense_cells=1, random_state=0
    )
    row_dense, col_dense, values_dense = correspondence_analysis(
        matrix, n_components=2, method="dense"
    )

    assert row_sparse.shape == (30, 2) and col_sparse.shape == (70, 2)
    np.testing.assert_allclose(values_sparse, values_dense, atol=1e-8)
    np.testing.assert_allclose(np.abs(row_sparse), np.abs(row_dense), atol=1e-6)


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
