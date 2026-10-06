"""
Smoke tests para a registry e dialogos da Suite Semantica Classica (Task 4).
Garante que a arquitetura da UI esta pronta para receber as analises das Tasks 5-11.
"""

from __future__ import annotations

import pytest

from src.ui.main_window import SEMANTIC_REGISTRY, SemanticAnalysisEntry
from src.ui.dialogs.semantic_analysis_dialogs import (
    YAKEDialog,
    LDADialog,
    KeywordAssociationsDialog,
    ThematicMapDialog,
)


class TestSemanticRegistrySmoke:

    def test_registry_has_all_entries(self):
        """Registry deve conter apenas as analises semanticas ativas."""
        expected_keys = {
            "yake", "lda", "keyword_associations", "thematic_map"
        }
        assert set(SEMANTIC_REGISTRY.keys()) == expected_keys

    def test_thematic_chd_is_retired(self):
        """CHD Temático foi aposentado: rótulos de classe agora vêm da própria CHD."""
        from src.core.analysis_dispatch import ANALYSIS_REGISTRY

        assert "thematic_chd" not in SEMANTIC_REGISTRY
        assert "thematic_chd" not in ANALYSIS_REGISTRY

    @pytest.mark.parametrize("key,expected_class,expected_image,expected_table,fallback", [
        ("yake", YAKEDialog, "yake_ranking.png", "yake_keyphrases.csv", None),
        ("lda", LDADialog, "lda_distribution.png", "lda_terms_beta.csv", None),
        ("keyword_associations", KeywordAssociationsDialog, "keyword_associations_bars.png", "keyword_associations.csv", None),
        ("thematic_map", ThematicMapDialog, "strategic_map.png", "thematic_communities.csv", None),
    ])
    def test_registry_entry_contracts(self, key, expected_class, expected_image, expected_table, fallback):
        """As entradas da registry devem estar corretamente tipadas e mapeadas."""
        entry = SEMANTIC_REGISTRY[key]
        assert isinstance(entry, SemanticAnalysisEntry)
        assert entry.analysis_type == key
        assert entry.dialog_class is expected_class
        assert entry.primary_image_field == expected_image
        assert entry.primary_table_field == expected_table
        assert entry.legacy_fallback_analysis_type == fallback

    def test_associative_heatmap_is_retired(self):
        """Heatmap Associativo foi substituído por Associações de Palavras-chave."""
        from src.core.analysis_dispatch import ANALYSIS_REGISTRY

        assert "associative_heatmap" not in SEMANTIC_REGISTRY
        assert "associative_heatmap" not in ANALYSIS_REGISTRY

    def test_runner_factory_is_callable(self):
        for entry in SEMANTIC_REGISTRY.values():
            assert callable(entry.runner_factory)
            assert callable(entry.history_metadata_adapter)

    def test_registry_history_adapters_accept_lda_and_thematic_map_results(self, tmp_path):
        import numpy as np

        from src.analysis.lda_analysis import LDAResult
        from src.analysis.thematic_map_analysis import ThematicMapResult
        from src.analysis.topic_modeling import DocTopicRow, LDAModelResult, TopicTerms

        lda_result = LDAResult(
            analysis_type="lda",
            output_dir=tmp_path,
            model_result=LDAModelResult(
                topic_terms=[TopicTerms(topic_id=0, label="T0", terms=[("dados", 1.0)])],
                doc_topic_rows=[DocTopicRow(doc_id=0, doc_label="Doc_0", topic_probabilities=[1.0])],
                perplexity=None,
                n_topics=1,
                topic_labels=["T0"],
                doc_topic_matrix=np.array([[1.0]]),
            ),
            topics_csv_path=tmp_path / "lda_topics.csv",
            doc_topic_csv_path=tmp_path / "lda_doc_topic.csv",
            terms_beta_csv_path=tmp_path / "lda_terms_beta.csv",
            documents_gamma_csv_path=tmp_path / "lda_documents_gamma.csv",
            distribution_image_path=tmp_path / "lda_distribution.png",
            top_terms_image_path=tmp_path / "lda_top_terms.png",
            heatmap_image_path=tmp_path / "lda_doc_topic_heatmap.png",
            k_requested=1,
            k_effective=1,
        )
        thematic_map_result = ThematicMapResult(
            analysis_type="thematic_map",
            output_dir=tmp_path,
            expression_network_image_path=tmp_path / "expression_network.png",
            strategic_map_image_path=tmp_path / "strategic_map.png",
            nodes_csv_path=tmp_path / "expression_nodes.csv",
            edges_csv_path=tmp_path / "expression_edges.csv",
            communities_csv_path=tmp_path / "thematic_communities.csv",
            strategic_map_csv_path=tmp_path / "strategic_map.csv",
            representative_sentences_csv_path=tmp_path / "thematic_representative_sentences.csv",
            summary_json_path=tmp_path / "thematic_map_summary.json",
            n_nodes=2,
            n_edges=1,
            community_count=1,
        )

        lda_meta = SEMANTIC_REGISTRY["lda"].history_metadata_adapter(lda_result)
        thematic_meta = SEMANTIC_REGISTRY["thematic_map"].history_metadata_adapter(thematic_map_result)

        assert lda_meta["analysis_type"] == "lda"
        assert lda_meta["graph_gallery"]["Distribuição de Tópicos"] == str(tmp_path / "lda_distribution.png")
        assert thematic_meta["analysis_type"] == "thematic_map"
        assert thematic_meta["graph_gallery"]["Mapa Estratégico"] == str(tmp_path / "strategic_map.png")

    def test_lda_dialog_declares_help_for_all_visible_options(self):
        expected = {
            "k",
            "method",
            "seed",
            "min_freq",
            "max_features",
            "n_iter",
            "gibbs_burnin",
            "gibbs_iter",
            "gibbs_thin",
            "enable_k_tuning",
            "k_range",
            "use_lemmas",
            "enable_advanced_diagnostics",
            "stability_n_seeds",
        }

        assert expected.issubset(set(LDADialog.HELP_TEXTS))
        assert all(str(LDADialog.HELP_TEXTS[key]).strip() for key in expected)
