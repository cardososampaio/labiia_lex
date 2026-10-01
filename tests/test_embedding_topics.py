import numpy as np

from src.analysis.embedding_topics import (
    build_embedding_topic_payload,
    split_token_ids,
)


def test_token_chunking_preserves_all_content_without_overlap():
    chunks = split_token_ids(list(range(11)), max_sequence_length=6, special_tokens=2)
    assert chunks == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10]]
    assert [token for chunk in chunks for token in chunk] == list(range(11))


def test_embedding_topics_returns_typed_graph_and_real_unit_memberships():
    units = [
        {"id": 101, "uci_id": 11, "text": "escola ensino aprendizagem"},
        {"id": 102, "uci_id": 11, "text": "aluno escola professor"},
        {"id": 201, "uci_id": 22, "text": "empresa mercado emprego"},
        {"id": 202, "uci_id": 22, "text": "trabalho empresa renda"},
    ]
    embeddings = np.asarray([[1.0, 0], [0.9, 0.1], [0, 1], [0.1, 0.9]], dtype=np.float32)

    result = build_embedding_topic_payload(
        units,
        embeddings,
        analysis_id="embedding-test",
        params={"k": 2, "unit_kind": "uce", "random_state": 42},
        model_fingerprint="model-sha",
    )

    assert result["graph"]["graph_kind"] == "embedding_topics"
    topics = [node for node in result["graph"]["nodes"] if node["node_type"] == "topic"]
    assert len(topics) == 2
    assert len(result["memberships"]) == 4
    assert {row["unit_id"] for row in result["memberships"]} == {101, 102, 201, 202}
    assert all(row["is_primary"] and 0.0 <= row["weight"] <= 1.0 for row in result["memberships"])
    assert any(edge["edge_type"] == "topic_similarity" for edge in result["graph"]["edges"])
    assert len(result["term_rankings"]) <= 40
