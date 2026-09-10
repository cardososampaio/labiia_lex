from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy import sparse

from src.analysis.large_corpus import iter_batches, read_sparse_bundle, write_sparse_bundle
from src.analysis.reinert.recovery import recover_presentation_artifacts
from src.analysis.similitude.matrix import (
    compute_association,
    compute_contingency,
    iter_association_blocks,
    iter_contingency_blocks,
)


def test_iter_batches_and_sparse_bundle_round_trip(tmp_path: Path) -> None:
    assert list(iter_batches(range(5), 2)) == [[0, 1], [2, 3], [4]]
    matrix = sparse.csr_matrix(np.array([[1, 0, 2], [0, 3, 0]], dtype=np.int8))
    bundle = write_sparse_bundle(matrix, tmp_path / "dtm", row_labels=["a", "b"], col_labels=["x", "y", "z"])
    restored, metadata = read_sparse_bundle(bundle["matrix"])
    assert np.array_equal(restored.toarray(), matrix.toarray())
    assert metadata["col_labels"] == ["x", "y", "z"]


def test_block_contingency_and_association_match_dense_reference() -> None:
    matrix = sparse.csr_matrix(np.array([[1, 1, 0], [1, 0, 1], [0, 1, 1]], dtype=np.int8))
    dense = compute_contingency(matrix)
    blocks = list(iter_contingency_blocks(matrix, block_size=2))
    assert np.array_equal(np.vstack([item[1] for item in blocks]), dense.a)
    values = np.vstack([item[1] for item in iter_association_blocks(matrix, coefficient="jaccard", block_size=2)])
    expected = compute_association(dense, "jaccard")
    assert np.allclose(values, expected)
    assert np.all(np.diag(values) == 0)


def test_presentation_recovery_runs_writer_only_for_missing_files(tmp_path: Path) -> None:
    (tmp_path / "dendrogram.png").write_bytes(b"ok")
    (tmp_path / "afc.png").write_bytes(b"ok")
    manifest = {
        "files": {
            "dendrogram": "dendrogram.png",
            "profile_afc": "afc.png",
            "afc_graph": "missing.png",
        }
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    calls = []

    def writer(root, missing):
        calls.append([p.name for p in missing])
        (root / "missing.png").write_bytes(b"recovered")
        return [root / "missing.png"]

    result = recover_presentation_artifacts(tmp_path, writer=writer)
    assert result.ok
    assert calls == [["missing.png"]]
    assert result.recovered == [tmp_path / "missing.png"]
