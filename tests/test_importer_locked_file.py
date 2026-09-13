"""Locked-file guidance tests for importers (1.20.1, P1-E)."""

from __future__ import annotations

import builtins
from pathlib import Path

import pytest

from src.importers.base_importer import BaseImporter, ImporterError
from src.importers.pdf_importer import PDFImporter


class _TextImporter(BaseImporter):
    SUPPORTED_EXTENSIONS = [".txt"]

    def can_handle(self, file_path: str) -> bool:
        return Path(file_path).suffix.lower() in self.SUPPORTED_EXTENSIONS

    def extract(self, file_path: str):
        raise NotImplementedError


def test_detect_encoding_permission_error_guides_closing_program(tmp_path, monkeypatch):
    target = tmp_path / "bloqueado.txt"
    target.write_text("conteudo", encoding="utf-8")

    real_open = builtins.open

    def fake_open(file, mode="r", *args, **kwargs):
        if str(file) == str(target) and "b" in mode:
            raise PermissionError(13, "Permission denied")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)

    importer = _TextImporter()
    with pytest.raises(ImporterError) as excinfo:
        importer.detect_encoding(str(target))

    message = str(excinfo.value)
    assert "bloqueado por outro programa" in message
    assert "Feche o programa" in message
    assert "corrompido" not in message


def test_pdf_permission_error_guides_closing_program(tmp_path, monkeypatch):
    target = tmp_path / "bloqueado.pdf"
    target.write_bytes(b"%PDF-1.4 fake")

    importer = PDFImporter()

    class _FakePdfplumber:
        @staticmethod
        def open(path):
            raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(importer, "_pdfplumber", _FakePdfplumber)

    with pytest.raises(ImporterError) as excinfo:
        importer.extract(str(target))

    message = str(excinfo.value)
    assert "bloqueado por outro programa" in message
    assert "Feche o programa" in message
    assert "sincronizada" in message


def test_pdf_encrypted_guidance_unchanged(tmp_path, monkeypatch):
    target = tmp_path / "protegido.pdf"
    target.write_bytes(b"%PDF-1.4 fake")

    importer = PDFImporter()

    class _FakePdfplumber:
        @staticmethod
        def open(path):
            raise RuntimeError("File is encrypted")

    monkeypatch.setattr(importer, "_pdfplumber", _FakePdfplumber)

    with pytest.raises(ImporterError) as excinfo:
        importer.extract(str(target))

    assert "protegido por senha" in str(excinfo.value)
