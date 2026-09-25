"""
ZipImporter - Importa coleções de documentos de um arquivo ZIP.
================================================================
Extrai todos os arquivos de texto suportados de um ZIP e combina
como corpus multi-documento (um arquivo = um UCI no corpus IRaMuTeQ).

Suporte a:
  - .txt/.md/.json/.net — texto
  - .pdf  — extrai texto via PDFImporter
  - .docx — extrai texto via DOCXImporter
  - .odt  — extrai texto via ODTImporter
  Arquivos macOS ._xxx ignorados automaticamente.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .base_importer import BaseImporter, ImporterError, ImportResult
from ..utils.logger import get_logger
from .file_selection import (
    IGNORED_DIRECTORY_NAMES,
    SUPPORTED_COLLECTION_EXTENSIONS,
    is_supported_collection_name,
)
from .parallel_extraction import MAX_EXTRACTORS, run_bounded, validate_max_workers

log = get_logger(__name__)

# Private aliases are retained for backwards compatibility.
_SUPPORTED_EXTENSIONS = set(SUPPORTED_COLLECTION_EXTENSIONS)
_MACOS_PREFIX = "._"
_IGNORED_DIRS = set(IGNORED_DIRECTORY_NAMES)


class ZipImporter(BaseImporter):
    """
    Importa todos os documentos de texto de um arquivo ZIP como coleção.

    Cada arquivo dentro do ZIP vira um documento separado (UCI) no corpus.
    Adequado para o Fluxo B (multi-documento) e CCA/Textometrica.
    """

    SUPPORTED_EXTENSIONS: List[str] = [".zip"]

    def __init__(self, max_workers: int = MAX_EXTRACTORS) -> None:
        super().__init__()
        self.max_workers = validate_max_workers(max_workers)

    def can_handle(self, file_path: str) -> bool:
        return Path(file_path).suffix.lower() == ".zip"

    def extract(self, file_path: str) -> ImportResult:
        """
        Extrai todos os documentos do ZIP como corpus multi-documento.

        Retorna ImportResult onde:
          - result.text   = corpus IRaMuTeQ com N UCIs (um por arquivo)
          - result.metadata['collection_mode'] = True
          - result.metadata['documents'] = lista de {name, text, warnings}
        """
        path = self._validate_file_exists(file_path)

        if not zipfile.is_zipfile(str(path)):
            raise ImporterError(
                what="Arquivo ZIP inválido.",
                why=f"O arquivo '{path.name}' não é um ZIP válido ou está corrompido.",
                how="Verifique se o arquivo ZIP está completo e não corrompido.",
            )

        self._report_progress(0.05, "Abrindo arquivo ZIP...")

        documents: List[Dict[str, Any]] = []
        warnings: List[str] = []

        ignored_file_count = 0
        with zipfile.ZipFile(str(path), "r") as zf:
            entries = []
            for entry in zf.infolist():
                if entry.is_dir():
                    continue
                entry_path = Path(entry.filename)
                if (
                    entry_path.name.startswith(_MACOS_PREFIX)
                    or entry_path.name.startswith(".")
                    or any(
                        part in _IGNORED_DIRS
                        or part.startswith(".")
                        or part.startswith("._")
                        for part in entry_path.parts[:-1]
                    )
                    or not is_supported_collection_name(entry_path)
                ):
                    ignored_file_count += 1
                    continue
                entries.append((entry, entry_path))

            total = max(1, len(entries))

            tasks = [
                lambda entry=entry, entry_path=entry_path: self._extract_one(
                    zf, entry, entry_path.suffix.lower()
                )
                for entry, entry_path in entries
            ]
            completed = 0

            def report_completed(index: int) -> None:
                nonlocal completed
                completed += 1
                entry_path = entries[index][1]
                progress = 0.1 + 0.8 * (completed / total)
                self._report_progress(progress, f"Extraindo: {entry_path.name}")

            extracted = run_bounded(
                tasks,
                max_workers=self.max_workers,
                on_complete=report_completed,
            )
            for (entry, entry_path), outcome in zip(entries, extracted):
                text, doc_warnings, error = outcome
                if error is not None:
                    msg = f"Falha ao extrair '{entry_path.name}': {error}"
                    warnings.append(msg)
                    log.warning(msg)
                    continue
                if text and text.strip():
                    documents.append({
                        "name": entry_path.stem,
                        "filename": entry_path.name,
                        "archive_path": entry.filename,
                        "text": text,
                        "warnings": doc_warnings,
                    })
                    warnings.extend(doc_warnings)
                    log.debug("Extraído: %s (%d chars)", entry_path.name, len(text))
                else:
                    warnings.append(f"Arquivo vazio ignorado: {entry_path.name}")

        if not documents:
            raise ImporterError(
                what="Nenhum documento encontrado no ZIP.",
                why=(
                    "O arquivo ZIP não contém arquivos de texto suportados "
                    f"({', '.join(sorted(_SUPPORTED_EXTENSIONS))})."
                ),
                how=(
                    "Certifique-se de que o ZIP contem arquivos suportados "
                    "(.txt/.md/.json/.net/.pdf/.docx/.odt). "
                    "Arquivos de subpastas também são incluídos automaticamente."
                ),
            )

        self._report_progress(0.95, "Montando corpus...")
        corpus_text = self._build_iramuteq_corpus(documents)

        self._report_progress(1.0, f"ZIP importado: {len(documents)} documento(s).")
        log.info("ZipImporter: %d documentos extraídos de %s", len(documents), path.name)

        return ImportResult(
            text=corpus_text,
            source_file=str(path),
            encoding="utf-8",
            warnings=warnings,
            metadata={
                "collection_mode": True,
                "source_type": "zip",
                "zip_name": path.name,
                "document_count": len(documents),
                "documents": documents,
                "iramuteq_text": corpus_text,
                "requested_file_count": len(entries),
                "selected_file_count": len(entries),
                "imported_file_count": len(documents),
                "failed_file_count": len(entries) - len(documents),
                "ignored_file_count": ignored_file_count,
                "selection_complete": ignored_file_count == 0,
                "truncated_file_count": 0,
                "import_complete": len(documents) == len(entries),
                "max_parallel_extractors": self.max_workers,
            },
        )

    def _extract_one(
        self,
        zf: zipfile.ZipFile,
        entry: zipfile.ZipInfo,
        ext: str,
    ) -> tuple[str, List[str], Exception | None]:
        """Extract one ZIP member in an isolated worker task."""
        try:
            text, warnings = self._extract_entry(zf, entry, ext)
            return text, warnings, None
        except Exception as exc:
            return "", [], exc

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _extract_entry(
        self,
        zf: zipfile.ZipFile,
        entry: zipfile.ZipInfo,
        ext: str,
    ) -> tuple[str, List[str]]:
        """Extrai texto de um membro do ZIP de acordo com seu formato."""
        import tempfile, os

        raw_bytes = zf.read(entry.filename)

        if ext in {".txt", ".md"}:
            text = self._decode_bytes(raw_bytes)
            return text, []

        # Para formatos com parser proprio, salvar temporariamente
        # e delegar para o importador correspondente.
        with tempfile.NamedTemporaryFile(
            suffix=ext, delete=False, dir=tempfile.gettempdir()
        ) as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name

        doc_warnings: List[str] = []
        try:
            importer = self._get_sub_importer(ext)
            result = importer.extract(tmp_path)
            text = result.text
            doc_warnings = result.warnings or []
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        return text, doc_warnings

    @staticmethod
    def _decode_bytes(raw: bytes) -> str:
        """Tenta decodificar bytes de texto com fallback robusto."""
        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _get_sub_importer(ext: str) -> BaseImporter:
        """Retorna importador adequado para uma extensão."""
        if ext == ".pdf":
            from .pdf_importer import PDFImporter
            return PDFImporter()
        if ext == ".docx":
            from .docx_importer import DOCXImporter
            return DOCXImporter()
        if ext == ".odt":
            from .odt_importer import ODTImporter
            return ODTImporter()
        if ext in {".json", ".net", ".md", ".txt"}:
            from .txt_importer import TXTImporter
            return TXTImporter()
        raise ImporterError(
            what=f"Sem importador para '{ext}'.",
            why="Formato não suportado dentro do ZIP.",
            how="Use apenas formatos suportados dentro do ZIP "
                "(.txt/.md/.json/.net/.pdf/.docx/.odt).",
        )

    @staticmethod
    def _build_iramuteq_corpus(documents: List[Dict[str, Any]]) -> str:
        """
        Monta corpus no formato IRaMuTeQ com um UCI por documento.

        Formato:
          **** *doc_nome_do_arquivo
          Texto do documento...

          **** *doc_outro_arquivo
          ...
        """
        lines: List[str] = [""]  # Linha em branco inicial obrigatória

        for doc in documents:
            # Sanitiza o nome do documento para variável IRaMuTeQ
            import re, unicodedata
            raw_name = str(doc.get("name", "doc")).strip()
            normalized = unicodedata.normalize("NFD", raw_name)
            normalized = "".join(
                c for c in normalized if unicodedata.category(c) != "Mn"
            )
            safe_name = re.sub(r"[^a-zA-Z0-9_]", "_", normalized).lower()
            safe_name = re.sub(r"_+", "_", safe_name).strip("_") or "doc"

            lines.append(f"**** *doc_{safe_name}")
            lines.append(doc.get("text", "").strip())
            lines.append("")

        return "\n".join(lines)
