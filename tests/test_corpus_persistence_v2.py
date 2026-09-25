"""E022 document and segment persistence tests."""

from __future__ import annotations

import sqlite3

from src.core.corpus import Corpus
from src.core.sqlite_schema import SCHEMA_VERSION


def test_documents_and_segments_round_trip_in_order(tmp_path) -> None:
    path = tmp_path / "corpus.db"
    first = Corpus()
    first.connect(path)
    first.add_uci("**** *source_a *year_2024", "*theme_one")
    first.add_uce(0, 3, "Primeiro segmento")
    first.add_uce(0, 4, "Segundo segmento")
    first.add_uci("**** *source_b", "*theme_two *theme_three")
    first.add_uce(1, 1, "Terceiro segmento")
    first.save_corpus()
    first.close()

    second = Corpus()
    second.load_corpus(path)
    try:
        assert [uci.ident for uci in second.ucis] == [0, 1]
        assert [uci.etoiles for uci in second.ucis] == [
            ["****", "*source_a", "*year_2024"],
            ["****", "*source_b"],
        ]
        assert [uci.paras for uci in second.ucis] == [
            ["*theme_one"],
            ["*theme_two", "*theme_three"],
        ]
        assert [
            (uce.ident, uce.uci, uce.para)
            for uci in second.ucis
            for uce in uci.uces
        ] == [(0, 0, 3), (1, 0, 4), (2, 1, 1)]
        assert list(second.get_uces()) == [
            (0, "Primeiro segmento"),
            (1, "Segundo segmento"),
            (2, "Terceiro segmento"),
        ]
        assert second._next_uci_id == 2
        assert second._next_uce_id == 3
    finally:
        second.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT COUNT(*) FROM ucis").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM uces").fetchone()[0] == 3


def test_version_one_segments_are_kept_and_loaded_as_legacy_document(tmp_path) -> None:
    path = tmp_path / "legacy-v1.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            PRAGMA user_version = 1;
            CREATE TABLE uces (id INTEGER PRIMARY KEY, content TEXT NOT NULL);
            INSERT INTO uces(id, content) VALUES (9, 'segmento antigo');
            CREATE TABLE formes (
                id INTEGER PRIMARY KEY, forme TEXT NOT NULL, lem TEXT,
                gram TEXT, freq INTEGER DEFAULT 1, act INTEGER DEFAULT 1
            );
            CREATE TABLE corpus_meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE uce_formes (
                uce_id INTEGER NOT NULL, forme_id INTEGER NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (uce_id, forme_id)
            );
            """
        )

    corpus = Corpus()
    corpus.load_corpus(path)
    try:
        assert list(corpus.get_uces()) == [(9, "segmento antigo")]
        assert list(corpus.get_uces([0])) == [(9, "segmento antigo")]
        assert len(corpus.ucis) == 1
        assert corpus.ucis[0].uces[0].ident == 9
        assert corpus.ucis[0].uces[0].uci == 0
    finally:
        corpus.close()
