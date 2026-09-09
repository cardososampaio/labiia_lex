"""
FolderImporter - Importa todos os documentos de uma pasta como coleção.
=======================================================================
Varre recursivamente uma pasta e importa todos os arquivos de texto
suportados como corpus multi-documento (um arquivo = um UCI).

Suporte a: .txt, .md, .json, .net, .pdf, .docx, .odt
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .base_importer import BaseImporter, ImporterError, ImportResult
from ..utils.logger import get_logger
from .file_selection import (
    IGNORED_DIRECTORY_NAMES,
    SUPPORTED_COLLECTION_EXTENSIONS,
    discover_folder_files,
)
from .parallel_extraction import MAX_EXTRACTORS, run_bounded, validate_max_workers

log = get_logger(__name__)

# Private aliases are kept for callers that imported these names from older
# releases.  Discovery itself is centralized in ``file_selection``.
_SUPPORTED_EXTENSIONS = set(SUPPORTED_COLLECTION_EXTENSIONS)
_IGNORED_DIRS = set(IGNORED_DIRECTORY_NAMES)


class FolderImporter(BaseImporter):
    """
    Importa todos os arquivos de texto de uma pasta (recursiva) como coleção.

    Cada arquivo vira um documento separado (UCI) no corpus IRaMuTeQ.
    Adequado para o Fluxo B (multi-documento) e CCA/Textometrica.
    """

    SUPPORTED_EXTENSIONS: List[str] = []  # Recebe pastas, não extensões

    def __init__(self, max_workers: int = MAX_EXTRACTORS) -> None:
        super().__init__()
        self.max_workers = validate_max_workers(max_workers)

    def can_handle(self, file_path: str) -> bool:
        """Retorna True se for um diretório."""
        return Path(file_path).is_dir()

    def extract(self, file_path: str) -> ImportResult:
        """
        Importa recursivamente todos os documentos da pasta.

        Returns ImportResult onde:
          - result.text   = corpus IRaMuTeQ com N UCIs (um por arquivo)
          - result.metadata['collection_mode'] = True
          - result.metadata['documents'] = lista de {name, text, warnings}
        """
        folder = Path(file_path)
        if not folder.is_dir():
            raise ImporterError(
                what="Pasta não encontrada.",
                why=f"O caminho '{file_path}' não é uma pasta válida.",
                how="Selecione uma pasta existente no seu computador.",
            )

        self._report_progress(0.05, "Listando arquivos...")
        selection = discover_folder_files(folder)
        candidate_files = list(selection.selected)

        if not candidate_files:
            raise ImporterError(
                what="Nenhum arquivo suportado encontrado na pasta.",
                why=(
                    f"A pasta '{folder.name}' não contém arquivos "
                    f"{', '.join(sorted(SUPPORTED_COLLECTION_EXTENSIONS))}."
                ),
                how=(
                    "Coloque arquivos .txt/.md/.json/.net/.pdf/.docx/.odt "
                    "na pasta selecionada "
                    "e tente novamente."
                ),
            )

        documents: List[Dict[str, Any]] = []
        warnings: List[str] = []
        total = max(1, len(candidate_files))

        tasks = [lambda path_obj=path_obj: self._extract_one(path_obj) for path_obj in candidate_files]
        completed = 0

        def report_completed(index: int) -> None:
            nonlocal completed
            completed += 1
            path_obj = candidate_files[index]
            progress = 0.10 + 0.80 * (completed / total)
            self._report_progress(progress, f"Importando: {path_obj.name}")

        extracted = run_bounded(
            tasks,
            max_workers=self.max_workers,
            on_complete=report_completed,
        )
        for file_path_obj, outcome in zip(candidate_files, extracted):
            text, doc_warnings, error = outcome
            if error is not None:
                msg = f"Falha ao importar '{file_path_obj.name}': {error}"
                warnings.append(msg)
                log.warning(msg)
                continue
            if text and text.strip():
                documents.append({
                    "name": file_path_obj.stem,
                    "filename": file_path_obj.name,
                    "path": str(file_path_obj),
                    "text": text,
                    "warnings": doc_warnings,
                })
                warnings.extend(doc_warnings)
            else:
                warnings.append(f"Arquivo vazio ignorado: {file_path_obj.name}")

        if not documents:
            raise ImporterError(
                what="Nenhum documento pôde ser importado da pasta.",
                why="Todos os arquivos encontrados estavam vazios ou causaram erros.",
                how=(
                    "Verifique se os arquivos suportados nao estao corrompidos "
                    "e nao estao protegidos por senha (no caso de PDFs)."
                ),
            )

        self._report_progress(0.95, "Montando corpus...")
        corpus_text = self._build_iramuteq_corpus(documents)

        self._report_progress(1.0, f"{len(documents)} documento(s) importado(s).")
        log.info("FolderImporter: %d docs de '%s'", len(documents), folder.name)

        return ImportResult(
            text=corpus_text,
            source_file=str(folder),
            encoding="utf-8",
            warnings=warnings,
            metadata={
                "collection_mode": True,
                "source_type": "folder",
                "folder_name": folder.name,
                "document_count": len(documents),
                "documents": documents,
                "iramuteq_text": corpus_text,
                **selection.to_metadata(),
                "imported_file_count": len(documents),
                "failed_file_count": len(candidate_files) - len(documents),
                "import_complete": len(documents) == len(candidate_files),
                "max_parallel_extractors": self.max_workers,
            },
        )

    @staticmethod
    def _extract_one(file_path_obj: Path) -> tuple[str, List[str], Exception | None]:
        """Extract one file in an isolated worker task."""
        try:
            from . import get_importer_for_file
            importer = get_importer_for_file(str(file_path_obj))
            result = importer.extract(str(file_path_obj))
            return str(result.text or ""), list(result.warnings or []), None
        except Exception as exc:
            return "", [], exc

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _collect_files(folder: Path) -> List[Path]:
        """Coleta recursivamente todos os arquivos suportados da pasta."""
        return list(discover_folder_files(folder).selected)

    @staticmethod
    def _build_iramuteq_corpus(documents: List[Dict[str, Any]]) -> str:
        """Monta corpus IRaMuTeQ com um UCI por documento."""
        import re, unicodedata
        lines: List[str] = [""]  # Linha em branco inicial obrigatória

        for doc in documents:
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
