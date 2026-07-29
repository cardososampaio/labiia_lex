"""End-to-end guards: es/en corpora must not be treated as Portuguese."""

from __future__ import annotations

from src.analysis.semantic_text_base import (
    SemanticTextBundle,
    _strip_transcript_artifacts,
)
from src.core.corpus import Corpus
from src.core.lexicon import Lexicon, resolve_lexicon_path

SPANISH_TEXT = (
    "el gobierno anuncio hoy una nueva politica economica para la region "
    "los ministros explicaron que la politica busca mejorar la economia local "
    "y reducir el desempleo en las principales ciudades del pais"
)
ENGLISH_TEXT = (
    "the government announced a new economic policy for the region because "
    "the ministers wanted to improve the local economy and reduce unemployment "
    "in the main cities of the country"
)
PORTUGUESE_TEXT = (
    "o governo anunciou hoje uma nova politica economica para a regiao "
    "os ministros explicaram que a politica busca melhorar a economia local "
    "e reduzir o desemprego nas principais cidades do pais"
)


def _corpus_for(language: str, text: str) -> Corpus:
    lexicon = Lexicon(strict_mode=True)
    lexicon.load(resolve_lexicon_path(language))
    corpus = Corpus(lexicon=lexicon)
    corpus.add_uci("**** *doc_1")
    corpus.add_uce(0, 0, text)
    for word in text.split():
        corpus.add_word(word, uce_id=0)
    return corpus


def test_spanish_bundle_excludes_function_words_and_keeps_content():
    bundle = SemanticTextBundle.from_corpus(
        _corpus_for("es", SPANISH_TEXT), min_freq=1, use_lemmas=False
    )

    for function_word in ("el", "la", "los", "las", "una", "que", "para", "y", "en", "del"):
        assert function_word not in bundle.vocabulary, function_word
    for content_word in ("gobierno", "politica", "economia", "desempleo", "ministros"):
        assert content_word in bundle.vocabulary, content_word


def test_english_bundle_excludes_function_words_and_keeps_content():
    bundle = SemanticTextBundle.from_corpus(
        _corpus_for("en", ENGLISH_TEXT), min_freq=1, use_lemmas=False
    )

    for function_word in ("the", "a", "for", "because", "to", "and", "in", "of"):
        assert function_word not in bundle.vocabulary, function_word
    for content_word in ("government", "policy", "economy", "unemployment", "ministers"):
        assert content_word in bundle.vocabulary, content_word


def test_portuguese_bundle_is_unaffected_by_multilingual_support():
    """Guarda anti-regressao: o caminho PT continua igual."""
    bundle = SemanticTextBundle.from_corpus(
        _corpus_for("pt", PORTUGUESE_TEXT), min_freq=1, use_lemmas=False
    )

    for function_word in ("o", "a", "os", "as", "uma", "que", "para", "e", "do"):
        assert function_word not in bundle.vocabulary, function_word
    for content_word in ("governo", "politica", "economia", "desemprego", "ministros"):
        assert content_word in bundle.vocabulary, content_word


def test_thematic_chd_stopword_list_blocks_function_words_and_urls():
    """O CountVectorizer do CHD Tematico ignorava as politicas do produto.

    Regressao: os topicos LDA saiam formados por "la/del/www/http" em vez de
    conteudo. A lista de corte agora segue o idioma do corpus.
    """
    from src.analysis.thematic_chd_analysis import ThematicCHDAnalysis

    texts = [
        "la democracia digital del gobierno en américa latina permite al ciudadano uno de los portales",
        "sus datos están en http www revista gob ar y en el journal of digital democracy",
    ]

    blocked = set(ThematicCHDAnalysis._build_stopword_list(texts, "es"))

    for noise in ("la", "en", "los", "del", "al", "uno", "sus", "www", "http", "of", "el"):
        assert noise in blocked, noise
    for content in ("democracia", "digital", "ciudadano", "portales", "datos"):
        assert content not in blocked, content


def test_thematic_chd_stopword_list_follows_the_language():
    """As mesmas palavras mudam de status conforme o idioma do corpus."""
    from src.analysis.thematic_chd_analysis import ThematicCHDAnalysis

    texts = ["uno del gobierno con datos"]

    blocked_es = set(ThematicCHDAnalysis._build_stopword_list(texts, "es"))
    blocked_pt = set(ThematicCHDAnalysis._build_stopword_list(texts, "pt"))

    # 'uno'/'del'/'con' sao funcionais em espanhol, nao em portugues.
    assert {"uno", "del", "con"} <= blocked_es
    assert not ({"uno", "del", "con"} & blocked_pt)
    # 'gobierno'/'datos' sao conteudo nos dois.
    assert "gobierno" not in blocked_es and "gobierno" not in blocked_pt


def test_transcript_roles_are_recognized_in_all_three_languages():
    assert _strip_transcript_artifacts("MARIA (ENTREVISTADOR) bom dia").startswith("bom dia")
    assert _strip_transcript_artifacts("JOHN (INTERVIEWER) good morning").startswith("good morning")
    assert _strip_transcript_artifacts("ANA (MODERADORA) buenos dias").startswith("buenos dias")
    assert _strip_transcript_artifacts("LUIS (INVESTIGADOR) hola").startswith("hola")
