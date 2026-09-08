"""E023 indexed count queries."""

from __future__ import annotations

from src.core.corpus import Corpus


def test_count_queries_are_exact_after_reopen_without_memory_map(tmp_path) -> None:
    path = tmp_path / "counts.db"
    corpus = Corpus()
    corpus.connect(path)
    corpus.add_uci("**** *doc_a")
    corpus.add_uce(0, 0, "alpha alpha beta")
    corpus.add_uce(0, 1, "alpha gamma")
    alpha = corpus.add_word("alpha", gram="noun", uce_id=0)
    corpus.add_word("alpha", gram="noun", uce_id=0)
    corpus.add_word("alpha", gram="noun", uce_id=1)
    beta = corpus.add_word("beta", gram="noun", uce_id=0)
    corpus.save_corpus()
    corpus.close()

    reopened = Corpus()
    reopened.load_corpus(path)
    try:
        # Force the SQL path to be the source of truth for this assertion.
        reopened.idformesuces = {}
        assert reopened.get_uce_form_counts(0) == {alpha.ident: 2, beta.ident: 1}
        assert reopened.get_uce_form_counts(1) == {alpha.ident: 1}
        assert reopened.get_form_uce_counts(alpha.ident) == {0: 2, 1: 1}
        assert reopened.get_form_uce_counts(beta.ident) == {0: 1}
    finally:
        reopened.close()


def test_count_queries_fallback_to_in_memory_corpus(tmp_path) -> None:
    corpus = Corpus()
    corpus.add_uci("**** *doc")
    corpus.add_uce(0, 0, "texto")
    word = corpus.add_word("texto", uce_id=0)
    assert corpus.get_uce_form_counts(0) == {word.ident: 1}
    assert corpus.get_form_uce_counts(word.ident) == {0: 1}


def test_count_indexes_exist(tmp_path) -> None:
    corpus = Corpus()
    path = tmp_path / "indexes.db"
    corpus.connect(path)
    try:
        names = {
            row[1]
            for row in corpus._conn.execute("PRAGMA index_list('uce_formes')")
        }
        assert "idx_uce_formes_uce_id" in names
        assert "idx_uce_formes_forme_id" in names
    finally:
        corpus.close()
