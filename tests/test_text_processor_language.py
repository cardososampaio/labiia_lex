"""Tests for language-aware vocabulary construction in TextProcessor."""

from __future__ import annotations

import pytest

from src.core.corpus import Corpus
from src.core.lexicon import Lexicon, resolve_lexicon_path
from src.core.text_processor import TextProcessor, TextProcessorError

SPANISH_SENTENCE = "el gobierno anuncio una nueva politica economica para la region"
PORTUGUESE_SENTENCE = "o governo anunciou uma nova politica economica para a regiao"


def _corpus_for(language: str, sentence: str) -> Corpus:
    lexicon = Lexicon(strict_mode=True)
    lexicon.load(resolve_lexicon_path(language))
    corpus = Corpus(lexicon=lexicon)
    corpus.add_uci("**** *doc_1")
    corpus.add_uce(0, 0, sentence)
    for word in sentence.split():
        corpus.add_word(word, uce_id=0)
    return corpus


def test_aggressive_lexicon_policy_filters_spanish_stopwords():
    corpus = _corpus_for("es", SPANISH_SENTENCE)
    processor = TextProcessor(corpus)
    processor.build_dtm(
        min_freq=1,
        use_lemmas=False,
        active_only=True,
        stopword_policy="aggressive_lexicon",
        language="es",
    )

    for function_word in ("el", "la", "una", "para"):
        assert function_word not in processor.vocabulary, function_word
    assert "gobierno" in processor.vocabulary


def test_portuguese_default_path_is_unchanged():
    """Guarda anti-regressao: o caminho PT historico segue identico."""
    corpus = _corpus_for("pt", PORTUGUESE_SENTENCE)
    processor = TextProcessor(corpus)
    processor.build_dtm(min_freq=1, use_lemmas=False, active_only=True)

    for function_word in ("o", "uma", "para", "a"):
        assert function_word not in processor.vocabulary, function_word
    assert "governo" in processor.vocabulary


def test_unknown_stopword_policy_still_raises_a_clear_error():
    corpus = _corpus_for("es", SPANISH_SENTENCE)
    processor = TextProcessor(corpus)
    with pytest.raises(TextProcessorError):
        processor.build_dtm(stopword_policy="not_a_real_policy")


def test_cooccurrence_matrix_accepts_language_too():
    corpus = _corpus_for("es", SPANISH_SENTENCE)
    processor = TextProcessor(corpus)
    processor.build_cooccurrence_matrix(
        min_freq=1,
        stopword_policy="aggressive_lexicon",
        language="es",
    )

    assert "el" not in processor.vocabulary
    assert "gobierno" in processor.vocabulary
