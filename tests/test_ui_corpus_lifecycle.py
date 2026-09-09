"""E030 tests for ownership of temporary and persisted corpus databases."""

from __future__ import annotations

from pathlib import Path

from src.ui.main_window import MainWindow


class _ClosedCorpus:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def _window_for_cleanup(corpus: _ClosedCorpus, db_path: Path, temporary: bool) -> MainWindow:
    window = object.__new__(MainWindow)
    window.corpus = corpus
    window._corpus_db_path = db_path
    window._corpus_db_temporary = temporary
    return window


def test_cleanup_removes_only_temporary_database(tmp_path: Path) -> None:
    temporary_path = tmp_path / "temporary.db"
    temporary_path.write_bytes(b"temporary")
    temporary_corpus = _ClosedCorpus()
    temporary_window = _window_for_cleanup(temporary_corpus, temporary_path, True)

    temporary_window._cleanup_corpus_storage()

    assert temporary_corpus.closed is True
    assert not temporary_path.exists()
    assert temporary_window._corpus_db_path is None
    assert temporary_window._corpus_db_temporary is False


def test_cleanup_closes_but_preserves_project_database(tmp_path: Path) -> None:
    project_path = tmp_path / "project" / "corpus.db"
    project_path.parent.mkdir()
    project_path.write_bytes(b"project database")
    project_corpus = _ClosedCorpus()
    project_window = _window_for_cleanup(project_corpus, project_path, False)

    project_window._cleanup_corpus_storage()

    assert project_corpus.closed is True
    assert project_path.read_bytes() == b"project database"
    assert project_window._corpus_db_path == project_path
    assert project_window._corpus_db_temporary is False
