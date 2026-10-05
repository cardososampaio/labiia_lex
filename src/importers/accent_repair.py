"""
Reparo de acentos soltos deixados por extração de PDF.

PDFs gerados por LaTeX costumam ser extraídos com o acento como caractere
separado, ANTES da letra e muitas vezes depois de um espaço:

    "cen ́ario"         -> "cenário"
    "Recomenda ̧c ̃oes"  -> "Recomendações"
    "Intelig ˆencia"    -> "Inteligência"
    "uso  ́etico"        -> "uso ético"
    "`a Reitoria"       -> "à Reitoria"

Sem reparo, o tokenizador corta a palavra no acento ("acad" + "emica") e
os fragmentos poluem CHD, AFC e demais análises. Texto já composto
corretamente não é alterado (apenas normalizado em NFC).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Tuple

# Acentos "de espaçamento" (caracteres próprios) -> acento combinante.
_SPACING_TO_COMBINING = {
    "ˆ": "̂",  # ˆ circunflexo
    "˜": "̃",  # ˜ til
    "´": "́",  # ´ agudo
    "¨": "̈",  # ¨ trema
    "ˇ": "̌",  # ˇ caron
    "¸": "̧",  # ¸ cedilha
}
_MARKS = "".join(_SPACING_TO_COMBINING) + "̀-ͯ"

# Um espaço opcional, o acento e a letra que ele modifica. A letra anterior
# (opcional) indica se o acento estava no meio da palavra.
_DETACHED = re.compile(
    rf"(?P<prev>[^\W\d_])?(?P<space>[ \t]?)(?P<mark>[{_MARKS}])(?P<letter>[A-Za-zı])"
)
# LaTeX acentua o "i" sem pingo ("cr ́ıtico"); a base correta é "i".
_BASE_LETTER = {"ı": "i"}
# Crase LaTeX: "`a" / "`as" como palavra, nunca dentro de `código`.
_GRAVE_A = re.compile(r"(?<![\w`])`(?P<a>[aA])(?P<s>[sS]?)(?![\w`])")


def repair_detached_accents(text: str) -> Tuple[str, int]:
    """Recompõe acentos soltos; devolve (texto, número de reparos)."""
    source = str(text or "")
    if not source:
        return source, 0
    repairs = 0

    def _compose(match: re.Match) -> str:
        nonlocal repairs
        mark = match.group("mark")
        combining = _SPACING_TO_COMBINING.get(mark, mark)
        letter = _BASE_LETTER.get(match.group("letter"), match.group("letter"))
        composed = unicodedata.normalize("NFC", letter + combining)
        if len(composed) != 1:
            # Combinação inexistente (ex.: acento sobre consoante qualquer):
            # mantém o original para não inventar caracteres.
            return match.group(0)
        repairs += 1
        prev = match.group("prev") or ""
        # No meio da palavra o espaço é artefato; no início ("uso  ́etico")
        # não há letra antes e o espaço que separa as palavras já veio antes.
        return f"{prev}{composed}"

    repaired = _DETACHED.sub(_compose, source)

    def _grave(match: re.Match) -> str:
        nonlocal repairs
        repairs += 1
        a = "à" if match.group("a") == "a" else "À"
        return a + match.group("s")

    repaired = _GRAVE_A.sub(_grave, repaired)
    if repairs:
        repaired = unicodedata.normalize("NFC", repaired)
    return repaired, repairs


# Hifenização de fim de linha: "implementa-\nção" -> "implementação".
# Só une através de UMA quebra de linha e quando a continuação começa em
# minúscula; linha em branco no meio costuma ser quebra de página com texto
# perdido ("pes-\n\nadulter"), que não deve ser colado.
_LINE_HYPHEN = re.compile(r"(?P<head>[^\W\d_]{2,})-[ \t]*\n[ \t]*(?P<tail>[a-zà-öø-ÿ]{2,})")


def repair_line_hyphenation(text: str) -> Tuple[str, int]:
    """Desfaz hifenização de fim de linha; devolve (texto, número de uniões)."""
    source = str(text or "")
    count = 0

    def _join(match: re.Match) -> str:
        nonlocal count
        count += 1
        return match.group("head") + match.group("tail")

    return _LINE_HYPHEN.sub(_join, source), count


# Links e caminhos de arquivo não são texto do corpus: viram tokens como
# "cardo" (de file:///C:/Users/cardo/...) ou "c3", "a7", "a3o" (acentos
# codificados em URL, "%C3%A7%C3%A3o"). São removidos antes da tokenização.
_LINK_OR_PATH = re.compile(
    r"(?:\b(?:https?|ftp|file)://|\bwww\.)[^\s<>()\[\]{}\"']+"
    r"|\b[A-Za-z]:[\\/][^\s<>()\[\]{}\"']+"
    # Restos de caminho após um espaço no nome da pasta ("Ensino Superior/
    # Normas/...") e qualquer trecho com acento codificado em URL (%C3%A7).
    r"|[^\s<>()\[\]{}\"']*%[0-9A-Fa-f]{2}[^\s<>()\[\]{}\"']*"
    r"|(?:[\w.\-]*[^\W\d_][\w.\-]*/){2,}[\w.\-]*"  # segmentos com letra: datas 12/03/2024 ficam
)


def strip_links_and_paths(text: str) -> Tuple[str, int]:
    """Remove URLs e caminhos de arquivo; devolve (texto, número de remoções)."""
    source = str(text or "")
    count = 0

    def _drop(_match: re.Match) -> str:
        nonlocal count
        count += 1
        return " "

    return _LINK_OR_PATH.sub(_drop, source), count


def repair_extraction_artifacts(text: str) -> Tuple[str, int]:
    """Acentos soltos, hifenização de fim de linha e links/caminhos, nessa ordem."""
    repaired, accents = repair_detached_accents(text)
    repaired, hyphens = repair_line_hyphenation(repaired)
    repaired, links = strip_links_and_paths(repaired)
    return repaired, accents + hyphens + links


__all__ = [
    "repair_detached_accents",
    "repair_extraction_artifacts",
    "repair_line_hyphenation",
    "strip_links_and_paths",
]
