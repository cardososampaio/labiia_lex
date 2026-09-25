"""
LabiiaLex - Modulos de Analise
===============================

Public surface of the analysis package. Names are resolved lazily (PEP 562):
importing this package no longer pulls scipy, networkx or subprocess-heavy
modules at application startup. Every historical name remains importable
exactly as before, including ``from src.analysis import CHDAnalysis``.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

_EXPORTS: dict[str, str] = {
    "StatisticsAnalysis": ".statistics",
    "CorpusStatistics": ".statistics",
    "CHDAnalysis": ".chd_reinert",
    "CHDResult": ".chd_reinert",
    "SimilarityAnalysis": ".similarity",
    "SimilarityResult": ".similarity",
    "SIMILARITY_COEFFICIENTS": ".similarity",
    "WordCloudAnalysis": ".wordcloud",
    "WordCloudResult": ".wordcloud",
    "PrototypicalAnalysis": ".prototypical",
    "PrototypicalResult": ".prototypical",
    "LabbeAnalysis": ".labbe",
    "LabbeResult": ".labbe",
    "Concordancer": ".concordancer",
    "ConcordanceContext": ".concordancer",
    "ConcordanceResult": ".concordancer",
    "ConcordancerError": ".concordancer",
    "SpecificitiesAnalysis": ".specificities",
    "SpecificitiesResult": ".specificities",
    "SpecificityEntry": ".specificities",
    "SpecificitiesAnalysisError": ".specificities",
    "ColoredCorpusExporter": ".colored_corpus",
    "FrequencyAnalysis": ".frequency",
    "FrequencyAnalysisError": ".frequency",
    "FrequencyEntry": ".frequency",
    "FrequencyResult": ".frequency",
    "Chi2MatrixAnalysis": ".chi2_matrix",
    "Chi2MatrixAnalysisError": ".chi2_matrix",
    "Chi2Result": ".chi2_matrix",
    "MatrixAnalysisAdapter": ".matrix_adapter",
    "MatrixAnalysisAdapterError": ".matrix_adapter",
    "MatrixAFCResult": ".matrix_adapter",
    "MatrixCHDResult": ".matrix_adapter",
    "MatrixSimilarityResult": ".matrix_adapter",
    "KeynessExtraAnalysis": ".keyness_extra",
    "KeynessExtraAnalysisError": ".keyness_extra",
    "KeynessExtraResult": ".keyness_extra",
    "KeynessRAnalysis": ".keyness_r",
    "KeynessRAnalysisError": ".keyness_r",
    "KeynessRResult": ".keyness_r",
    "KeynessRRow": ".keyness_r",
    "BigramNetworkExtraAnalysis": ".bigram_network_extra",
    "BigramNetworkExtraAnalysisError": ".bigram_network_extra",
    "BigramNetworkExtraResult": ".bigram_network_extra",
    "TrigramNetworkExtraAnalysis": ".trigram_network_extra",
    "TrigramNetworkExtraAnalysisError": ".trigram_network_extra",
    "TrigramNetworkExtraResult": ".trigram_network_extra",
    "WordfishExtraAnalysis": ".wordfish_extra",
    "WordfishExtraAnalysisError": ".wordfish_extra",
    "WordfishExtraResult": ".wordfish_extra",
    "XRayExtraAnalysis": ".xray_extra",
    "XRayExtraAnalysisError": ".xray_extra",
    "XRayExtraResult": ".xray_extra",
    "SentimentExtraAnalysis": ".sentiment_extra",
    "SentimentExtraAnalysisError": ".sentiment_extra",
    "SentimentExtraResult": ".sentiment_extra",
    "WordTreeExtraAnalysis": ".word_tree_extra",
    "WordTreeExtraAnalysisError": ".word_tree_extra",
    "WordTreeExtraResult": ".word_tree_extra",
    "NetworkTextAnalysis": ".network_text_analysis",
    "NetworkTextAnalysisError": ".network_text_analysis",
    "NetworkTextAnalysisResult": ".network_text_analysis",
    "VoyantSuiteAnalysis": ".voyant_suite",
    "VoyantSuiteAnalysisError": ".voyant_suite",
    "VoyantSuiteResult": ".voyant_suite",
    "EmotionsAnalysis": ".emotions",
    "EmotionsAnalysisError": ".emotions",
    "EmotionsResult": ".emotions",
    "SemanticAnalysisError": ".semantic_contracts",
    "ArtifactManifest": ".semantic_contracts",
    "BaseSemanticParams": ".semantic_contracts",
    "BaseSemanticResult": ".semantic_contracts",
    "KeyphraseCandidate": ".semantic_contracts",
    "SemanticTextBundle": ".semantic_text_base",
    "SparseMatrixBundle": ".semantic_text_base",
    "SemanticDocument": ".semantic_text_base",
    "SemanticSegment": ".semantic_text_base",
    "build_cooccurrence_matrix": ".association_metrics",
    "compute_ppmi": ".association_metrics",
    "rank_association_pairs": ".association_metrics",
    "AssociationPair": ".association_metrics",
    "train_lda": ".topic_modeling",
    "generate_topic_labels": ".topic_modeling",
    "LDAModelResult": ".topic_modeling",
    "TopicTerms": ".topic_modeling",
    "DocTopicRow": ".topic_modeling",
    "extract_ranked_keyphrases": ".keyphrase_yake",
    "GraphNode": ".semantic_graph_exports",
    "GraphEdge": ".semantic_graph_exports",
    "write_nodes_csv": ".semantic_graph_exports",
    "write_edges_csv": ".semantic_graph_exports",
    "write_summary_json": ".semantic_graph_exports",
    "write_diagnostics_json": ".semantic_graph_exports",
}

__all__ = list(_EXPORTS)

if TYPE_CHECKING:  # pragma: no cover - static surface for type checkers
    from .statistics import StatisticsAnalysis, CorpusStatistics
    from .chd_reinert import CHDAnalysis, CHDResult
    from .similarity import SimilarityAnalysis, SimilarityResult, SIMILARITY_COEFFICIENTS
    from .wordcloud import WordCloudAnalysis, WordCloudResult
    from .prototypical import PrototypicalAnalysis, PrototypicalResult
    from .labbe import LabbeAnalysis, LabbeResult
    from .concordancer import (
        Concordancer,
        ConcordanceContext,
        ConcordanceResult,
        ConcordancerError,
    )
    from .specificities import (
        SpecificitiesAnalysis,
        SpecificitiesResult,
        SpecificityEntry,
        SpecificitiesAnalysisError,
    )
    from .colored_corpus import ColoredCorpusExporter
    from .frequency import (
        FrequencyAnalysis,
        FrequencyAnalysisError,
        FrequencyEntry,
        FrequencyResult,
    )
    from .chi2_matrix import (
        Chi2MatrixAnalysis,
        Chi2MatrixAnalysisError,
        Chi2Result,
    )
    from .matrix_adapter import (
        MatrixAnalysisAdapter,
        MatrixAnalysisAdapterError,
        MatrixAFCResult,
        MatrixCHDResult,
        MatrixSimilarityResult,
    )
    from .keyness_extra import (
        KeynessExtraAnalysis,
        KeynessExtraAnalysisError,
        KeynessExtraResult,
    )
    from .keyness_r import (
        KeynessRAnalysis,
        KeynessRAnalysisError,
        KeynessRResult,
        KeynessRRow,
    )
    from .bigram_network_extra import (
        BigramNetworkExtraAnalysis,
        BigramNetworkExtraAnalysisError,
        BigramNetworkExtraResult,
    )
    from .trigram_network_extra import (
        TrigramNetworkExtraAnalysis,
        TrigramNetworkExtraAnalysisError,
        TrigramNetworkExtraResult,
    )
    from .wordfish_extra import (
        WordfishExtraAnalysis,
        WordfishExtraAnalysisError,
        WordfishExtraResult,
    )
    from .xray_extra import (
        XRayExtraAnalysis,
        XRayExtraAnalysisError,
        XRayExtraResult,
    )
    from .sentiment_extra import (
        SentimentExtraAnalysis,
        SentimentExtraAnalysisError,
        SentimentExtraResult,
    )
    from .word_tree_extra import (
        WordTreeExtraAnalysis,
        WordTreeExtraAnalysisError,
        WordTreeExtraResult,
    )
    from .network_text_analysis import (
        NetworkTextAnalysis,
        NetworkTextAnalysisError,
        NetworkTextAnalysisResult,
    )
    from .voyant_suite import (
        VoyantSuiteAnalysis,
        VoyantSuiteAnalysisError,
        VoyantSuiteResult,
    )
    from .emotions import (
        EmotionsAnalysis,
        EmotionsAnalysisError,
        EmotionsResult,
    )
    from .semantic_contracts import (
        SemanticAnalysisError,
        ArtifactManifest,
        BaseSemanticParams,
        BaseSemanticResult,
        KeyphraseCandidate,
    )
    from .semantic_text_base import (
        SemanticTextBundle,
        SparseMatrixBundle,
        SemanticDocument,
        SemanticSegment,
    )
    from .association_metrics import (
        build_cooccurrence_matrix,
        compute_ppmi,
        rank_association_pairs,
        AssociationPair,
    )
    from .topic_modeling import (
        train_lda,
        generate_topic_labels,
        LDAModelResult,
        TopicTerms,
        DocTopicRow,
    )
    from .keyphrase_yake import extract_ranked_keyphrases
    from .semantic_graph_exports import (
        GraphNode,
        GraphEdge,
        write_nodes_csv,
        write_edges_csv,
        write_summary_json,
        write_diagnostics_json,
    )


def __getattr__(name: str) -> Any:
    """Resolve a public analysis name on first access (PEP 562)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(module_name, __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
