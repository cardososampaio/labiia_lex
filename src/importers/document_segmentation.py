"""
Detecção de documentos dentro de um arquivo único.

O LabiiaLex promete importar corpus sem que a pessoa escreva as linhas
``****``. Quando o material chega como pasta ou ZIP, cada arquivo já é um
documento. Quando chega como arquivo único, as fronteiras precisam ser
inferidas da estrutura visual do texto. Este módulo testa, em ordem de
confiança, quatro padrões:

1. Títulos Markdown (``#``, ``##``...): o nível mais raso que se repete.
2. Títulos do Word (estilos Título/Heading), informados pelo importador DOCX.
3. Rótulos numerados no início de linha curta (``Entrevista 1``,
   ``PARTICIPANTE 02``, ``Documento 3:``), com o mesmo rótulo e números
   diferentes.
4. Linhas separadoras (``---``, ``===``, ``***``, ``___``).

Só há divisão quando o padrão aparece ao menos duas vezes e produz ao menos
dois documentos com texto. Sem padrão, o comportamento anterior é mantido
(um único documento). O resultado traz a descrição do padrão para que a UI
mostre o que foi detectado e a pessoa possa recusar a divisão.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

MIN_DOCUMENTS = 2
PREAMBLE_NAME = "preambulo"

_COMMAND_LINE = re.compile(r"^\s*\*{4}(?:\s|$)", re.MULTILINE)
_MD_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
_MD_FENCE = re.compile(r"^\s*(```|~~~)")
_SEPARATOR_LINE = re.compile(r"^\s*([-=_*#~])(?:\s*\1){2,}\s*$")
_NUMBERED_LABEL = re.compile(
    r"^\W{0,4}"                                   # marcadores: **, [, (, -, #
    r"(?P<label>[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.]*(?:[ \t]+[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.]*){0,2})"
    r"[ \t]*(?:n[º°o]\.?|nº|#|-)?[ \t]*"
    r"(?P<number>\d{1,4})"
    r"(?![\d/.,]\d)"                               # evita datas, frações e decimais
    r"(?P<rest>.{0,80})$"
)
# Rótulos estruturais que numeram partes de um mesmo documento, não
# documentos diferentes (leis, livros, roteiros de entrevista, figuras).
_STRUCTURAL_LABELS: Set[str] = {
    "art", "art.", "artigo", "capitulo", "cap", "cap.", "secao", "seção",
    "paragrafo", "par", "inciso", "alinea", "item", "itens", "anexo",
    "pagina", "pag", "pag.", "p", "p.", "pp", "folha", "fl", "fls",
    "figura", "fig", "fig.", "tabela", "quadro", "grafico", "imagem",
    "pergunta", "questao", "questão", "q", "bloco", "parte", "etapa",
    "passo", "nota", "slide", "linha", "versiculo", "verso", "estrofe",
    "chapter", "section", "page", "figure", "table", "question", "step",
    "part", "article", "capitulo.", "titulo", "título", "livro", "volume", "vol",
}
_MAX_LABEL_LINE_CHARS = 120


@dataclass(frozen=True)
class DocumentSegmentation:
    """Resultado de uma detecção: padrão usado e documentos (título, corpo)."""

    strategy: str
    description: str
    documents: Tuple[Tuple[str, str], ...]

    @property
    def document_count(self) -> int:
        return len(self.documents)


def detect_documents(
    text: str,
    *,
    heading_lines: Optional[Sequence[Sequence[object]]] = None,
) -> Optional[DocumentSegmentation]:
    """Detecta documentos em um arquivo único; ``None`` quando não há padrão."""
    raw = _normalize_newlines(text)
    if not raw.strip() or _COMMAND_LINE.search(raw):
        return None
    lines = raw.split("\n")
    for detector in (
        _detect_markdown,
        lambda ls: _detect_docx_headings(ls, heading_lines),
        _detect_numbered_labels,
        _detect_separators,
    ):
        found = detector(lines)
        if found is not None:
            return found
    return None


def segmentation_to_iramuteq(documents: Iterable[Tuple[str, str]]) -> str:
    """Serializa documentos como blocos ``**** *doc_<titulo>``."""
    blocks: List[str] = []
    used: Set[str] = set()
    for idx, (title, body) in enumerate(documents, start=1):
        token = slugify_token(title, default=f"{idx}", max_len=40)
        unique = token
        suffix = 2
        while unique in used:
            unique = f"{token}_{suffix}"
            suffix += 1
        used.add(unique)
        blocks.append(f"**** *doc_{unique}\n{body}")
    return "\n\n".join(blocks).strip()


def segmentation_metadata(segmentation: DocumentSegmentation) -> Dict[str, object]:
    """Resumo serializável (vai para metadados e cache de importação)."""
    return {
        "strategy": segmentation.strategy,
        "description": segmentation.description,
        "document_count": segmentation.document_count,
        "names": [title for title, _body in segmentation.documents],
    }


def describe_segmentation(summary: Dict[str, object], limit: int = 15) -> str:
    """Texto da prévia de importação a partir de ``segmentation_metadata``."""
    names = [str(name) for name in (summary.get("names") or [])]
    listed = "\n".join(f"  [{idx}] {name}" for idx, name in enumerate(names[:limit], start=1))
    extra = f"\n  ... e mais {len(names) - limit} documento(s)" if len(names) > limit else ""
    return (
        "=== DOCUMENTOS DETECTADOS NO ARQUIVO ===\n"
        f"Padrão: {summary.get('description', '')}\n"
        f"Documentos: {summary.get('document_count', len(names))}\n"
        f"{listed}{extra}\n"
        "Se a divisão não fizer sentido, desmarque \"Detectar documentos\" "
        "e atualize a prévia.\n"
        f"{'=' * 40}\n\n"
    )


def slugify_token(value: str, default: str, max_len: int = 32) -> str:
    """Normaliza texto para o padrão de variável ``*nome_valor``."""
    normalized = unicodedata.normalize("NFD", value or "")
    normalized = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized.lower())
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    if max_len > 0:
        normalized = normalized[:max_len].strip("_")
    return normalized or default


# --------------------------------------------------------------------------
# Detectores
# --------------------------------------------------------------------------

def _detect_markdown(lines: List[str]) -> Optional[DocumentSegmentation]:
    headings: List[Tuple[int, int, str]] = []
    for idx, line, fenced in _iter_unfenced(lines):
        if fenced:
            continue
        match = _MD_HEADING.match(line)
        if match:
            headings.append((idx, len(match.group(1)), match.group(2).strip()))
    level = _shallowest_repeated_level((lvl for _idx, lvl, _title in headings))
    if level is None:
        return None
    starts = [(idx, title) for idx, lvl, title in headings if lvl == level]
    docs = _cut(lines, starts, strip_markdown=True)
    if docs is None:
        return None
    return DocumentSegmentation("markdown", f"títulos Markdown de nível {'#' * level}", docs)


def _detect_docx_headings(
    lines: List[str],
    heading_lines: Optional[Sequence[Sequence[object]]],
) -> Optional[DocumentSegmentation]:
    if not heading_lines:
        return None
    level_by_text: Dict[str, int] = {}
    for item in heading_lines:
        try:
            level, title = int(item[0]), str(item[1]).strip()
        except (TypeError, ValueError, IndexError):
            continue
        if title:
            key = _squash(title)
            level_by_text[key] = min(level, level_by_text.get(key, level))
    found: List[Tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        level = level_by_text.get(_squash(stripped))
        if level is not None:
            found.append((idx, level, stripped))
    level = _shallowest_repeated_level((lvl for _idx, lvl, _title in found))
    if level is None:
        return None
    starts = [(idx, title) for idx, lvl, title in found if lvl == level]
    docs = _cut(lines, starts)
    if docs is None:
        return None
    label = "Título" if level == 0 else f"Título {level}"
    return DocumentSegmentation("docx_headings", f"estilo de {label} do Word", docs)


def _detect_numbered_labels(lines: List[str]) -> Optional[DocumentSegmentation]:
    by_label: Dict[str, List[Tuple[int, int, str]]] = {}
    display: Dict[str, str] = {}
    content_lines: Set[int] = set()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or len(stripped) > _MAX_LABEL_LINE_CHARS:
            continue
        match = _NUMBERED_LABEL.match(stripped)
        if not match:
            continue
        label = match.group("label").strip()
        key = slugify_token(label, default="", max_len=0)
        if not key or key in _STRUCTURAL_LABELS or label.lower() in _STRUCTURAL_LABELS:
            continue
        rest = match.group("rest").strip()
        # Linha de rótulo é curta ou termina o rótulo com pontuação; frases
        # comuns ("Ontem 3 pessoas vieram...") ficam de fora.
        if rest and not re.match(r"^[\W_]", rest) and len(rest.split()) > 6:
            continue
        by_label.setdefault(key, []).append((idx, int(match.group("number")), stripped))
        display.setdefault(key, label)
        if len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", rest)) >= 4:
            content_lines.add(idx)

    best_key: Optional[str] = None
    best_hits: List[Tuple[int, int, str]] = []
    for key, hits in by_label.items():
        numbers = [number for _idx, number, _title in hits]
        if len(set(numbers)) < MIN_DOCUMENTS:
            continue
        ascending = sum(1 for a, b in zip(numbers, numbers[1:]) if b > a)
        if len(numbers) > 2 and ascending < (len(numbers) - 1) * 0.6:
            continue
        if len(hits) > len(best_hits):
            best_key, best_hits = key, hits
    if best_key is None:
        return None
    starts = [(idx, title) for idx, _number, title in best_hits]
    docs = _cut(lines, starts, keep_lines=content_lines)
    if docs is None:
        return None
    return DocumentSegmentation(
        "numbered_labels",
        f"rótulo numerado \"{display[best_key]} N\"",
        docs,
    )


def _detect_separators(lines: List[str]) -> Optional[DocumentSegmentation]:
    separator_idx = [
        idx for idx, line, fenced in _iter_unfenced(lines)
        if not fenced and _SEPARATOR_LINE.match(line) and not _COMMAND_LINE.match(line)
    ]
    if len(separator_idx) < MIN_DOCUMENTS - 1:
        return None
    bounds = [-1] + separator_idx + [len(lines)]
    docs: List[Tuple[str, str]] = []
    for start, end in zip(bounds, bounds[1:]):
        body = "\n".join(lines[start + 1:end]).strip()
        if body:
            first = next((ln.strip() for ln in body.split("\n") if ln.strip()), "")
            docs.append((_short_title(first, len(docs) + 1), body))
    if len(docs) < MIN_DOCUMENTS:
        return None
    return DocumentSegmentation("separators", "linhas separadoras (---, ===, ***)", tuple(docs))


# --------------------------------------------------------------------------
# Auxiliares
# --------------------------------------------------------------------------

def _normalize_newlines(text: str) -> str:
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def _iter_unfenced(lines: List[str]):
    fenced = False
    for idx, line in enumerate(lines):
        if _MD_FENCE.match(line):
            fenced = not fenced
            yield idx, line, True
            continue
        yield idx, line, fenced


def _shallowest_repeated_level(levels: Iterable[int]) -> Optional[int]:
    counts: Dict[int, int] = {}
    for level in levels:
        counts[level] = counts.get(level, 0) + 1
    return next((lvl for lvl in sorted(counts) if counts[lvl] >= MIN_DOCUMENTS), None)


def _strip_markdown_headings(chunk: List[str]) -> List[str]:
    out: List[str] = []
    fenced = False
    for line in chunk:
        if _MD_FENCE.match(line):
            fenced = not fenced
            out.append(line)
            continue
        match = None if fenced else _MD_HEADING.match(line)
        out.append(match.group(2).strip() if match else line)
    return out


def _cut(
    lines: List[str],
    starts: List[Tuple[int, str]],
    *,
    strip_markdown: bool = False,
    keep_lines: Optional[Set[int]] = None,
) -> Optional[Tuple[Tuple[str, str], ...]]:
    """Corta o texto nos inícios dados; o texto anterior vira preâmbulo.

    A linha de início sai do corpo (vira o nome do documento), exceto as de
    ``keep_lines``, que também carregam conteúdo.
    """
    if len(starts) < MIN_DOCUMENTS:
        return None

    def _join(chunk: List[str]) -> str:
        if strip_markdown:
            chunk = _strip_markdown_headings(chunk)
        return "\n".join(chunk).strip()

    documents: List[Tuple[str, str]] = []
    preamble = _join(lines[: starts[0][0]])
    if preamble:
        documents.append((PREAMBLE_NAME, preamble))
    for pos, (start, title) in enumerate(starts):
        end = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        body_start = start if keep_lines and start in keep_lines else start + 1
        body = _join(lines[body_start:end])
        if body:
            documents.append((title, body))
    if sum(1 for name, _body in documents if name != PREAMBLE_NAME) < MIN_DOCUMENTS:
        return None
    return tuple(documents)


def _squash(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def _short_title(line: str, idx: int) -> str:
    words = re.sub(r"[#*_`>\[\]]+", " ", line).split()
    return " ".join(words[:6]) if words else f"{idx}"


__all__ = [
    "DocumentSegmentation",
    "describe_segmentation",
    "detect_documents",
    "segmentation_metadata",
    "segmentation_to_iramuteq",
    "slugify_token",
]
