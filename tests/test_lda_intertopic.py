"""Mapa de distância entre tópicos do LDA (método LDAvis)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analysis.lda_intertopic import (
    compute_intertopic,
    relevance_ranking,
    render_intertopic_html,
    topic_term_matrix,
)

VOCAB = ["saude", "hospital", "medico", "escola", "aluno", "professor", "voto", "eleicao"]


def _toy():
    # Tópicos 1 e 2 compartilham vocabulário (saúde); o 3 é educação.
    phi = np.array([
        [0.40, 0.30, 0.20, 0.02, 0.02, 0.02, 0.02, 0.02],
        [0.35, 0.25, 0.30, 0.02, 0.02, 0.02, 0.02, 0.02],
        [0.02, 0.02, 0.02, 0.40, 0.30, 0.20, 0.02, 0.02],
    ])
    theta = np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8], [0.6, 0.2, 0.2]])
    lengths = np.array([100, 80, 120, 50])
    term_freq = (theta * lengths[:, None]) @ phi
    return phi, theta, lengths, term_freq


def test_similar_topics_are_closer_and_sizes_sum_to_one():
    phi, theta, lengths, term_freq = _toy()
    data = compute_intertopic(phi, theta, lengths, term_freq, VOCAB, ["a", "b", "c"])
    topics = data["topics"]
    assert abs(sum(t["proportion"] for t in topics) - 1.0) < 1e-9
    pos = [np.array([t["x"], t["y"]]) for t in topics]
    assert np.linalg.norm(pos[0] - pos[1]) < np.linalg.norm(pos[0] - pos[2])
    assert data["salient"], "visão geral precisa de termos salientes"
    for term in data["terms"]:
        assert abs(sum(term["by_topic"]) - term["freq"]) < 0.05


def test_relevance_lambda_one_follows_phi_and_zero_follows_lift():
    phi, theta, lengths, term_freq = _toy()
    data = compute_intertopic(phi, theta, lengths, term_freq, VOCAB, ["a", "b", "c"])
    assert relevance_ranking(data, 2, 1.0, 3) == ["escola", "aluno", "professor"]
    # λ=0: exclusividade; termos de saúde não aparecem no topo do tópico de educação.
    assert relevance_ranking(data, 2, 0.0, 1)[0] in {"escola", "aluno", "professor"}


def test_topic_term_matrix_prefers_full_model_matrix():
    phi, *_ = _toy()
    model = SimpleNamespace(n_topics=3, topic_word_matrix=phi * 5, topic_terms=[])
    out = topic_term_matrix(model, VOCAB)
    assert np.allclose(out.sum(axis=1), 1.0)
    assert np.allclose(out, phi / phi.sum(axis=1, keepdims=True))


def test_html_is_self_contained_and_escapes_payload():
    phi, theta, lengths, term_freq = _toy()
    data = compute_intertopic(phi, theta, lengths, term_freq, VOCAB, ["</script><b>", "b", "c"])
    html = render_intertopic_html(data)
    assert "__INTERTOPIC_JSON__" not in html and "__CAN_OPEN_NETWORK__" not in html
    assert "</script><b>" not in html
    assert "<script src" not in html  # sem dependências externas (funciona offline)


def test_explorer_bundle_opens_intertopic_first(tmp_path):
    from src.interactive_explorer import load_intertopic_data, render_intertopic_page

    phi, theta, lengths, term_freq = _toy()
    data = compute_intertopic(phi, theta, lengths, term_freq, VOCAB, ["a", "b", "c"])
    (tmp_path / "intertopic.json").write_text(json.dumps(data), encoding="utf-8")
    loaded = load_intertopic_data(tmp_path)
    assert loaded is not None and len(loaded["topics"]) == 3
    assert "const CAN_OPEN_NETWORK = true" in render_intertopic_page(loaded)
    (tmp_path / "intertopic.json").write_text("{\"schema\": \"outro\"}", encoding="utf-8")
    assert load_intertopic_data(tmp_path) is None
