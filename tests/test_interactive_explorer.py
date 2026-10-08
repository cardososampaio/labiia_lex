import json
import sqlite3
from types import SimpleNamespace

import pytest

from src.analysis.interactive_explorer import (
    _graph_digest,
    build_graph_payload,
    build_network_graph,
    build_chd_graph,
    build_lda_graph,
    write_explorer_bundle,
)
from src.interactive_explorer import ExplorerBridge, validate_explorer_bundle
from src.analysis.topic_modeling import DocTopicRow, TopicTerms
from src.core.artifact_manifest import validate_manifest
from src.core.corpus_builder import CorpusBuilder


def test_network_graph_keeps_ids_weights_metrics_and_positions():
    result = SimpleNamespace(
        nodes_table=[
            {"id": "governo", "frequency": 4, "degree": 1, "weighted_degree": 2.5,
             "betweenness": 0.25, "community": 2, "x": 1.5, "y": -0.5},
            {"id": "medida", "frequency": 3, "degree": 1, "weighted_degree": 2.5,
             "betweenness": 0.25, "community": 2, "x": -1.0, "y": 0.5},
        ],
        edges_table=[{"source": "governo", "target": "medida", "weight": 2.5}],
        layout_backend_used="test-layout",
    )

    graph = build_network_graph(result, analysis_id="test-1", analysis_type="network_text")

    assert graph["schema_version"] == 1
    assert graph["nodes"][0]["id"] == "word:governo"
    assert graph["nodes"][0]["metrics"]["degree"] == 1
    assert graph["nodes"][0]["position"] == {"x": 1.5, "y": -0.5}
    assert graph["edges"][0]["raw_weight"] == 2.5
    assert graph["provenance"]["backend"] == "test-layout"


def test_explorer_fits_initial_view_after_render_and_state_restore():
    from src.interactive_explorer import render_explorer_html

    graph = build_graph_payload(
        [{"id": "word:governo", "label": "governo", "node_type": "word"}],
        [],
        analysis_id="initial-fit",
        analysis_type="network_text",
    )
    html = render_explorer_html(graph)

    assert 'network.on("afterDrawing", fitInitialViewIfReady)' in html
    assert "network.fit({animation: false})" in html
    assert "initialFitPending = true;\n          redraw();" in html
    assert "waitForInitialView" not in html


def test_similarity_explorer_has_zoom_controls_and_readable_initial_scale():
    from src.interactive_explorer import render_explorer_html

    graph = build_graph_payload(
        [
            {"id": "term:a", "label": "a", "node_type": "term", "position": {"x": -25, "y": 0}},
            {"id": "term:b", "label": "b", "node_type": "term", "position": {"x": 25, "y": 0}},
        ],
        [],
        analysis_id="similarity-zoom",
        analysis_type="similarity",
    )
    html = render_explorer_html(graph)

    assert 'class="zoom-controls" role="group" aria-label="Zoom da rede"' in html
    assert 'id="zoom-out"' in html and 'id="zoom-in"' in html
    assert 'const positionScale = isGephiMap || isReadableMap ? 1 : graph.analysis_type === "similarity" ? 20 : isAfcMap ? 300 : 100;' in html
    assert 'byId("zoom-in").addEventListener("click"' in html
    assert 'byId("zoom-out").addEventListener("click"' in html
    assert 'position_scale: positionScale' in html


def test_similarity_interactive_bundle_uses_graph_from_legacy_result_adapter(tmp_path, monkeypatch):
    import networkx as nx
    import numpy as np

    from src.analysis.similarity import SimilarityAnalysis
    from src.core.corpus_builder import CorpusBuilder
    from src.ui.main_window import MainWindow

    graph = nx.Graph()
    graph.add_edge("governo", "medida", weight=0.75)
    graph_data = SimpleNamespace(
        graph=graph,
        vocabulary=["governo", "medida"],
        communities={"governo": 1, "medida": 1},
        metrics={"governo": {"weighted_degree": 0.75}, "medida": {"weighted_degree": 0.75}},
        term_frequencies=np.array([3, 2]),
        positions={"governo": (0.0, 1.0), "medida": (1.0, 0.0)},
        is_mst=True,
        config=SimpleNamespace(coefficient="jaccard"),
    )
    engine_result = SimpleNamespace(
        graph_path=tmp_path / "similitude.png",
        adjacency_matrix=None,
        communities=graph_data.communities,
        centrality={},
        graph_data=graph_data,
    )

    class _SimilitudeAnalysis:
        def __init__(self, _corpus, _output_dir):
            pass

        def run(self, _params):
            return engine_result

    monkeypatch.setattr("src.analysis.similitude.SimilitudeAnalysis", _SimilitudeAnalysis)
    with CorpusBuilder(strict=False, uce_size=20).build(
        "**** *id_01\ngoverno aprovou medida social escola"
    ) as corpus:
        runner = SimilarityAnalysis.__new__(SimilarityAnalysis)
        runner.corpus = corpus
        runner.output_dir = tmp_path / "similitude"
        result = runner._run_new_engine({"strict_iramuteq_style": False})

        bundle = MainWindow._prepare_interactive_bundle(
            result, runner, corpus, tmp_path / "similitude", "similarity", {}
        )

    assert bundle is not None
    assert (bundle / "manifest.json").is_file()
    saved_graph = json.loads((bundle / "graph.json").read_text(encoding="utf-8"))
    assert saved_graph["graph_kind"] == "similitude_mst"
    assert {node["label"] for node in saved_graph["nodes"]} == {"governo", "medida"}


def test_missing_pywebview_error_gives_source_install_instructions(tmp_path, monkeypatch):
    import src.ui.main_window as main_window

    from src.ui.main_window import MainWindow

    shown = {}
    monkeypatch.setattr(main_window, "show_error", lambda _parent, **kwargs: shown.update(kwargs))

    class _ExitedProcess:
        def poll(self):
            return 1

    window = MainWindow.__new__(MainWindow)
    window._interactive_explorer_process = _ExitedProcess()
    window._interactive_explorer_bundle = tmp_path
    log_path = tmp_path / "viewer.log"
    log_path.write_text(
        "ModuleNotFoundError: No module named 'webview'", encoding="utf-8"
    )

    MainWindow._check_interactive_explorer_start(window, window._interactive_explorer_process, log_path)

    assert "pywebview" in shown["why"].casefold()
    assert "traceback" not in shown["why"].casefold()
    assert "requirements_interactive.txt" in shown["how"]


def test_graph_payload_rejects_nonfinite_weights_and_dangling_edges():
    node = {"id": "word:a", "label": "a", "node_type": "word"}
    with pytest.raises(ValueError, match="finite"):
        build_graph_payload(
            [node], [{"source": "word:a", "target": "word:b", "weight": float("inf")}],
            analysis_id="bad", analysis_type="network_text",
        )

    with pytest.raises(ValueError, match="endpoint"):
        build_graph_payload(
            [node], [{"source": "word:a", "target": "word:b", "weight": 1}],
            analysis_id="bad", analysis_type="network_text",
        )


def test_bundle_publishes_portable_graph_and_indexed_text_evidence(tmp_path):
    text = (
        "**** *id_01 *sexo_F\n"
        "governo aprovou medida social escola\n"
        "**** *id_02 *sexo_M\n"
        "governo pesquisa medida politica escola"
    )
    graph = build_graph_payload(
        [
            {"id": "word:governo", "label": "governo", "node_type": "word", "metrics": {}},
            {"id": "word:medida", "label": "medida", "node_type": "word", "metrics": {}},
        ],
        [{"source": "word:governo", "target": "word:medida", "weight": 1.0}],
        analysis_id="test-evidence", analysis_type="network_text",
    )
    with CorpusBuilder(strict=False, uce_size=20).build(text) as corpus:
        manifest_path = write_explorer_bundle(tmp_path / "interactive", graph, corpus)

    manifest = validate_manifest(manifest_path, verify_hash=True)
    assert manifest["ok"] is True
    graph_path = tmp_path / "interactive" / "graph.json"
    persisted = json.loads(graph_path.read_text(encoding="utf-8"))
    stored_hash = persisted.pop("graph_hash")
    assert stored_hash == _graph_digest(persisted)
    assert persisted["provenance"]["corpus_sha256"]
    assert next(node for node in persisted["nodes"] if node["id"] == "word:governo")["frequency_units"] == 2

    bridge = ExplorerBridge(manifest_path.parent, dialogs=False)
    view_state = {
        "schema_version": 1,
        "graph_hash": stored_hash,
        "position_scale": 20,
        "positions": {"word:governo": {"x": 20, "y": -10}},
    }
    assert bridge.save_view(view_state)
    assert bridge.get_view()["position_scale"] == 20
    with pytest.raises(ValueError, match="escala das posições"):
        bridge.save_view({**view_state, "position_scale": 10})
    # Mapa AFC: escala própria e apenas rótulos arrastados pela pessoa.
    assert bridge.save_view({**view_state, "position_scale": 300, "afc_layout_version": 2,
                             "moved": ["word:governo", "word:inexistente"]})
    afc_view = bridge.get_view()
    assert afc_view["position_scale"] == 300
    assert afc_view["afc_layout_version"] == 2
    assert afc_view["moved"] == ["word:governo"]

    with sqlite3.connect(tmp_path / "interactive" / "evidence.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM units").fetchone()[0] > 0
        assert connection.execute(
            "SELECT value FROM unit_metadata WHERE variable='sexo' AND value='F'"
        ).fetchone() == ("F",)
        assert connection.execute(
            "SELECT SUM(count) FROM node_terms WHERE node_id='word:governo'"
        ).fetchone()[0] == 2


def test_lda_bundle_keeps_document_probabilities_and_topic_term_evidence(tmp_path):
    text = (
        "**** *id_01 *sexo_F\n"
        "governo escola publica\n"
        "**** *id_02 *sexo_M\n"
        "mercado empresa privada"
    )
    with CorpusBuilder(strict=False, uce_size=40).build(text) as corpus:
        first, second = (int(uci.ident) for uci in corpus.ucis)
        model = SimpleNamespace(
            topic_terms=[
                TopicTerms(topic_id=0, label="política", terms=[("governo", 0.8)]),
                TopicTerms(topic_id=1, label="mercado", terms=[("empresa", 0.7)]),
            ],
            topic_labels=["política", "mercado"],
            doc_topic_rows=[
                DocTopicRow(doc_id=first, doc_label="Documento 1", topic_probabilities=[0.8, 0.2]),
                DocTopicRow(doc_id=second, doc_label="Documento 2", topic_probabilities=[0.1, 0.9]),
            ],
            backend="test-lda",
        )
        graph, memberships, rankings = build_lda_graph(
            SimpleNamespace(model_result=model), analysis_id="lda-test"
        )
        manifest = write_explorer_bundle(
            tmp_path / "lda", graph, corpus, memberships=memberships, term_rankings=rankings
        )

    bridge = ExplorerBridge(manifest.parent, dialogs=False)
    topic_evidence = bridge.get_evidence({"node_id": "topic:lda:1"})
    assert topic_evidence["total"] == 2
    assert {row["unit_kind"] for row in topic_evidence["items"]} == {"uci"}
    assert sorted(row["score"] for row in topic_evidence["items"]) == [0.1, 0.8]
    relevance = bridge.get_evidence(
        {"node_id": "topic:lda:1"}, sort_key="relevancia", descending=True
    )
    assert relevance["items"][0]["score"] == pytest.approx(1.0)
    assert relevance["items"][1]["score"] == pytest.approx(0.0)
    assert relevance["items"][1]["membership_weight"] == pytest.approx(0.1)
    term_evidence = bridge.get_evidence({"source_id": "topic:lda:1", "target_id": "term:governo"})
    assert term_evidence["total"] == 1
    assert term_evidence["items"][0]["count"] >= 1
    assert bridge.get_node("topic:lda:1")["term_rankings"][0]["value"] == 0.8


def test_chd_bundle_uses_effective_class_uce_map_for_evidence(tmp_path):
    text = "**** *id_01\ngoverno escola medida\n**** *id_02\nempresa mercado"
    with CorpusBuilder(strict=False, uce_size=15).build(text) as corpus:
        uce_ids = [int(uce.ident) for uci in corpus.ucis for uce in uci.uces]
        result = SimpleNamespace(
            class_sizes={1: len(uce_ids)},
            profiles={1: [("governo", 9.5, 2, 50.0, "+")]},
            classification_engine="native",
        )
        runner = SimpleNamespace(_effective_class_uce_map={1: uce_ids}, corpus=corpus)
        graph, memberships, rankings = build_chd_graph(result, runner, analysis_id="chd-test")
        manifest = write_explorer_bundle(
            tmp_path / "chd", graph, corpus, memberships=memberships, term_rankings=rankings
        )

    bridge = ExplorerBridge(manifest.parent, dialogs=False)
    evidence = bridge.get_evidence({"node_id": "topic:chd:1"})
    assert evidence["total"] == len(uce_ids)
    assert {row["unit_kind"] for row in evidence["items"]} == {"uce"}
    term_evidence = bridge.get_evidence({"source_id": "topic:chd:1", "target_id": "term:governo"})
    assert term_evidence["total"] > 0


def test_chd_graph_uses_afc2dl_points_as_map(tmp_path):
    """Com os pontos do AFC2DL, o explorador mostra o mesmo mapa (sem roda de arestas)."""
    (tmp_path / "afc_row.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "afc2dl_points.csv").write_text(
        '"term","x","y","classe","chi2","cex","color"\n'
        '"governo",1.5,0.5,1,40,3,"#FF0076"\n'
        '"escola",1.0,1.0,1,10,1,"#FF0076"\n'
        '"mercado",-1.0,-2.0,2,20,2,"#00B900"\n'
        '"oculto",0,0,2,5,0.8,"#00B900"\n',
        encoding="utf-8",
    )
    (tmp_path / "AFC2DL.png_notplotted.csv").write_text(
        '"";"";"";"";"oculto";""\n"1";"oculto";"0";"0";"1";"5"\n', encoding="utf-8"
    )
    result = SimpleNamespace(
        class_sizes={1: 1, 2: 1},
        profiles={1: [("governo", 40.0)], 2: [("mercado", 20.0)]},
        classification_engine="native",
        afc_row_path=tmp_path / "afc_row.csv",
        afc2dl_notplotted_path=tmp_path / "AFC2DL.png_notplotted.csv",
    )
    runner = SimpleNamespace(_effective_class_uce_map={1: [1], 2: [2]}, corpus=None)
    graph, _memberships, rankings = build_chd_graph(result, runner, analysis_id="chd-afc")

    assert graph["graph_kind"] == "afc_map"
    assert graph["edges"] == []
    terms = {node["label"]: node for node in graph["nodes"] if node["node_type"] == "term"}
    assert set(terms) == {"governo", "escola", "mercado"}
    assert terms["governo"]["position"] == {"x": 1.5, "y": -0.5}
    assert terms["governo"]["metrics"]["label_scale"] == 3
    assert terms["mercado"]["metadata"]["color"] == "#00B900"
    topic_1 = next(node for node in graph["nodes"] if node["id"] == "topic:chd:1")
    assert topic_1["position"] == {"x": 1.25, "y": -0.75}
    assert len(rankings) == 2


def test_topic_scores_and_bh_metadata_edges_are_document_level_and_auditable(tmp_path):
    documents = []
    memberships = []
    for index in range(12):
        group = "A" if index < 6 else "B"
        topic_id = f"topic:{group}"
        documents.append(f"**** *id_{index:02d} *grupo_{group}\n" +
                         ("governo politica escola publica" if group == "A" else "mercado empresa trabalho renda"))
        memberships.append({"unit_id": index, "topic_id": topic_id, "weight": 1.0, "is_primary": True})
    for index in range(12, 16):
        group = "A" if index < 14 else "B"
        documents.append(f"**** *id_{index:02d}\ntexto sem valor de grupo")
        memberships.append({"unit_id": index, "topic_id": f"topic:{group}", "weight": 1.0, "is_primary": True})
    graph = build_graph_payload(
        [
            {"id": "topic:A", "label": "Tópico A", "node_type": "topic", "community": 1},
            {"id": "topic:B", "label": "Tópico B", "node_type": "topic", "community": 2},
        ],
        [], analysis_id="topic-metadata-test", analysis_type="lda", graph_kind="topic_term", unit_kind="uci",
    )
    with CorpusBuilder(strict=False, uce_size=40).build("\n".join(documents)) as corpus:
        manifest = write_explorer_bundle(
            tmp_path / "topic", graph, corpus, memberships=memberships
        )

    explorer = validate_explorer_bundle(manifest.parent)[1]
    categories = [node for node in explorer["nodes"] if node["node_type"] == "metadata_category"]
    assert {node["metadata"]["value"] for node in categories} == {"A", "B"}
    edges = [edge for edge in explorer["edges"] if edge["edge_type"] == "topic_category"]
    assert len(edges) == 2
    assert all(edge["details"]["association_unit"] == "UCI" for edge in edges)
    assert all(edge["details"]["q_value_bh"] <= 0.05 for edge in edges)
    assert {edge["details"]["test"] for edge in edges} == {"Fisher bilateral"}
    assert {(edge["details"]["topic_documents"], edge["details"]["other_documents"]) for edge in edges} == {(6, 6)}

    bridge = ExplorerBridge(manifest.parent, dialogs=False)
    topic_id, category_id = edges[0]["source"], edges[0]["target"]
    evidence = bridge.get_evidence({"source_id": topic_id, "target_id": category_id})
    assert evidence["total"] == 6
    assert {row["unit_kind"] for row in evidence["items"]} == {"uci"}
    category_evidence = bridge.get_evidence({"node_id": category_id})
    assert category_evidence["total"] == 6
    with sqlite3.connect(manifest.parent / "evidence.sqlite") as connection:
        score_rows = connection.execute(
            "SELECT metric,COUNT(*) FROM unit_scores WHERE topic_id=? GROUP BY metric", (topic_id,)
        ).fetchall()
    assert {metric for metric, _count in score_rows} == {"N-TF-IDF", "N-Simi", "Especificidade"}
    assert {count for _metric, count in score_rows} == {8}


def test_multi_uce_document_aggregates_lexical_occurrences_once_per_term(tmp_path):
    text = "**** *id_01 *grupo_A\ngoverno escola medida. governo trabalho empresa."
    with CorpusBuilder(strict=False, uce_size=2).build(text) as corpus:
        uci_id = int(corpus.ucis[0].ident)
        graph = build_graph_payload(
            [{"id": "term:governo", "label": "governo", "node_type": "term"}], [],
            analysis_id="multi-uce", analysis_type="lda", graph_kind="topic_term", unit_kind="uci",
        )
        manifest = write_explorer_bundle(tmp_path / "multi", graph, corpus)
    with sqlite3.connect(manifest.parent / "evidence.sqlite") as connection:
        observed = connection.execute(
            "SELECT count FROM node_terms WHERE node_id='term:governo' AND unit_id=?", (uci_id,)
        ).fetchone()
    assert observed == (2,)


def test_network_explorer_mirrors_static_render_points(tmp_path):
    """A rede textual no explorador usa posição, tamanho e cor finais da figura."""
    from types import SimpleNamespace

    from src.analysis.interactive_explorer import build_network_graph

    image = tmp_path / "network_text.png"
    (tmp_path / "network_render_points.csv").write_text(
        "node,label,x,y,font_data,community,color\n"
        "uso,uso,0,0,4,1,#F07F0A\n"
        "dado,dado,10,5,2,2,#2E9E3F\n",
        encoding="utf-8",
    )
    result = SimpleNamespace(
        graph_image_path=image,
        nodes_table=[
            {"id": "uso", "label": "uso", "community": 1, "frequency": 9, "x": 99, "y": 99},
            {"id": "dado", "label": "dado", "community": 2, "frequency": 3},
            {"id": "oculto", "label": "oculto", "community": 2, "frequency": 1},
        ],
        edges_table=[{"source": "uso", "target": "dado", "weight": 2.0}],
    )
    graph = build_network_graph(result, analysis_id="x")
    assert graph["graph_kind"] == "gephi_map"
    nodes = {n["id"]: n for n in graph["nodes"]}
    assert nodes["word:uso"]["position"] == {"x": -2000.0, "y": 1000.0}
    assert nodes["word:dado"]["position"] == {"x": 2000.0, "y": -1000.0}
    assert float(nodes["word:uso"]["metadata"]["font"]) == 1600.0
    assert nodes["word:oculto"]["metadata"]["hidden"] == "1"
    assert nodes["word:dado"]["metadata"]["color"] == "#2E9E3F"



def test_bridge_exposes_only_methods_to_pywebview():
    """O pywebview percorre os atributos públicos do js_api; dados e a janela
    nativa precisam ficar privados para não travar o explorador."""
    import re
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "src" / "interactive_explorer.py").read_text(encoding="utf-8")
    bridge = source[source.index("class ExplorerBridge:"):]
    bridge = bridge[: bridge.index("\ndef ")]
    public = sorted(set(re.findall(r"self\.([a-zA-Z]\w*)\s*=", bridge)))
    assert public == []
    assert "bridge.window" not in source


def test_thematic_map_explorer_mirrors_expression_network(tmp_path):
    """O Mapa Temático ganha explorador com a rede de expressões da figura."""
    import networkx as nx
    from types import SimpleNamespace

    from src.analysis.interactive_explorer import build_readable_map_graph
    from src.analysis.readable_network_plot import write_readable_network_plot

    graph = nx.Graph()
    graph.add_edge("ensino", "pesquisa", weight=0.8)
    graph.add_edge("pesquisa", "extensao", weight=0.5)
    image = tmp_path / "expression_network.png"
    write_readable_network_plot(graph, image, title="t", community_by_node={"ensino": 0, "pesquisa": 0, "extensao": 1})
    edges_csv = tmp_path / "expression_edges.csv"
    edges_csv.write_text("source;target;cooccurrence;association_weight\nensino;pesquisa;4;0.8\npesquisa;extensao;2;0.5\n", encoding="utf-8")
    result = SimpleNamespace(expression_network_image_path=image, edges_csv_path=edges_csv, nodes_csv_path=None)
    payload = build_readable_map_graph(result, analysis_id="x")
    assert payload["graph_kind"] == "readable_map"
    assert {n["label"] for n in payload["nodes"]} == {"ensino", "pesquisa", "extensao"}
    assert len(payload["edges"]) == 2
    assert all(float(n["metadata"]["radius"]) > 0 and n["metadata"]["color"] for n in payload["nodes"])
