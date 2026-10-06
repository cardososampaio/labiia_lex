"""Mapa de distância entre tópicos do LDA (método LDAvis, Sievert e Shirley, 2014).

Calcula, a partir de phi (tópico x termo), theta (documento x tópico), do
tamanho dos documentos e da frequência dos termos:

- a posição de cada tópico: distância de Jensen-Shannon entre as linhas de
  phi, projetada em 2D por escalonamento multidimensional clássico (PCoA);
- o tamanho de cada tópico: proporção dos tokens do corpus atribuída a ele;
- a saliência geral dos termos e, por tópico, os termos candidatos para a
  relevância ``lambda * log(phi) + (1 - lambda) * log(phi / p(termo))``.

As mesmas quantidades alimentam a figura estática (PNG) e a página interativa
(HTML autocontido, sem bibliotecas externas).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from ..core.chart_theme import CHD_CLASS_PALETTE

_EPS = 1e-12
DEFAULT_LAMBDA = 0.6
SALIENT_TERMS = 30
CANDIDATES_PER_TOPIC = 60
_HTML_TEMPLATE = Path(__file__).resolve().parents[2] / "resources" / "interactive_explorer" / "intertopic.html"


def topic_term_matrix(model_result: Any, vocabulary: Sequence[str], dtm: Any = None) -> np.ndarray:
    """Return phi (K x V) aligned with ``vocabulary``, rows summing to 1.

    Usa a matriz completa do modelo quando existe; senão, os pesos de
    ``topic_terms`` (completos no backend R). Se os termos vierem truncados,
    estima phi pelas contagens esperadas ``theta' x DTM``.
    """
    n_topics = int(getattr(model_result, "n_topics", 0) or 0)
    vocab_index = {str(term): idx for idx, term in enumerate(vocabulary)}
    n_terms = len(vocab_index)
    matrix = getattr(model_result, "topic_word_matrix", None)
    if matrix is not None:
        phi = np.asarray(matrix, dtype=float)
        if phi.shape == (n_topics, n_terms):
            return _normalize_rows(phi)
    phi = np.zeros((n_topics, n_terms), dtype=float)
    covered = 0
    for topic in getattr(model_result, "topic_terms", []) or []:
        k = int(getattr(topic, "topic_id", -1))
        if not 0 <= k < n_topics:
            continue
        for term, weight in getattr(topic, "terms", []) or []:
            idx = vocab_index.get(str(term))
            if idx is not None:
                phi[k, idx] = max(0.0, float(weight))
                covered += 1
    if covered >= 0.9 * n_topics * n_terms or dtm is None:
        return _normalize_rows(phi)
    theta = np.asarray(getattr(model_result, "doc_topic_matrix", np.empty((0, n_topics))), dtype=float)
    if theta.shape[0] != dtm.shape[0] or theta.shape[1] != n_topics:
        return _normalize_rows(phi)
    expected = np.asarray((dtm.T @ theta).T, dtype=float) + 0.01
    return _normalize_rows(expected)


def _normalize_rows(matrix: np.ndarray) -> np.ndarray:
    matrix = np.clip(np.asarray(matrix, dtype=float), 0.0, None)
    sums = matrix.sum(axis=1, keepdims=True)
    uniform = np.full_like(matrix, 1.0 / max(1, matrix.shape[1]))
    return np.where(sums > 0, matrix / np.where(sums > 0, sums, 1.0), uniform)


def _jensen_shannon(phi: np.ndarray) -> np.ndarray:
    k = phi.shape[0]
    dist = np.zeros((k, k), dtype=float)
    safe = np.clip(phi, _EPS, None)
    for i in range(k):
        for j in range(i + 1, k):
            m = 0.5 * (safe[i] + safe[j])
            value = 0.5 * float(np.sum(safe[i] * np.log(safe[i] / m))) + 0.5 * float(np.sum(safe[j] * np.log(safe[j] / m)))
            dist[i, j] = dist[j, i] = max(0.0, value)
    return dist


def _classical_mds(dist: np.ndarray) -> np.ndarray:
    """PCoA em 2D (equivalente ao ``jsPCA`` do LDAvis)."""
    k = dist.shape[0]
    if k == 1:
        return np.zeros((1, 2))
    if k == 2:
        half = float(dist[0, 1]) / 2.0
        return np.array([[-half, 0.0], [half, 0.0]])
    centering = np.eye(k) - np.ones((k, k)) / k
    b = -0.5 * centering @ (dist ** 2) @ centering
    values, vectors = np.linalg.eigh(b)
    order = np.argsort(values)[::-1][:2]
    coords = vectors[:, order] * np.sqrt(np.clip(values[order], 0.0, None))
    for axis in range(coords.shape[1]):
        # Sinal determinístico: o tópico de maior |coordenada| fica no lado positivo.
        pivot = int(np.argmax(np.abs(coords[:, axis])))
        if coords[pivot, axis] < 0:
            coords[:, axis] *= -1
    return coords


def compute_intertopic(
    phi: np.ndarray,
    theta: np.ndarray,
    doc_lengths: Sequence[float],
    term_frequency: Sequence[float],
    vocabulary: Sequence[str],
    topic_labels: Sequence[str],
    *,
    salient_terms: int = SALIENT_TERMS,
    candidates_per_topic: int = CANDIDATES_PER_TOPIC,
) -> Dict[str, Any]:
    phi = _normalize_rows(phi)
    n_topics, n_terms = phi.shape
    theta = np.asarray(theta, dtype=float)
    lengths = np.asarray(doc_lengths, dtype=float)
    if theta.shape == (lengths.shape[0], n_topics) and lengths.sum() > 0:
        topic_frequency = theta.T @ lengths
    else:
        topic_frequency = theta.mean(axis=0) if theta.size else np.ones(n_topics)
    topic_frequency = np.clip(np.asarray(topic_frequency, dtype=float), _EPS, None)
    topic_proportion = topic_frequency / topic_frequency.sum()

    term_freq = np.clip(np.asarray(term_frequency, dtype=float), 0.0, None)
    if term_freq.shape[0] != n_terms or term_freq.sum() <= 0:
        term_freq = (phi * topic_frequency[:, None]).sum(axis=0)
    term_proportion = term_freq / max(term_freq.sum(), _EPS)

    # Frequência estimada do termo em cada tópico, reescalada para que a soma
    # por termo reproduza a frequência observada (como no LDAvis).
    term_topic = phi * topic_frequency[:, None]
    column = term_topic.sum(axis=0)
    term_topic = term_topic * np.divide(term_freq, column, out=np.zeros_like(column), where=column > 0)

    topic_given_term = np.divide(term_topic, term_topic.sum(axis=0, keepdims=True),
                                 out=np.zeros_like(term_topic), where=term_topic.sum(axis=0, keepdims=True) > 0)
    ratio = np.divide(topic_given_term, topic_proportion[:, None], out=np.ones_like(topic_given_term),
                      where=topic_given_term > 0)
    distinctiveness = np.sum(topic_given_term * np.log(np.clip(ratio, _EPS, None)), axis=0)
    saliency = term_proportion * distinctiveness

    coords = _classical_mds(_jensen_shannon(phi))
    lift = phi / np.clip(term_proportion[None, :], _EPS, None)

    selected: set[int] = set(int(i) for i in np.argsort(saliency)[::-1][:salient_terms] if term_freq[i] > 0)
    candidates: List[List[int]] = []
    for k in range(n_topics):
        by_phi = np.argsort(phi[k])[::-1][:candidates_per_topic]
        # Lift só entre termos com presença real no tópico para evitar raridades.
        present = np.where(term_topic[k] >= 2.0)[0]
        by_lift = present[np.argsort(lift[k, present])[::-1][:candidates_per_topic]] if present.size else np.array([], dtype=int)
        chosen = sorted({int(i) for i in by_phi} | {int(i) for i in by_lift})
        candidates.append(chosen)
        selected.update(chosen)

    term_ids = sorted(selected)
    position = {idx: n for n, idx in enumerate(term_ids)}
    terms_payload = [
        {
            "term": str(vocabulary[idx]),
            "freq": round(float(term_freq[idx]), 3),
            "p": float(term_proportion[idx]),
            "saliency": float(saliency[idx]),
            "by_topic": [round(float(term_topic[k, idx]), 3) for k in range(n_topics)],
        }
        for idx in term_ids
    ]
    topics_payload = [
        {
            "id": k + 1,
            "label": str(topic_labels[k]) if k < len(topic_labels) else f"Tópico {k + 1}",
            "x": float(coords[k, 0]),
            "y": float(coords[k, 1]) if coords.shape[1] > 1 else 0.0,
            "proportion": float(topic_proportion[k]),
            "terms": [[position[idx], float(phi[k, idx])] for idx in candidates[k]],
        }
        for k in range(n_topics)
    ]
    salient = sorted((position[i] for i in selected if i in position),
                     key=lambda n: -terms_payload[n]["saliency"])[:salient_terms]
    return {
        "schema": "labiialex.lda_intertopic.v1",
        "method": "LDAvis (Sievert e Shirley, 2014): distância de Jensen-Shannon + PCoA",
        "lambda_default": DEFAULT_LAMBDA,
        "n_tokens": round(float(term_freq.sum()), 1),
        "topics": topics_payload,
        "terms": terms_payload,
        "salient": salient,
    }


def relevance_ranking(data: Dict[str, Any], topic_index: int, lam: float, top_n: int = SALIENT_TERMS) -> List[str]:
    """Mesma ordenação que a página interativa usa (útil para testes e PNG)."""
    topic = data["topics"][topic_index]
    scored = []
    for term_pos, phi_value in topic["terms"]:
        p = max(float(data["terms"][term_pos]["p"]), _EPS)
        phi_value = max(float(phi_value), _EPS)
        scored.append((lam * math.log(phi_value) + (1.0 - lam) * math.log(phi_value / p), term_pos))
    scored.sort(key=lambda item: (-item[0], data["terms"][item[1]]["term"]))
    return [data["terms"][pos]["term"] for _score, pos in scored[:top_n]]


def write_intertopic_json(data: Dict[str, Any], path: Path) -> Path:
    path = Path(path)
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return path


def write_intertopic_png(data: Dict[str, Any], path: Path) -> Optional[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker  # noqa: F401  (formatador com vírgula decimal)

    topics = data.get("topics") or []
    if not topics:
        return None
    xs = np.array([t["x"] for t in topics], dtype=float)
    ys = np.array([t["y"] for t in topics], dtype=float)
    props = np.array([t["proportion"] for t in topics], dtype=float)
    span = max(float(np.ptp(xs)) if xs.size else 0.0, float(np.ptp(ys)) if ys.size else 0.0, 1e-6)
    # Área proporcional à prevalência; o maior círculo ocupa ~1/6 do campo.
    radii = np.sqrt(props / max(props.max(), _EPS)) * span / 6.0

    fig, ax = plt.subplots(figsize=(9, 8), dpi=150)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.axhline(0, color="#9AA0A6", lw=0.8, zorder=0)
    ax.axvline(0, color="#9AA0A6", lw=0.8, zorder=0)
    fill, edge = CHD_CLASS_PALETTE[4], "#0B4F7D"
    for topic, x, y, r in zip(topics, xs, ys, radii):
        ax.add_patch(plt.Circle((x, y), r, facecolor=fill, alpha=0.28, edgecolor=edge, lw=1.2, zorder=2))
        ax.text(x, y, str(topic["id"]), ha="center", va="bottom", fontsize=13, fontweight="bold", color="#1A1A1A", zorder=3)
        # Sem interação no PNG: os 3 termos do rótulo ficam sob o número.
        ax.text(x, y, "\n".join(str(topic.get("label", "")).split(" / ")[:3]), ha="center", va="top",
                fontsize=8.5, color="#1A1A1A", zorder=3, linespacing=1.1)
    pad = float(radii.max()) * 1.15 + span * 0.05
    ax.set_xlim(xs.min() - pad, xs.max() + pad)
    ax.set_ylim(ys.min() - pad, ys.max() + pad)
    ax.set_aspect("equal")
    ax.set_xlabel("CP1", fontsize=12)
    ax.set_ylabel("CP2", fontsize=12)
    ax.tick_params(labelsize=9, colors="#5F6368")
    comma = matplotlib.ticker.FuncFormatter(lambda v, _pos: f"{v:.2f}".replace(".", ","))
    ax.xaxis.set_major_formatter(comma)
    ax.yaxis.set_major_formatter(comma)
    for spine in ax.spines.values():
        spine.set_color("#C8CCD0")
    ax.set_title("Mapa de distância entre tópicos", fontsize=15, fontweight="bold", loc="left", color="#1A1A1A")
    fig.text(0.01, 0.01,
             "Distância de Jensen-Shannon entre tópicos projetada em 2D (PCoA). Área do círculo = proporção dos tokens.",
             fontsize=9, color="#5F6368")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return Path(path)


def render_intertopic_html(data: Dict[str, Any], *, can_open_network: bool = False,
                           template_path: Optional[Path] = None) -> str:
    template = Path(template_path or _HTML_TEMPLATE).read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    html = template.replace("__INTERTOPIC_JSON__", payload)
    html = html.replace("__CAN_OPEN_NETWORK__", "true" if can_open_network else "false")
    if "__INTERTOPIC_JSON__" in html:
        raise ValueError("modelo HTML do mapa de tópicos está incompleto")
    return html


def write_intertopic_html(data: Dict[str, Any], path: Path) -> Path:
    path = Path(path)
    path.write_text(render_intertopic_html(data), encoding="utf-8")
    return path


__all__ = [
    "compute_intertopic",
    "relevance_ranking",
    "render_intertopic_html",
    "topic_term_matrix",
    "write_intertopic_html",
    "write_intertopic_json",
    "write_intertopic_png",
]
