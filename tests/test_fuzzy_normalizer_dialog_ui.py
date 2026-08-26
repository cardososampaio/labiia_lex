from __future__ import annotations

from types import SimpleNamespace

from src.ui.dialogs import fuzzy_normalizer_dialog as dialog_module
from src.ui.dialogs.fuzzy_normalizer_dialog import FuzzyNormalizerDialog
from src.importers.fuzzy_normalizer import FuzzyCluster


class FakeTree:
    def __init__(
        self,
        *,
        region: str = "cell",
        column: str = "#1",
        row: str = "0",
        values=None,
    ) -> None:
        self.region = region
        self.column = column
        self.row = row
        self.values = list(values or ("Sim", "publico", "publicos", 2, "levenshtein1"))
        self.tags = ()

    def identify(self, kind: str, _x: int, _y: int) -> str:
        if kind == "region":
            return self.region
        raise AssertionError(f"identify inesperado: {kind}")

    def identify_column(self, _x: int) -> str:
        return self.column

    def identify_row(self, _y: int) -> str:
        return self.row

    def item(self, _iid: str, option=None, **kwargs):
        if "values" in kwargs:
            self.values = list(kwargs["values"])
        if "tags" in kwargs:
            self.tags = tuple(kwargs["tags"])
        if option == "values":
            return tuple(self.values)
        return {"values": tuple(self.values), "tags": self.tags}


def make_dialog_with_cluster(canonical: str, variants: list[str]):
    dialog = FuzzyNormalizerDialog.__new__(FuzzyNormalizerDialog)
    dialog._tree = FakeTree(
        column="#3",
        values=("Sim", canonical, " | ".join(variants[1:]), 3, "levenshtein1"),
    )
    dialog._cluster_objects = [
        FuzzyCluster(
            canonical=canonical,
            variants=list(variants),
            frequency=3,
            source="levenshtein1",
        )
    ]
    dialog._selected_rows = {"0": True}
    return dialog


def test_selection_cell_click_toggles_once_and_consumes_event() -> None:
    dialog = FuzzyNormalizerDialog.__new__(FuzzyNormalizerDialog)
    dialog._tree = FakeTree()
    dialog._selected_rows = {"0": True}

    result = dialog._on_tree_click(SimpleNamespace(x=5, y=5))

    assert result == "break"
    assert dialog._selected_rows["0"] is False
    assert dialog._tree.values[0] == "Não"
    assert dialog._tree.tags == ("unchecked",)


def test_selection_uses_button_press_event() -> None:
    assert dialog_module._TREE_TOGGLE_EVENT == "<Button-1>"


def test_selection_style_maps_define_contrasting_foreground() -> None:
    colors = {"selection": "#D7E8FF", "text": "#10213A"}

    style_map = FuzzyNormalizerDialog._selection_style_map(colors)

    assert style_map["background"] == [("selected", "#D7E8FF")]
    assert style_map["foreground"] == [("selected", "#10213A")]


def test_double_click_variants_routes_to_variant_editor() -> None:
    dialog = FuzzyNormalizerDialog.__new__(FuzzyNormalizerDialog)
    dialog._tree = FakeTree(column="#3")
    calls = []
    dialog._edit_variants = calls.append

    result = dialog._on_tree_double_click(SimpleNamespace(x=50, y=5))

    assert result == "break"
    assert calls == ["0"]


def test_apply_variant_selection_keeps_canonical_and_updates_table() -> None:
    dialog = make_dialog_with_cluster(
        "publico", ["publico", "publicos", "publica"]
    )

    dialog._apply_variant_selection("0", ["publica"])

    assert dialog._cluster_objects[0].variants == ["publico", "publica"]
    assert dialog._tree.values[2] == "publica"
    assert dialog._selected_rows["0"] is True


def test_apply_variant_selection_deduplicates_and_protects_canonical() -> None:
    dialog = make_dialog_with_cluster(
        "publico", ["publico", "publicos", "publica"]
    )

    dialog._apply_variant_selection(
        "0", ["publico", "publica", "publica", "publicos"]
    )

    assert dialog._cluster_objects[0].variants == [
        "publico",
        "publica",
        "publicos",
    ]
    assert dialog._tree.values[2] == "publica | publicos"


def test_removing_every_variant_deselects_cluster() -> None:
    dialog = make_dialog_with_cluster("publico", ["publico", "publicos"])

    dialog._apply_variant_selection("0", [])

    assert dialog._cluster_objects[0].variants == ["publico"]
    assert dialog._tree.values[0] == "Não"
    assert dialog._tree.values[2] == ""
    assert dialog._selected_rows["0"] is False


def test_variant_popup_opens_with_supported_customtkinter_arguments() -> None:
    import customtkinter as ctk
    import pytest

    try:
        root = ctk.CTk()
    except Exception as exc:
        pytest.skip(f"Tk indisponível no ambiente atual: {exc}")

    try:
        root.withdraw()
        dialog = FuzzyNormalizerDialog(
            root,
            corpus_text="publico publicos publica",
        )
        dialog._run_detection = lambda *_args, **_kwargs: None
        dialog._populate_tree(
            [
                FuzzyCluster(
                    canonical="publico",
                    variants=["publico", "publicos", "publica"],
                    frequency=3,
                    source="levenshtein1",
                )
            ],
            "levenshtein1",
        )

        dialog._edit_variants("0")
        root.update()

        popup = next(
            child
            for child in dialog.winfo_children()
            if isinstance(child, ctk.CTkToplevel)
        )

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        buttons = [
            child for child in descendants(popup) if isinstance(child, ctk.CTkButton)
        ]
        popup_bottom = popup.winfo_rooty() + popup.winfo_height()

        assert len(buttons) == 2
        assert all(button.winfo_height() >= 26 for button in buttons)
        assert all(
            button.winfo_rooty() + button.winfo_height() <= popup_bottom
            for button in buttons
        )
    finally:
        root.destroy()
