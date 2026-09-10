"""Core package with lazy public exports.

Headless entrypoints must not import every scientific and UI module merely to
access a small execution contract. Public names remain available through PEP
562 lazy attribute loading, preserving the historical import API.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

_EXPORTS: dict[str, tuple[str, str]] = {
    "Word": (".corpus", "Word"), "Lem": (".corpus", "Lem"),
    "Uci": (".corpus", "Uci"), "Uce": (".corpus", "Uce"),
    "Corpus": (".corpus", "Corpus"), "CorpusError": (".corpus", "CorpusError"),
    "decouperlist": (".corpus", "decouperlist"), "decoupercharact": (".corpus", "decoupercharact"),
    "testetoile": (".corpus", "testetoile"), "testint": (".corpus", "testint"),
    "TextProcessor": (".text_processor", "TextProcessor"), "TextProcessorError": (".text_processor", "TextProcessorError"),
    "RScriptGenerator": (".r_script_generator", "RScriptGenerator"), "RScriptGeneratorError": (".r_script_generator", "RScriptGeneratorError"),
    "RExecutor": (".r_executor", "RExecutor"), "RNotFoundError": (".r_executor", "RNotFoundError"),
    "RExecutionError": (".r_executor", "RExecutionError"), "RTimeoutError": (".r_executor", "RTimeoutError"),
    "ExecutionResult": (".r_executor", "ExecutionResult"),
    "AnalysisExecutor": (".analysis_executor", "AnalysisExecutor"), "AnalysisExecutorError": (".analysis_executor", "AnalysisExecutorError"),
    "AnalysisTask": (".analysis_executor", "AnalysisTask"), "AnalysisType": (".analysis_executor", "AnalysisType"), "TaskStatus": (".analysis_executor", "TaskStatus"),
    "Lexicon": (".lexicon", "Lexicon"), "resolve_lexicon_path": (".lexicon", "resolve_lexicon_path"), "ACTIVE_GRAM_TYPES": (".lexicon", "ACTIVE_GRAM_TYPES"),
    "AnalysisHistory": (".history", "AnalysisHistory"), "HistoryEntry": (".history", "HistoryEntry"), "HistoryError": (".history", "HistoryError"),
    "Project": (".project", "Project"), "ProjectManager": (".project", "ProjectManager"), "ProjectError": (".project", "ProjectError"),
    "Tableau": (".tableau", "Tableau"), "TableauError": (".tableau", "TableauError"),
    "ReportGenerator": (".report_generator", "ReportGenerator"), "ReportGeneratorError": (".report_generator", "ReportGeneratorError"),
    "APP_NAME": (".version", "APP_NAME"), "APP_VERSION": (".version", "APP_VERSION"),
    "DERIVED_STAGES": (".preparation_revision", "DERIVED_STAGES"), "PreparationRevision": (".preparation_revision", "PreparationRevision"),
    "REVISION_SCHEMA": (".preparation_revision", "REVISION_SCHEMA"), "fingerprint": (".preparation_revision", "fingerprint"),
    "MatrixCache": (".matrix_cache", "MatrixCache"), "MatrixCacheEntry": (".matrix_cache", "MatrixCacheEntry"),
    "ArtifactSpec": (".artifact_manifest", "ArtifactSpec"), "create_manifest": (".artifact_manifest", "create_manifest"),
    "recover_missing_artifacts": (".artifact_manifest", "recover_missing_artifacts"), "validate_manifest": (".artifact_manifest", "validate_manifest"),
    "Page": (".pagination", "Page"), "page": (".pagination", "page"), "iter_pages": (".pagination", "iter_pages"),
    "build_dependency_snapshot": (".dependency_manifest", "build_dependency_snapshot"),
    "compare_dependency_snapshots": (".dependency_manifest", "compare_dependency_snapshots"),
    "package_name": (".dependency_manifest", "package_name"),
    "close_matplotlib_figure": (".resource_lifecycle", "close_matplotlib_figure"),
    "close_quietly": (".resource_lifecycle", "close_quietly"), "managed_resource": (".resource_lifecycle", "managed_resource"),
    "AnalysisCapability": (".analysis_capabilities", "AnalysisCapability"), "active_capabilities": (".analysis_capabilities", "active_capabilities"),
    "capability_for": (".analysis_capabilities", "capability_for"), "capability_manifest": (".analysis_capabilities", "capability_manifest"),
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    try:
        module_name, attribute_name = _EXPORTS[name]
    except KeyError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc
    value = getattr(import_module(module_name, __name__), attribute_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


if TYPE_CHECKING:
    # Keep the historical public surface visible to type checkers.
    from .corpus import Corpus, CorpusError, Lem, Uce, Uci, Word, decoupercharact, decouperlist, testetoile, testint
    from .text_processor import TextProcessor, TextProcessorError
    from .r_script_generator import RScriptGenerator, RScriptGeneratorError
    from .r_executor import ExecutionResult, RExecutionError, RExecutor, RNotFoundError, RTimeoutError
    from .analysis_executor import AnalysisExecutor, AnalysisExecutorError, AnalysisTask, AnalysisType, TaskStatus
    from .lexicon import ACTIVE_GRAM_TYPES, Lexicon, resolve_lexicon_path
    from .history import AnalysisHistory, HistoryEntry, HistoryError
    from .project import Project, ProjectError, ProjectManager
    from .tableau import Tableau, TableauError
    from .report_generator import ReportGenerator, ReportGeneratorError
    from .version import APP_NAME, APP_VERSION
    from .preparation_revision import DERIVED_STAGES, PreparationRevision, REVISION_SCHEMA, fingerprint
    from .matrix_cache import MatrixCache, MatrixCacheEntry
    from .artifact_manifest import ArtifactSpec, create_manifest, recover_missing_artifacts, validate_manifest
    from .pagination import Page, iter_pages, page
    from .dependency_manifest import build_dependency_snapshot, compare_dependency_snapshots, package_name
    from .resource_lifecycle import close_matplotlib_figure, close_quietly, managed_resource
    from .analysis_capabilities import AnalysisCapability, active_capabilities, capability_for, capability_manifest

