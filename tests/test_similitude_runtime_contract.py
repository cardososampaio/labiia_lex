from __future__ import annotations

from src.core.text_processor import TextProcessor


def test_text_processor_exposes_term_validity_helper_for_similitude() -> None:
    assert hasattr(TextProcessor, "_is_valid_term")
    assert TextProcessor._is_valid_term("humano") is True
    assert TextProcessor._is_valid_term(".") is False
    assert TextProcessor._is_valid_term("a") is False
