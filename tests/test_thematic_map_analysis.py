from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from src.core.corpus import Corpus


def _make_corpus_with_expressions(include_expressions: bool = True) -> MagicMock:
    corpus = MagicMock(spec=Corpus)
    words = [
        "inteligencia_artificial" if include_expressions else "inteligencia",
        "aprendizado_maquina" if include_expressions else "aprendizado",
        "saude_publica" if include_expressions else "saude",
        "politica_publica" if include_expressions else "politica",
        "dados",
        "modelo",
        "hospital",
        "governo",
    ]
    corpus.formes = {}
    corpus.lems = {}
    for word in words:
        item = MagicMock()
        item.forme = word
        item.lem = word
        item.freq = 5
        item.act = 1
        corpus.formes[word] = item
        corpus.lems[word] = item

    texts = [
        (0, f"{words[0]} dados modelo {words[1]} dados"),
        (1, f"{words[0]} modelo {words[1]} dados"),
        (2, f"{words[2]} hospital governo {words[3]}"),
        (3, f"{words[2]} {words[3]} governo hospital"),
    ]
    ucis = []
    for idx, (uce_id, _text) in enumerate(texts):
        uci = MagicMock()
        uci.ident = idx
        uci.paras = {"title": f"Doc_{idx}"}
        uce = MagicMock()
        uce.ident = uce_id
        uci.uces = [uce]
        ucis.append(uci)
    corpus.ucis = ucis
    corpus.get_uces = MagicMock(return_value=texts)
    corpus.getconcorde = MagicMock(side_effect=lambda ids: [(uid, txt) for uid, txt in texts if uid in ids])
    corpus.lexicon = None
    corpus.parametres = {}
    return corpus


def test_thematic_map_uses_filtered_terms_without_prepared_multiwords(tmp_path) -> None:
    from src.analysis.thematic_map_analysis import ThematicMapAnalysis, ThematicMapParams

    result = ThematicMapAnalysis().run(
        _make_corpus_with_expressions(include_expressions=False),
        tmp_path,
        ThematicMapParams(min_freq=1, min_cooc=1, top_edges=20, max_nodes=40),
    )

    summary = json.loads(result.summary_json_path.read_text(encoding="utf-8"))
    assert summary["source_mode"] == "filtered_terms"
    assert "sem expressões compostas" in summary["interpretation_note"].lower()
    assert result.strategic_map_image_path.exists()


def test_thematic_map_falls_back_when_matrix_cooccurrence_is_too_sparse(tmp_path) -> None:
    from src.analysis.thematic_map_analysis import ThematicMapAnalysis, ThematicMapParams

    result = ThematicMapAnalysis().run(
        _make_corpus_with_expressions(include_expressions=False),
        tmp_path,
        ThematicMapParams(min_freq=1, min_cooc=99, top_edges=20, max_nodes=40),
    )

    summary = json.loads(result.summary_json_path.read_text(encoding="utf-8"))
    assert summary["source_mode"] == "filtered_terms"
    assert summary["network_fallback"] in {"relaxed_cooccurrence", "sequential_window"}
    assert result.n_edges >= 1
    assert result.strategic_map_image_path.exists()


def test_thematic_map_generates_network_communities_and_strategy(tmp_path) -> None:
    from src.analysis.thematic_map_analysis import ThematicMapAnalysis, ThematicMapParams

    result = ThematicMapAnalysis().run(
        _make_corpus_with_expressions(include_expressions=True),
        tmp_path,
        ThematicMapParams(min_freq=1, min_cooc=1, top_edges=20, max_nodes=40),
    )

    assert result.analysis_type == "thematic_map"
    assert result.expression_network_image_path.exists()
    assert result.strategic_map_image_path.exists()
    assert result.nodes_csv_path.exists()
    assert result.edges_csv_path.exists()
    assert result.communities_csv_path.exists()
    assert result.strategic_map_csv_path.exists()
    assert result.representative_sentences_csv_path.exists()

    summary = json.loads(result.summary_json_path.read_text(encoding="utf-8"))
    assert summary["source_mode"] == "expressions"
    assert summary["multiword_expression_count"] >= 4
    assert summary["community_count"] >= 1
    assert summary["community_legend"]
    assert all(str(item["community_code"]).startswith("C") for item in summary["community_legend"])
    assert all(str(item["community_code"]).startswith("C") for item in summary["communities"])
    assert summary["representative_sentences_count"] >= 1
    assert "Temas motores" in {item["quadrant"] for item in summary["communities"]}
