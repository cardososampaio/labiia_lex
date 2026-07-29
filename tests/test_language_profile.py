"""Tests for the shared language normalization registry."""

from __future__ import annotations

import pytest

from src.core.language_profile import (
    SUPPORTED_LANGUAGES,
    UnsupportedLanguageError,
    get_corpus_language,
    normalize_language,
)


def test_normalize_language_defaults_to_pt_when_empty():
    assert normalize_language(None) == "pt"
    assert normalize_language("") == "pt"
    assert normalize_language("   ") == "pt"


def test_normalize_language_accepts_known_aliases():
    assert normalize_language("portuguese") == "pt"
    assert normalize_language("pt_BR") == "pt"
    assert normalize_language("English") == "en"
    assert normalize_language("Spanish") == "es"
    assert normalize_language("french") == "fr"


def test_latam_spanish_variants_all_normalize_to_es():
    # Requisito do produto: "espanhol e suas variacoes na America Latina".
    # Todas as variantes regionais colapsam para o mesmo codigo 'es' (um
    # unico lexico/lista de stopwords pan-hispanica nesta versao).
    for variant in ("es_AR", "es-MX", "es_CO", "es_CL", "es_PE", "es_UY", "es_419"):
        assert normalize_language(variant) == "es"


def test_normalize_language_falls_back_silently_by_default():
    assert normalize_language("klingon") == "pt"


def test_normalize_language_strict_raises_for_unknown_code():
    with pytest.raises(UnsupportedLanguageError):
        normalize_language("klingon", strict=True)


def test_supported_languages_tuple_is_stable():
    assert SUPPORTED_LANGUAGES == ("pt", "en", "es", "fr")


class _FakeLexicon:
    def __init__(self, language_key: str) -> None:
        self._language_key = language_key


class _FakeCorpus:
    def __init__(self, lexicon=None) -> None:
        self.lexicon = lexicon


def test_get_corpus_language_defaults_to_pt_without_lexicon():
    assert get_corpus_language(_FakeCorpus(lexicon=None)) == "pt"
    assert get_corpus_language(None) == "pt"


def test_get_corpus_language_reads_lexicon_stem():
    assert get_corpus_language(_FakeCorpus(lexicon=_FakeLexicon("lexique_sp"))) == "es"
    assert get_corpus_language(_FakeCorpus(lexicon=_FakeLexicon("lexique_en"))) == "en"
    assert get_corpus_language(_FakeCorpus(lexicon=_FakeLexicon("lexique_pt"))) == "pt"
    assert get_corpus_language(_FakeCorpus(lexicon=_FakeLexicon("lexique_fr"))) == "fr"


def test_get_corpus_language_falls_back_to_pt_for_unknown_lexicon():
    assert get_corpus_language(_FakeCorpus(lexicon=_FakeLexicon("mini_lexicon"))) == "pt"
