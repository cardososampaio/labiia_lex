"""E036 tests for the explicit cleaning/lexicon/normalization contract."""

from __future__ import annotations

from src.importers.corpus_cleaner import CorpusCleaner
from src.importers.preparation_pipeline import (
    PreparationPipeline,
    PreparationStep,
)


def test_pipeline_runs_enabled_steps_in_declared_order() -> None:
    calls: list[str] = []

    def step(name: str):
        def transform(value: str) -> str:
            calls.append(name)
            return value + name

        return transform

    pipeline = PreparationPipeline(
        [
            PreparationStep("first", "cleaning", True, step("first")),
            PreparationStep("skipped", "lexicon", False, step("skipped")),
            PreparationStep("last", "normalization", True, step("last")),
        ]
    )

    run = pipeline.run("")

    assert run.text == "firstlast"
    assert calls == ["first", "last"]
    assert run.applied_steps == ("first", "last")
    assert pipeline.describe() == [
        {"name": "first", "category": "cleaning", "enabled": True},
        {"name": "skipped", "category": "lexicon", "enabled": False},
        {"name": "last", "category": "normalization", "enabled": True},
    ]


def test_corpus_cleaner_exposes_stable_stage_order_and_user_choices() -> None:
    cleaner = CorpusCleaner(
        limpar_dados_internet=False,
        remover_numeros=True,
        remover_acentos=True,
        converter_minusculas=True,
    )

    description = cleaner.describe_pipeline()
    names = [str(item["name"]) for item in description if item["enabled"]]
    categories = [str(item["category"]) for item in description]

    assert names == [
        "protect_command_lines",
        "replace_forbidden_characters",
        "remove_text_asterisks",
        "process_hyphens",
        "process_numbers",
        "substitute_compound_expressions",
        "restore_command_lines",
        "validate_command_lines",
        "normalize_variable_accents",
        "normalize_text_accents",
        "normalize_case",
        "substitute_normalized_compounds",
        "normalize_spaces",
        "normalize_line_breaks",
        "remove_empty_uci_blocks",
        "ensure_initial_blank_line",
    ]
    assert categories[:6] == ["cleaning"] * 6
    assert categories[6] == "lexicon"
    assert categories[7:11] == ["normalization"] * 4
    assert categories[11] == "normalization"
    assert categories[12] == "lexicon"

    cleaned = cleaner.limpar("**** *doc_1\nPolítica pública 123")

    assert "politica_publica" in cleaned
    assert "123" not in cleaned
    assert cleaner.last_preparation_trace == tuple(names)


def test_corpus_cleaner_disabled_options_remain_disabled_in_trace() -> None:
    cleaner = CorpusCleaner(
        limpar_dados_internet=False,
        remover_numeros=False,
        remover_acentos=False,
        converter_minusculas=False,
    )

    cleaner.limpar("**** *doc_1\nTexto")

    assert "clean_internet_data" not in cleaner.last_preparation_trace
    assert "normalize_text_accents" not in cleaner.last_preparation_trace
    assert "normalize_case" not in cleaner.last_preparation_trace
    assert "substitute_normalized_compounds" not in cleaner.last_preparation_trace
