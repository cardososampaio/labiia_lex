"""E028 tests for sparse count/presence exports and identifier maps."""

from __future__ import annotations

import csv
import json

import numpy as np

from src.core.corpus import Corpus
from src.core.text_processor import TextProcessor


def _processor() -> TextProcessor:
    corpus = Corpus()
    corpus.add_uci("**** *doc_a")
    corpus.add_uce(0, 0, "alpha alpha beta")
    corpus.add_uce(0, 1, "beta gamma")
    corpus.add_word("alpha", gram="noun", uce_id=0)
    corpus.add_word("alpha", gram="noun", uce_id=0)
    corpus.add_word("beta", gram="noun", uce_id=0)
    corpus.add_word("beta", gram="noun", uce_id=1)
    corpus.add_word("gamma", gram="noun", uce_id=1)
    processor = TextProcessor(corpus)
    processor.build_dtm(min_freq=1, active_only=False, stopword_policy="legacy")
    return processor


def test_sparse_export_separates_counts_presence_and_maps(tmp_path) -> None:
    processor = _processor()
    files = processor.export_sparse_for_r(tmp_path)

    assert set(files) == {"counts", "presence", "rows", "columns", "manifest"}
    counts = files["counts"].read_text(encoding="utf-8").splitlines()
    presence = files["presence"].read_text(encoding="utf-8").splitlines()
    assert counts[:2] == [
        "%%MatrixMarket matrix coordinate integer general",
        "2 3 4",
    ]
    assert counts[2:] == ["1 1 2", "1 2 1", "2 2 1", "2 3 1"]
    assert presence[:2] == [
        "%%MatrixMarket matrix coordinate integer general",
        "2 3 4",
    ]
    assert all(line.rsplit(" ", 1)[-1] == "1" for line in presence[2:])

    with files["rows"].open(encoding="utf-8", newline="") as handle:
        assert list(csv.reader(handle, delimiter=";")) == [
            ["row", "uce_id"], ["1", "0"], ["2", "1"]
        ]
    with files["columns"].open(encoding="utf-8", newline="") as handle:
        assert list(csv.reader(handle, delimiter=";")) == [
            ["col", "term"], ["1", "alpha"], ["2", "beta"], ["3", "gamma"]
        ]

    manifest = json.loads(files["manifest"].read_text(encoding="utf-8"))
    assert manifest["shape"] == [2, 3]
    assert manifest["counts"]["nnz"] == 4
    assert manifest["presence"]["value_semantics"] == "binary presence"


def test_presence_matrix_is_binary_and_sparse(tmp_path) -> None:
    processor = _processor()
    presence = processor.presence_matrix()

    assert presence.getformat() == "csr"
    assert np.array_equal(presence.toarray(), np.array([[1, 1, 0], [0, 1, 1]]))


def test_sparse_export_does_not_call_toarray(tmp_path, monkeypatch) -> None:
    processor = _processor()

    def fail_toarray(*_args, **_kwargs):
        raise AssertionError("exportação esparsa não deveria densificar a DTM")

    monkeypatch.setattr(processor.dtm, "toarray", fail_toarray)
    processor.export_sparse_for_r(tmp_path)
    assert (tmp_path / "dtm_counts.mtx").exists()
