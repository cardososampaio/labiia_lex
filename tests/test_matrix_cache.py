"""E029 tests for persistent, revision-scoped sparse matrix caching."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

from src.core.matrix_cache import MatrixCache
from src.core.preparation_revision import PreparationRevision


def _revision(
    *, preparation: str = "prep", source: str = "source", analysis: str = "analysis"
) -> PreparationRevision:
    return PreparationRevision.from_inputs(
        source={"path": source},
        extraction={"encoding": "utf-8"},
        preparation={"options": preparation},
        analysis={"tokenizer": analysis},
    )


def test_roundtrip_uses_revision_and_parameter_scoped_key(tmp_path: Path) -> None:
    cache = MatrixCache(tmp_path)
    revision = _revision()
    params = {"min_freq": 2, "active_only": False}
    key = cache.build_key(revision, params=params)
    matrix = sparse.csr_matrix(np.array([[1, 0], [0, 3]], dtype=np.int32))

    entry = cache.put(
        key,
        matrix,
        revision=revision,
        row_ids=[10, 11],
        vocabulary=["alpha", "beta"],
        params=params,
        stage="matrix",
    )
    loaded = cache.get(key)

    assert entry.revision_id == revision.revision_id
    assert loaded is not None
    assert loaded.stage == "matrix"
    assert loaded.row_ids == (10, 11)
    assert loaded.vocabulary == ("alpha", "beta")
    assert loaded.params == params
    assert np.array_equal(loaded.matrix.toarray(), matrix.toarray())
    assert cache.build_key(revision, params=params) == key
    assert cache.build_key(_revision(analysis="changed"), params=params) == key
    assert cache.build_key(_revision(preparation="changed"), params=params) != key
    assert cache.build_key(_revision(source="changed"), params=params) != key
    assert cache.build_key(revision, params={"min_freq": 3}) != key


def test_get_rejects_incomplete_or_tampered_manifest(tmp_path: Path) -> None:
    cache = MatrixCache(tmp_path)
    revision = _revision()
    key = cache.build_key(revision)
    cache.put(
        key,
        sparse.csr_matrix([[1, 0]]),
        revision=revision,
        row_ids=[10],
        vocabulary=["alpha", "beta"],
    )

    manifest_path = tmp_path / f"{key}.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["shape"] = [99, 2]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert cache.get(key) is None

    manifest["shape"] = [1, 2]
    manifest["revision_id"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert cache.get(key) is None


def test_put_rolls_back_matrix_when_manifest_publication_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = MatrixCache(tmp_path)
    revision = _revision()
    key = cache.build_key(revision)

    def fail(_payload, _target):
        raise OSError("manifest unavailable")

    monkeypatch.setattr(MatrixCache, "_atomic_write_json", staticmethod(fail))
    with pytest.raises(OSError, match="manifest unavailable"):
        cache.put(
            key,
            sparse.csr_matrix([[1]]),
            revision=revision,
            row_ids=[10],
            vocabulary=["alpha"],
        )
    assert not (tmp_path / f"{key}.npz").exists()
    assert not (tmp_path / f"{key}.json").exists()
    assert list(tmp_path.iterdir()) == []


def test_invalid_key_and_dimension_are_rejected(tmp_path: Path) -> None:
    cache = MatrixCache(tmp_path)
    revision = _revision()
    with pytest.raises(ValueError):
        cache.get("invalid")
    with pytest.raises(ValueError):
        cache.put(
            "a" * 64,
            sparse.csr_matrix([[1]]),
            revision=revision,
            row_ids=[1, 2],
            vocabulary=["alpha"],
        )
