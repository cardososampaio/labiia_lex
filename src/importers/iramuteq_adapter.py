"""
Adaptação automática de texto para formato IRaMuTeQ.

Converte conteúdo bruto (TXT/PDF/DOCX/CSV/XLSX já extraído) em
blocos `**** *variavel_valor` sem exigir preparo manual do usuário.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


class IramuteqAutoAdapter:
    """Gera corpus IRaMuTeQ automaticamente a partir de texto livre."""

    _command_pattern = re.compile(r"^\s*\*{4}(?:\s|$)", re.MULTILINE)

    def to_iramuteq(
        self,
        text: str,
        source_file: str = "",
        source_label: str = "",
    ) -> str:
        """
        Retorna texto em formato IRaMuTeQ.

        Se o texto já contém `****`, retorna sem alterar estrutura.
        """
        raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not raw:
            return ""
        if self._command_pattern.search(raw):
            return raw

        src_name = source_label or Path(source_file or "documento").stem or "documento"
        source_token = self._slugify(src_name, default="documento", max_len=24)
        source_ext = Path(source_file).suffix.lower().lstrip(".") if source_file else ""
        source_ext = self._slugify(source_ext, default="txt", max_len=12)

        documents = self._split_documents(raw)
        lines: List[str] = []
        for idx, doc in enumerate(documents, start=1):
            body = self._normalize_body(doc)
            if not body:
                continue
            lines.append(
                f"**** *doc_{idx} *fonte_{source_token} *tipo_{source_ext}"
            )
            lines.append(body)
            lines.append("")
        return "\n".join(lines).strip()

    def _split_documents(self, text: str) -> List[str]:
        """Heurística de segmentação em documentos para texto bruto."""
        markdown_docs = split_markdown_documents(text)
        if markdown_docs:
            return [body for _title, body in markdown_docs]
        blocks = [
            block.strip()
            for block in re.split(r"\n\s*\n+", text)
            if block and block.strip()
        ]
        if len(blocks) >= 2:
            return blocks

        return [text]

    @staticmethod
    def _normalize_body(text: str) -> str:
        """Normaliza corpo textual preservando quebras de parágrafo."""
        lines = [re.sub(r"\s+", " ", line).strip() for line in str(text).split("\n")]
        compact = [line for line in lines if line]
        return "\n".join(compact).strip()

    @staticmethod
    def _slugify(value: str, default: str, max_len: int = 32) -> str:
        """Normaliza token para padrão *nome_valor."""
        normalized = unicodedata.normalize("NFD", value or "")
        normalized = "".join(
            char for char in normalized
            if unicodedata.category(char) != "Mn"
        )
        normalized = normalized.lower()
        normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
        normalized = re.sub(r"_+", "_", normalized).strip("_")
        if max_len > 0:
            normalized = normalized[:max_len].strip("_")
        return normalized or default


_MD_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
_MD_FENCE = re.compile(r"^\s*(```|~~~)")


def split_markdown_documents(text: str) -> Optional[List[Tuple[str, str]]]:
    """Detecta documentos em um arquivo unico pelos titulos Markdown.

    Usa o nivel de titulo mais raso que se repete (ex.: varios ``##`` sob um
    unico ``#`` de capa). Cada titulo desse nivel abre um documento; o texto
    antes do primeiro vira um bloco ``preambulo``. Titulos mais profundos
    ficam no corpo, sem os marcadores ``#``. Retorna ``None`` quando nao ha
    estrutura repetida ou quando o texto ja tem linhas ``****``.
    """
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not raw.strip() or IramuteqAutoAdapter._command_pattern.search(raw):
        return None
    lines = raw.split("\n")
    headings: List[Tuple[int, int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines):
        if _MD_FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _MD_HEADING.match(line)
        if match:
            headings.append((idx, len(match.group(1)), match.group(2).strip()))
    if not headings:
        return None
    counts: Dict[int, int] = {}
    for _idx, level, _title in headings:
        counts[level] = counts.get(level, 0) + 1
    split_level = next((lvl for lvl in sorted(counts) if counts[lvl] >= 2), None)
    if split_level is None:
        return None

    def _clean(chunk: List[str]) -> str:
        out: List[str] = []
        fenced = False
        for line in chunk:
            if _MD_FENCE.match(line):
                fenced = not fenced
                out.append(line)
                continue
            match = None if fenced else _MD_HEADING.match(line)
            out.append(match.group(2).strip() if match else line)
        return "\n".join(out).strip()

    starts = [(idx, title) for idx, level, title in headings if level == split_level]
    documents: List[Tuple[str, str]] = []
    preamble = _clean(lines[: starts[0][0]])
    if preamble:
        documents.append(("preambulo", preamble))
    for pos, (start, title) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        body = _clean(lines[start + 1:end])
        if body:
            documents.append((title, body))
    if sum(1 for name, _body in documents if name != "preambulo") < 2:
        return None
    return documents


def markdown_documents_to_iramuteq(documents: List[Tuple[str, str]]) -> str:
    """Serializa documentos detectados como blocos ``**** *doc_<titulo>``."""
    blocks: List[str] = []
    used: Set[str] = set()
    for idx, (title, body) in enumerate(documents, start=1):
        token = IramuteqAutoAdapter._slugify(title, default=f"doc_{idx}", max_len=40)
        unique = token
        suffix = 2
        while unique in used:
            unique = f"{token}_{suffix}"
            suffix += 1
        used.add(unique)
        blocks.append(f"**** *doc_{unique}\n{body}")
    return "\n\n".join(blocks).strip()
