"""Tests for lexical dictionary integration with Corpus/TextProcessor."""

from __future__ import annotations

from pathlib import Path
import tempfile

import pytest

from src.core.corpus import Corpus
from src.core.lexicon import Lexicon, resolve_lexicon_path, resolve_expression_path
from src.core.text_processor import TextProcessor


@pytest.fixture
def tiny_lexicon_file(tmp_path: Path) -> Path:
    path = tmp_path / "mini_lexicon.txt"
    path.write_text(
        "abacateiros\tabacateiro\tnom\n"
        "abacateiro\tabacateiro\tnom\n"
        "os\to\tart_def\n",
        encoding="utf-8",
    )
    return path


def test_lexicon_load_lookup_and_active_types(tiny_lexicon_file: Path):
    lexicon = Lexicon()
    loaded = lexicon.load(tiny_lexicon_file)

    assert loaded == 3
    assert lexicon.lookup("abacateiros") == ("abacateiro", "nom")
    assert lexicon.lookup("inexistente") is None
    assert lexicon.is_active("nom") is True
    assert lexicon.is_active("art_def") is False


def test_resolve_lexicon_path_uses_expected_file():
    path = resolve_lexicon_path("portuguese")
    assert path.name == "lexique_pt.txt"


def test_lexicon_load_expressions_supports_tab_and_multi_space(tmp_path: Path):
    path = tmp_path / "expressions.txt"
    path.write_text(
        "inteligência artificial\tinteligencia_artificial\n"
        "redes sociais  redes_sociais\n",
        encoding="utf-8",
    )
    lexicon = Lexicon()
    expressions = lexicon.load_expressions(path)

    assert expressions["inteligência artificial"] == "inteligencia_artificial"
    assert expressions["redes sociais"] == "redes_sociais"


def test_resolve_expression_path_points_to_portuguese_dictionary():
    path = resolve_expression_path("portuguese")
    assert path.name == "expression_pt.txt"


def test_resolve_lexicon_path_supports_spanish_aliases():
    for alias in ("spanish", "es", "es_419", "es_AR", "es_MX"):
        assert resolve_lexicon_path(alias).name == "lexique_sp.txt"


def test_resolve_lexicon_path_supports_french():
    assert resolve_lexicon_path("french").name == "lexique_fr.txt"
    assert resolve_lexicon_path("fr").name == "lexique_fr.txt"


def test_resolve_lexicon_path_unknown_language_falls_back_to_portuguese():
    assert resolve_lexicon_path("klingon").name == "lexique_pt.txt"


def test_resolve_expression_path_supports_spanish_and_english():
    assert resolve_expression_path("es").name == "expression_sp.txt"
    assert resolve_expression_path("english").name == "expression_en.txt"


def test_build_stopwords_from_lexicon_defaults_to_portuguese():
    from src.core.lexicon import (
        build_portuguese_stopwords_from_lexicon,
        build_stopwords_from_lexicon,
    )

    assert build_portuguese_stopwords_from_lexicon() == build_stopwords_from_lexicon("pt")


def test_build_stopwords_from_lexicon_supports_english_and_spanish():
    from src.core.lexicon import build_stopwords_from_lexicon

    en_stops = build_stopwords_from_lexicon("en")
    es_stops = build_stopwords_from_lexicon("es")

    assert "the" in en_stops
    assert "and" in en_stops
    assert "el" in es_stops
    assert "de" in es_stops

    # As listas nao devem contaminar uma a outra.
    assert "the" not in es_stops
    assert "el" not in en_stops


def test_lexicon_load_adds_language_specific_fallback_stopwords(tmp_path: Path):
    path = tmp_path / "lexique_sp.txt"
    path.write_text("perro\tperro\tnom\n", encoding="utf-8")

    lexicon = Lexicon()
    lexicon.load(path)

    # Vem da lista de fallback espanhola, nao do arquivo minusculo acima.
    assert lexicon.is_stopword("el")
    assert lexicon.is_stopword("de")
    assert not lexicon.is_stopword("perro")


def test_lexicon_load_does_not_add_fallback_for_unknown_stem(tmp_path: Path):
    path = tmp_path / "mini_lexicon.txt"
    path.write_text("perro\tperro\tnom\n", encoding="utf-8")

    lexicon = Lexicon()
    lexicon.load(path)

    assert not lexicon.is_stopword("el")


def test_strict_mode_still_folds_accents_for_spanish_lexicon(tmp_path: Path):
    """O lexico espanhol guarda so a forma acentuada ('política', nao 'politica').

    Sem o folding, corpus espanhol digitado sem acentos perde lematizacao.
    Nao ha contrato de paridade IRaMuTeQ para espanhol, entao liberar o
    folding aqui e seguro.
    """
    path = tmp_path / "lexique_sp.txt"
    path.write_text("política\tpolítico\tadj\n", encoding="utf-8")

    lexicon = Lexicon(strict_mode=True)
    lexicon.load(path)

    assert lexicon.lookup("política") == ("político", "adj")
    assert lexicon.lookup("politica") == ("político", "adj")


def test_strict_mode_keeps_portuguese_parity_without_accent_folding(tmp_path: Path):
    """Guarda anti-regressao: PT em modo estrito mantem o comportamento historico."""
    path = tmp_path / "lexique_pt.txt"
    path.write_text("análise\tanálise\tnom\n", encoding="utf-8")

    lexicon = Lexicon(strict_mode=True)
    lexicon.load(path)

    assert lexicon.lookup("análise") == ("análise", "nom")
    assert lexicon.lookup("analise") is None


def test_corpus_uses_lexicon_for_lemma_gram_and_activity(tiny_lexicon_file: Path):
    lexicon = Lexicon()
    lexicon.load(tiny_lexicon_file)
    corpus = Corpus(lexicon=lexicon)

    corpus.add_uci("**** *doc_1")
    corpus.add_uce(0, 0, "abacateiros os")
    corpus.add_word("abacateiros", uce_id=0)
    corpus.add_word("os", uce_id=0)

    assert corpus.formes["abacateiros"].lem == "abacateiro"
    assert corpus.formes["abacateiros"].gram == "nom"
    assert corpus.formes["abacateiros"].act == 1
    assert corpus.formes["os"].act == 2
    assert corpus.getlemuces("abacateiro") == [0]
    assert corpus.getlemuceseff("abacateiro") == {0: 1}


def test_dtm_use_lemmas_groups_word_forms(tiny_lexicon_file: Path):
    lexicon = Lexicon()
    lexicon.load(tiny_lexicon_file)
    corpus = Corpus(lexicon=lexicon)

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "lexicon_corpus.db"
        corpus.connect(db_path)
        corpus.add_uci("**** *doc_1")
        uce = corpus.add_uce(0, 0, "abacateiros abacateiro")
        corpus.add_word("abacateiros", uce_id=uce.ident)
        corpus.add_word("abacateiro", uce_id=uce.ident)

        processor = TextProcessor(corpus)
        dtm = processor.build_dtm(min_freq=1, use_lemmas=True, active_only=True)
        assert "abacateiro" in processor.vocabulary
        lemma_idx = processor.vocabulary.index("abacateiro")
        assert int(dtm.toarray()[0, lemma_idx]) == 2
        corpus.close()


def test_lookup_fallback_maps_portuguese_plural_to_singular_when_variant_is_missing(tmp_path: Path):
    path = tmp_path / "mini_plural_lexicon.txt"
    path.write_text(
        "digital\tdigital\tnom\n"
        "código\tcódigo\tnom\n",
        encoding="utf-8",
    )
    lexicon = Lexicon()
    lexicon.load(path)

    assert lexicon.lookup("digitais") == ("digital", "nom")
    assert lexicon.lookup("códigos") == ("código", "nom")


def test_corpus_and_cooccurrence_use_lemma_fallback_for_plural_forms(tmp_path: Path):
    path = tmp_path / "mini_plural_lexicon.txt"
    path.write_text(
        "digital\tdigital\tnom\n"
        "código\tcódigo\tnom\n",
        encoding="utf-8",
    )
    lexicon = Lexicon()
    lexicon.load(path)
    corpus = Corpus(lexicon=lexicon)

    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            db_path = Path(tmpdir) / "lexicon_corpus.db"
            corpus.connect(db_path)
            corpus.add_uci("**** *doc_1")
            uce = corpus.add_uce(0, 0, "digitais digital códigos código")
            corpus.add_word("digitais", uce_id=uce.ident)
            corpus.add_word("digital", uce_id=uce.ident)
            corpus.add_word("códigos", uce_id=uce.ident)
            corpus.add_word("código", uce_id=uce.ident)

            processor = TextProcessor(corpus)
            processor.build_cooccurrence_matrix(
                window_size=2,
                min_freq=1,
                active_only=True,
                use_lemmas=True,
            )
            assert "digital" in processor.vocabulary
            assert "código" in processor.vocabulary
            assert "digitais" not in processor.vocabulary
            assert "códigos" not in processor.vocabulary
        finally:
            corpus.close()
