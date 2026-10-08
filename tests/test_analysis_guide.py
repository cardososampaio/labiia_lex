"""Guia de cada teste: cobertura, resolução das abas e HTML sincronizado."""

from pathlib import Path

import pytest

from src.core.analysis_dispatch import ANALYSIS_REGISTRY
from src.core.analysis_guide import (
    GUIDES,
    HELP_BLOCK_END,
    HELP_BLOCK_START,
    render_help_block,
    resolve_guide_key,
)

ROOT = Path(__file__).resolve().parents[1]

# Testes que não passam pelo registro de despacho (janelas próprias e matriz).
UI_ONLY = {
    "statistics", "kwic", "cca", "rolling_window", "keyness", "embedding_topics",
    "matrix_frequency", "matrix_chi2", "matrix_afc", "matrix_chd", "matrix_similarity",
}


def test_every_analysis_has_a_complete_guide():
    expected = set(ANALYSIS_REGISTRY) | UI_ONLY
    missing = sorted(key for key in expected if resolve_guide_key(key) not in GUIDES)
    assert missing == []
    for guide in GUIDES.values():
        assert guide.what and guide.when, guide.key
        assert guide.how_to_read, f"{guide.key}: falta 'como interpretar'"
        assert guide.cautions, f"{guide.key}: faltam cuidados"


@pytest.mark.parametrize(("label", "key"), [
    ("THEMATIC_MAP · 22:49", "thematic_map"),
    ("CHD · 22:25", "chd"),
    ("NETWORK_TEXT", "network_text"),
    ("Tópicos por embeddings", "embedding_topics"),
    ("KEYWORD_ASSOCIATIONS · 22:47", "keyword_associations"),
    ("Concordância (KWIC)", "kwic"),
    ("lda_diagnostics", "lda"),
    ("Início", None),
    ("", None),
])
def test_tab_labels_resolve_to_guides(label, key):
    assert resolve_guide_key(label) == key


@pytest.mark.parametrize("page", ["analises", "matriz"])
def test_help_pages_match_the_guide_source(page):
    text = (ROOT / "docs" / "help" / f"{page}.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = text.index(HELP_BLOCK_START)
    end = text.index(HELP_BLOCK_END) + len(HELP_BLOCK_END)
    assert text[start:end] == render_help_block(page), (
        "Ajuda dessincronizada: rode scripts/sync_help_guide.py"
    )
    for guide in GUIDES.values():
        if guide.help_page == page:
            assert f'id="{guide.help_anchor}"' in text


def test_results_bar_has_help_button_right_of_export():
    source = (ROOT / "src" / "ui" / "widgets" / "results_viewer.py").read_text(encoding="utf-8")
    # Empacotado antes de "Exportar" com side="right" -> fica à direita dele.
    assert source.index('text="?"') < source.index('text="Exportar"')
    assert "def open_analysis_help" in source


@pytest.mark.parametrize(("dialog", "key"), [
    ("concordance_dialog.py", "kwic"),
    ("kwic_dialog.py", "kwic"),
    ("cca_dialog.py", "cca"),
    ("rolling_window_dialog.py", "rolling_window"),
    ("keyness_dialog.py", "keyness"),
])
def test_standalone_dialogs_have_help_button(dialog, key):
    source = (ROOT / "src" / "ui" / "dialogs" / dialog).read_text(encoding="utf-8")
    assert f'add_help_button(' in source and f'"{key}"' in source
