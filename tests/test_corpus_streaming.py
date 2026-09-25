"""E026 tests for paged corpus access without loading occurrence maps."""

from __future__ import annotations

import pytest

from src.core.corpus import Corpus


def _make_persisted_corpus(path):
    corpus = Corpus()
    corpus.connect(path)
    corpus.add_uci("**** *document_a")
    for index in range(5):
        corpus.add_uce(0, index, f"segmento {index}")
    alpha = corpus.add_word("alpha", uce_id=0)
    corpus.add_word("alpha", uce_id=0)
    corpus.add_word("alpha", uce_id=1)
    beta = corpus.add_word("beta", uce_id=2)
    corpus.save_corpus(batch_size=2)
    return corpus, alpha.ident, beta.ident


def test_load_corpus_can_keep_occurrences_on_disk(tmp_path) -> None:
    path = tmp_path / "streaming.db"
    source, alpha_id, beta_id = _make_persisted_corpus(path)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        assert corpus.occurrence_index_loaded is False
        assert corpus.idformesuces == {}
        assert list(corpus.iter_occurrences(page_size=2)) == [
            (0, alpha_id, 2),
            (1, alpha_id, 1),
            (2, beta_id, 1),
        ]
        assert corpus.get_uce_form_counts(0) == {alpha_id: 2}
        assert corpus.get_form_uce_counts(alpha_id) == {0: 2, 1: 1}
    finally:
        corpus.close()


def test_paged_uce_and_filtered_occurrence_access_preserve_order(tmp_path) -> None:
    path = tmp_path / "pages.db"
    source, alpha_id, _beta_id = _make_persisted_corpus(path)
    source.close()

    corpus = Corpus()
    corpus.load_corpus(path, load_occurrence_index=False)
    try:
        assert list(corpus.iter_uces(page_size=2)) == [
            (index, f"segmento {index}") for index in range(5)
        ]
        assert list(corpus.iter_occurrences(uce_id=0, forme_id=alpha_id, page_size=1)) == [
            (0, alpha_id, 2)
        ]
        assert list(corpus.iter_occurrences(forme_id=alpha_id, page_size=1)) == [
            (0, alpha_id, 2),
            (1, alpha_id, 1),
        ]
    finally:
        corpus.close()


@pytest.mark.parametrize("page_size", [0, -1, True, 1.5])
def test_streaming_access_rejects_invalid_page_size(tmp_path, page_size) -> None:
    corpus = Corpus()
    corpus.connect(tmp_path / "invalid.db")
    try:
        with pytest.raises(ValueError, match="page_size"):
            list(corpus.iter_uces(page_size=page_size))
        with pytest.raises(ValueError, match="page_size"):
            list(corpus.iter_occurrences(page_size=page_size))
    finally:
        corpus.close()
