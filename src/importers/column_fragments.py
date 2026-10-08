"""
Fragmentos de palavras cortadas em PDFs de duas colunas.

Quando o PDF é extraído fora da ordem de leitura, a hifenização de fim de
linha separa as metades da palavra por uma linha em branco e, muitas vezes,
por trechos de outra coluna:

    "... mínima representa pes-"      (fim de parágrafo)
    "público-alvo ..."                (outra coluna)
    "quisa completa, mas ..."         (início de parágrafo)

O reparo comum de hifenização (uma única quebra de linha) não pode colar
esses pedaços. Aqui, com o dicionário do idioma:

1. une a cabeça (última palavra de um parágrafo) à cauda (primeira palavra
   de um dos parágrafos seguintes) quando a união é uma palavra conhecida e
   nenhuma das duas metades é;
2. descarta as metades que sobram, desde que sejam desconhecidas, nunca
   apareçam no meio de um parágrafo e pareçam pedaço de palavra (há palavra
   conhecida que começa com a cabeça ou termina com a cauda).

Nomes próprios (inicial maiúscula), palavras do dicionário e termos que
aparecem normalmente no corpus nunca são tocados.
"""

from __future__ import annotations

import bisect
import re
from collections import Counter
from typing import Any, List, Optional, Tuple

_WORD = re.compile(r"[^\W\d_]+")
_LOOKAHEAD_PARAGRAPHS = 6
_MIN_DROP_LENGTH = 4


class _Dictionary:
    """Consultas de palavra conhecida, prefixo e sufixo sobre o léxico."""

    def __init__(self, lexicon: Any) -> None:
        self.lexicon = lexicon
        words = [w for w in getattr(lexicon, "_entries", {}) if w.isalpha() and len(w) >= 3]
        self.prefixes = sorted(words)
        self.suffixes = sorted(w[::-1] for w in words)

    def known(self, word: str) -> bool:
        try:
            return self.lexicon.lookup(word) is not None or bool(self.lexicon.is_stopword(word))
        except Exception:
            return True  # na dúvida, não mexe

    @staticmethod
    def _has_extension(sorted_words: List[str], stem: str) -> bool:
        idx = bisect.bisect_left(sorted_words, stem)
        while idx < len(sorted_words) and sorted_words[idx].startswith(stem):
            if len(sorted_words[idx]) >= len(stem) + 2:
                return True
            idx += 1
        return False

    def is_word_start(self, head: str) -> bool:
        return self._has_extension(self.prefixes, head)

    def is_word_end(self, tail: str) -> bool:
        return self._has_extension(self.suffixes, tail[::-1])


def _dictionary_for(lexicon: Any) -> _Dictionary:
    cached = getattr(lexicon, "_column_fragment_dictionary", None)
    if cached is None:
        cached = _Dictionary(lexicon)
        try:
            setattr(lexicon, "_column_fragment_dictionary", cached)
        except Exception:
            pass
    return cached


def _is_header(line: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith("****") or stripped.startswith("-*")


def _paragraphs(lines: List[str]) -> List[Tuple[int, int]]:
    """Intervalos (primeira, última) de linhas não vazias entre linhas em branco."""
    spans: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for idx, line in enumerate(lines + [""]):
        if line.strip() and not _is_header(line):
            if start is None:
                start = idx
        else:
            if start is not None:
                spans.append((start, idx - 1))
                start = None
    return spans


def repair_column_fragments(text: str, lexicon: Any) -> Tuple[str, int]:
    """Une ou descarta metades de palavras separadas entre colunas.

    Devolve (texto, número de reparos). Sem léxico, o texto volta igual.
    """
    source = str(text or "")
    if not source or lexicon is None or "\n" not in source:
        return source, 0
    lines = source.split("\n")
    spans = _paragraphs(lines)
    if len(spans) < 2:
        return source, 0

    # Onde cada palavra aparece: na borda de um parágrafo ou no meio dele.
    total: Counter = Counter()
    for line in lines:
        if not _is_header(line):
            total.update(m.group(0) for m in _WORD.finditer(line))

    heads = {}  # índice do parágrafo -> (linha, match)
    tails = {}
    boundary: Counter = Counter()
    for p_idx, (first, last) in enumerate(spans):
        head_matches = list(_WORD.finditer(lines[last]))
        if head_matches:
            m = head_matches[-1]
            if not lines[last][m.end():].strip(" \t-"):
                heads[p_idx] = (last, m)
                boundary[m.group(0)] += 1
        m = _WORD.search(lines[first])
        if m is not None and not lines[first][: m.start()].strip():
            tails[p_idx] = (first, m)
            boundary[m.group(0)] += 1

    dictionary = _dictionary_for(lexicon)
    known_cache: dict = {}

    def known(word: str) -> bool:
        if word not in known_cache:
            known_cache[word] = dictionary.known(word)
        return known_cache[word]

    def stopword(word: str) -> bool:
        try:
            return bool(lexicon.is_stopword(word))
        except Exception:
            return True

    def candidate(word: str) -> bool:
        # Minúscula, só nas bordas de parágrafo e não funcional. Palavras do
        # dicionário podem ser metades ("mento" é "queixo"; "desenvolvi" é verbo).
        return (
            word == word.lower()
            and len(word) >= 2
            and total[word] == boundary[word]
            and not stopword(word)
        )

    edits: dict = {}  # linha -> lista de (início, fim, substituto)
    used_tails = set()
    touched = set()
    merged_halves = set()
    repairs = 0

    # 1) Colar cabeça e cauda quando a união é palavra conhecida.
    for p_idx in sorted(heads):
        line_idx, hm = heads[p_idx]
        head = hm.group(0)
        if not candidate(head):
            continue
        for q_idx in range(p_idx + 1, min(len(spans), p_idx + 1 + _LOOKAHEAD_PARAGRAPHS)):
            if q_idx in used_tails or q_idx not in tails:
                continue
            t_line, tm = tails[q_idx]
            tail = tm.group(0)
            if (t_line, tm.start()) == (line_idx, hm.start()) or not candidate(tail):
                continue
            joined = (head + tail).lower()
            if len(joined) < 5 or not known(joined) or (known(head) and known(tail) and len(joined) < 8):
                continue
            hyphen_end = len(lines[line_idx].rstrip())
            edits.setdefault(line_idx, []).append((hm.start(), hyphen_end, head + tail))
            edits.setdefault(t_line, []).append((tm.start(), tm.end(), ""))
            used_tails.add(q_idx)
            touched.update({(line_idx, hm.start()), (t_line, tm.start())})
            merged_halves.update({head, tail})
            repairs += 1
            break

    def droppable(word: str, looks_like_fragment) -> bool:
        if len(word) < _MIN_DROP_LENGTH or not candidate(word) or not looks_like_fragment(word):
            return False
        # Palavra conhecida só sai se o mesmo pedaço já foi colado em outro ponto.
        return not known(word) or word in merged_halves

    # 2) Descartar as metades que sobraram.
    for p_idx, (line_idx, hm) in heads.items():
        if (line_idx, hm.start()) in touched:
            continue
        if droppable(hm.group(0), dictionary.is_word_start):
            edits.setdefault(line_idx, []).append((hm.start(), len(lines[line_idx].rstrip()), ""))
            touched.add((line_idx, hm.start()))
            repairs += 1
    for q_idx, (t_line, tm) in tails.items():
        if q_idx in used_tails or (t_line, tm.start()) in touched:
            continue
        if droppable(tm.group(0), dictionary.is_word_end):
            edits.setdefault(t_line, []).append((tm.start(), tm.end(), ""))
            touched.add((t_line, tm.start()))
            repairs += 1

    if not repairs:
        return source, 0
    for line_idx, changes in edits.items():
        line = lines[line_idx]
        for start, end, replacement in sorted(changes, reverse=True):
            line = line[:start] + replacement + line[end:]
        lines[line_idx] = line.strip(" \t") if line.strip() else ""
    return "\n".join(lines), repairs


__all__ = ["repair_column_fragments"]
