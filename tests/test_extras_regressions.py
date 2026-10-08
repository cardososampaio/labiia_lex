"""Regressões: termos do X-Ray, expressão no Word Tree e barra da Keyness."""

from pathlib import Path
from types import SimpleNamespace

from src.analysis.word_tree_extra import WordTreeExtraAnalysis
from src.core.analysis_dispatch import _build_xray_params

ROOT = Path(__file__).resolve().parents[1]


def test_xray_dialog_terms_reach_the_analysis():
    params = _build_xray_params({"terms": "inteligência, dados", "active_only": True}, None)
    assert params["patterns"] == "inteligência, dados"
    assert _build_xray_params({"patterns": "uso"}, None)["patterns"] == "uso"


def test_xray_default_patterns_is_an_instance_method():
    from src.analysis.xray_extra import XRayExtraAnalysis

    source = (ROOT / "src" / "analysis" / "xray_extra.py").read_text(encoding="utf-8")
    assert "def _infer_default_patterns(self, records)" in source
    assert callable(getattr(XRayExtraAnalysis, "_infer_default_patterns"))


def test_word_tree_merges_multiword_root():
    tokens = ["uso", "inteligência", "artificial", "generativa", "universidade", "inteligência", "artificial"]
    merged = WordTreeExtraAnalysis._merge_phrase(tokens, ["inteligência", "artificial", "generativa"])
    assert merged == ["uso", "inteligência artificial generativa", "universidade", "inteligência", "artificial"]


def test_word_tree_no_longer_falls_back_silently():
    source = (ROOT / "src" / "analysis" / "word_tree_extra.py").read_text(encoding="utf-8")
    assert "Termo central não encontrado." in source
    assert "keyword = keyword_raw if keyword_raw in token_counter else" not in source


def test_keyness_action_bar_is_reserved_before_tabs():
    source = (ROOT / "src" / "ui" / "dialogs" / "keyness_dialog.py").read_text(encoding="utf-8")
    assert 'btn_row.pack(fill="x", side="bottom", padx=10, pady=6, before=self._tabs)' in source
