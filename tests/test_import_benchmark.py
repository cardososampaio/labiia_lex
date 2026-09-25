from __future__ import annotations

from pathlib import Path


def test_import_benchmark_records_counts_and_progress(tmp_path: Path) -> None:
    from src.core.import_benchmark import benchmark_import

    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("um texto com palavras", encoding="utf-8")
    second.write_text("outro texto para medir", encoding="utf-8")
    progress: list[tuple[float, str]] = []

    result = benchmark_import(
        [first, second],
        progress_callback=lambda value, message: progress.append((value, message)),
    )

    assert result.status == "completed"
    assert result.requested_count == 2
    assert result.imported_count == 2
    assert result.failed_count == 0
    assert result.document_count == 2
    assert result.character_count > 0
    assert result.word_count == 8
    assert result.wall_seconds >= 0
    assert result.performance["stages"][0]["name"] == "extraction"
    assert progress[0][0] == 0
    assert progress[-1][0] == 1


def test_import_benchmark_keeps_failed_source_visible(tmp_path: Path) -> None:
    from src.core.import_benchmark import benchmark_import

    valid = tmp_path / "valid.txt"
    valid.write_text("texto válido", encoding="utf-8")
    missing = tmp_path / "missing.txt"

    result = benchmark_import([valid, missing])

    assert result.status == "completed_with_errors"
    assert result.imported_count == 1
    assert result.failed_count == 1
    assert result.errors
    assert "missing.txt" in result.errors[0]
