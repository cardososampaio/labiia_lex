"""
Associações de palavras-chave (colocados de termos focais).

A pessoa escolhe de 1 a 6 termos focais; para cada um, a análise lista os
termos que aparecem nos mesmos segmentos (UCEs) mais do que o esperado pelo
acaso, ordenados pela razão de verossimilhança G² de Dunning (log-likelihood),
medida padrão de colocação em linguística de corpus.

Saídas:
- gráfico de barras por termo focal (como em Silge & Robinson, *Text Mining
  with R*, cap. 4);
- rede centrada em cada termo focal, com os colocados mais fortes mais perto
  (como no GraphColl do #LancsBox);
- tabela de associações e trechos do corpus em que termo focal e colocado
  aparecem juntos.

Substitui o antigo Heatmap Associativo, cujo gráfico principal (correlação
entre proporções de tópicos que somam 1) era enviesado por construção.
"""

from __future__ import annotations

import csv
import json
import math
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.analysis.semantic_contracts import ArtifactManifest, BaseSemanticParams, BaseSemanticResult, SemanticAnalysisError
from src.analysis.semantic_text_base import SemanticTextBundle
from src.core.chart_theme import ggplot_hue, save_figure
from src.core.corpus import Corpus

MAX_FOCAL_TERMS = 6


@dataclass(slots=True, kw_only=True)
class KeywordAssociationsParams(BaseSemanticParams):
    """Parâmetros das associações de palavras-chave."""

    # Termos focais separados por vírgula; vazio = os 4 termos mais frequentes.
    focal_terms: str = ""
    top_n: int = 12
    min_joint: int = 3
    min_freq: int = 2
    use_lemmas: bool = True
    examples_per_pair: int = 2


@dataclass(slots=True, kw_only=True)
class Collocate:
    focal: str
    term: str
    log_likelihood: float
    joint: int
    focal_segments: int
    term_segments: int

    @property
    def share_of_focal(self) -> float:
        return self.joint / self.focal_segments if self.focal_segments else 0.0


@dataclass(slots=True, kw_only=True)
class KeywordAssociationsResult(BaseSemanticResult):
    """Resultado das associações de palavras-chave."""

    bars_image_path: Path
    network_image_path: Path
    associations_csv_path: Path
    examples_csv_path: Path
    summary_json_path: Path
    focal_terms: List[str] = field(default_factory=list)
    missing_terms: List[str] = field(default_factory=list)
    collocates: Dict[str, List[Collocate]] = field(default_factory=dict)

    def primary_image_path(self) -> Optional[Path]:
        return self.bars_image_path

    def primary_table_path(self) -> Optional[Path]:
        return self.associations_csv_path

    def artifact_manifest(self) -> ArtifactManifest:
        return ArtifactManifest(
            primary_image=self.bars_image_path,
            primary_table=self.associations_csv_path,
            summary_json=self.summary_json_path,
            secondary_images=[self.network_image_path],
            secondary_tables=[self.examples_csv_path],
        )


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", str(value or "").strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def parse_focal_terms(raw: Any) -> List[str]:
    """Aceita "a, b; c" ou lista; remove vazios e duplicados, até 6 termos."""
    if isinstance(raw, (list, tuple)):
        items = [str(item) for item in raw]
    else:
        items = str(raw or "").replace(";", ",").replace("\n", ",").split(",")
    seen: List[str] = []
    for item in items:
        term = item.strip().lower()
        if term and term not in seen:
            seen.append(term)
    return seen[:MAX_FOCAL_TERMS]


def dunning_log_likelihood(joint: int, focal_only: int, term_only: int, neither: int) -> float:
    """G² de Dunning para a tabela 2×2 de presença em segmentos."""
    total = joint + focal_only + term_only + neither
    if total <= 0:
        return 0.0

    def part(observed: float, expected: float) -> float:
        return observed * math.log(observed / expected) if observed > 0 and expected > 0 else 0.0

    row_focal = joint + focal_only
    row_other = term_only + neither
    col_term = joint + term_only
    col_other = focal_only + neither
    return 2.0 * (
        part(joint, row_focal * col_term / total)
        + part(focal_only, row_focal * col_other / total)
        + part(term_only, row_other * col_term / total)
        + part(neither, row_other * col_other / total)
    )


def rank_collocates(
    segments: Sequence[set],
    focal: str,
    *,
    top_n: int,
    min_joint: int,
) -> List[Collocate]:
    """Colocados com associação positiva ao termo focal, por G² decrescente."""
    total = len(segments)
    doc_freq = Counter(term for segment in segments for term in segment)
    with_focal = [segment for segment in segments if focal in segment]
    n_focal = len(with_focal)
    if n_focal == 0:
        return []
    joint_counts = Counter(term for segment in with_focal for term in segment if term != focal)
    ranked: List[Collocate] = []
    for term, joint in joint_counts.items():
        if joint < min_joint:
            continue
        n_term = doc_freq[term]
        # Só atração: proporção do termo nos segmentos do foco acima da geral.
        if joint / n_focal <= n_term / total:
            continue
        g2 = dunning_log_likelihood(joint, n_focal - joint, n_term - joint, total - n_focal - n_term + joint)
        ranked.append(Collocate(
            focal=focal, term=term, log_likelihood=g2, joint=joint,
            focal_segments=n_focal, term_segments=n_term,
        ))
    ranked.sort(key=lambda item: (-item.log_likelihood, -item.joint, item.term))
    return ranked[: max(1, int(top_n))]


class KeywordAssociationsAnalysis:
    """Orquestrador das associações de palavras-chave."""

    def run(self, corpus: Corpus, output_dir: Path, params: KeywordAssociationsParams) -> KeywordAssociationsResult:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        bundle = SemanticTextBundle.from_corpus(
            corpus,
            min_freq=params.min_freq,
            use_lemmas=params.use_lemmas,
            max_features=100_000,
        )
        vocabulary = set(bundle.vocabulary)
        token_lists = bundle.get_segment_tokens(use_lemmas=params.use_lemmas)
        segments = [set(tokens) & vocabulary for tokens in token_lists]
        texts = [segment.text for segment in bundle.segments]
        if len(segments) < 2 or len(vocabulary) < 2:
            raise SemanticAnalysisError(
                "Corpus insuficiente.",
                "As associações precisam de pelo menos 2 segmentos com vocabulário de conteúdo.",
                "Use um corpus maior ou reduza a frequência mínima.",
            )

        requested = parse_focal_terms(params.focal_terms)
        frequency = Counter(term for segment in segments for term in segment)
        if not requested:
            requested = [term for term, _count in frequency.most_common(4)]
        folded_vocab: Dict[str, str] = {}
        for term in sorted(vocabulary, key=lambda value: -frequency[value]):
            folded_vocab.setdefault(_fold(term), term)
        lexicon = getattr(corpus, "lexicon", None)
        focal_terms: List[str] = []
        missing: List[str] = []
        for term in requested:
            match = term if term in vocabulary else folded_vocab.get(_fold(term))
            if not match and params.use_lemmas and lexicon is not None:
                # A análise trabalha com lemas: "dados" vira "dado".
                try:
                    entry = lexicon.lookup(term)
                except Exception:
                    entry = None
                lemma = str(entry[0]).strip().lower() if entry else ""
                if lemma:
                    match = lemma if lemma in vocabulary else folded_vocab.get(_fold(lemma))
            if match and match not in focal_terms:
                focal_terms.append(match)
            elif not match:
                missing.append(term)
        if not focal_terms:
            raise SemanticAnalysisError(
                "Termos focais não encontrados.",
                f"Nenhum dos termos ({', '.join(requested)}) aparece no vocabulário analisado.",
                "Confira a grafia, use a forma de dicionário (ex.: 'dado' em vez de 'dados') ou reduza a frequência mínima.",
            )

        collocates = {
            focal: rank_collocates(segments, focal, top_n=params.top_n, min_joint=params.min_joint)
            for focal in focal_terms
        }

        associations_csv = output_dir / "keyword_associations.csv"
        examples_csv = output_dir / "keyword_association_examples.csv"
        bars_png = output_dir / "keyword_associations_bars.png"
        network_png = output_dir / "keyword_associations_network.png"
        summary_json = output_dir / "keyword_associations_summary.json"

        _write_associations_csv(associations_csv, collocates)
        _write_examples_csv(examples_csv, collocates, segments, texts, params.examples_per_pair)
        colors = ggplot_hue(len(focal_terms))
        _write_bars_plot(bars_png, focal_terms, collocates, colors)
        _write_network_plot(network_png, focal_terms, collocates, colors)
        summary_json.write_text(json.dumps({
            "analysis_type": "keyword_associations",
            "measure": "log_likelihood_dunning",
            "unit": "segmento (UCE)",
            "n_segments": len(segments),
            "focal_terms": focal_terms,
            "missing_terms": missing,
            "min_joint": int(params.min_joint),
            "collocates": {
                focal: [
                    {"term": c.term, "log_likelihood": round(c.log_likelihood, 4), "joint": c.joint}
                    for c in items
                ]
                for focal, items in collocates.items()
            },
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        return KeywordAssociationsResult(
            analysis_type="keyword_associations",
            output_dir=output_dir,
            bars_image_path=bars_png,
            network_image_path=network_png,
            associations_csv_path=associations_csv,
            examples_csv_path=examples_csv,
            summary_json_path=summary_json,
            focal_terms=focal_terms,
            missing_terms=missing,
            collocates=collocates,
        )


def _write_associations_csv(path: Path, collocates: Dict[str, List[Collocate]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow([
            "termo_focal", "posicao", "colocado", "log_likelihood", "segmentos_juntos",
            "segmentos_foco", "segmentos_colocado", "pct_dos_segmentos_do_foco",
        ])
        for focal, items in collocates.items():
            for rank, item in enumerate(items, start=1):
                writer.writerow([
                    focal, rank, item.term, f"{item.log_likelihood:.4f}", item.joint,
                    item.focal_segments, item.term_segments, f"{100 * item.share_of_focal:.1f}",
                ])


def _write_examples_csv(
    path: Path,
    collocates: Dict[str, List[Collocate]],
    segments: Sequence[set],
    texts: Sequence[str],
    per_pair: int,
) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["termo_focal", "colocado", "trecho"])
        for focal, items in collocates.items():
            for item in items:
                shown = 0
                for terms, text in zip(segments, texts):
                    if focal in terms and item.term in terms:
                        writer.writerow([focal, item.term, " ".join(str(text).split())[:400]])
                        shown += 1
                        if shown >= max(1, int(per_pair)):
                            break


def _grid(n: int) -> Tuple[int, int]:
    cols = 1 if n == 1 else 2 if n <= 4 else 3
    return math.ceil(n / cols), cols


def _write_bars_plot(path: Path, focal_terms: List[str], collocates: Dict[str, List[Collocate]], colors) -> None:
    rows, cols = _grid(len(focal_terms))
    fig, axes = plt.subplots(rows, cols, figsize=(6.2 * cols, 4.6 * rows), squeeze=False)
    for idx, ax in enumerate(axes.ravel()):
        if idx >= len(focal_terms):
            ax.axis("off")
            continue
        focal = focal_terms[idx]
        items = collocates.get(focal, [])
        color = colors[idx]
        if not items:
            ax.text(0.5, 0.5, f"Sem colocados para «{focal}»\ncom os limites atuais", ha="center", va="center", fontsize=12)
            ax.axis("off")
            continue
        terms = [item.term for item in items][::-1]
        scores = [item.log_likelihood for item in items][::-1]
        joints = [item.joint for item in items][::-1]
        ax.barh(terms, scores, color=color, alpha=0.9)
        for y, (score, joint) in enumerate(zip(scores, joints)):
            ax.text(score, y, f"  {joint}×", va="center", fontsize=10, color="#333333")
        ax.set_title(f"«{focal}»  ({items[0].focal_segments} segmentos)", fontsize=14, fontweight="bold", color=color)
        ax.tick_params(axis="y", labelsize=12)
        ax.tick_params(axis="x", labelsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlabel("força da associação (log-likelihood)", fontsize=10)
        ax.set_xlim(0, max(scores) * 1.18)
    fig.suptitle("Associações de palavras-chave", fontsize=16, fontweight="bold")
    fig.text(0.5, 0.005, "n× = segmentos em que termo focal e colocado aparecem juntos", ha="center", fontsize=10, color="#555555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    save_figure(fig, path)


def _write_network_plot(path: Path, focal_terms: List[str], collocates: Dict[str, List[Collocate]], colors) -> None:
    rows, cols = _grid(len(focal_terms))
    fig, axes = plt.subplots(rows, cols, figsize=(7.0 * cols, 6.6 * rows), squeeze=False)
    for idx, ax in enumerate(axes.ravel()):
        ax.axis("off")
        if idx >= len(focal_terms):
            continue
        focal = focal_terms[idx]
        items = collocates.get(focal, [])
        color = colors[idx]
        ax.set_xlim(-1.45, 1.45)
        ax.set_ylim(-1.3, 1.3)
        ax.set_aspect("equal")
        if items:
            g_max = max(item.log_likelihood for item in items) or 1.0
            j_max = max(item.joint for item in items) or 1
            n = len(items)
            for rank, item in enumerate(items):
                strength = item.log_likelihood / g_max
                # Mais forte = mais perto; ângulos espalhados e raio alternado
                # para que rótulos vizinhos não se encostem.
                angle = 2 * math.pi * rank / n + math.pi / 2
                dist = 0.55 + 0.55 * (1 - strength) + (0.12 if rank % 2 else 0.0)
                x, y = dist * math.cos(angle), dist * math.sin(angle)
                ax.plot([0, x], [0, y], color=color, alpha=0.25 + 0.6 * strength,
                        linewidth=0.8 + 4.0 * strength, zorder=1)
                ax.text(x, y, item.term, ha="center", va="center", fontsize=10 + 7 * item.joint / j_max,
                        color="#151515", zorder=3,
                        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=color, lw=0.9))
        ax.text(0, 0, focal, ha="center", va="center", fontsize=18, fontweight="bold", color="white", zorder=4,
                bbox=dict(boxstyle="round,pad=0.5", fc=color, ec="none"))
    fig.suptitle("Colocados por termo focal", fontsize=16, fontweight="bold")
    fig.text(0.5, 0.005, "Mais perto e linha mais grossa = associação mais forte; rótulo maior = mais segmentos em comum",
             ha="center", fontsize=10, color="#555555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    save_figure(fig, path)


__all__ = [
    "Collocate",
    "KeywordAssociationsAnalysis",
    "KeywordAssociationsParams",
    "KeywordAssociationsResult",
    "dunning_log_likelihood",
    "parse_focal_terms",
    "rank_collocates",
]
