"""E027 tests for building a sparse DTM from persisted occurrences."""

from __future__ import annotations

import sqlite3

import numpy as np

from src.core.corpus import Corpus
from src.core.text_processor import TextProcessor


def test_iter_occurrences_rowvalue_pagination_matches_reference(tmp_path) -> None:
    """Row-value keyset must return exactly the legacy OR predicate rows.

    The legacy predicate is executed side by side against the same database,
    proving equal rows, equal order and equal counts (D4 adjudication).
    """
    path = tmp_path / "pagination.db"
    source = Corpus()
    source.connect(path)
    source.add_uci("**** *doc")
    for index in range(40):
        source.add_uce(0, index, f"texto {index}")
    for index in range(40):
        source.add_word("alpha" if index % 3 else "beta", gram="noun", uce_id=index)
        source.add_word("gamma" if index % 2 else "delta", gram="noun", uce_id=index)
    source.save_corpus(batch_size=7)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        legacy_sql = (
            "SELECT uce_id, forme_id, count FROM uce_formes "
            "WHERE (uce_id > ? OR (uce_id = ? AND forme_id > ?)) "
            "ORDER BY uce_id, forme_id LIMIT ?"
        )
        reference = []
        last_uce, last_forme = -1, -1
        while True:
            rows = list(
                corpus._conn.execute(legacy_sql, (last_uce, last_uce, last_forme, 5))
            )
            if not rows:
                break
            reference.extend((int(r[0]), int(r[1]), int(r[2])) for r in rows)
            last_uce, last_forme = int(rows[-1][0]), int(rows[-1][1])

        paginated = list(corpus.iter_occurrences(page_size=5))

        assert paginated == reference
        assert len(reference) > 40
        assert reference == sorted(reference, key=lambda row: (row[0], row[1]))
    finally:
        corpus.close()


def test_iter_occurrences_rowvalue_uses_index_search(tmp_path) -> None:
    """The persisted path must use the (uce_id, forme_id) index SEARCH plan."""
    path = tmp_path / "plan.db"
    source = Corpus()
    source.connect(path)
    source.add_uci("**** *doc")
    source.add_uce(0, 0, "texto")
    source.add_word("alpha", gram="noun", uce_id=0)
    source.save_corpus(batch_size=5)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        plan = list(
            corpus._conn.execute(
                "EXPLAIN QUERY PLAN SELECT uce_id, forme_id, count FROM uce_formes "
                "WHERE (uce_id, forme_id) > (?, ?) ORDER BY uce_id, forme_id LIMIT ?",
                (-1, -1, 5),
            )
        )
        details = " ".join(str(row[-1]) for row in plan).upper()
        assert "SEARCH" in details
        assert "SCAN" not in details
    finally:
        corpus.close()


def test_dtm_matches_full_scan_with_mixed_page_sizes(tmp_path) -> None:
    """DTM built through pagination must equal the single-query reference matrix."""
    path = tmp_path / "dtm_equality.db"
    source = Corpus()
    source.connect(path)
    source.add_uci("**** *document_a")
    source.add_uci("**** *document_b")
    for uce_id in range(12):
        source.add_uce(uce_id % 2, uce_id, f"texto bruto {uce_id}")
        for _ in range(uce_id % 3 + 1):
            source.add_word("alpha", gram="noun", uce_id=uce_id)
        if uce_id % 2 == 0:
            source.add_word("beta", gram="noun", uce_id=uce_id)
    source.save_corpus(batch_size=4)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        processor = TextProcessor(corpus)
        dtm = processor.build_dtm(min_freq=1, active_only=False, stopword_policy="legacy")

        vocabulary = list(processor.vocabulary)
        doc_ids = list(processor.doc_ids)
        reference = np.zeros((len(doc_ids), len(vocabulary)), dtype=float)
        vocabulary_index = {word: idx for idx, word in enumerate(vocabulary)}
        order = {doc_id: idx for idx, doc_id in enumerate(doc_ids)}
        for uce_id, forme_id, count in corpus._conn.execute(
            "SELECT uce_id, forme_id, count FROM uce_formes ORDER BY uce_id, forme_id"
        ):
            word = corpus.make_idformes().get(int(forme_id))
            if word is None:
                continue
            token = str(getattr(word, "forme", "") or "").strip().lower()
            if token in vocabulary_index and int(uce_id) in order:
                reference[order[int(uce_id)], vocabulary_index[token]] += int(count)

        assert vocabulary == sorted(vocabulary)
        np.testing.assert_array_equal(dtm.toarray(), reference)
    finally:
        corpus.close()


def test_dtm_uses_occurrences_without_scanning_all_text(tmp_path) -> None:
    path = tmp_path / "dtm.db"
    source = Corpus()
    source.connect(path)
    source.add_uci("**** *document_a")
    source.add_uce(0, 0, "texto bruto que não será lido")
    source.add_uce(0, 1, "outro texto bruto que não será lido")
    alpha = source.add_word("alpha", gram="noun", uce_id=0)
    source.add_word("alpha", gram="noun", uce_id=0)
    source.add_word("alpha", gram="noun", uce_id=1)
    beta = source.add_word("beta", gram="noun", uce_id=1)
    source.save_corpus(batch_size=2)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        def fail_if_text_is_requested(*_args, **_kwargs):
            raise AssertionError("DTM não deveria ler textos quando as ocorrências cobrem os UCEs")

        corpus.iter_uces = fail_if_text_is_requested
        processor = TextProcessor(corpus)
        dtm = processor.build_dtm(
            min_freq=1,
            active_only=False,
            stopword_policy="legacy",
        )

        assert processor.doc_ids == [0, 1]
        assert processor.vocabulary == ["alpha", "beta"]
        assert np.array_equal(dtm.toarray(), np.array([[2, 0], [1, 1]], dtype=float))
    finally:
        corpus.close()
