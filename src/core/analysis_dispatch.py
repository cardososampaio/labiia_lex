"""Headless dispatch of corpus analyses.

The main window used to contain one large ``if`` chain for constructing and
running analysis classes.  This module owns that execution decision while
leaving dialogs, threads, presentation and history in the UI layer.

Imports of concrete analysis classes are deliberately lazy.  A worker can
therefore import this module without importing ``src.ui`` or any Tk module.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

from .language_profile import get_corpus_language

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None]
RunnerFactory = Callable[..., Any]
ParameterBuilder = Callable[[Mapping[str, Any], "DispatchContext"], Dict[str, Any]]
RunHandler = Callable[[Any, Any, Path, Mapping[str, Any]], Any]
ResultPathGetter = Callable[[Any], Optional[Path]]
EffectiveParametersBuilder = Callable[
    [Dict[str, Any], Any, "DispatchContext"], Dict[str, Any]
]
ContextParametersBuilder = Callable[
    [Mapping[str, Any], Mapping[str, Any], "DispatchContext"], Dict[str, Any]
]


class UnknownAnalysisOperationError(ValueError):
    """Raised when a request does not identify a registered operation."""

    def __init__(self, operation: Any, available: Sequence[str]):
        self.operation = str(operation or "")
        self.available = tuple(available)
        choices = ", ".join(self.available)
        super().__init__(
            f"Tipo de análise desconhecido: {self.operation or '<vazio>'}. "
            f"Operações disponíveis: {choices}."
        )


@dataclass(frozen=True)
class DispatchContext:
    """Input metadata available to an entry's parameter builder."""

    operation: str
    corpus: Any
    output_dir: Path
    requested_parameters: Mapping[str, Any] = field(default_factory=dict)
    requested_typegraph: Any = "png"
    display_typegraph: str = "png"


@dataclass(frozen=True)
class AnalysisDispatchEntry:
    """One executable operation in the core registry."""

    operation: str
    runner_factory: RunnerFactory
    parameter_builder: ParameterBuilder
    run_handler: RunHandler
    result_path_getter: ResultPathGetter
    compatibility_runner: Optional[Callable[..., Any]] = None
    normalize_typegraph: bool = True
    effective_parameters_builder: Optional[EffectiveParametersBuilder] = None
    context_parameters_builder: Optional[ContextParametersBuilder] = None


@dataclass(frozen=True)
class AnalysisDispatchResult:
    """Result and execution metadata returned by :func:`dispatch_analysis`."""

    operation: str
    runner: Any
    result: Any
    parameters: Dict[str, Any]
    output_dir: Path
    result_path: Optional[Path]
    context: Dict[str, Any]
    effective_parameters: Dict[str, Any] = field(default_factory=dict)


def _load_analysis_class(module_name: str, class_name: str) -> Any:
    """Load an analysis class lazily, honoring package-level compatibility aliases."""

    # Existing tests and integrations patch ``src.analysis.CHDAnalysis`` and
    # similar public aliases.  Looking there first preserves that seam while
    # keeping the import out of module initialization.
    from .. import analysis as analysis_package

    package_alias = getattr(analysis_package, class_name, None)
    if package_alias is not None:
        return package_alias

    package_name = f"{__package__.rsplit('.', 1)[0]}.analysis"
    module = importlib.import_module(f"{package_name}.{module_name}")
    return getattr(module, class_name)


def _load_params_class(module_name: str, class_name: str) -> Any:
    """Load a semantic parameter dataclass without importing the UI."""

    package_name = f"{__package__.rsplit('.', 1)[0]}.analysis"
    module = importlib.import_module(f"{package_name}.{module_name}")
    return getattr(module, class_name)


def _validate_output_dir(output_dir: Any, operation: str) -> Path:
    if output_dir is None:
        raise TypeError(f"output_dir é None para '{operation}'.")
    resolved = Path(output_dir)
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _normalize_display_typegraph(value: Any) -> str:
    # The current viewer accepts PNG only.  NetworkText receives the requested
    # type separately below, matching the existing UI branch.
    return "png"


def _emit_progress(callback: Optional[ProgressCallback], value: int, message: str) -> None:
    if callback is None:
        return
    try:
        callback(int(value), str(message))
    except Exception:
        # A UI progress callback must never make a scientific runner fail.
        log.warning("Falha no callback de progresso do despacho", exc_info=True)


def _build_analysis_runner(
    runner_cls: Any,
    corpus: Any,
    output_dir: Path,
    *,
    r_executor: Any = None,
    r_executor_factory: Optional[Callable[[], Any]] = None,
) -> Any:
    """Instantiate a runner, injecting configured R only when supported."""

    try:
        signature = inspect.signature(runner_cls.__init__)
        accepts_r_executor = "r_executor" in signature.parameters
    except (TypeError, ValueError, AttributeError):
        accepts_r_executor = False

    if accepts_r_executor:
        configured = r_executor
        if configured is None and r_executor_factory is not None:
            configured = r_executor_factory()
        if configured is not None:
            return runner_cls(corpus, output_dir, r_executor=configured)

    return runner_cls(corpus, output_dir)


def _standard_factory(module_name: str, class_name: str) -> RunnerFactory:
    def factory(
        corpus: Any,
        output_dir: Path,
        *,
        r_executor: Any = None,
        r_executor_factory: Optional[Callable[[], Any]] = None,
    ) -> Any:
        runner_cls = _load_analysis_class(module_name, class_name)
        return _build_analysis_runner(
            runner_cls,
            corpus,
            output_dir,
            r_executor=r_executor,
            r_executor_factory=r_executor_factory,
        )

    factory.__name__ = f"build_{class_name}"
    return factory


def _run_standard(
    runner: Any,
    _corpus: Any,
    _output_dir: Path,
    parameters: Mapping[str, Any],
) -> Any:
    return runner.run(dict(parameters))


def _first_result_path(*field_names: str) -> ResultPathGetter:
    def getter(result: Any) -> Optional[Path]:
        if result is None:
            return None
        for field_name in field_names:
            value = getattr(result, field_name, None)
            if value:
                return Path(value)
        return None

    return getter


def _semantic_factory(
    analysis_module: str,
    analysis_class: str,
    params_module: str,
    params_class: str,
) -> RunnerFactory:
    def factory(
        corpus: Any,
        output_dir: Path,
        *,
        r_executor: Any = None,
        r_executor_factory: Optional[Callable[[], Any]] = None,
    ) -> Any:
        del corpus, output_dir, r_executor, r_executor_factory
        analyzer_cls = _load_analysis_class(analysis_module, analysis_class)
        params_cls = _load_params_class(params_module, params_class)
        return _SemanticRunner(analyzer_cls(), params_cls)

    factory.__name__ = f"build_{analysis_class}"
    return factory


@dataclass(frozen=True)
class _SemanticRunner:
    analyzer: Any
    params_class: Any


def _run_semantic(
    runner: _SemanticRunner,
    corpus: Any,
    output_dir: Path,
    parameters: Mapping[str, Any],
) -> Any:
    semantic_params = runner.params_class(**dict(parameters))
    return runner.analyzer.run(corpus, output_dir, semantic_params)


def _without_analysis_type(parameters: Mapping[str, Any]) -> Dict[str, Any]:
    result = dict(parameters)
    result.pop("analysis_type", None)
    return result


def _context_from_request(
    normalized_request: Mapping[str, Any],
    _runner_parameters: Mapping[str, Any],
    _context: DispatchContext,
) -> Dict[str, Any]:
    """Keep the normalized request used by the original UI context copy."""

    return dict(normalized_request)


def _context_from_runner_parameters(
    _normalized_request: Mapping[str, Any],
    runner_parameters: Mapping[str, Any],
    _context: DispatchContext,
) -> Dict[str, Any]:
    """Use the branch-specific parameter mapping saved by the original UI."""

    return dict(runner_parameters)


def _build_chd_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    strict_flag = bool(request.get("strict_iramuteq_clone", True))
    analysis_mode = str(
        request.get("analysis_mode", "strict" if strict_flag else "legacy")
    ).strip().lower()
    if analysis_mode not in {"strict", "legacy"}:
        analysis_mode = "strict" if strict_flag else "legacy"
    target_classes = int(request.get("n_classes", 5) or 5)
    return {
        "analysis_mode": analysis_mode,
        "nb_classes": target_classes,
        "min_classes": request.get("min_classes", 2),
        "min_freq": request.get("min_freq", 2),
        "min_uce": request.get("min_uce", 0),
        "method": request.get("method", "ward.D2"),
        "classif_mode": request.get("classif_mode", 1),
        "tailleuc1": request.get("tailleuc1", 12),
        "tailleuc2": request.get("tailleuc2", 14),
        "max_actives": request.get("max_actives", 20000),
        "stopword_policy": request.get("stopword_policy", "aggressive_pt"),
        "strict_stopword_filter": request.get("strict_stopword_filter", True),
        "prefer_portuguese_br": request.get("prefer_portuguese_br", False),
        "strict_iramuteq_clone": analysis_mode == "strict",
        "use_native_chd": request.get("use_native_chd", True),
        "native_fallback_legacy": request.get("native_fallback_legacy", True),
        "nbcl_p1": int(request.get("nbcl_p1", max(10, 2 * target_classes))),
        "svd_method": request.get("svd_method", "irlba"),
        "prefer_readable_afc_profiles": request.get(
            "prefer_readable_afc_profiles", False
        ),
        "nb_per_class": request.get("nb_per_class", 80),
        "max_words": request.get("max_words", 600),
        "min_visible_words": request.get("min_visible_words", 120),
        "typegraph": request.get("typegraph", "png"),
        "width": request.get("width", 1400),
        "height": request.get("height", 1000),
        "dendro_type": request.get("dendro_type", "profile"),
        "type_dendro": request.get("type_dendro", "phylogram"),
        "nb_words": request.get("nb_words", 60),
        "bw": request.get("bw", False),
        "lab": request.get("lab"),
        "direction": request.get("direction", "downwards"),
    }


def _build_similarity_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    coefficient = request.get("coefficient", 0)
    if isinstance(coefficient, str):
        coefficient = coefficient.strip()
    raw = {
        "analysis_mode": request.get(
            "analysis_mode",
            "strict" if request.get("strict_iramuteq_style", True) else "legacy",
        ),
        "min_freq": request.get("min_freq", 3),
        "coefficient": coefficient,
        "layout": request.get("layout", "frutch"),
        "parity_profile": request.get("parity_profile"),
        "render_profile": request.get("render_profile"),
        "use_lemmas": request.get("use_lemmas", True),
        "active_only": request.get("active_only", True),
        "vertex_scaling": request.get("vertex_scaling", "frequency"),
        "grayscale": request.get("grayscale", False),
        "min_edge": request.get("min_edge", 0),
        "arbremax": request.get("arbremax", True),
        "detect_communities": request.get("detect_communities", False),
        "community_method": request.get("community_method", "edge_betweenness"),
        "show_halo": request.get("show_halo", False),
        "show_edge_labels": request.get("show_edge_labels", False),
        "cexalpha": request.get("cexalpha", False),
        "strict_iramuteq_style": request.get("strict_iramuteq_style", True),
        "graph_word": request.get("graph_word"),
        "gexf_output": request.get("gexf_output", ""),
        "renderer_backend": request.get("renderer_backend", "iramuteq_r"),
        "stopword_policy": request.get("stopword_policy", "aggressive_pt"),
        "typegraph": request.get("typegraph", "png"),
        "selected_words": request.get("selected_words"),
        "selected_words_explicit": request.get("selected_words_explicit", False),
    }
    if "width" in request and request.get("width") is not None:
        raw["width"] = request.get("width")
    if "height" in request and request.get("height") is not None:
        raw["height"] = request.get("height")

    similarity_cls = _load_analysis_class("similarity", "SimilarityAnalysis")
    sanitizer = getattr(similarity_cls, "sanitize_params", None)
    return dict(sanitizer(raw)) if callable(sanitizer) else raw


def _build_wordcloud_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    # The old branch passed the request dictionary through unchanged.  Keep
    # ``analysis_type`` for that compatibility path and let the analysis class
    # merge its own defaults.
    return dict(parameters)


def _build_specificities_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "index_type": request.get("index_type", "chi2"),
        "min_freq": request.get("min_freq", 3),
        "gram_type": request.get("gram_type", 0),
        "metadata_tokens": request.get("metadata_tokens", []),
        "run_afc": request.get("run_afc", False),
        "backend": request.get("backend", "python"),
        "allow_python_fallback": request.get("allow_python_fallback", True),
        "generate_plot": request.get("generate_plot", True),
        "plot_top_n": request.get("plot_top_n", 30),
        "plot_bw": request.get("plot_bw", False),
        "plot_width": request.get("plot_width", 1200),
        "plot_height": request.get("plot_height", 800),
        "plot_typegraph": request.get(
            "plot_typegraph", request.get("typegraph", "png")
        ),
    }


def build_prototypical_freq_rank(corpus: Any) -> list:
    """Build ``(word, frequency, mean_position)`` rows without UI state."""

    if not corpus:
        return []
    items = [
        (word.forme, int(word.freq))
        for word in (getattr(corpus, "formes", {}) or {}).values()
        if getattr(word, "act", 1) == 1 and int(getattr(word, "freq", 0)) > 0
    ]
    items.sort(key=lambda item: (-item[1], item[0]))
    if not items:
        return []

    token_pattern = re.compile(r"\b[a-zA-ZÀ-ÿ]+\b")
    tracked_words = {word for word, _ in items}
    position_sum: Dict[str, float] = {}
    occurrence_count: Dict[str, int] = {}

    for _uce_id, uce_text in corpus.get_uces():
        position = 0
        for token in token_pattern.findall((uce_text or "").lower()):
            if len(token) <= 2:
                continue
            position += 1
            if token not in tracked_words:
                continue
            position_sum[token] = position_sum.get(token, 0.0) + float(position)
            occurrence_count[token] = occurrence_count.get(token, 0) + 1

    fallback_rank = {word: float(index + 1) for index, (word, _freq) in enumerate(items)}
    rows = []
    for word, freq in items:
        occurrences = occurrence_count.get(word, 0)
        rank = (
            position_sum[word] / occurrences
            if occurrences > 0
            else fallback_rank[word]
        )
        rows.append((word, freq, float(rank)))
    return rows


def _build_prototypical_params(
    parameters: Mapping[str, Any], context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "freq_rank": build_prototypical_freq_rank(context.corpus),
        "mfreq": request.get("freq_threshold"),
        "mrank": request.get("rank_threshold"),
    }


def _build_labbe_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    return {"min_freq": dict(parameters).get("min_freq", 3)}


def _build_keyness_extra_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "variable": request.get("variable", ""),
        "target_value": request.get("target_value", ""),
        "min_freq": request.get("min_freq", 3),
        "top_n": request.get("top_n", 20),
        "measure": request.get("measure", "lr"),
        "remove_stopwords": request.get("remove_stopwords", True),
    }


def _build_bigram_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "min_bigram_freq": request.get("min_bigram_freq", 2),
        "top_edges": request.get("top_edges", 120),
    }


def _build_trigram_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "min_trigram_freq": request.get("min_trigram_freq", 2),
        "top_edges": request.get("top_edges", 120),
    }


def _build_word_tree_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "keyword": request.get("keyword", ""),
        "min_freq": request.get("min_freq", 3),
        "max_depth": request.get("max_depth", 4),
        "min_branch_freq": request.get("min_branch_freq", 2),
        "top_branches": request.get("top_branches", 120),
        "use_lemmas": request.get("use_lemmas", True),
        "active_only": request.get("active_only", True),
    }


def _build_network_params(
    parameters: Mapping[str, Any], context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    request["typegraph"] = str(context.requested_typegraph or "png").strip().lower()
    return request


def _network_effective_parameters(
    parameters: Dict[str, Any], result: Any, context: DispatchContext
) -> Dict[str, Any]:
    effective = dict(getattr(result, "layout_params", {}) or {})
    if effective:
        stable = {
            str(key): value
            for key, value in effective.items()
            if str(key) and not str(key).startswith("_")
        }
        stable["analysis_type"] = "network_text"
        return stable
    fallback = dict(parameters)
    fallback["typegraph"] = str(context.requested_typegraph or "png").strip().lower()
    return fallback


def _build_voyant_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "query": request.get("query", ""),
        "num_initial_terms": request.get("num_initial_terms", 20),
        "context": request.get("context", 5),
        "bins": request.get("bins", 10),
        "max_docs": request.get("max_docs", 50),
        "min_freq": request.get("min_freq", 2),
        "use_lemmas": request.get("use_lemmas", True),
        "active_only": request.get("active_only", True),
        "remove_stopwords": request.get("remove_stopwords", True),
        "max_context_rows": request.get("max_context_rows", 800),
        "mode": request.get("mode", "top"),
        "width": request.get("width", 1400),
        "height": request.get("height", 900),
    }


def _build_wordfish_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "group_variable": request.get("group_variable", ""),
        "min_freq": request.get("min_freq", 3),
        "max_features": request.get("max_features", 1200),
    }


def _build_xray_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "patterns": request.get("patterns", ""),
        "max_docs": request.get("max_docs", 200),
    }


def _build_sentiment_params(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "with_timeline": request.get("with_timeline", True),
        "top_words": request.get("top_words", 25),
    }


def _build_emotions_params(
    parameters: Mapping[str, Any], context: DispatchContext
) -> Dict[str, Any]:
    request = dict(parameters)
    return {
        "width": request.get("width", 1200),
        "height": request.get("height", 900),
        "corpus_language": get_corpus_language(context.corpus),
    }


def _semantic_parameters(
    parameters: Mapping[str, Any], _context: DispatchContext
) -> Dict[str, Any]:
    return _without_analysis_type(parameters)


def _semantic_result_path(*field_names: str) -> ResultPathGetter:
    return _first_result_path(*field_names)


def _run_compatibility(
    operation: str,
    corpus: Any,
    output_dir: Path,
    *,
    r_executor: Any = None,
    r_executor_factory: Optional[Callable[[], Any]] = None,
    **parameters: Any,
) -> Any:
    return dispatch_analysis(
        operation,
        corpus,
        output_dir,
        parameters,
        r_executor=r_executor,
        r_executor_factory=r_executor_factory,
    ).result


def run_yake(corpus: Any, output_dir: Path, **parameters: Any) -> Any:
    return _run_compatibility("yake", corpus, output_dir, **parameters)


def run_lda(corpus: Any, output_dir: Path, **parameters: Any) -> Any:
    return _run_compatibility("lda", corpus, output_dir, **parameters)


def run_associative_heatmap(corpus: Any, output_dir: Path, **parameters: Any) -> Any:
    return _run_compatibility("associative_heatmap", corpus, output_dir, **parameters)


def run_thematic_map(corpus: Any, output_dir: Path, **parameters: Any) -> Any:
    return _run_compatibility("thematic_map", corpus, output_dir, **parameters)


def run_thematic_chd(corpus: Any, output_dir: Path, **parameters: Any) -> Any:
    return _run_compatibility("thematic_chd", corpus, output_dir, **parameters)


def _entry(
    operation: str,
    runner_factory: RunnerFactory,
    parameter_builder: ParameterBuilder,
    result_path_getter: ResultPathGetter,
    *,
    compatibility_runner: Optional[Callable[..., Any]] = None,
    normalize_typegraph: bool = True,
    effective_parameters_builder: Optional[EffectiveParametersBuilder] = None,
    context_parameters_builder: Optional[ContextParametersBuilder] = None,
) -> AnalysisDispatchEntry:
    return AnalysisDispatchEntry(
        operation=operation,
        runner_factory=runner_factory,
        parameter_builder=parameter_builder,
        run_handler=_run_standard,
        result_path_getter=result_path_getter,
        compatibility_runner=compatibility_runner,
        normalize_typegraph=normalize_typegraph,
        effective_parameters_builder=effective_parameters_builder,
        context_parameters_builder=context_parameters_builder,
    )


ANALYSIS_REGISTRY: Dict[str, AnalysisDispatchEntry] = {
    "chd": _entry(
        "chd",
        _standard_factory("chd_reinert", "CHDAnalysis"),
        _build_chd_params,
        _first_result_path("dendrogram_path", "afc_graph_path", "profile_afc_path"),
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "similarity": _entry(
        "similarity",
        _standard_factory("similarity", "SimilarityAnalysis"),
        _build_similarity_params,
        _first_result_path("graph_path"),
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "wordcloud": _entry(
        "wordcloud",
        _standard_factory("wordcloud", "WordCloudAnalysis"),
        _build_wordcloud_params,
        _first_result_path("image_path"),
    ),
    "specificities": _entry(
        "specificities",
        _standard_factory("specificities", "SpecificitiesAnalysis"),
        _build_specificities_params,
        _first_result_path(
            "specificities_plot_path", "afc_graph_path", "scores_csv_path"
        ),
    ),
    "prototypical": _entry(
        "prototypical",
        _standard_factory("prototypical", "PrototypicalAnalysis"),
        _build_prototypical_params,
        _first_result_path("graph_path"),
    ),
    "labbe": _entry(
        "labbe",
        _standard_factory("labbe", "LabbeAnalysis"),
        _build_labbe_params,
        _first_result_path("dendrogram_path", "heatmap_path"),
    ),
    "keyness_extra": _entry(
        "keyness_extra",
        _standard_factory("keyness_extra", "KeynessExtraAnalysis"),
        _build_keyness_extra_params,
        _first_result_path("graph_path", "table_path"),
    ),
    "bigram_network_extra": _entry(
        "bigram_network_extra",
        _standard_factory("bigram_network_extra", "BigramNetworkExtraAnalysis"),
        _build_bigram_params,
        _first_result_path("graph_path", "edges_path"),
    ),
    "trigram_network_extra": _entry(
        "trigram_network_extra",
        _standard_factory("trigram_network_extra", "TrigramNetworkExtraAnalysis"),
        _build_trigram_params,
        _first_result_path("graph_path", "edges_path"),
    ),
    "word_tree_extra": _entry(
        "word_tree_extra",
        _standard_factory("word_tree_extra", "WordTreeExtraAnalysis"),
        _build_word_tree_params,
        _first_result_path("graph_path", "table_path"),
    ),
    "network_text": _entry(
        "network_text",
        _standard_factory("network_text_analysis", "NetworkTextAnalysis"),
        _build_network_params,
        _first_result_path("graph_image_path", "graph_svg_path", "nodes_csv_path"),
        effective_parameters_builder=_network_effective_parameters,
    ),
    "voyant_suite": _entry(
        "voyant_suite",
        _standard_factory("voyant_suite", "VoyantSuiteAnalysis"),
        _build_voyant_params,
        _first_result_path("graph_path", "table_path", "summary_json_path"),
    ),
    "wordfish_extra": _entry(
        "wordfish_extra",
        _standard_factory("wordfish_extra", "WordfishExtraAnalysis"),
        _build_wordfish_params,
        _first_result_path("graph_path", "scores_path"),
    ),
    "xray_extra": _entry(
        "xray_extra",
        _standard_factory("xray_extra", "XRayExtraAnalysis"),
        _build_xray_params,
        _first_result_path("graph_path", "points_path"),
    ),
    "sentiment_extra": _entry(
        "sentiment_extra",
        _standard_factory("sentiment_extra", "SentimentExtraAnalysis"),
        _build_sentiment_params,
        _first_result_path("distribution_graph_path", "distribution_csv_path"),
    ),
    "emotions": _entry(
        "emotions",
        _standard_factory("emotions", "EmotionsAnalysis"),
        _build_emotions_params,
        _first_result_path("bar_graph_path", "stats_csv_path"),
    ),
    "yake": AnalysisDispatchEntry(
        operation="yake",
        runner_factory=_semantic_factory(
            "yake_analysis", "YAKEAnalysis", "yake_analysis", "YAKEParams"
        ),
        parameter_builder=_semantic_parameters,
        run_handler=_run_semantic,
        result_path_getter=_semantic_result_path("ranking_image_path", "keyphrases_csv_path"),
        compatibility_runner=run_yake,
        normalize_typegraph=False,
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "lda": AnalysisDispatchEntry(
        operation="lda",
        runner_factory=_semantic_factory(
            "lda_analysis", "LDAAnalysis", "lda_analysis", "LDAParams"
        ),
        parameter_builder=_semantic_parameters,
        run_handler=_run_semantic,
        result_path_getter=_semantic_result_path(
            "distribution_image_path", "terms_beta_csv_path"
        ),
        compatibility_runner=run_lda,
        normalize_typegraph=False,
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "associative_heatmap": AnalysisDispatchEntry(
        operation="associative_heatmap",
        runner_factory=_semantic_factory(
            "associative_heatmap_analysis",
            "AssociativeHeatmapAnalysis",
            "associative_heatmap_analysis",
            "AssociativeHeatmapParams",
        ),
        parameter_builder=_semantic_parameters,
        run_handler=_run_semantic,
        result_path_getter=_semantic_result_path("heatmap_image_path", "top_pairs_csv_path"),
        compatibility_runner=run_associative_heatmap,
        normalize_typegraph=False,
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "thematic_map": AnalysisDispatchEntry(
        operation="thematic_map",
        runner_factory=_semantic_factory(
            "thematic_map_analysis",
            "ThematicMapAnalysis",
            "thematic_map_analysis",
            "ThematicMapParams",
        ),
        parameter_builder=_semantic_parameters,
        run_handler=_run_semantic,
        result_path_getter=_semantic_result_path(
            "strategic_map_image_path", "communities_csv_path"
        ),
        compatibility_runner=run_thematic_map,
        normalize_typegraph=False,
        context_parameters_builder=_context_from_runner_parameters,
    ),
    "thematic_chd": AnalysisDispatchEntry(
        operation="thematic_chd",
        runner_factory=_semantic_factory(
            "thematic_chd_analysis",
            "ThematicCHDAnalysis",
            "thematic_chd_analysis",
            "ThematicCHDParams",
        ),
        parameter_builder=_semantic_parameters,
        run_handler=_run_semantic,
        result_path_getter=_semantic_result_path(
            "class_topic_heatmap_path", "class_topic_mix_csv_path"
        ),
        compatibility_runner=run_thematic_chd,
        normalize_typegraph=False,
        context_parameters_builder=_context_from_runner_parameters,
    ),
}


def dispatch_analysis(
    operation: str,
    corpus: Any,
    output_dir: Any,
    params: Optional[Mapping[str, Any]] = None,
    *,
    r_executor: Any = None,
    r_executor_factory: Optional[Callable[[], Any]] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> AnalysisDispatchResult:
    """Dispatch one registered operation synchronously in a headless core.

    The caller owns threading and presentation.  The returned ``context`` is
    intentionally composed of strings, paths and dictionaries so it can be
    copied into UI history state without retaining a window object.
    """

    key = str(operation or "").strip().lower()
    entry = ANALYSIS_REGISTRY.get(key)
    if entry is None:
        raise UnknownAnalysisOperationError(key, tuple(ANALYSIS_REGISTRY))

    resolved_output_dir = _validate_output_dir(output_dir, key)
    requested_parameters = dict(params or {})
    requested_typegraph = requested_parameters.get("typegraph", "png")
    display_typegraph = _normalize_display_typegraph(requested_typegraph)
    builder_parameters = dict(requested_parameters)
    if entry.normalize_typegraph:
        builder_parameters["typegraph"] = display_typegraph

    context = DispatchContext(
        operation=key,
        corpus=corpus,
        output_dir=resolved_output_dir,
        requested_parameters=requested_parameters,
        requested_typegraph=requested_typegraph,
        display_typegraph=display_typegraph,
    )

    _emit_progress(progress_callback, 0, "Iniciando análise...")
    runner = entry.runner_factory(
        corpus=corpus,
        output_dir=resolved_output_dir,
        r_executor=r_executor,
        r_executor_factory=r_executor_factory,
    )
    parameters = entry.parameter_builder(builder_parameters, context)
    _emit_progress(progress_callback, 25, "Preparando parâmetros...")
    _emit_progress(progress_callback, 50, "Executando análise...")
    result = entry.run_handler(runner, corpus, resolved_output_dir, parameters)
    effective_parameters = (
        entry.effective_parameters_builder(parameters, result, context)
        if entry.effective_parameters_builder is not None
        else dict(parameters)
    )
    result_path = entry.result_path_getter(result)
    _emit_progress(progress_callback, 100, "Análise concluída!")

    context_parameters = (
        entry.context_parameters_builder(
            builder_parameters,
            parameters,
            context,
        )
        if entry.context_parameters_builder is not None
        else _context_from_request(builder_parameters, parameters, context)
    )

    dispatch_context = {
        "analysis_type": key,
        "params": dict(context_parameters),
        "result_path": str(result_path) if result_path else "",
        "output_dir": str(resolved_output_dir),
    }
    return AnalysisDispatchResult(
        operation=key,
        runner=runner,
        result=result,
        parameters=dict(parameters),
        output_dir=resolved_output_dir,
        result_path=result_path,
        context=dispatch_context,
        effective_parameters=dict(effective_parameters),
    )


__all__ = [
    "ANALYSIS_REGISTRY",
    "AnalysisDispatchEntry",
    "AnalysisDispatchResult",
    "DispatchContext",
    "UnknownAnalysisOperationError",
    "build_prototypical_freq_rank",
    "dispatch_analysis",
    "run_associative_heatmap",
    "run_lda",
    "run_thematic_chd",
    "run_thematic_map",
    "run_yake",
]
