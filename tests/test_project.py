"""Tests for project save/load support."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.project import Project, ProjectError, ProjectManager
from src.core.corpus import Corpus


def test_project_save_load_and_export_portable(tmp_path):
    manager = ProjectManager()
    source_db = tmp_path / "source.db"
    source_db.write_text("sqlite-placeholder", encoding="utf-8")
    artifact = tmp_path / "result.png"
    artifact.write_text("fake-image", encoding="utf-8")
    report = tmp_path / "report.html"
    report.write_text("<html>relatorio</html>", encoding="utf-8")
    gallery = tmp_path / "gallery.png"
    gallery.write_text("fake-gallery", encoding="utf-8")

    project = Project(
        name="demo",
        corpus_path=tmp_path / "corpus.txt",
        db_path=source_db,
        config={"language": "portuguese", "uce_size": 40},
        analyses=[
            {
                "entry_id": "abc123",
                "analysis_type": "chd",
                "params": {"n_classes": 4},
                "result_path": str(artifact),
                "timestamp": "2026-02-06T19:00:00+00:00",
                "metadata": {
                    "n_classes": 4,
                    "report_path": str(report),
                    "image_gallery": {"Dendrograma": str(gallery)},
                },
            }
        ],
        created_at="2026-02-06T19:00:00+00:00",
        updated_at="2026-02-06T19:00:00+00:00",
        corpus_snapshot="**** *doc_1\ntexto de exemplo\n",
    )

    saved = manager.save(project, tmp_path / "demo.lexproj")
    assert saved.lexproj_path is not None
    assert saved.lexproj_path.exists()
    assert saved.project_dir is not None
    assert saved.project_dir.exists()
    assert (saved.project_dir / "project.json").exists()
    assert (saved.project_dir / "config.json").exists()
    assert (saved.project_dir / "analysis_history.json").exists()
    assert (saved.project_dir / "corpus_snapshot.txt").exists()

    loaded = manager.load(saved.lexproj_path)
    assert loaded.name == "demo"
    assert loaded.config.get("language") == "portuguese"
    assert len(loaded.analyses) == 1
    loaded_artifact = Path(loaded.analyses[0]["result_path"])
    assert loaded_artifact.exists()
    assert "artifacts" in str(loaded_artifact)
    loaded_report = Path(loaded.analyses[0]["metadata"]["report_path"])
    loaded_gallery = Path(loaded.analyses[0]["metadata"]["image_gallery"]["Dendrograma"])
    assert loaded_report.exists()
    assert loaded_gallery.exists()
    assert loaded_report.parent == loaded_artifact.parent
    assert loaded_gallery.parent == loaded_artifact.parent

    zip_path = manager.export_portable(loaded, tmp_path / "demo_portable.zip")
    assert zip_path.exists()
    assert zip_path.suffix == ".zip"


def test_project_load_missing_file_raises_friendly_error(tmp_path):
    manager = ProjectManager()
    with pytest.raises(ProjectError) as exc_info:
        manager.load(tmp_path / "nao_existe.lexproj")

    message = str(exc_info.value)
    assert "O que aconteceu:" in message
    assert "Por que aconteceu:" in message
    assert "Como resolver:" in message


def test_project_reopen_prefers_sqlite_and_can_save_over_itself(tmp_path: Path) -> None:
    source_db = tmp_path / "source.db"
    corpus = Corpus()
    corpus.connect(source_db)
    corpus.add_uci("**** *grupo_a")
    corpus.add_uce(0, 0, "texto persistido")
    corpus.add_word("persistido", gram="noun", uce_id=0)
    corpus.save_corpus()
    corpus.close()

    manager = ProjectManager()
    project = Project(
        name="persisted",
        corpus_path=None,
        db_path=source_db,
        config={},
        analyses=[],
        created_at="2026-09-08T00:00:00+00:00",
        updated_at="2026-09-08T00:00:00+00:00",
        # Deliberately different from the database: opening the project must
        # preserve the scientific SQLite state instead of rebuilding text.
        corpus_snapshot="**** *wrong\ntexto reconstruído\n",
    )
    saved = manager.save(project, tmp_path / "persisted.lexproj")
    loaded = manager.load(saved.lexproj_path)

    kind, path = manager.resolve_corpus_source(loaded)
    assert kind == "sqlite"
    assert path == loaded.db_path
    reopened = Corpus()
    reopened.load_corpus(path)
    assert list(reopened.iter_uces()) == [(0, "texto persistido")]
    assert reopened.formes["persistido"].freq == 1
    reopened.close()

    # Saving a project loaded from disk must not copy a file onto itself.
    resaved = manager.save(loaded, saved.lexproj_path)
    assert resaved.db_path == loaded.db_path
    assert resaved.db_path.exists()


def test_project_source_falls_back_to_snapshot_only_without_database(tmp_path: Path) -> None:
    snapshot = tmp_path / "corpus_snapshot.txt"
    snapshot.write_text("**** *doc\ntexto\n", encoding="utf-8")
    project = Project(
        name="snapshot",
        corpus_path=None,
        db_path=None,
        config={},
        analyses=[],
        created_at="",
        updated_at="",
        corpus_snapshot_path=snapshot,
        corpus_snapshot=snapshot.read_text(encoding="utf-8"),
    )

    assert ProjectManager().resolve_corpus_source(project) == ("snapshot", snapshot)
