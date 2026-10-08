"""Thematic map from prepared multiword expressions and association communities."""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
from src.core.chart_theme import ggplot_hue, save_figure
from src.core.corpus import Corpus
from src.analysis.readable_network_plot import write_readable_network_plot


@dataclass(slots=True, kw_only=True)
class ThematicMapParams(BaseSemanticParams):
    min_freq: int = 2
    max_features: int = 300
    # Orçamento de ligações da rede de copalavras (índice de equivalência).
    top_edges: int = 400
    max_nodes: int = 120
    min_cooc: int = 2
    alpha: float = 0.75
    use_lemmas: bool = True
    # Parametro de resolucao da maximizacao de modularidade (gamma de
    # Reichardt & Bornholdt, 2006). Valores < 1 produzem menos comunidades e
    # maiores; valores > 1, mais e menores.
    #
    # O padrao e 0.5 e nao 1.0 porque a rede de coocorrencia deste teste e
    # esparsa (grau medio ~2-3). Nesse regime, a modularidade sofre do limite
    # de resolucao (Fortunato & Barthelemy, 2007) e quebra temas legitimos em
    # fragmentos quase desconectados. Medido em grafo do mesmo regime: de
    # resolution=1.0 para 0.6 as comunidades caem de 13 para 10 com perda de
    # modularidade de 0.796 para 0.795 -- ou seja, as divisoes extras nao
    # capturavam estrutura real.
    #
    # O valor efetivo e gravado nos metadados da analise para reprodutibilidade.
    resolution: float = 0.5
    # Como no thematicMap do bibliometrix (Aria e Cuccurullo):
    # - label_words: quantas palavras nomeiam cada tema (1 a 3);
    # - label_alpha: peso da frequência relativa x PageRank na escolha delas;
    # - min_theme_freq: frequência mínima (por mil segmentos) de um termo para
    #   entrar no mapa; temas sem nenhum termo acima dela são descartados.
    label_words: int = 2
    label_alpha: float = 0.5
    min_theme_freq: float = 5.0

    def __post_init__(self) -> None:
        self.min_freq = max(1, int(self.min_freq))
        self.max_features = max(20, int(self.max_features))
        self.top_edges = max(10, int(self.top_edges))
        self.max_nodes = max(10, int(self.max_nodes))
        self.min_cooc = max(1, int(self.min_cooc))
        self.alpha = max(0.1, min(1.0, float(self.alpha)))
        self.use_lemmas = bool(self.use_lemmas)
        self.resolution = max(0.1, min(3.0, float(self.resolution)))
        self.label_words = max(1, min(3, int(self.label_words)))
        self.label_alpha = max(0.0, min(1.0, float(self.label_alpha)))
        self.min_theme_freq = max(0.0, min(1000.0, float(self.min_theme_freq)))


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
    documents_csv_path: Optional[Path] = None
    categories_csv_path: Optional[Path] = None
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
            ] + [p for p in (self.documents_csv_path, self.categories_csv_path) if p is not None and p.exists()],
        )

    def to_history_metadata(self) -> Dict[str, object]:
        meta = BaseSemanticResult.to_history_metadata(self)
        table_gallery = {
            "Comunidades Temáticas": str(self.communities_csv_path),
            "Nós": str(self.nodes_csv_path),
            "Arestas": str(self.edges_csv_path),
            "Mapa Estratégico": str(self.strategic_map_csv_path),
            "Frases Representativas": str(self.representative_sentences_csv_path),
        }
        if self.documents_csv_path is not None and self.documents_csv_path.exists():
            table_gallery["Documentos por Tema"] = str(self.documents_csv_path)
        if self.categories_csv_path is not None and self.categories_csv_path.exists():
            table_gallery["Temas por Categoria"] = str(self.categories_csv_path)
        meta.update(
            {
                "graph_gallery": {
                    "Mapa Estratégico": str(self.strategic_map_image_path),
                    "Rede de Expressões": str(self.expression_network_image_path),
                },
                "table_gallery": table_gallery,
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
        # Análise de copalavras (Callon): o índice de equivalência
        # E = c_ij² / (c_i·c_j) pondera a força da ligação pela frequência
        # dos dois termos. O PPMI usado antes favorecia pares raros e gerava
        # "temas" feitos de coocorrências esporádicas.
        ranked_pairs = _rank_equivalence_pairs(
            cooc=cooc,
            dtm=matrix_bundle.matrix,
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

        raw_graph = nx.Graph()
        for pair in selected_pairs:
            raw_graph.add_edge(
                str(pair.term_a),
                str(pair.term_b),
                weight=float(pair.ppmi),
                cooccurrence=int(pair.cooccurrence),
            )

        legacy_trimmed_graph = raw_graph
        if legacy_trimmed_graph.number_of_nodes() > params.max_nodes:
            strengths = dict(legacy_trimmed_graph.degree(weight="weight"))
            keep = {
                node
                for node, _score in sorted(
                    strengths.items(),
                    key=lambda item: (float(item[1]), str(item[0])),
                    reverse=True,
                )[: params.max_nodes]
            }
            legacy_trimmed_graph = legacy_trimmed_graph.subgraph(keep).copy()
        legacy_isolates = list(nx.isolates(legacy_trimmed_graph))

        graph, skipped_edges_by_node_budget = _build_budgeted_graph(
            selected_pairs,
            max_nodes=params.max_nodes,
        )
        isolated_nodes_removed = len(legacy_isolates)
        # As ligações mais fortes pelo índice de equivalência privilegiam pares
        # exclusivos (nomes próprios, expressões fixas) e partem a rede em ilhas.
        # Em ilhas a centralidade é zero por definição e todos os temas empatam
        # no mapa. Uma espinha dorsal (árvore geradora máxima pelo mesmo índice)
        # reconecta as ilhas com as ligações mais fortes disponíveis.
        backbone_edges_added = _connect_components(
            graph, cooc, matrix_bundle.matrix, matrix_bundle.vocabulary, min_cooc=params.min_cooc
        )

        if graph.number_of_edges() <= 0 or graph.number_of_nodes() < 2:
            raise SemanticAnalysisError(
                "Rede temática vazia.",
                "Os filtros e o limite de nós removeram todas as relações temáticas exibíveis.",
                "Aumente o máximo de nós, reduza a coocorrência mínima ou use um corpus maior.",
            )

        component_sizes = [len(component) for component in nx.connected_components(graph)]
        network_component_count = len(component_sizes)
        largest_component_ratio = (
            max(component_sizes) / float(graph.number_of_nodes())
            if component_sizes and graph.number_of_nodes() > 0
            else 0.0
        )

        communities = list(
            nx.algorithms.community.louvain_communities(
                graph, weight="weight", resolution=params.resolution, seed=42
            )
        )
        if not communities:
            communities = [set(graph.nodes())]
        communities = [
            set(community)
            for community in communities
            if len(set(community)) >= 2 or any(graph.degree(node) > 0 for node in community)
        ]
        if not communities:
            communities = [set(graph.nodes())]
        community_by_node: Dict[str, int] = {}
        for idx, community in enumerate(communities):
            for node in community:
                if node in graph:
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
        term_frequency = {
            str(node): int(matrix_bundle.matrix[:, matrix_bundle.word_to_idx[str(node)]].sum())
            for node in graph.nodes()
            if str(node) in matrix_bundle.word_to_idx
        }
        n_segments = int(matrix_bundle.matrix.shape[0])
        min_term_freq = max(2, int(params.min_theme_freq * n_segments // 1000))
        communities_before_filter = len(communities)
        communities, theme_graph = _filter_low_frequency_terms(graph, communities, term_frequency, min_term_freq)
        if not communities:
            raise SemanticAnalysisError(
                "Nenhum tema atingiu a frequência mínima.",
                f"Nenhum termo da rede aparece ao menos {min_term_freq} vezes "
                f"({params.min_theme_freq:g} por mil segmentos).",
                "Reduza a frequência mínima do tema.",
            )
        community_rows = _community_rows(
            theme_graph,
            communities,
            expressions,
            term_frequency,
            label_words=params.label_words,
            label_alpha=params.label_alpha,
        )
        display_community_rows = _spread_strategic_display_coordinates(community_rows)

        nodes_csv = output_dir / "expression_nodes.csv"
        edges_csv = output_dir / "expression_edges.csv"
        communities_csv = output_dir / "thematic_communities.csv"
        strategic_csv = output_dir / "strategic_map.csv"
        representative_csv = output_dir / "thematic_representative_sentences.csv"
        documents_csv = output_dir / "thematic_documents.csv"
        categories_csv = output_dir / "thematic_categories.csv"
        network_png = output_dir / "expression_network.png"
        strategic_png = output_dir / "strategic_map.png"
        summary_json = output_dir / "thematic_map_summary.json"

        write_nodes_csv(nodes, nodes_csv)
        write_edges_csv(edges, edges_csv)
        _write_rows_csv(communities_csv, display_community_rows)
        _write_rows_csv(strategic_csv, display_community_rows)
        _write_network_plot(graph, community_by_node, network_png)
        _write_strategic_plot(display_community_rows, strategic_png)
        representative_sentences = rank_representative_sentences(
            sentences_from_bundle(bundle, use_lemmas=params.use_lemmas),
            targets=community_targets_from_rows(display_community_rows),
            per_target=3,
        )
        write_representative_sentences_csv(representative_csv, representative_sentences)
        document_rows = _assign_documents_to_themes(bundle, communities, community_rows)
        _write_rows_csv(documents_csv, document_rows)
        category_rows = _themes_by_category(bundle, document_rows)
        if category_rows:
            _write_rows_csv(categories_csv, category_rows)
        else:
            categories_csv.unlink(missing_ok=True)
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
            # Gravado para reprodutibilidade: o numero de comunidades depende
            # deste valor, entao ele precisa acompanhar o resultado.
            "community_resolution": round(float(params.resolution), 4),
            "community_algorithm": "louvain",
            "strategic_axes": "rankings (bibliometrix); valores brutos em centrality/density",
            "label_words": int(params.label_words),
            "label_alpha": float(params.label_alpha),
            "min_theme_freq_per_thousand": float(params.min_theme_freq),
            "min_term_frequency": int(min_term_freq),
            "themes_removed_by_frequency": int(communities_before_filter - len(communities)),
            "documents_assigned": sum(1 for row in document_rows if row.get("tema_principal")),
            "network_fallback": network_fallback,
            "raw_network_nodes": int(raw_graph.number_of_nodes()),
            "raw_network_edges": int(raw_graph.number_of_edges()),
            "skipped_edges_by_node_budget": int(skipped_edges_by_node_budget),
            "isolated_nodes_removed": int(isolated_nodes_removed),
            "backbone_edges_added": int(backbone_edges_added),
            "network_component_count": int(network_component_count),
            "largest_component_ratio": round(float(largest_component_ratio), 6),
            "network_labels_hidden": 0,
            "communities": display_community_rows,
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
            documents_csv_path=documents_csv,
            categories_csv_path=categories_csv if category_rows else None,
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


def _connect_components(graph, cooc, dtm, vocabulary, *, min_cooc: int) -> int:
    """Liga as componentes da rede pelas ligações mais fortes entre elas.

    Kruskal sobre os pares candidatos (índice de equivalência), aceitando só as
    arestas que unem componentes diferentes. Tenta primeiro com a coocorrência
    mínima do usuário e depois com 1. Devolve quantas arestas foram somadas.
    """
    import networkx as nx

    if graph.number_of_nodes() < 2 or nx.number_connected_components(graph) <= 1:
        return 0
    nodes = {str(node) for node in graph.nodes()}
    # Rótulo de componente por termo; unir = renomear o rótulo de um lado.
    label = {}
    for idx, component in enumerate(nx.connected_components(graph)):
        for node in component:
            label[str(node)] = idx
    added = 0
    n_components = len(set(label.values()))
    for threshold in sorted({max(1, int(min_cooc)), 1}, reverse=True):
        if n_components <= 1:
            break
        candidates = _rank_equivalence_pairs(
            cooc=cooc, dtm=dtm, vocabulary=vocabulary, top_n=10**7, min_cooc=threshold
        )
        for pair in candidates:
            a, b = str(pair.term_a), str(pair.term_b)
            if a not in nodes or b not in nodes:
                continue
            la, lb = label[a], label[b]
            if la == lb:
                continue
            graph.add_edge(a, b, weight=float(pair.ppmi), cooccurrence=int(pair.cooccurrence), backbone=True)
            for node, value in label.items():
                if value == lb:
                    label[node] = la
            added += 1
            n_components -= 1
            if n_components <= 1:
                break
    return added


def _build_budgeted_graph(
    pairs: Sequence[AssociationPair],
    *,
    max_nodes: int,
) -> tuple[Any, int]:
    """Build a graph from ranked pairs without creating post-trim isolates."""
    import networkx as nx

    graph = nx.Graph()
    max_nodes = max(2, int(max_nodes))

    ranked = sorted(
        pairs,
        key=lambda pair: (-float(pair.ppmi), -int(pair.cooccurrence), str(pair.term_a), str(pair.term_b)),
    )

    skipped_by_budget = 0
    for pair in ranked:
        first = str(pair.term_a)
        second = str(pair.term_b)
        if not first or not second or first == second:
            continue

        new_nodes = {node for node in (first, second) if node not in graph}
        if graph.number_of_nodes() + len(new_nodes) > max_nodes:
            skipped_by_budget += 1
            continue

        graph.add_edge(
            first,
            second,
            weight=float(pair.ppmi),
            cooccurrence=int(pair.cooccurrence),
        )

    isolated = list(nx.isolates(graph))
    if isolated:
        graph.remove_nodes_from(isolated)

    return graph, int(skipped_by_budget)


def _rank_equivalence_pairs(
    *,
    cooc,
    dtm,
    vocabulary: Sequence[str],
    top_n: int,
    min_cooc: int,
) -> List[AssociationPair]:
    """Pares ranqueados pelo índice de equivalência E = c_ij² / (c_i·c_j).

    ``c_ij`` é o número de segmentos em que os dois termos aparecem juntos
    e ``c_i``, o número de segmentos de cada termo. O campo ``ppmi`` do par
    carrega o peso E (o nome é herdado do contrato de ``AssociationPair``).
    """
    binary = dtm.copy()
    binary.data = np.ones_like(binary.data)
    doc_freq = np.asarray(binary.sum(axis=0)).ravel().astype(float)
    upper = cooc.tocoo()
    pairs: List[AssociationPair] = []
    for i, j, value in zip(upper.row, upper.col, upper.data):
        if i >= j or value < min_cooc:
            continue
        denom = doc_freq[i] * doc_freq[j]
        if denom <= 0:
            continue
        pairs.append(
            AssociationPair(
                term_a=str(vocabulary[i]),
                term_b=str(vocabulary[j]),
                cooccurrence=int(value),
                ppmi=float(value * value / denom),
                doc_count=int(value),
            )
        )
    pairs.sort(key=lambda pair: (-pair.ppmi, -pair.cooccurrence, pair.term_a, pair.term_b))
    return pairs[: max(0, int(top_n))]


def _filter_low_frequency_terms(graph, communities, term_frequency, min_term_freq):
    """Remove termos abaixo da frequência mínima e temas que ficam vazios.

    Igual ao ``minfreq`` do bibliometrix: as métricas do tema passam a usar só
    as ligações entre os termos mantidos.
    """
    kept = [
        {node for node in community if int(term_frequency.get(str(node), 0)) >= int(min_term_freq)}
        for community in communities
    ]
    kept = [community for community in kept if community]
    nodes = set().union(*kept) if kept else set()
    return kept, graph.subgraph(nodes).copy()


def _rank(values: Sequence[float]) -> List[float]:
    """Posição média (1 = menor), como ``rank()`` do R com empates."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for k in range(start, end + 1):
            ranks[order[k]] = (start + end) / 2.0 + 1.0
        start = end + 1
    return ranks


def _assign_documents_to_themes(bundle, communities, rows) -> List[Dict[str, Any]]:
    """Atribui cada documento ao tema cujos termos ele mais usa."""
    dtm = bundle.doc_term_matrix
    if dtm is None:
        return []
    matrix = dtm.matrix.tocsc()
    theme_counts = []
    for community in communities:
        cols = [dtm.word_to_idx[str(t)] for t in community if str(t) in dtm.word_to_idx]
        if cols:
            theme_counts.append(np.asarray(matrix[:, cols].sum(axis=1)).ravel())
        else:
            theme_counts.append(np.zeros(matrix.shape[0]))
    counts = np.vstack(theme_counts).T if theme_counts else np.zeros((matrix.shape[0], 0))
    labels = {int(doc.doc_id): _document_name(doc) for doc in bundle.documents}
    out: List[Dict[str, Any]] = []
    for r, doc_id in enumerate(dtm.row_ids):
        row = counts[r]
        total = float(row.sum())
        record: Dict[str, Any] = {"doc_id": int(doc_id), "documento": labels.get(int(doc_id), f"Doc_{doc_id}")}
        if total > 0:
            best = int(np.argmax(row))
            record.update({
                "tema_principal": rows[best]["community_code"],
                "rotulo_tema": rows[best]["label"],
                "participacao": round(float(row[best]) / total, 4),
            })
        else:
            record.update({"tema_principal": "", "rotulo_tema": "", "participacao": 0.0})
        for idx, theme in enumerate(rows):
            record[f"ocorrencias_{theme['community_code']}"] = int(row[idx]) if idx < len(row) else 0
        out.append(record)
    return out


_CATEGORY_SKIP = {"title", "name", "label", "date"}


def _document_name(doc) -> str:
    """Rótulo legível: título, ou a primeira variável do documento (*var_valor)."""
    label = str(getattr(doc, "label", "") or "")
    if label and not label.startswith("Doc_"):
        return label
    for key, value in (getattr(doc, "metadata", None) or {}).items():
        if str(key).lower() in _CATEGORY_SKIP or value in (None, "", []):
            continue
        first = value[0] if isinstance(value, list) else value
        return f"{key}_{first}"
    return label or f"Doc_{getattr(doc, 'doc_id', '')}"


def _themes_by_category(bundle, document_rows) -> List[Dict[str, Any]]:
    """Documentos por tema principal em cada categoria (variáveis *var_valor)."""
    primary = {row["doc_id"]: (row["tema_principal"], row["rotulo_tema"]) for row in document_rows if row.get("tema_principal")}
    counts: Dict[tuple, int] = {}
    totals: Dict[tuple, int] = {}
    for doc in bundle.documents:
        theme = primary.get(int(doc.doc_id))
        if theme is None:
            continue
        for key, value in (doc.metadata or {}).items():
            if str(key).lower() in _CATEGORY_SKIP:
                continue
            for item in (value if isinstance(value, list) else [value]):
                if item in (None, ""):
                    continue
                cat = (str(key), str(item))
                totals[cat] = totals.get(cat, 0) + 1
                counts[cat + theme] = counts.get(cat + theme, 0) + 1
    # Variáveis que só identificam documentos (um valor por documento) não
    # formam categorias comparáveis.
    distinct: Dict[str, set] = {}
    for var, val in totals:
        distinct.setdefault(var, set()).add(val)
    n_docs = len(primary)
    identifiers = {var for var, vals in distinct.items() if n_docs > 1 and len(vals) >= n_docs}
    rows = [
        {
            "variavel": var,
            "categoria": val,
            "tema": code,
            "rotulo_tema": label,
            "documentos": n,
            "percentual_da_categoria": round(100.0 * n / totals[(var, val)], 1),
        }
        for (var, val, code, label), n in counts.items()
        if var not in identifiers
    ]
    rows.sort(key=lambda r: (r["variavel"], r["categoria"], -r["documentos"], r["tema"]))
    return rows


def _community_rows(
    graph,
    communities: Sequence[set],
    expressions: set[str],
    term_frequency: Optional[Dict[str, int]] = None,
    *,
    label_words: int = 3,
    label_alpha: float = 0.5,
) -> List[Dict[str, Any]]:
    """Centralidade e densidade de Callon por comunidade (diagrama estratégico).

    - Centralidade: soma dos pesos das ligações da comunidade com o resto da
      rede (quanto o tema se conecta aos demais), × 10.
    - Densidade: soma dos pesos internos dividida pelo número de termos
      (coesão interna), × 100. Dividir pelo total de pares possíveis, como
      antes, favorecia sistematicamente comunidades pequenas.
    Rótulo: como no bibliometrix, os termos com maior
    ``alpha * frequência relativa no tema + (1 - alpha) * PageRank``.
    O gráfico usa as posições (rankings) de centralidade e densidade.
    """
    import networkx as nx

    term_frequency = term_frequency or {}
    try:
        pagerank = nx.pagerank(graph, weight="weight") if graph.number_of_edges() else {}
    except Exception:  # pragma: no cover - convergência rara
        pagerank = {}
    raw_rows: List[Dict[str, Any]] = []
    for idx, community in enumerate(communities):
        nodes = [str(node) for node in community]
        node_set = set(nodes)
        subgraph = graph.subgraph(nodes)
        internal_weight = sum(float(data.get("weight", 0.0)) for _u, _v, data in subgraph.edges(data=True))
        external_weight = 0.0
        for node in nodes:
            for _u, other, data in graph.edges(node, data=True):
                if other not in node_set:
                    external_weight += float(data.get("weight", 0.0))
        strength = {node: float(subgraph.degree(node, weight="weight")) for node in nodes}
        ranked = sorted(nodes, key=lambda node: (-strength[node], -term_frequency.get(node, 0), node))
        density = float(nx_density(subgraph, internal_weight))
        centrality = float(external_weight * 10.0)
        expressions_in = [node for node in ranked if node in expressions]
        theme_freq = float(sum(term_frequency.get(node, 0) for node in nodes)) or 1.0
        scored = sorted(
            nodes,
            key=lambda node: (
                -(label_alpha * term_frequency.get(node, 0) / theme_freq
                  + (1.0 - label_alpha) * float(pagerank.get(node, 0.0))),
                node,
            ),
        )
        label_terms = scored[: max(1, int(label_words))]
        raw_rows.append(
            {
                "community_id": int(idx),
                "community_code": f"C{idx}",
                "label": " / ".join(label_terms),
                "n_nodes": len(nodes),
                "n_expressions": len(expressions_in),
                "frequency": int(sum(term_frequency.get(node, 0) for node in nodes)),
                "centrality": centrality,
                "density": density,
                "top_terms": ", ".join(ranked[:12]),
            }
        )
    rc = _rank([row["centrality"] for row in raw_rows])
    rd = _rank([row["density"] for row in raw_rows])
    mean_c = float(np.mean(rc)) if rc else 0.0
    mean_d = float(np.mean(rd)) if rd else 0.0
    for row, c_rank, d_rank in zip(raw_rows, rc, rd):
        row["rank_centrality"] = c_rank
        row["rank_density"] = d_rank
        # Quadrantes pelas posições, com as linhas na média (bibliometrix).
        row["quadrant"] = _quadrant(c_rank, d_rank, mean_c, mean_d)
    return raw_rows


def nx_density(subgraph, internal_weight: float) -> float:
    """Densidade de Callon: peso interno médio por termo (× 100)."""
    n_nodes = subgraph.number_of_nodes()
    if n_nodes <= 1:
        return 0.0
    return float(internal_weight / n_nodes * 100.0)


def _quadrant(centrality: float, density: float, central_median: float, density_median: float) -> str:
    high_central = centrality >= central_median
    high_density = density >= density_median
    if high_central and high_density:
        return "Temas motores"
    if high_central and not high_density:
        return "Temas básicos"
    if (not high_central) and high_density:
        return "Temas especializados"
    # Sem dimensão temporal não se distingue "emergente" de "em declínio".
    return "Temas periféricos"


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
        max_labels=max(1, int(graph.number_of_nodes())),
    )


def _copy_community_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return dict(row)


def _spread_strategic_display_coordinates(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Add display coordinates for crowded strategic-map bubbles.

    Analytical metrics remain unchanged:
    - centrality
    - density
    - quadrant

    Only display_centrality/display_density may be shifted.
    """
    spread_rows = [_copy_community_row(row) for row in rows]
    if not spread_rows:
        return spread_rows

    xs = np.asarray([float(row.get("rank_centrality", row.get("centrality", 0.0)) or 0.0) for row in spread_rows], dtype=float)
    ys = np.asarray([float(row.get("rank_density", row.get("density", 0.0)) or 0.0) for row in spread_rows], dtype=float)
    x_min, x_max = float(np.min(xs)), float(np.max(xs))
    y_min, y_max = float(np.min(ys)), float(np.max(ys))
    x_span = max(x_max - x_min, 0.02)
    y_span = max(y_max - y_min, 0.02)

    norm_positions: List[list[float]] = [
        [(float(x) - x_min) / x_span, (float(y) - y_min) / y_span]
        for x, y in zip(xs, ys)
    ]

    # Minimum normalized distance between bubble centers in display space.
    # Small enough to preserve quadrant reading, large enough to separate labels.
    min_dist = 0.055 if len(spread_rows) <= 20 else 0.045
    max_shift = 0.075

    original_positions = [pos[:] for pos in norm_positions]
    for _pass_idx in range(180):
        moved = False
        for idx in range(len(norm_positions)):
            for jdx in range(idx + 1, len(norm_positions)):
                dx = norm_positions[jdx][0] - norm_positions[idx][0]
                dy = norm_positions[jdx][1] - norm_positions[idx][1]
                dist = float((dx * dx + dy * dy) ** 0.5)
                if dist >= min_dist:
                    continue

                if dist <= 1e-9:
                    angle = ((idx + 1) * 2.399963229728653) % (np.pi * 2.0)
                    ux = float(np.cos(angle))
                    uy = float(np.sin(angle))
                    dist = 1.0
                else:
                    ux = dx / dist
                    uy = dy / dist

                push = (min_dist - dist) * 0.52
                norm_positions[idx][0] -= ux * push
                norm_positions[idx][1] -= uy * push
                norm_positions[jdx][0] += ux * push
                norm_positions[jdx][1] += uy * push
                moved = True

        for idx, pos in enumerate(norm_positions):
            ox, oy = original_positions[idx]
            dx = pos[0] - ox
            dy = pos[1] - oy
            shift = float((dx * dx + dy * dy) ** 0.5)
            if shift > max_shift:
                scale = max_shift / shift
                pos[0] = ox + dx * scale
                pos[1] = oy + dy * scale
            pos[0] = min(1.04, max(-0.04, pos[0]))
            pos[1] = min(1.04, max(-0.04, pos[1]))

        if not moved:
            break

    for row, pos in zip(spread_rows, norm_positions):
        display_x = x_min + pos[0] * x_span
        display_y = y_min + pos[1] * y_span
        row["display_centrality"] = float(display_x)
        row["display_density"] = float(display_y)

    return spread_rows


def _write_strategic_plot(rows: Sequence[Dict[str, Any]], path: Path) -> None:
    """Diagrama estratégico no estilo do bibliometrix.

    Eixos = posições (rankings) de centralidade e densidade, linhas tracejadas
    na média das posições, rótulos do tema dentro das bolhas e área da bolha
    proporcional à frequência dos termos. Os valores brutos ficam nos CSVs.
    """
    from matplotlib import patheffects

    fig, ax = plt.subplots(figsize=(10.0, 7.4))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    if not rows:
        save_figure(fig, path)
        return
    xs = [float(row.get("display_centrality", row.get("rank_centrality", 0.0))) for row in rows]
    ys = [float(row.get("display_density", row.get("rank_density", 0.0))) for row in rows]
    rc = [float(row.get("rank_centrality", 0.0)) for row in rows]
    rd = [float(row.get("rank_density", 0.0)) for row in rows]
    mean_c, mean_d = float(np.mean(rc)), float(np.mean(rd))
    freqs = [float(row.get("frequency", 0) or 0) for row in rows]
    f_max = max(freqs) if freqs and max(freqs) > 0 else 1.0
    sizes = [400 + 5200 * (f / f_max) for f in freqs]
    colors = ggplot_hue(max(1, len(rows)))
    ax.axvline(mean_c, color="#333333", linestyle="--", linewidth=1.2, zorder=1)
    ax.axhline(mean_d, color="#333333", linestyle="--", linewidth=1.2, zorder=1)
    order = sorted(range(len(rows)), key=lambda i: -sizes[i])  # bolhas grandes atrás
    for idx in order:
        ax.scatter(xs[idx], ys[idx], s=sizes[idx], color=colors[idx], alpha=0.42,
                   edgecolors=colors[idx], linewidths=1.0, zorder=2)
    halo = [patheffects.withStroke(linewidth=2.6, foreground="white")]
    texts = []
    for idx, row in enumerate(rows):
        label = str(row.get("label") or row.get("community_code") or "").replace(" / ", "\n")
        texts.append(ax.text(xs[idx], ys[idx], label, ha="center", va="center", fontsize=10.5,
                             color="#1A1A1A", zorder=3, linespacing=1.05, path_effects=halo))
    n = len(rows)
    pad = 0.9 + 0.05 * n
    ax.set_xlim(min(xs + [1.0]) - pad, max(xs + [float(n)]) + pad)
    ax.set_ylim(min(ys + [1.0]) - pad, max(ys + [float(n)]) + pad)
    corner = dict(transform=ax.transAxes, fontsize=10, color="#8A8F98")
    ax.text(0.99, 0.99, "Temas motores", ha="right", va="top", **corner)
    ax.text(0.01, 0.99, "Temas especializados", ha="left", va="top", **corner)
    ax.text(0.99, 0.01, "Temas básicos", ha="right", va="bottom", **corner)
    ax.text(0.01, 0.01, "Temas periféricos", ha="left", va="bottom", **corner)
    ax.set_xlabel("Grau de relevância (posição na centralidade)", fontsize=11)
    ax.set_ylabel("Grau de desenvolvimento (posição na densidade)", fontsize=11)
    ax.set_title("Mapa Estratégico de Temas", fontsize=14, fontweight="bold", loc="left")
    ax.set_xticks([])
    ax.set_yticks([])
    if len(texts) > 1:
        # Rótulos que ainda colidem são afastados, com linha fina até a bolha.
        try:
            from adjustText import adjust_text

            adjust_text(
                texts,
                ax=ax,
                expand=(1.08, 1.2),
                force_text=(0.3, 0.5),
                force_static=(0.0, 0.0),
                force_pull=(0.05, 0.05),
                only_move={"text": "xy", "static": "", "explode": "xy", "pull": "xy"},
                arrowprops=dict(arrowstyle="-", color="#9AA0A6", lw=0.6),
            )
        except Exception:
            pass
    for spine in ax.spines.values():
        spine.set_color("#C8CCD0")
    save_figure(fig, path)
