"""E024 tests for bounded persistence and transactional rollback."""

from __future__ import annotations

import sqlite3

import pytest

from src.core.corpus import Corpus, Uce


def test_save_corpus_writes_batches_and_round_trips(tmp_path) -> None:
    path = tmp_path / "batched.db"
    corpus = Corpus()
    corpus.connect(path)
    try:
        corpus.add_uci("**** *document_a")
        for index in range(7):
            corpus.add_uce(0, index, f"segmento {index}")
        for _ in range(3):
            corpus.add_word("texto", uce_id=0)

        corpus.save_corpus(batch_size=2)
    finally:
        corpus.close()
    loaded = Corpus()
    loaded.load_corpus(path)
    try:
        assert list(loaded.get_uces()) == [
            (index, f"segmento {index}") for index in range(7)
        ]
        assert loaded.formes["texto"].freq == 3
        assert loaded.get_uce_form_counts(0) == {0: 3}
    finally:
        loaded.close()


@pytest.mark.parametrize("batch_size", [0, -1, True, 1.5])
def test_save_corpus_rejects_invalid_batch_size(tmp_path, batch_size) -> None:
    corpus = Corpus()
    corpus.connect(tmp_path / "invalid.db")
    try:
        with pytest.raises(ValueError, match="batch_size"):
            corpus.save_corpus(batch_size=batch_size)
    finally:
        corpus.close()


def test_save_corpus_rolls_back_every_table_after_batch_failure(tmp_path) -> None:
    path = tmp_path / "rollback.db"
    corpus = Corpus()
    corpus.connect(path)
    try:
        corpus.add_uci("**** *document_a")
        corpus.add_uce(0, 0, "estado consistente")
        corpus.add_word("texto", uce_id=0)
        corpus.save_corpus(batch_size=1)

        corpus._conn.execute(
            """
            CREATE TRIGGER reject_injected_uce
            BEFORE INSERT ON uces
            WHEN NEW.content = 'falha injetada'
            BEGIN
                SELECT RAISE(ABORT, 'falha de teste');
            END
            """
        )
        failed = Uce(ident=99, para=1, uci=0)
        corpus.ucis[0].uces.append(failed)
        corpus._uce_texts[failed.ident] = "falha injetada"

        with pytest.raises(sqlite3.IntegrityError, match="falha de teste"):
            corpus.save_corpus(batch_size=1)

        # The delete and the successful first batch were both inside the
        # savepoint, so the previously committed corpus is still readable.
        assert list(corpus.get_uces()) == [(0, "estado consistente")]
        assert corpus.get_uce_form_counts(0) == {0: 1}
        assert corpus.formes["texto"].freq == 1
        assert corpus._conn.execute("SELECT COUNT(*) FROM ucis").fetchone()[0] == 1
    finally:
        corpus.close()
