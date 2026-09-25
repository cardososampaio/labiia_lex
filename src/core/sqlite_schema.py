"""Versioned, non-destructive SQLite schema for persisted corpora."""

from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from typing import Mapping


SCHEMA_VERSION = 2
APPLICATION_ID = 0x4C414249  # ASCII ``LABI``


class SchemaCompatibilityError(RuntimeError):
    """Raised when a database cannot be opened safely by this version."""


_REQUIRED_COLUMNS: Mapping[str, frozenset[str]] = {
    "uces": frozenset({"id", "content"}),
    "formes": frozenset({"id", "forme", "lem", "gram", "freq", "act"}),
    "corpus_meta": frozenset({"key", "value"}),
    "uce_formes": frozenset({"uce_id", "forme_id", "count"}),
    "schema_meta": frozenset({"key", "value"}),
    "ucis": frozenset({"id", "metadata_json", "paras_json", "ordinal"}),
}

def ensure_schema(connection: sqlite3.Connection) -> None:
    """Create or migrate the current corpus schema without deleting data."""

    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if version > SCHEMA_VERSION:
        raise SchemaCompatibilityError(
            f"versão do banco {version} é mais nova que a suportada {SCHEMA_VERSION}"
        )
    application_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
    if application_id not in {0, APPLICATION_ID}:
        raise SchemaCompatibilityError(
            f"identificador de aplicação incompatível: {application_id}"
        )

    existing_tables = _table_names(connection)
    if "schema_meta" in existing_tables:
        metadata = dict(connection.execute("SELECT key, value FROM schema_meta"))
        stored_version = _metadata_int(metadata, "schema_version")
        if stored_version is not None and stored_version > SCHEMA_VERSION:
            raise SchemaCompatibilityError(
                f"versão registrada {stored_version} é mais nova que a suportada {SCHEMA_VERSION}"
            )
        stored_application = _metadata_int(metadata, "application_id")
        if stored_application is not None and stored_application not in {0, APPLICATION_ID}:
            raise SchemaCompatibilityError(
                f"identificador registrado incompatível: {stored_application}"
            )
    for table, required_columns in _REQUIRED_COLUMNS.items():
        if table in existing_tables:
            columns = _table_columns(connection, table)
            missing = sorted(required_columns - columns)
            if missing:
                raise SchemaCompatibilityError(
                    f"tabela {table} incompatível; faltam colunas: {', '.join(missing)}"
                )

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS uces (
            id INTEGER PRIMARY KEY,
            content TEXT NOT NULL,
            uci_id INTEGER,
            para_id INTEGER,
            ordinal INTEGER
        );

        CREATE TABLE IF NOT EXISTS ucis (
            id INTEGER PRIMARY KEY,
            metadata_json TEXT NOT NULL,
            paras_json TEXT NOT NULL,
            ordinal INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS formes (
            id INTEGER PRIMARY KEY,
            forme TEXT NOT NULL,
            lem TEXT,
            gram TEXT,
            freq INTEGER DEFAULT 1,
            act INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS corpus_meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS uce_formes (
            uce_id INTEGER NOT NULL,
            forme_id INTEGER NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (uce_id, forme_id)
        );

        CREATE TABLE IF NOT EXISTS schema_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_formes_forme ON formes(forme);
        CREATE INDEX IF NOT EXISTS idx_formes_lem ON formes(lem);
        CREATE INDEX IF NOT EXISTS idx_uce_formes_uce_id ON uce_formes(uce_id);
        CREATE INDEX IF NOT EXISTS idx_uce_formes_forme_id ON uce_formes(forme_id);
        """
    )
    # ALTER TABLE is additive and therefore preserves every legacy segment.
    existing_uce_columns = _table_columns(connection, "uces")
    for column, declaration in (
        ("uci_id", "INTEGER"),
        ("para_id", "INTEGER"),
        ("ordinal", "INTEGER"),
    ):
        if column not in existing_uce_columns:
            connection.execute(f"ALTER TABLE uces ADD COLUMN {column} {declaration}")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_uces_uci_ordinal ON uces(uci_id, ordinal, id)"
    )
    if application_id == 0:
        connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")

    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    connection.execute(
        "INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('created_at', ?)",
        (now,),
    )
    connection.execute(
        """
        INSERT INTO schema_meta(key, value) VALUES ('schema_version', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (str(SCHEMA_VERSION),),
    )
    connection.execute(
        """
        INSERT INTO schema_meta(key, value) VALUES ('application_id', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (str(APPLICATION_ID),),
    )
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    connection.commit()


def _table_names(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    )
    return {str(row[0]).lower() for row in rows}


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    # Table names come exclusively from the fixed internal mapping above.
    rows = connection.execute(f'PRAGMA table_info("{table}")')
    return {str(row[1]).lower() for row in rows}


def _metadata_int(metadata: Mapping[object, object], key: str) -> int | None:
    value = metadata.get(key)
    if value is None:
        return None
    try:
        parsed = int(str(value))
    except (TypeError, ValueError) as exc:
        raise SchemaCompatibilityError(f"metadado {key} não é numérico") from exc
    if parsed < 0:
        raise SchemaCompatibilityError(f"metadado {key} não pode ser negativo")
    return parsed


__all__ = ["APPLICATION_ID", "SCHEMA_VERSION", "SchemaCompatibilityError", "ensure_schema"]
