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
