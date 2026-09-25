"""E034 regressions for bounded PDF page retention."""

from __future__ import annotations

from pathlib import Path

from src.importers.pdf_importer import PDFImporter


class _FakePage:
    def __init__(self, text: str) -> None:
        self._text = text

    def extract_text(self) -> str:
        return self._text


class _FakePdf:
    def __init__(self, pages: list[_FakePage]) -> None:
        self.pages = pages

    def __enter__(self) -> "_FakePdf":
        return self

    def __exit__(self, *_args) -> None:
        return None


class _FakePdfPlumber:
    def __init__(self, pages: list[_FakePage]) -> None:
        self.pages = pages

    def open(self, _path: Path) -> _FakePdf:
        return _FakePdf(self.pages)


def test_pdf_uses_single_page_buffer_and_preserves_reference_text(tmp_path: Path) -> None:
    source = tmp_path / "reference.pdf"
    source.write_bytes(b"fake pdf")
    body_one = "Primeira página com texto suficiente para permanecer no corpus de referência."
    body_two = "Segunda página com texto suficiente para permanecer no corpus de referência."
    importer = PDFImporter()
    importer._pdfplumber = _FakePdfPlumber(
        [_FakePage(f"REVISTA XYZ\n{body_one}"), _FakePage(f"REVISTA XYZ\n{body_two}")]
    )

    result = importer.extract(source)

    assert body_one in result.text
    assert body_two in result.text
    assert "REVISTA XYZ" not in result.text
    assert result.metadata["page_count"] == 2
    assert result.metadata["page_buffer_pages"] == 1
    assert result.metadata["page_storage"] == "temporary_file"
    assert result.metadata["memory_strategy"] == "single_page_buffer"
