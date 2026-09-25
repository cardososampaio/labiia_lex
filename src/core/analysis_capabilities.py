"""Machine-readable capability map for active LabiiaLex analyses.

This is an execution contract, not a second dispatcher.  It records which
operations have bounded transport, paged output, R-backed presentation and
artifact recovery so future IA adapters can target stable analysis results.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable


@dataclass(frozen=True, slots=True)
class AnalysisCapability:
    operation: str
    module: str
    requires_r: bool
    bounded_transport: bool
    paginated_output: bool
    artifact_recovery: bool
    future_ai_input: bool = True


_R_BACKED = {"chd", "similarity", "wordcloud", "specificities", "labbe", "sentiment_extra", "emotions"}
_PAGED = {"word_tree_extra", "xray_extra", "voyant_suite", "network_text", "chd", "similarity"}
_BOUNDED = {"chd", "similarity", "lda", "associative_heatmap", "thematic_map", "thematic_chd", "network_text", "voyant_suite", "word_tree_extra", "xray_extra"}

_MODULES = {
    "chd": "src.analysis.chd_reinert",
    "similarity": "src.analysis.similitude",
    "wordcloud": "src.analysis.wordcloud",
    "lda": "src.analysis.lda_analysis",
    "associative_heatmap": "src.analysis.associative_heatmap_analysis",
    "thematic_map": "src.analysis.thematic_map_analysis",
    "thematic_chd": "src.analysis.thematic_chd_analysis",
    "network_text": "src.analysis.network_text_analysis",
    "voyant_suite": "src.analysis.voyant_suite",
    "word_tree_extra": "src.analysis.word_tree_extra",
    "xray_extra": "src.analysis.xray_extra",
    "wordfish_extra": "src.analysis.wordfish_extra",
    "keyness_extra": "src.analysis.keyness_extra",
    "specificities": "src.analysis.specificities",
    "prototypical": "src.analysis.prototypical",
    "labbe": "src.analysis.labbe",
    "sentiment_extra": "src.analysis.sentiment_extra",
    "emotions": "src.analysis.emotions",
    "bigram_network_extra": "src.analysis.bigram_network_extra",
    "trigram_network_extra": "src.analysis.trigram_network_extra",
    "yake": "src.analysis.yake_analysis",
}


def capability_for(operation: str) -> AnalysisCapability:
    key = str(operation or "").strip().lower()
    if key not in _MODULES:
        raise KeyError(key)
    return AnalysisCapability(
        operation=key,
        module=_MODULES[key],
        requires_r=key in _R_BACKED,
        bounded_transport=key in _BOUNDED,
        paginated_output=key in _PAGED,
        artifact_recovery=True,
    )


def active_capabilities(operations: Iterable[str] | None = None) -> list[AnalysisCapability]:
    keys = sorted(set(operations or _MODULES))
    return [capability_for(key) for key in keys if key in _MODULES]


def capability_manifest(operations: Iterable[str] | None = None) -> dict[str, Any]:
    """Return a stable JSON-ready catalog for reports and future adapters."""

    rows = [asdict(item) for item in active_capabilities(operations)]
    return {"schema_version": 1, "ia_enabled": False, "analyses": rows}


__all__ = ["AnalysisCapability", "active_capabilities", "capability_for", "capability_manifest"]
