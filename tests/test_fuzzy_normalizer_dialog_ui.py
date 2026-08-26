from __future__ import annotations

from types import SimpleNamespace

from src.ui.dialogs import fuzzy_normalizer_dialog as dialog_module
from src.ui.dialogs.fuzzy_normalizer_dialog import FuzzyNormalizerDialog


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
