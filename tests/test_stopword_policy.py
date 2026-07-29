"""Tests for language-aware stopword gating."""

from __future__ import annotations

from src.core.stopword_policy import (
    default_stopwords,
    is_chd_visual_content_term,
    is_content_term,
    is_stopword_like,
    is_visual_content_term,
    resolve_stopword_policy_for_language,
)


def test_default_stopwords_without_args_is_unchanged_portuguese():
    words = default_stopwords()
    assert "gente" in words
    assert "pra" in words
    assert "tipo" in words


def test_default_stopwords_supports_english():
    words = default_stopwords("en")
    assert "the" in words
    assert "like" in words  # marcador conversacional


def test_default_stopwords_supports_spanish():
    words = default_stopwords("es")
    assert "el" in words
    assert "pues" in words  # marcador conversacional


def test_is_stopword_like_respects_language():
    # 'because'/'whom' sao stopwords so em ingles. Note que 'the'/'and' NAO
    # servem para este teste: a lista portuguesa inclui de proposito algumas
    # stopwords inglesas, para corpora mistos com citacoes em ingles.
    assert is_stopword_like("because", language="en") is True
    assert is_stopword_like("because", language="pt") is False
    assert is_stopword_like("whom", language="en") is True
    assert is_stopword_like("whom", language="pt") is False

    assert is_stopword_like("gato", language="pt") is False
    assert is_stopword_like("perro", language="es") is False
    assert is_stopword_like("el", language="es") is True


def test_portuguese_keeps_bundled_english_stopwords_for_mixed_corpora():
    """Guarda anti-regressao de um comportamento intencional preexistente."""
    assert is_stopword_like("the", language="pt") is True
    assert is_stopword_like("et_al", language="pt") is True


def test_is_content_term_respects_language():
    assert is_content_term("economy", language="en") is True
    assert is_content_term("the", language="en") is False


def test_is_visual_content_term_respects_language():
    assert is_visual_content_term("economia", language="es") is True
    assert is_visual_content_term("el", language="es") is False


def test_chd_visual_gate_respects_language():
    assert is_chd_visual_content_term("gobierno", language="es") is True
    assert is_chd_visual_content_term("el", language="es") is False


def test_chd_portuguese_negation_heuristic_does_not_leak_into_other_languages():
    """O filtro de prefixo 'n'/'nao' e morfologia portuguesa.

    'nature'/'nada' em ingles/espanhol nao devem ser descartados por uma
    regra criada para artefatos de transcricao em portugues.
    """
    assert is_chd_visual_content_term("nature", language="en") is True
    assert is_chd_visual_content_term("naciones", language="es") is True


def test_ambient_language_scope_changes_gate_behavior():
    from src.core.stopword_policy import corpus_language_scope

    assert is_stopword_like("because") is False  # default pt
    with corpus_language_scope("en"):
        assert is_stopword_like("because") is True
    assert is_stopword_like("because") is False  # restaurado


def test_explicit_language_argument_wins_over_ambient_scope():
    from src.core.stopword_policy import corpus_language_scope

    with corpus_language_scope("en"):
        assert is_stopword_like("el", language="es") is True
        assert is_stopword_like("because", language="pt") is False


def test_ambient_scope_is_restored_even_when_body_raises():
    from src.core.stopword_policy import corpus_language_scope

    try:
        with corpus_language_scope("es"):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert is_stopword_like("el") is False  # voltou a pt


def test_ambient_scope_reaches_the_chd_visual_gate():
    """E este gate que o motor nativo do Reinert usa."""
    from src.core.stopword_policy import corpus_language_scope

    with corpus_language_scope("es"):
        assert is_chd_visual_content_term("el") is False
        assert is_chd_visual_content_term("gobierno") is True


def test_ambient_scope_does_not_leak_into_a_new_thread():
    """Documenta a restricao: ContextVar nao cruza threading.Thread.

    E por isso que o escopo e aberto DENTRO do run() de cada analise, que ja
    executa na worker thread, e nunca na UI antes de disparar a thread.
    """
    import threading

    from src.core.stopword_policy import corpus_language_scope

    seen = {}

    def worker():
        seen["because_is_stopword"] = is_stopword_like("because")

    with corpus_language_scope("en"):
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()

    assert seen["because_is_stopword"] is False


def test_resolve_stopword_policy_keeps_portuguese_on_the_historical_policy():
    assert resolve_stopword_policy_for_language("pt") == "aggressive_pt"
    assert resolve_stopword_policy_for_language("portuguese") == "aggressive_pt"
    assert resolve_stopword_policy_for_language("es") == "aggressive_lexicon"
    assert resolve_stopword_policy_for_language("en") == "aggressive_lexicon"
