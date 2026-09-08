"""E021 versioned SQLite schema tests."""

from __future__ import annotations

import sqlite3

import pytest

from src.core.corpus import Corpus, CorpusError
from src.core.sqlite_schema import APPLICATION_ID, SCHEMA_VERSION


def test_new_database_is_versioned_and_identified(tmp_path) -> None:
    path = tmp_path / "new.db"
    corpus = Corpus()
    try:
        corpus.connect(path)
    finally:
        corpus.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
        metadata = dict(connection.execute("SELECT key, value FROM schema_meta"))
    assert metadata["schema_version"] == str(SCHEMA_VERSION)
    assert metadata["application_id"] == str(APPLICATION_ID)


def test_legacy_database_is_migrated_without_deleting_rows(tmp_path) -> None:
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE uces (id INTEGER PRIMARY KEY, content TEXT NOT NULL);
            INSERT INTO uces(id, content) VALUES (7, 'texto legado');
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
    try:
        corpus.connect(path)
    finally:
        corpus.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT content FROM uces WHERE id = 7").fetchone()[0] == "texto legado"
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT value FROM schema_meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)


def test_future_database_is_rejected_without_overwrite(tmp_path) -> None:
    path = tmp_path / "future.db"
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version = 999")
        connection.execute("CREATE TABLE sentinel (value TEXT NOT NULL)")
        connection.execute("INSERT INTO sentinel(value) VALUES ('keep')")
        connection.commit()

    corpus = Corpus()
    with pytest.raises(CorpusError, match="versão do banco"):
        corpus.connect(path)
    assert corpus._conn is None

    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 999
        assert connection.execute("SELECT value FROM sentinel").fetchone()[0] == "keep"
