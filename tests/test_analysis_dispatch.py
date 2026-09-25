"""Caracterização do dispatcher de análises extraído da janela principal."""

from __future__ import annotations

import ast
import importlib
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest


CORPUS_OPERATIONS = (
    "chd",
    "similarity",
    "wordcloud",
    "specificities",
    "prototypical",
    "labbe",
    "keyness_extra",
    "bigram_network_extra",
    "trigram_network_extra",
    "word_tree_extra",
    "network_text",
    "voyant_suite",
    "wordfish_extra",
    "xray_extra",
    "sentiment_extra",
    "emotions",
)

SEMANTIC_OPERATIONS = (
    "yake",
    "lda",
    "associative_heatmap",
    "thematic_map",
    "thematic_chd",
)


RUNNER_SPECS = {
    "chd": ("chd_reinert", "CHDAnalysis", "dendrogram_path"),
    "similarity": ("similarity", "SimilarityAnalysis", "graph_path"),
    "wordcloud": ("wordcloud", "WordCloudAnalysis", "image_path"),
    "specificities": ("specificities", "SpecificitiesAnalysis", "specificities_plot_path"),
    "prototypical": ("prototypical", "PrototypicalAnalysis", "graph_path"),
    "labbe": ("labbe", "LabbeAnalysis", "dendrogram_path"),
    "keyness_extra": ("keyness_extra", "KeynessExtraAnalysis", "graph_path"),
    "bigram_network_extra": (
        "bigram_network_extra",
        "BigramNetworkExtraAnalysis",
        "graph_path",
    ),
    "trigram_network_extra": (
        "trigram_network_extra",
        "TrigramNetworkExtraAnalysis",
        "graph_path",
    ),
    "word_tree_extra": ("word_tree_extra", "WordTreeExtraAnalysis", "graph_path"),
    "network_text": ("network_text_analysis", "NetworkTextAnalysis", "graph_image_path"),
    "voyant_suite": ("voyant_suite", "VoyantSuiteAnalysis", "graph_path"),
    "wordfish_extra": ("wordfish_extra", "WordfishExtraAnalysis", "graph_path"),
    "xray_extra": ("xray_extra", "XRayExtraAnalysis", "graph_path"),
    "sentiment_extra": (
        "sentiment_extra",
        "SentimentExtraAnalysis",
        "distribution_graph_path",
    ),
    "emotions": ("emotions", "EmotionsAnalysis", "bar_graph_path"),
}


def test_core_dispatch_registry_declares_all_extracted_operations():
    module = importlib.import_module("src.core.analysis_dispatch")

    assert set(module.ANALYSIS_REGISTRY) == set(CORPUS_OPERATIONS + SEMANTIC_OPERATIONS)
    assert all(entry.operation == key for key, entry in module.ANALYSIS_REGISTRY.items())
    assert all(callable(entry.runner_factory) for entry in module.ANALYSIS_REGISTRY.values())
    assert all(callable(entry.parameter_builder) for entry in module.ANALYSIS_REGISTRY.values())
    assert all(callable(entry.result_path_getter) for entry in module.ANALYSIS_REGISTRY.values())


def test_dispatch_unknown_operation_is_explicit(tmp_path):
    module = importlib.import_module("src.core.analysis_dispatch")

    with pytest.raises(module.UnknownAnalysisOperationError, match="desconhecido"):
        module.dispatch_analysis(
            "not_registered",
            corpus=object(),
            output_dir=tmp_path,
            params={},
        )


def test_dispatch_preserves_chd_defaults_and_context_without_running_r(tmp_path, monkeypatch):
    module = importlib.import_module("src.core.analysis_dispatch")
    calls = {}

    class DummyCHD:
        def __init__(self, corpus, output_dir, r_executor=None):
            calls["init"] = (corpus, Path(output_dir), r_executor)

        def run(self, params):
            calls["params"] = dict(params)
            return SimpleNamespace(dendrogram_path=Path(tmp_path) / "dendrogramme.png")

    monkeypatch.setattr(module, "_load_analysis_class", lambda _module, _name: DummyCHD)
    progress = []
    corpus = object()
    output_dir = tmp_path / "chd"

    result = module.dispatch_analysis(
        "chd",
        corpus=corpus,
        output_dir=output_dir,
        params={"analysis_type": "chd", "n_classes": 4, "min_freq": 7},
        progress_callback=lambda value, message: progress.append((value, message)),
        r_executor_factory=lambda: "configured-r",
    )

    assert calls["init"] == (corpus, output_dir, "configured-r")
    assert calls["params"]["nb_classes"] == 4
    assert calls["params"]["min_freq"] == 7
    assert calls["params"]["analysis_mode"] == "strict"
    assert "analysis_type" not in calls["params"]
    assert result.operation == "chd"
    assert result.runner.__class__ is DummyCHD
    assert result.result_path == Path(tmp_path) / "dendrogramme.png"
    assert result.output_dir == output_dir
    assert result.context["analysis_type"] == "chd"
    assert result.context["output_dir"] == str(output_dir)
    assert result.context["result_path"] == str(Path(tmp_path) / "dendrogramme.png")
    assert progress[0][0] == 0
    assert progress[-1][0] == 100


def test_dispatch_runner_factory_does_not_construct_r_for_runner_without_parameter(
    tmp_path, monkeypatch
):
    module = importlib.import_module("src.core.analysis_dispatch")
    calls = []

    class DummyNetwork:
        def __init__(self, corpus, output_dir):
            calls.append((corpus, Path(output_dir)))

        def run(self, params):
            return SimpleNamespace(graph_path=Path(tmp_path) / "network.png")

    monkeypatch.setattr(module, "_load_analysis_class", lambda _module, _name: DummyNetwork)
    result = module.dispatch_analysis(
        "word_tree_extra",
        corpus="corpus",
        output_dir=tmp_path / "tree",
        params={"analysis_type": "word_tree_extra", "keyword": "dados"},
        r_executor_factory=lambda: (_ for _ in ()).throw(AssertionError("R não esperado")),
    )

    assert calls == [("corpus", tmp_path / "tree")]
    assert result.result_path == tmp_path / "network.png"


def test_dispatch_progress_adapter_failure_does_not_change_callback_sequence(
    tmp_path, monkeypatch
):
    module = importlib.import_module("src.core.analysis_dispatch")
    progress = []

    class DummyCHD:
        def __init__(self, corpus, output_dir, r_executor=None):
            del corpus, output_dir, r_executor

        def run(self, params):
            del params
            return SimpleNamespace(dendrogram_path=tmp_path / "dendrogramme.png")

    def failing_adapter(value, message):
        progress.append((value, message))
        raise RuntimeError("adaptador de eventos indisponivel")

    monkeypatch.setattr(module, "_load_analysis_class", lambda _module, _name: DummyCHD)
    result = module.dispatch_analysis(
        "chd",
        corpus=object(),
        output_dir=tmp_path / "chd",
        params={},
        progress_callback=failing_adapter,
    )

    assert result.result_path == tmp_path / "dendrogramme.png"
    assert [value for value, _message in progress] == [0, 25, 50, 100]


def test_semantic_compatibility_runner_comes_from_core_registry(tmp_path, monkeypatch):
    module = importlib.import_module("src.core.analysis_dispatch")
    calls = {}

    class DummySemantic:
        def run(self, corpus, output_dir, params):
            calls["args"] = (corpus, Path(output_dir), params)
            return SimpleNamespace(
                analysis_type="yake",
                output_dir=Path(output_dir),
                keyphrases_csv_path=Path(output_dir) / "keywords.csv",
            )

    monkeypatch.setattr(module, "_load_analysis_class", lambda _module, _name: DummySemantic)
    result = module.run_yake(
        corpus="corpus",
        output_dir=tmp_path / "yake",
        min_freq=3,
        top_n=12,
    )

    assert calls["args"][0] == "corpus"
    assert calls["args"][1] == tmp_path / "yake"
    assert calls["args"][2].min_freq == 3
    assert calls["args"][2].top_n == 12
    assert result.analysis_type == "yake"
    assert module.ANALYSIS_REGISTRY["yake"].compatibility_runner is module.run_yake


def test_prototypical_rank_helper_is_core_only(tmp_path):
    module = importlib.import_module("src.core.analysis_dispatch")
    corpus = SimpleNamespace(
        formes={
            "alpha": SimpleNamespace(forme="alpha", freq=3, act=1),
            "beta": SimpleNamespace(forme="beta", freq=2, act=1),
        },
        get_uces=lambda: [(0, "beta alpha alpha"), (1, "alpha beta")],
    )

    rows = module.build_prototypical_freq_rank(corpus)
    assert rows == [("alpha", 3, pytest.approx(2.0)), ("beta", 2, pytest.approx(1.5))]


def test_dispatch_module_can_be_imported_without_ui_modules():
    repo_root = Path(__file__).resolve().parents[1]
    probe = (
        "import importlib, sys; "
        "importlib.import_module('src.core.analysis_dispatch'); "
        "blocked = [name for name in sys.modules if name == 'src.ui' "
        "or name.startswith('src.ui.') or name in ('tkinter', 'customtkinter')]; "
        "assert not blocked, blocked"
    )
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(repo_root)
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    completed = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=repo_root,
        env=environment,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def _original_dispatch_method():
    """Load the pre extraction method from the checked-in source snapshot."""

    fixture_path = Path(__file__).parent / "fixtures" / "e012_dispatch_reference.py.txt"
    source = fixture_path.read_text(encoding="utf-8")
    assert "commit f999bba7965c97e83dd0d96b6b499346e35bfc93" in source
    source = source[source.index("    def _execute_analysis_async"):]

    tree = ast.parse(textwrap.dedent(source), filename="main_window.py")
    method = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "_execute_analysis_async"
    )
    namespace = {
        "__name__": "src.ui.main_window",
        "__package__": "src.ui",
        "Any": object,
        "Dict": dict,
    }
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]),
            "main_window.py@f999bba",
            "exec",
        ),
        namespace,
    )
    return namespace["_execute_analysis_async"], namespace


def _fake_runner_classes(calls):
    classes = {}
    for operation, (_module_name, class_name, result_field) in RUNNER_SPECS.items():
        def init(self, corpus, output_dir, _operation=operation):
            self.corpus = corpus
            self.output_dir = Path(output_dir)
            calls["init"][_operation] = (corpus, self.output_dir)

        def run(self, parameters, _operation=operation, _result_field=result_field):
            calls["run"][_operation] = dict(parameters)
            result = {
                _result_field: self.output_dir / f"{_operation}.png",
            }
            if _operation == "network_text":
                result["layout_params"] = {
                    "layout": "frutch",
                    "_runtime": "discard",
                }
            return SimpleNamespace(**result)

        attrs = {"__init__": init, "run": run}
        if class_name == "SimilarityAnalysis":
            attrs["sanitize_params"] = staticmethod(lambda params: dict(params))
        classes[class_name] = type(class_name, (), attrs)
    return classes


def test_dispatch_matches_original_ui_calls_and_context_for_all_16_operations(
    tmp_path, monkeypatch
):
    """Execute the historical branch chain and the registry with the same fakes."""

    module = importlib.import_module("src.core.analysis_dispatch")
    original_method, original_globals = _original_dispatch_method()
    corpus = SimpleNamespace(formes={}, get_uces=lambda: [])
    params = {
        "analysis_type": "placeholder",
        "typegraph": "svg",
        "extra_marker": 17,
    }
    custom_params = {
        "chd": {
            "analysis_mode": "legacy",
            "strict_iramuteq_clone": False,
            "n_classes": 7,
            "nbcl_p1": 13,
            "width": None,
            "height": 777,
        },
        "similarity": {
            "analysis_mode": "legacy",
            "strict_iramuteq_style": False,
            "coefficient": " 0.7 ",
            "width": 1000,
            "height": None,
            "selected_words": ["alpha", "beta"],
            "selected_words_explicit": True,
        },
        "network_text": {"layout": "circle"},
    }

    old_calls = {"init": {}, "run": {}}
    old_classes = _fake_runner_classes(old_calls)
    import src.analysis as analysis_package

    for _operation, (_module_name, class_name, _result_field) in RUNNER_SPECS.items():
        monkeypatch.setattr(analysis_package, class_name, old_classes[class_name])

    class ImmediateThread:
        def __init__(self, target, daemon=True):
            self.target = target

        def start(self):
            self.target()

    original_globals["threading"] = SimpleNamespace(Thread=ImmediateThread)
    original_globals["get_corpus_language"] = lambda _corpus: "pt"

    for operation in CORPUS_OPERATIONS:
        old_calls["init"].clear()
        old_calls["run"].clear()

        class OldWindow:
            pass

        old_window = OldWindow()
        old_window.corpus = corpus
        old_window._set_status = lambda *args, **kwargs: None
        old_window._enable_analysis_buttons = lambda *args, **kwargs: None
        old_window._prepare_new_analysis_run = lambda: None
        old_window._normalize_display_typegraph = lambda _value: "png"
        old_window._get_analysis_output_dir = lambda _key: tmp_path / operation
        old_window._build_analysis_runner = (
            lambda runner_cls, runner_corpus, output_dir:
            runner_cls(runner_corpus, output_dir)
        )
        old_window._build_prototypical_freq_rank = (
            lambda: module.build_prototypical_freq_rank(corpus)
        )
        old_window.after = lambda _delay, callback: callback()
        old_window._on_analysis_complete = lambda *args, **kwargs: None
        old_window._on_analysis_error = lambda *args, **kwargs: None

        original_globals["analysis_type_key"] = operation
        operation_params = {
            **params,
            "analysis_type": operation,
            **custom_params.get(operation, {}),
        }
        original_method(old_window, "probe", operation_params)
        old_context = old_window._last_analysis_context
        old_runner_params = old_calls["run"][operation]

        new_calls = {"init": {}, "run": {}}
        new_classes = _fake_runner_classes(new_calls)
        monkeypatch.setattr(
            module,
            "_load_analysis_class",
            lambda _module_name, class_name: new_classes[class_name],
        )
        monkeypatch.setattr(module, "get_corpus_language", lambda _corpus: "pt")
        new_result = module.dispatch_analysis(
            operation,
            corpus,
            tmp_path / operation,
            operation_params,
        )

        assert old_runner_params == new_result.parameters, operation
        assert old_context == {"name": "probe", **new_result.context}, operation
        assert old_calls["init"][operation][1] == new_calls["init"][operation][1]
        assert old_calls["run"][operation] == new_calls["run"][operation], operation
        if operation == "network_text":
            assert new_result.effective_parameters == {
                "layout": "frutch",
                "analysis_type": "network_text",
            }
