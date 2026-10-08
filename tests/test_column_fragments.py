"""Fragmentos de palavras entre colunas de PDF, abreviações e lemas corrigidos."""

import pytest

from src.core.lexicon import Lexicon, resolve_lexicon_path
from src.core.stopword_policy import is_noise_token, is_stopword_like
from src.importers.column_fragments import repair_column_fragments


@pytest.fixture(scope="module")
def lexicon():
    lex = Lexicon(strict_mode=True)
    lex.load(resolve_lexicon_path("pt"))
    return lex


def test_halves_split_across_columns_are_joined(lexicon):
    text = (
        "a escolha do veículo representa uma pes-\n\n"
        "público-alvo da norma institucional\n\n"
        "quisa completa, mas aumenta o custo\n"
    )
    out, n = repair_column_fragments(text, lexicon)
    assert n == 1
    assert "pesquisa" in out
    assert "quisa" not in out.replace("pesquisa", "")


def test_known_half_dropped_only_when_same_piece_was_joined(lexicon):
    # "mento" existe no dicionário (queixo), mas aqui é metade de palavra.
    text = (
        "o plano prevê o desenvolvi\n\n"
        "mento das regras institucionais\n\n"
        "texto sem relação com a frase\n\n"
        "mento da maioria dos modelos\n"
    )
    out, _n = repair_column_fragments(text, lexicon)
    assert "desenvolvimento" in out
    assert "mento" not in out.replace("desenvolvimento", "")


def test_unpaired_dangling_head_is_removed(lexicon):
    text = "nas relações entre inte-\n\na responsabilidade e a qualidade\n"
    out, n = repair_column_fragments(text, lexicon)
    assert n == 1 and "inte" not in out
    assert "responsabilidade" in out


def test_regular_text_names_and_mid_text_words_are_untouched(lexicon):
    text = (
        "Paulo Freire escreveu sobre educação\n\n"
        "chatgpt aparece no meio do texto e também chatgpt aqui\n\n"
        "a universidade publicou diretrizes claras\n"
    )
    out, n = repair_column_fragments(text, lexicon)
    assert n == 0 and out == text


def test_without_lexicon_nothing_changes():
    text = "pes\n\nquisa\n"
    assert repair_column_fragments(text, None) == (text, 0)


@pytest.mark.parametrize("token", ["jul", "set", "ago", "ed", "ad", "am", "id", "etc", "doc", "cf", "prof"])
def test_document_abbreviations_are_noise(token):
    assert is_noise_token(token)
    assert is_stopword_like(token)


@pytest.mark.parametrize("token", ["mar", "arte", "dado", "pesquisa"])
def test_common_words_are_not_abbreviations(token):
    assert not is_noise_token(token)


def test_prefixes_keep_their_own_lemma(lexicon):
    assert lexicon.lookup("pós") == ("pós", "adj")
    assert lexicon.lookup("pré") == ("pré", "adj")
    assert lexicon.lookup("pó")[0] == "pó"
