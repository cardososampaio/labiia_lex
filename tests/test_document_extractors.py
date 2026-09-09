"""E033 regressions for ordered document extraction and ZIP provenance."""

from __future__ import annotations

from pathlib import Path
import zipfile

import pytest

from src.importers.docx_importer import DOCXImporter
from src.importers.odt_importer import ODTImporter
from src.importers.zip_importer import ZipImporter


def test_docx_preserves_paragraph_table_paragraph_order(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    source = tmp_path / "ordered.docx"
    document = docx.Document()
    document.add_paragraph("Antes da tabela")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Campo da tabela"
    document.add_paragraph("Depois da tabela")
    document.save(source)

    result = DOCXImporter().extract(source)

    assert result.text.index("Antes da tabela") < result.text.index("Campo da tabela")
    assert result.text.index("Campo da tabela") < result.text.index("Depois da tabela")
    assert result.metadata["paragraph_count"] == 2
    assert result.metadata["table_count"] == 1
    assert result.metadata["block_count"] == 3
    assert result.metadata["document_boundary"] == "paragraph/table block order"


def test_odt_list_item_is_not_emitted_twice(tmp_path: Path) -> None:
    source = tmp_path / "list.odt"
    content_xml = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
  xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
  <office:body><office:text>
    <text:p>Antes.</text:p>
    <text:list><text:list-item><text:p>Item único.</text:p></text:list-item></text:list>
    <text:p>Depois.</text:p>
  </office:text></office:body>
</office:document-content>"""
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("content.xml", content_xml)

    result = ODTImporter().extract(source)

    assert result.text.count("Item único.") == 1
    assert result.text.index("Antes.") < result.text.index("Item único.")
    assert result.text.index("Item único.") < result.text.index("Depois.")
    assert result.metadata["block_count"] == 3
    assert result.metadata["document_boundary"] == "paragraph/heading/list block order"


def test_zip_documents_keep_archive_member_path(tmp_path: Path) -> None:
    source = tmp_path / "nested.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("first/report.txt", "primeiro")
        archive.writestr("second/report.txt", "segundo")

    result = ZipImporter().extract(source)

    assert [item["archive_path"] for item in result.metadata["documents"]] == [
        "first/report.txt",
        "second/report.txt",
    ]
    assert result.metadata["document_count"] == 2
