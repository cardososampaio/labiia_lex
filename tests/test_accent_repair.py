from __future__ import annotations

import pytest

from src.importers.accent_repair import (
    repair_detached_accents,
    repair_extraction_artifacts,
    repair_line_hyphenation,
)
from src.importers.base_importer import ImportResult


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("cen ́ario de", "cenário de"),
        ("Recomenda ̧c ̃oes `a Reitoria", "Recomendações à Reitoria"),
        ("Inteligˆencia Artificial", "Inteligência Artificial"),
        ("uso  ́etico do", "uso ético do"),
        ("tamb ́em", "também"),
        ("cr ́ıtico", "crítico"),
        ("Comiss ̃ao", "Comissão"),
    ],
)
def test_detached_accents_are_recomposed(raw, expected):
    assert repair_detached_accents(raw)[0] == expected


def test_clean_text_and_code_spans_are_untouched():
    text = "acadêmico já está ok; veja `DOC-01` e `arquivo.pdf`."
    assert repair_detached_accents(text) == (text, 0)


def test_line_hyphenation_joins_only_single_break_with_lowercase():
    text = "implementa-\nção e bem-\nEstar e pes-\n\nadulter"
    repaired, count = repair_line_hyphenation(text)
    assert repaired == "implementação e bem-\nEstar e pes-\n\nadulter"
    assert count == 1


def test_import_result_repairs_text_table_and_headings():
    result = ImportResult(
        text="Inteligˆencia e implementa-\nção",
        source_file="x.pdf",
        metadata={
            "iramuteq_text": "**** *doc_1\ncen ́ario",
            "heading_lines": [[1, "Pol ́ıtica"]],
        },
    )
    assert result.text == "Inteligência e implementação"
    assert result.metadata["iramuteq_text"] == "**** *doc_1\ncenário"
    assert result.metadata["heading_lines"] == [[1, "Política"]]
    assert result.metadata["accent_repairs"] == 3
    assert any("artefato" in warning for warning in result.warnings)


def test_combined_repair_counts_both_kinds():
    assert repair_extraction_artifacts("tamb ́em e comuni-\ndade") == ("também e comunidade", 2)


def test_links_and_file_paths_are_removed_but_dates_kept():
    from src.importers.accent_repair import strip_links_and_paths

    text = (
        "ver [doc](file:///C:/Users/cardo/Desktop/AI-educa%C3%A7%C3%A3o/x.pdf) "
        "e https://ufrj.br/ia?x=1 ou www.gov.br/mec; resto Superior/Normas/Artigo%202/a.md "
        "em 12/03/2024, ensino e/ou pesquisa"
    )
    cleaned, count = strip_links_and_paths(text)
    for fragment in ("cardo", "C3", "ufrj", "gov.br", "Normas"):
        assert fragment not in cleaned
    assert "12/03/2024" in cleaned and "e/ou" in cleaned
    assert count == 4  # o resto de caminho com %20 sai numa remoção só
