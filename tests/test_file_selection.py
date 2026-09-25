"""E031 tests for complete collection discovery and selection accounting."""

from __future__ import annotations

from pathlib import Path
import zipfile

from src.importers.file_selection import (
    discover_folder_files,
    normalize_selected_files,
)
from src.importers.folder_importer import FolderImporter
from src.importers.zip_importer import ZipImporter


def test_folder_importer_does_not_truncate_after_500_files(tmp_path: Path) -> None:
    for index in range(501):
        (tmp_path / f"doc_{index:03d}.txt").write_text(
            f"Documento {index} com texto suficiente para importação.",
            encoding="utf-8",
        )

    result = FolderImporter().extract(tmp_path)

    assert result.metadata["requested_file_count"] == 501
    assert result.metadata["imported_file_count"] == 501
    assert result.metadata["failed_file_count"] == 0
    assert result.metadata["selection_complete"] is True
    assert result.metadata["truncated_file_count"] == 0
    assert result.metadata["document_count"] == 501
    assert result.metadata["max_parallel_extractors"] == 2
    assert len(result.metadata["documents"]) == 501
    assert result.text.count("**** ") == 501


def test_folder_discovery_is_deterministic_and_accounts_for_ignored_files(tmp_path: Path) -> None:
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    (tmp_path / "a.md").write_text("a", encoding="utf-8")
    (tmp_path / "ignore.bin").write_bytes(b"x")
    hidden = tmp_path / ".hidden"
    hidden.mkdir()
    (hidden / "secret.txt").write_text("secret", encoding="utf-8")

    selection = discover_folder_files(tmp_path)

    assert [path.name for path in selection.selected] == ["a.md", "b.txt"]
    assert selection.requested_count == 2
    assert selection.ignored_count == 2
    assert selection.complete is False
    assert selection.to_metadata() == {
        "requested_file_count": 2,
        "selected_file_count": 2,
        "ignored_file_count": 2,
        "selection_complete": False,
        "truncated_file_count": 0,
    }


def test_normalize_selected_files_preserves_order_and_reports_duplicates(tmp_path: Path) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("first", encoding="utf-8")
    second.write_text("second", encoding="utf-8")

    selection = normalize_selected_files(
        [first, second, first, tmp_path / "missing.txt", tmp_path / "other.bin"]
    )

    assert selection.selected == (first.resolve(), second.resolve())
    assert selection.requested_count == 5
    assert selection.selected_count == 2
    assert selection.ignored_count == 3
    assert selection.complete is False


def test_zip_import_reports_ignored_members_without_truncating(tmp_path: Path) -> None:
    archive = tmp_path / "collection.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("docs/first.txt", "primeiro documento")
        zf.writestr("docs/second.md", "segundo documento")
        zf.writestr("docs/ignored.bin", b"nao textual")
        zf.writestr(".hidden/secret.txt", "arquivo oculto")

    result = ZipImporter().extract(archive)

    assert result.metadata["requested_file_count"] == 2
    assert result.metadata["selected_file_count"] == 2
    assert result.metadata["imported_file_count"] == 2
    assert result.metadata["failed_file_count"] == 0
    assert result.metadata["ignored_file_count"] == 2
    assert result.metadata["selection_complete"] is False
    assert result.metadata["truncated_file_count"] == 0
    assert result.metadata["document_count"] == 2
    assert result.metadata["max_parallel_extractors"] == 2
