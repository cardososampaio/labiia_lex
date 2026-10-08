from __future__ import annotations

import networkx as nx
import numpy as np
from scipy import sparse

from src.analysis.chd_labels import suggest_class_label, suggest_class_labels, write_class_labels_csv
from src.analysis.thematic_map_analysis import _community_rows, _quadrant, _rank_equivalence_pairs
from src.analysis.association_metrics import build_cooccurrence_matrix


def test_equivalence_index_weights_by_both_frequencies():
    # 3 termos em 4 segmentos: "a" e "b" sempre juntos; "c" raro com "a".
    dtm = sparse.csr_matrix(np.array([[1, 1, 0], [1, 1, 0], [1, 1, 1], [1, 1, 0]]))
    pairs = _rank_equivalence_pairs(
        cooc=build_cooccurrence_matrix(dtm), dtm=dtm, vocabulary=["a", "b", "c"], top_n=10, min_cooc=1
    )
    weights = {(p.term_a, p.term_b): p.ppmi for p in pairs}
    assert weights[("a", "b")] == 1.0          # 4² / (4·4)
    assert abs(weights[("a", "c")] - 0.25) < 1e-9  # 1² / (4·1)
    assert pairs[0].term_a == "a" and pairs[0].term_b == "b"


def test_community_label_follows_internal_strength_not_alphabet():
    graph = nx.Graph()
    graph.add_edge("zebra", "yak", weight=5.0)
    graph.add_edge("zebra", "abelha", weight=0.1)
    graph.add_edge("yak", "xis", weight=4.0)
    rows = _community_rows(graph, [set(graph.nodes())], set(), {"zebra": 10, "yak": 8, "xis": 3, "abelha": 1})
    assert rows[0]["label"].split(" / ")[0] in {"zebra", "yak"}
    assert "abelha" not in rows[0]["label"]
    assert rows[0]["frequency"] == 22


def test_callon_density_does_not_penalize_larger_communities():
    graph = nx.Graph()
    # Comunidade grande coesa (4 termos, todas ligações 1) e pequena (2 termos, ligação 1).
    for u, v in [("a", "b"), ("a", "c"), ("a", "d"), ("b", "c"), ("b", "d"), ("c", "d")]:
        graph.add_edge(u, v, weight=1.0)
    graph.add_edge("x", "y", weight=1.0)
    graph.add_edge("a", "x", weight=0.5)
    rows = {row["n_nodes"]: row for row in _community_rows(graph, [{"a", "b", "c", "d"}, {"x", "y"}], set())}
    assert rows[4]["density"] > rows[2]["density"]          # 6/4 > 1/2 (×100)
    assert rows[4]["centrality"] == rows[2]["centrality"] == 5.0  # ligação externa 0,5 × 10


def test_low_low_quadrant_is_peripheral():
    assert _quadrant(0.0, 0.0, 1.0, 1.0) == "Temas periféricos"


def test_chd_class_labels_use_top_positive_chi2_without_noise(tmp_path):
    profiles = {
        1: [("art", 181.0, 10, 50.0, "+"), ("ii", 100.0, 5, 4.0, "+"), ("resolução", 90.0, 3, 3.0, "+"),
            ("uso", 80.0, 1, 1.0, "-"), ("reitor", 70.0, 1, 1.0, "+")],
        2: [("dados", 50.0, 9, 9.0, "+"), ("pessoais", 40.0, 8, 8.0, "+")],
    }
    assert suggest_class_label(profiles[1]) == "art / resolução / reitor"
    assert suggest_class_labels(profiles)[2] == "dados / pessoais"
    csv_path = write_class_labels_csv(tmp_path / "labels.csv", profiles, {1: 30, 2: 12})
    content = csv_path.read_text(encoding="utf-8")
    assert "1;30;art / resolução / reitor" in content
    assert "2;12;dados / pessoais" in content


# --- Recursos inspirados no thematicMap do bibliometrix ---------------------

def test_rank_matches_r_average_ties():
    from src.analysis.thematic_map_analysis import _rank

    assert _rank([0.0, 5.0, 0.0, 2.0]) == [1.5, 4.0, 1.5, 3.0]


def test_quadrants_use_rank_positions_with_mean_lines():
    graph = nx.Graph()
    for u, v, w in [("a", "b", 3.0), ("c", "d", 2.0), ("e", "f", 1.0), ("a", "c", 0.5), ("c", "e", 0.2)]:
        graph.add_edge(u, v, weight=w)
    rows = _community_rows(graph, [{"a", "b"}, {"c", "d"}, {"e", "f"}], set(), {n: 5 for n in "abcdef"})
    assert sorted(r["rank_centrality"] for r in rows) == [1.0, 2.0, 3.0]
    assert sorted(r["rank_density"] for r in rows) == [1.0, 2.0, 3.0]
    # "c/d" liga-se aos dois outros temas: maior centralidade.
    assert max(rows, key=lambda r: r["centrality"])["rank_centrality"] == 3.0


def test_label_words_and_frequency_pagerank_score():
    graph = nx.Graph()
    graph.add_edge("hub", "a", weight=1.0)
    graph.add_edge("hub", "b", weight=1.0)
    graph.add_edge("hub", "c", weight=1.0)
    freq = {"hub": 2, "a": 50, "b": 1, "c": 1}
    only_freq = _community_rows(graph, [set(graph)], set(), freq, label_words=1, label_alpha=1.0)
    only_rank = _community_rows(graph, [set(graph)], set(), freq, label_words=1, label_alpha=0.0)
    assert only_freq[0]["label"] == "a"
    assert only_rank[0]["label"] == "hub"
    two = _community_rows(graph, [set(graph)], set(), freq, label_words=2)
    assert len(two[0]["label"].split(" / ")) == 2


def test_low_frequency_terms_and_empty_themes_are_dropped():
    from src.analysis.thematic_map_analysis import _filter_low_frequency_terms

    graph = nx.Graph()
    graph.add_edge("a", "b", weight=1.0)
    graph.add_edge("x", "y", weight=1.0)
    kept, sub = _filter_low_frequency_terms(graph, [{"a", "b"}, {"x", "y"}], {"a": 9, "b": 1, "x": 1, "y": 2}, 3)
    assert kept == [{"a"}]
    assert set(sub.nodes()) == {"a"}


def test_documents_assigned_to_main_theme_and_categories_skip_identifiers():
    from types import SimpleNamespace

    from src.analysis.thematic_map_analysis import _assign_documents_to_themes, _themes_by_category

    vocab = ["saude", "hospital", "escola", "aluno"]
    dtm = SimpleNamespace(
        matrix=sparse.csr_matrix(np.array([[5, 3, 1, 0], [0, 1, 4, 4], [2, 2, 0, 0]])),
        word_to_idx={w: i for i, w in enumerate(vocab)},
        row_ids=[10, 11, 12],
    )
    docs = [
        SimpleNamespace(doc_id=10, label="Doc_10", metadata={"id": "a", "regiao": "norte"}),
        SimpleNamespace(doc_id=11, label="Entrevista B", metadata={"id": "b", "regiao": "norte"}),
        SimpleNamespace(doc_id=12, label="Doc_12", metadata={"id": "c", "regiao": "sul"}),
    ]
    bundle = SimpleNamespace(doc_term_matrix=dtm, documents=docs)
    rows = [{"community_code": "C0", "label": "saude"}, {"community_code": "C1", "label": "escola"}]
    out = _assign_documents_to_themes(bundle, [{"saude", "hospital"}, {"escola", "aluno"}], rows)
    assert [r["tema_principal"] for r in out] == ["C0", "C1", "C0"]
    assert out[0]["documento"] == "id_a" and out[1]["documento"] == "Entrevista B"
    assert abs(out[0]["participacao"] - 8 / 9) < 1e-3
    cats = _themes_by_category(bundle, out)
    assert {r["variavel"] for r in cats} == {"regiao"}  # "id" identifica documentos
    norte = {r["tema"]: r["documentos"] for r in cats if r["categoria"] == "norte"}
    assert norte == {"C0": 1, "C1": 1}


def test_backbone_connects_islands_so_centrality_is_not_zero():
    from src.analysis.thematic_map_analysis import _connect_components

    # "a-b" e "c-d" são ilhas; "b" e "c" coocorrem uma vez.
    dtm = sparse.csr_matrix(np.array([[1, 1, 0, 0], [1, 1, 0, 0], [0, 1, 1, 0], [0, 0, 1, 1], [0, 0, 1, 1]]))
    cooc = build_cooccurrence_matrix(dtm)
    graph = nx.Graph()
    graph.add_edge("a", "b", weight=1.0)
    graph.add_edge("c", "d", weight=1.0)
    added = _connect_components(graph, cooc, dtm, ["a", "b", "c", "d"], min_cooc=2)
    assert added == 1 and nx.is_connected(graph)
    assert graph.has_edge("b", "c") and graph["b"]["c"]["backbone"] is True
    rows = _community_rows(graph, [{"a", "b"}, {"c", "d"}], set(), {n: 3 for n in "abcd"})
    assert all(row["centrality"] > 0 for row in rows)
