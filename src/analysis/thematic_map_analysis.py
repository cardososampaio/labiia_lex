"""Thematic map from prepared multiword expressions and association communities."""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.analysis.association_metrics import AssociationPair, build_cooccurrence_matrix, compute_ppmi, rank_association_pairs
from src.analysis.semantic_contracts import ArtifactManifest, BaseSemanticParams, BaseSemanticResult, SemanticAnalysisError
from src.analysis.extractive_summary import (
    community_targets_from_rows,
    rank_representative_sentences,
    sentences_from_bundle,
    write_representative_sentences_csv,
)
from src.analysis.semantic_graph_exports import GraphEdge, GraphNode, write_edges_csv, write_nodes_csv
from src.analysis.semantic_text_base import SemanticTextBundle
from src.core.chart_theme import create_figure, draw_legend_panel, ggplot_hue, save_figure, style_axes
from src.core.corpus import Corpus
from src.analysis.readable_network_plot import write_readable_network_plot


@dataclass(slots=True, kw_only=True)
class ThematicMapParams(BaseSemanticParams):
    min_freq: int = 2
    max_features: int = 300
    top_edges: int = 160
    max_nodes: int = 120
    min_cooc: int = 2
    alpha: float = 0.75
    use_lemmas: bool = True

    def __post_init__(self) -> None:
        self.min_freq = max(1, int(self.min_freq))
        self.max_features = max(20, int(self.max_features))
        self.top_edges = max(10, int(self.top_edges))
        self.max_nodes = max(10, int(self.max_nodes))
        self.min_cooc = max(1, int(self.min_cooc))
        self.alpha = max(0.1, min(1.0, float(self.alpha)))
        self.use_lemmas = bool(self.use_lemmas)


@dataclass(slots=True, kw_only=True)
class ThematicMapResult(BaseSemanticResult):
    expression_network_image_path: Path
    strategic_map_image_path: Path
    nodes_csv_path: Path
    edges_csv_path: Path
    communities_csv_path: Path
    strategic_map_csv_path: Path
    representative_sentences_csv_path: Path
    summary_json_path: Path
    n_nodes: int
    n_edges: int
    community_count: int

    def primary_image_path(self) -> Optional[Path]:
        return self.strategic_map_image_path

    def primary_table_path(self) -> Optional[Path]:
        return self.communities_csv_path

    def artifact_manifest(self) -> ArtifactManifest:
        return ArtifactManifest(
            primary_image=self.primary_image_path(),
            primary_table=self.primary_table_path(),
            summary_json=self.summary_json_path,
            secondary_images=[self.expression_network_image_path],
            secondary_tables=[
                self.nodes_csv_path,
                self.edges_csv_path,
                self.strategic_map_csv_path,
                self.representative_sentences_csv_path,
            ],
        )

    def to_history_metadata(self) -> Dict[str, object]:
        meta = super().to_history_metadata()
        meta.update(
            {
                "graph_gallery": {
                    "Mapa Estratégico": str(self.strategic_map_image_path),
                    "Rede de Expressões": str(self.expression_network_image_path),
                },
                "table_gallery": {
                    "Comunidades Temáticas": str(self.communities_csv_path),
                    "Nós": str(self.nodes_csv_path),
                    "Arestas": str(self.edges_csv_path),
                    "Mapa Estratégico": str(self.strategic_map_csv_path),
                    "Frases Representativas": str(self.representative_sentences_csv_path),
                },
                "n_nodes": self.n_nodes,
                "n_edges": self.n_edges,
                "community_count": self.community_count,
            }
        )
        return meta


class ThematicMapAnalysis:
    """Build expression network, communities, and strategic map."""

    def run(self, corpus: Corpus, output_dir: Path, params: ThematicMapParams) -> ThematicMapResult:
        import networkx as nx

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        bundle = SemanticTextBundle.from_corpus(
            corpus,
            min_freq=params.min_freq,
            use_lemmas=params.use_lemmas,
            max_features=params.max_features,
        )
        matrix_bundle = bundle.uce_term_matrix
        if matrix_bundle is None or matrix_bundle.matrix.shape[1] < 2:
            raise SemanticAnalysisError(
                "Vocabulário insuficiente.",
                "O mapa temático precisa de pelo menos 2 termos válidos.",
                "Reduza a frequência mínima ou use um corpus maior.",
            )

        expressions = {term for term in matrix_bundle.vocabulary if "_" in str(term)}
        source_mode = "expressions" if expressions else "filtered_terms"
        interpretation_note = (
            "Este mapa usa expressões compostas preparadas na etapa Preparar corpus."
            if expressions
            else "Este mapa foi gerado sem expressões compostas preparadas; ele usa termos filtrados do corpus."
        )

        cooc = build_cooccurrence_matrix(matrix_bundle.matrix)
        ppmi = compute_ppmi(cooc, alpha=params.alpha)
        ranked_pairs = rank_association_pairs(
            cooc=cooc,
            ppmi=ppmi,
            vocabulary=matrix_bundle.vocabulary,
            top_n=params.top_edges * 3,
            min_cooc=params.min_cooc,
        )
        if expressions:
            selected_pairs = [
                pair for pair in ranked_pairs if pair.term_a in expressions or pair.term_b in expressions
            ][: params.top_edges]
        else:
            selected_pairs = ranked_pairs[: params.top_edges]
        network_fallback = "none"
        if not selected_pairs:
            relaxed_pairs = rank_association_pairs(
                cooc=cooc,
                ppmi=ppmi,
                vocabulary=matrix_bundle.vocabulary,
                top_n=params.top_edges * 3,
                min_cooc=1,
            )
            if expressions:
                selected_pairs = [
                    pair for pair in relaxed_pairs if pair.term_a in expressions or pair.term_b in expressions
                ][: params.top_edges]
            else:
                selected_pairs = relaxed_pairs[: params.top_edges]
            if selected_pairs:
                network_fallback = "relaxed_cooccurrence"
        if not selected_pairs:
            selected_pairs = _rank_sequential_window_pairs(
                bundle,
                matrix_bundle.vocabulary,
                top_n=params.top_edges,
                use_lemmas=params.use_lemmas,
            )
            if selected_pairs:
                network_fallback = "sequential_window"
        if not selected_pairs:
            raise SemanticAnalysisError(
                "Rede temática vazia.",
                "Mesmo o fallback com termos filtrados não encontrou relações mínimas entre palavras.",
                "Reduza a frequência mínima ou use um corpus maior.",
            )

        graph = nx.Graph()
        for pair in selected_pairs:
            graph.add_edge(pair.term_a, pair.term_b, weight=float(pair.ppmi), cooccurrence=int(pair.cooccurrence))
        if graph.number_of_nodes() > params.max_nodes:
            strengths = dict(graph.degree(weight="weight"))
            keep = {node for node, _score in sorted(strengths.items(), key=lambda item: item[1], reverse=True)[: params.max_nodes]}
            graph = graph.subgraph(keep).copy()

        communities = list(nx.algorithms.community.greedy_modularity_communities(graph, weight="weight"))
        if not communities:
            communities = [set(graph.nodes())]
        community_by_node: Dict[str, int] = {}
        for idx, community in enumerate(communities):
            for node in community:
                community_by_node[str(node)] = idx

        degree = nx.degree_centrality(graph)
        betweenness = nx.betweenness_centrality(graph, weight="weight", normalized=True) if graph.number_of_nodes() > 2 else {n: 0.0 for n in graph.nodes()}
        nodes = [
            GraphNode(
                node_id=str(node),
                label=str(node),
                frequency=int(matrix_bundle.matrix[:, matrix_bundle.word_to_idx[str(node)]].sum()) if str(node) in matrix_bundle.word_to_idx else 0,
                degree_centrality=float(degree.get(node, 0.0)),
                betweenness_centrality=float(betweenness.get(node, 0.0)),
                community_id=int(community_by_node.get(str(node), 0)),
                node_type="expression" if str(node) in expressions else "term",
                label_priority=float(graph.degree(node, weight="weight")),
                is_representative_label=False,
            )
            for node in graph.nodes()
        ]
        edges = [
            GraphEdge(
                source=str(u),
                target=str(v),
                cooccurrence=int(data.get("cooccurrence", 0)),
                association_weight=float(data.get("weight", 0.0)),
                edge_type="expression_association",
            )
            for u, v, data in graph.edges(data=True)
        ]
        community_rows = _community_rows(graph, communities, expressions)

        nodes_csv = output_dir / "expression_nodes.csv"
        edges_csv = output_dir / "expression_edges.csv"
        communities_csv = output_dir / "thematic_communities.csv"
        strategic_csv = output_dir / "strategic_map.csv"
        representative_csv = output_dir / "thematic_representative_sentences.csv"
        network_png = output_dir / "expression_network.png"
        strategic_png = output_dir / "strategic_map.png"
        summary_json = output_dir / "thematic_map_summary.json"

        write_nodes_csv(nodes, nodes_csv)
        write_edges_csv(edges, edges_csv)
        _write_rows_csv(communities_csv, community_rows)
        _write_rows_csv(strategic_csv, community_rows)
        _write_network_plot(graph, community_by_node, network_png)
        _write_strategic_plot(community_rows, strategic_png)
        representative_sentences = rank_representative_sentences(
            sentences_from_bundle(bundle, use_lemmas=params.use_lemmas),
            targets=community_targets_from_rows(community_rows),
            per_target=3,
        )
        write_representative_sentences_csv(representative_csv, representative_sentences)
        community_legend = [
            {
                "community_code": str(row.get("community_code", f"C{row.get('community_id', idx)}")),
                "label": str(row.get("label", "")),
                "top_terms": str(row.get("top_terms", "")),
                "n_nodes": int(row.get("n_nodes", 0) or 0),
                "quadrant": str(row.get("quadrant", "")),
            }
            for idx, row in enumerate(community_rows)
        ]
        summary_payload = {
            "analysis_type": "thematic_map",
            "source_mode": source_mode,
            "interpretation_note": interpretation_note,
            "multiword_expression_count": len(expressions),
            "n_nodes": graph.number_of_nodes(),
            "n_edges": graph.number_of_edges(),
            "community_count": len(community_rows),
            "network_fallback": network_fallback,
            "communities": community_rows,
            "community_legend": community_legend,
            "representative_sentences_count": len(representative_sentences),
            "representative_sentences": representative_sentences[:30],
        }
        summary_json.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        return ThematicMapResult(
            analysis_type="thematic_map",
            output_dir=output_dir,
            expression_network_image_path=network_png,
            strategic_map_image_path=strategic_png,
            nodes_csv_path=nodes_csv,
            edges_csv_path=edges_csv,
            communities_csv_path=communities_csv,
            strategic_map_csv_path=strategic_csv,
            representative_sentences_csv_path=representative_csv,
            summary_json_path=summary_json,
            n_nodes=graph.number_of_nodes(),
            n_edges=graph.number_of_edges(),
            community_count=len(community_rows),
        )


def _rank_sequential_window_pairs(
    bundle: SemanticTextBundle,
    vocabulary: Sequence[str],
    *,
    top_n: int,
    use_lemmas: bool,
    window: int = 4,
) -> List[AssociationPair]:
    """Build a light fallback network from nearby filtered terms in text order."""
    vocab_set = {str(term) for term in vocabulary}
    counts: Counter[tuple[str, str]] = Counter()
    for segment in bundle.segments:
        raw_terms = segment.lemmas if use_lemmas else segment.tokens
        terms = [str(term) for term in raw_terms if str(term) in vocab_set]
        if len(terms) < 2:
            continue
        for idx, first in enumerate(terms):
            upper = min(len(terms), idx + max(2, int(window)))
            for second in terms[idx + 1 : upper]:
                if first == second:
                    continue
                pair = tuple(sorted((first, second)))
                counts[pair] += 1

    rows = [
        AssociationPair(
            term_a=first,
            term_b=second,
            cooccurrence=int(freq),
            ppmi=float(freq),
            doc_count=int(freq),
        )
        for (first, second), freq in counts.items()
        if int(freq) > 0
    ]
    rows.sort(key=lambda row: (-float(row.ppmi), row.term_a, row.term_b))
    return rows[: max(1, int(top_n))]


def _community_rows(graph, communities: Sequence[set], expressions: set[str]) -> List[Dict[str, Any]]:
    total_weight = sum(float(data.get("weight", 0.0)) for _u, _v, data in graph.edges(data=True)) or 1.0
    raw_rows: List[Dict[str, Any]] = []
    for idx, community in enumerate(communities):
        nodes = sorted(str(node) for node in community)
        subgraph = graph.subgraph(nodes)
        internal_weight = sum(float(data.get("weight", 0.0)) for _u, _v, data in subgraph.edges(data=True))
        incident_weight = 0.0
        for node in nodes:
            for _u, _v, data in graph.edges(node, data=True):
                incident_weight += float(data.get("weight", 0.0))
        external_weight = max(0.0, incident_weight - (2.0 * internal_weight))
        density = float(nx_density(subgraph, internal_weight))
        centrality = float(external_weight / total_weight)
        expressions_in = [node for node in nodes if node in expressions]
        label_terms = expressions_in[:3] if expressions_in else nodes[:3]
        raw_rows.append(
            {
                "community_id": int(idx),
                "community_code": f"C{idx}",
                "label": " / ".join(label_terms),
                "n_nodes": len(nodes),
                "n_expressions": len(expressions_in),
                "centrality": centrality,
                "density": density,
                "top_terms": ", ".join(nodes[:12]),
            }
        )
    central_median = float(np.median([row["centrality"] for row in raw_rows])) if raw_rows else 0.0
    density_median = float(np.median([row["density"] for row in raw_rows])) if raw_rows else 0.0
    for row in raw_rows:
        row["quadrant"] = _quadrant(row["centrality"], row["density"], central_median, density_median)
    return raw_rows


def nx_density(subgraph, internal_weight: float) -> float:
    n_nodes = subgraph.number_of_nodes()
    if n_nodes <= 1:
        return 0.0
    possible = n_nodes * (n_nodes - 1) / 2
    return float(internal_weight / possible)


def _quadrant(centrality: float, density: float, central_median: float, density_median: float) -> str:
    high_central = centrality >= central_median
    high_density = density >= density_median
    if high_central and high_density:
        return "Temas motores"
    if high_central and not high_density:
        return "Temas básicos"
    if (not high_central) and high_density:
        return "Temas especializados"
    return "Temas emergentes/declinantes"


def _write_rows_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    fieldnames = list(rows[0].keys()) if rows else ["empty"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def _write_network_plot(graph, community_by_node: Dict[str, int], path: Path) -> None:
    write_readable_network_plot(
        graph,
        path,
        title="Rede de Expressões Compostas",
        community_by_node=community_by_node,
        max_labels=60,
    )


def _write_strategic_plot(rows: Sequence[Dict[str, Any]], path: Path) -> None:
    legend_entries = [
        (
            str(row.get("community_code", f"C{row.get('community_id', idx)}")),
            str(row.get("label") or row.get("top_terms") or "Comunidade"),
        )
        for idx, row in enumerate(rows)
    ]
    fig, ax, ax_leg = create_figure(
        width=9.2,
        height=7.2,
        with_legend_panel=bool(legend_entries),
        legend_entries=legend_entries,
    )
    centrality = [float(row["centrality"]) for row in rows]
    density = [float(row["density"]) for row in rows]
    sizes = [180 + 35 * int(row["n_nodes"]) for row in rows]
    colors = ggplot_hue(max(1, len(rows)))
    c_med = float(np.median(centrality)) if centrality else 0.0
    d_med = float(np.median(density)) if density else 0.0
    ax.axvline(c_med, color="#666666", linestyle="--", linewidth=1.0)
    ax.axhline(d_med, color="#666666", linestyle="--", linewidth=1.0)
    for idx, row in enumerate(rows):
        ax.scatter(float(row["centrality"]), float(row["density"]), s=sizes[idx], color=colors[idx], alpha=0.75)
        code = str(row.get("community_code", f"C{row['community_id']}"))
        ax.text(float(row["centrality"]), float(row["density"]), code, ha="center", va="center", fontsize=9, fontweight="bold")
    ax.set_xlabel("Centralidade")
    ax.set_ylabel("Densidade")
    ax.set_title("Mapa Estratégico de Temas")
    ax.text(0.98, 0.98, "Temas motores", transform=ax.transAxes, ha="right", va="top", fontsize=9)
    ax.text(0.02, 0.98, "Temas especializados", transform=ax.transAxes, ha="left", va="top", fontsize=9)
    ax.text(0.98, 0.02, "Temas básicos", transform=ax.transAxes, ha="right", va="bottom", fontsize=9)
    ax.text(0.02, 0.02, "Emergentes/declinantes", transform=ax.transAxes, ha="left", va="bottom", fontsize=9)
    style_axes(ax, grid_axis="both", spines=("bottom", "left"))
    if ax_leg is not None:
        draw_legend_panel(ax_leg, legend_entries, colors, title="Comunidades")
    save_figure(fig, path)
