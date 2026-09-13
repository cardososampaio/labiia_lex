"""Dialog-level regression tests for WordSelectorDialog (1.20.1 hotfix).

These tests require a working Tk. When Tk cannot initialise (headless CI,
trimmed Python installation), they skip instead of failing.
"""

from __future__ import annotations

import pytest

ctk = pytest.importorskip("customtkinter")

from src.core.corpus import Corpus
from src.ui.dialogs.word_selector_dialog import WordSelectorDialog


ROWS = [
    ("ne", 60), ("achar", 55), ("entao", 50), ("gente", 45),
    ("pessoa", 40), ("assim", 35), ("falar", 30), ("porque", 25),
    ("rafael", 20), ("governo", 18), ("tudo", 15), ("aqui", 12),
]


def _make_root():
    try:
        root = ctk.CTk()
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Tk indisponivel: {exc}")
    root.geometry("300x200")
    root.update()
    return root


@pytest.fixture
def dialog_corpus():
    corpus = Corpus({"ucemethod": 0, "ucesize": 100})
    corpus.add_uci("**** *doc_1")
    for uce_id in range(12):
        corpus.add_uce(0, uce_id, f"segmento {uce_id}")
    for word, freq in ROWS:
        for rep in range(freq):
            corpus.add_word(word, gram="noun", lem=word, uce_id=rep % 12)
    for word in corpus.formes.values():
        word.act = 1
    for lem in corpus.lems.values():
        lem.act = 1
    yield corpus
    corpus.close()


@pytest.fixture
def dialog_root():
    root = _make_root()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


def test_unselected_row_shows_nao_label(dialog_corpus, dialog_root):
    """Unchecking a word must show a readable 'Não', never an empty cell."""
    dialog = WordSelectorDialog(
        dialog_root, dialog_corpus, max_words=50, min_freq=1, use_lemmas=False
    )
    try:
        dialog.update()
        tree = dialog.tree
        rows = tree.get_children()
        assert rows

        # Every row starts selected and labelled "Sim".
        for item in rows:
            assert tree.item(item, "values")[0] == "Sim"

        # Uncheck the first word. _refresh_rows re-inserts every row, so the
        # item identifiers change; read fresh children afterwards.
        tree.selection_set(rows[0])
        dialog._toggle_selected_from_click(None)
        dialog.update()

        refreshed = tree.get_children()
        values = tree.item(refreshed[0], "values")
        assert values[0] == "Não", f"rotulo encontrado: {values[0]!r}"
        assert values[1], "a palavra deve continuar visivel na linha"

        # The remaining rows keep "Sim".
        for item in refreshed[1:]:
            assert tree.item(item, "values")[0] == "Sim"
    finally:
        dialog._cancel()


def test_toggling_back_restores_sim(dialog_corpus, dialog_root):
    dialog = WordSelectorDialog(
        dialog_root, dialog_corpus, max_words=50, min_freq=1, use_lemmas=False
    )
    try:
        dialog.update()
        tree = dialog.tree

        tree.selection_set(tree.get_children()[0])
        dialog._toggle_selected_from_click(None)
        dialog.update()
        assert tree.item(tree.get_children()[0], "values")[0] == "Não"

        tree.selection_set(tree.get_children()[0])
        dialog._toggle_selected_from_click(None)
        dialog.update()
        assert tree.item(tree.get_children()[0], "values")[0] == "Sim"
    finally:
        dialog._cancel()


def test_dialog_only_offers_eligible_words(dialog_corpus, dialog_root):
    """Stopwords must not appear in the dialog list at all."""
    dialog = WordSelectorDialog(
        dialog_root, dialog_corpus, max_words=50, min_freq=1, use_lemmas=False
    )
    try:
        dialog.update()
        listed = {word for word, _, _ in dialog._words}
        assert "ne" not in listed
        assert "gente" not in listed
        assert "tudo" not in listed
        assert "achar" in listed
        assert "governo" in listed
    finally:
        dialog._cancel()


def test_selected_rows_use_explicit_readable_tags(dialog_corpus, dialog_root):
    """Rows carry the explicit tags that keep text legible in every state."""
    dialog = WordSelectorDialog(
        dialog_root, dialog_corpus, max_words=50, min_freq=1, use_lemmas=False
    )
    try:
        dialog.update()
        tree = dialog.tree
        tree.selection_set(tree.get_children()[0])
        dialog._toggle_selected_from_click(None)
        dialog.update()

        refreshed = tree.get_children()
        tags = tree.item(refreshed[0], "tags")
        assert WordSelectorDialog._TAG_UNSELECTED in tags

        selected_tags = tree.item(refreshed[1], "tags")
        assert WordSelectorDialog._TAG_SELECTED in selected_tags
    finally:
        dialog._cancel()
