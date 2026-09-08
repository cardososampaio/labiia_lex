"""E027 tests for building a sparse DTM from persisted occurrences."""

from __future__ import annotations

import numpy as np

from src.core.corpus import Corpus
from src.core.text_processor import TextProcessor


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
