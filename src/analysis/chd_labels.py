"""Rótulos sugeridos para as classes da CHD.

Cada classe da CHD já tem seu perfil lexical ordenado por qui². O rótulo
sugerido são os termos positivos de maior qui² que passam pelo mesmo filtro
visual das demais análises (sem stopwords, romanos ou fragmentos web). É um
ponto de partida para a interpretação, não um nome definitivo do tema.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from ..core.stopword_policy import is_visual_content_term


def suggest_class_label(rows: Iterable[Sequence[Any]], *, n_terms: int = 3, lexicon: Any = None) -> str:
    """Rótulo "a / b / c" com os termos positivos de maior qui² da classe.

    ``rows`` segue o formato dos perfis da CHD: (palavra, chi2, freq, %, sinal).
    """
    candidates: List[tuple[float, str]] = []
    for row in rows:
        if len(row) < 2:
            continue
        word = str(row[0]).strip()
        sign = str(row[4]).strip() if len(row) > 4 else "+"
        try:
            chi2 = float(row[1])
        except (TypeError, ValueError):
            continue
        if sign == "-" or chi2 <= 0 or not word:
            continue
        if not is_visual_content_term(word, lexicon=lexicon):
            continue
        candidates.append((chi2, word))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return " / ".join(word for _chi2, word in candidates[: max(1, int(n_terms))])


def suggest_class_labels(
    profiles: Mapping[Any, Iterable[Sequence[Any]]],
    *,
    n_terms: int = 3,
    lexicon: Any = None,
) -> Dict[int, str]:
    """Rótulo sugerido para cada classe (chave inteira)."""
    labels: Dict[int, str] = {}
    for class_id, rows in (profiles or {}).items():
        try:
            key = int(class_id)
        except (TypeError, ValueError):
            continue
        labels[key] = suggest_class_label(list(rows or []), n_terms=n_terms, lexicon=lexicon)
    return labels


def write_class_labels_csv(
    path: Path,
    profiles: Mapping[Any, Iterable[Sequence[Any]]],
    class_sizes: Optional[Mapping[Any, int]] = None,
    *,
    lexicon: Any = None,
) -> Path:
    """Grava classe, tamanho, rótulo sugerido e os 10 termos de maior qui²."""
    class_sizes = class_sizes or {}
    path = Path(path)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["classe", "n_segmentos", "rotulo_sugerido", "termos_principais"])
        for class_id in sorted(profiles or {}, key=lambda value: int(value)):
            rows = list(profiles[class_id] or [])
            top_terms = suggest_class_label(rows, n_terms=10, lexicon=lexicon).replace(" / ", ", ")
            writer.writerow([
                int(class_id),
                int(class_sizes.get(class_id, class_sizes.get(int(class_id), 0)) or 0),
                suggest_class_label(rows, lexicon=lexicon),
                top_terms,
            ])
    return path


__all__ = ["suggest_class_label", "suggest_class_labels", "write_class_labels_csv"]
