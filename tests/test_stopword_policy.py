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


def test_brazilian_acronyms_do_not_override_other_languages():
    """Regressao: 'sus' e sigla do Sistema Unico de Saude em PT.

    Em espanhol 'sus' e o possessivo e deve ser stopword. A allowlist de
    siglas estava global e fazia 'sus' passar como conteudo em corpus
    espanhol, aparecendo nas nuvens e nos rotulos de classe.
    """
    # 'sus' e o caso critico: e stopword em espanhol E estava na allowlist
    # global de siglas, entao a allowlist ganhava e ele passava como conteudo.
    assert is_stopword_like("sus", language="es") is True
    assert is_visual_content_term("sus", language="es") is False
    # Em portugues continua sendo conteudo (sigla do sistema de saude).
    assert is_visual_content_term("sus", language="pt") is True


def test_visual_allowlist_never_rescues_a_function_word():
    """Uma sigla na allowlist nao pode ser palavra funcional do idioma.

    Se for, ela sobrepoe a lista de stopwords e volta como "conteudo" nos
    graficos. Foi o que aconteceu com 'sus' em espanhol e, depois, com
    'us'/'un' em ingles quando a allowlist foi dividida por idioma.

    Excecao documentada: 'ia' em portugues (Inteligencia Artificial) colide
    com o imperfeito de 'ir'. E intencional e anterior ao suporte multilingue.
    """
    from src.core.stopword_policy import (
        VISUAL_ALLOWLIST_BY_LANGUAGE,
        VISUAL_ALLOWLIST_SHARED,
    )

    excecoes = {("pt", "ia")}

    for language in ("pt", "en", "es"):
        stops = default_stopwords(language)
        allowlist = VISUAL_ALLOWLIST_SHARED | VISUAL_ALLOWLIST_BY_LANGUAGE.get(language, set())
        conflitos = {
            (language, token)
            for token in allowlist
            if token in stops
        } - excecoes
        assert not conflitos, f"siglas conflitando com stopwords: {sorted(conflitos)}"


def test_english_pronoun_us_is_not_treated_as_content():
    """Regressao direta do bug acima."""
    assert is_stopword_like("us", language="en") is True
    assert is_visual_content_term("us", language="en") is False


def test_citation_and_url_noise_is_filtered_in_every_language():
    """Ruido de referencia bibliografica nao deve virar termo de conteudo."""
    for language in ("pt", "en", "es"):
        for token in ("www", "http", "of", "and", "for", "doi", "pp"):
            assert is_stopword_like(token, language=language) is True, (language, token)


def test_negation_is_never_treated_as_citation_noise():
    """'no' e negacao em es/en e precisa sobreviver a lista obrigatoria."""
    from src.core.stopword_layers import MANDATORY_EXTRA_STOPWORDS

    assert "no" not in MANDATORY_EXTRA_STOPWORDS


def test_resolve_stopword_policy_keeps_portuguese_on_the_historical_policy():
    assert resolve_stopword_policy_for_language("pt") == "aggressive_pt"
    assert resolve_stopword_policy_for_language("portuguese") == "aggressive_pt"
    assert resolve_stopword_policy_for_language("es") == "aggressive_lexicon"
    assert resolve_stopword_policy_for_language("en") == "aggressive_lexicon"


# Palavras reportadas pelo usuario como vazamento na lista de stopwords.
_USER_REPORTED_LEAKS = (
    "outro", "outros", "outra", "outras",
    "desse", "dessa", "desses", "dessas",
    "nesse", "nessa", "nesses", "nessas",
    "todo", "toda", "todos", "todas",
    "muito", "muitos", "muita", "muitas",
    "vários", "várias",
)

# Correlatos amplos do mesmo paradigma (demonstrativos, quantificadores,
# possessivos) que precisam ser barrados junto com a lista reportada.
_BROAD_CORRELATES = (
    "nisso", "nisto", "disso", "disto", "naquilo", "daquilo",
    "algum", "alguma", "alguns", "algumas",
    "nenhum", "nenhuma", "quaisquer", "quais", "cujos", "cujas",
    "quanto", "quanta", "quantos", "quantas",
    "meus", "minhas", "teus", "tuas", "nossos", "nossas",
    "este", "estes", "estas", "esse", "essa", "essas", "esses",
    "aquele", "aquela", "aqueles", "aquelas",
    "isto", "isso", "aquilo", "aqui", "ali",
)

_REPORTED_AND_CORRELATES = _USER_REPORTED_LEAKS + _BROAD_CORRELATES


def test_user_reported_leaks_are_stopwords_without_a_lexicon():
    """O fallback (sem dicionario) tambem precisa cobrir a lista reportada."""
    for token in _USER_REPORTED_LEAKS:
        assert is_stopword_like(token) is True, token
        assert is_visual_content_term(token) is False, token


def test_user_reported_leaks_are_stopwords_with_the_bundled_lexicon():
    """Com o lexico oficial carregado, nenhuma palavra da lista deve vazar."""
    from src.core.lexicon import Lexicon, resolve_lexicon_path

    lexicon = Lexicon()
    assert lexicon.load(resolve_lexicon_path("pt")) > 0
    for token in _REPORTED_AND_CORRELATES:
        assert is_stopword_like(token, lexicon=lexicon) is True, token
        assert is_visual_content_term(token, lexicon=lexicon) is False, token


def test_stopword_fallback_marks_reported_words_for_plain_tokenizers():
    """Consumidores sem lexico (skill standalone) usam o fallback direto."""
    from src.core.lexicon import FALLBACK_STOPWORDS_PT

    for token in _REPORTED_AND_CORRELATES:
        assert token in FALLBACK_STOPWORDS_PT, token

