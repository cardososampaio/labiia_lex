from __future__ import annotations

import numpy as np
from scipy import sparse

from src.analysis.similitude.matrix import available_coefficients, iter_association_blocks


def test_all_active_coefficients_are_finite_and_zero_diagonal() -> None:
    matrix = sparse.csr_matrix(np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.int8))
    for coefficient in available_coefficients():
        rows = np.vstack([block for _sl, block in iter_association_blocks(matrix, coefficient=coefficient, block_size=1)])
        assert np.isfinite(rows).all(), coefficient
        assert np.allclose(np.diag(rows), 0.0), coefficient
