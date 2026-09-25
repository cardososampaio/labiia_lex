"""E032 regressions for tabular fields and row document boundaries."""

from __future__ import annotations

from pathlib import Path

from src.importers.xlsx_importer import XLSXImporter


def test_csv_keeps_duplicate_field_names_addressable(tmp_path: Path) -> None:
    source = tmp_path / "responses.csv"
    source.write_text(
        "Grupo,grupo,Texto\n"
        "A,B,Depoimento da primeira linha\n"
        "B,A,Depoimento da segunda linha\n",
        encoding="utf-8",
    )

    result = XLSXImporter().extract(source)
    iramuteq_text = result.metadata["iramuteq_text"]

    assert iramuteq_text.count("**** ") == 2
    assert "*grupo_a" in iramuteq_text
    assert "*grupo_2_b" in iramuteq_text
    assert "*grupo_b" in iramuteq_text
    assert "*grupo_2_a" in iramuteq_text
    assert "Depoimento da primeira linha" in iramuteq_text
    assert "Depoimento da segunda linha" in iramuteq_text


def test_csv_exposes_row_boundary_and_document_counts(tmp_path: Path) -> None:
    source = tmp_path / "interviews.csv"
    source.write_text(
        "texto,grupo\n"
        "Primeira fala,A\n"
        "Segunda fala,B\n",
        encoding="utf-8",
    )

    result = XLSXImporter().extract(source)

    assert result.metadata["document_boundary"] == "row"
    assert result.metadata["document_count"] == 2
    assert result.metadata["iramuteq_doc_count"] == 2
    assert result.metadata["field_preservation"].startswith("header names")
