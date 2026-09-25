"""Regression tests for the similitude word-selection dialog (1.20.1 hotfix).

Bug 1: the dialog listed raw ``act=1`` forms while the analysis applies the
stopword policy and the visual content gate, so strong conversational
stopwords (ne, ai, ali, la, gente...) appeared in the list but were silently
discarded by the engine.

Bug 2: unchecking a word wrote an empty string into the selection column,
leaving it unreadable instead of the "Não" label.
"""

from __future__ import annotations

import pytest

from src.analysis.similitude.matrix import (
    build_eligible_vocabulary,
    build_similitude_matrix,
)
from src.core.corpus import Corpus


USER_ROWS = [
    ("ne", 3990), ("achar", 3067), ("entao", 3025), ("gente", 2830),
    ("pessoa", 2777), ("assim", 2731), ("falar", 2451), ("porque", 2345),
    ("rafael", 2169), ("cardoso", 2124), ("sampaio", 2124), ("coisa", 2067),
    ("ai", 1908), ("querer", 1348), ("bolsonaro", 1083), ("ali", 1047),
    ("la", 999), ("questao", 921), ("ficar", 908), ("acreditar", 870),
    ("aqui", 851), ("opiniao", 850), ("entender", 815), ("governo", 790),
    ("tudo", 789),
]

EXPECTED_CONTENT = {
    "achar", "acreditar", "bolsonaro", "cardoso", "entender", "falar",
    "governo", "opiniao", "rafael", "sampaio",
}
EXPECTED_STOPWORDS = {
    "ne", "entao", "gente", "pessoa", "assim", "porque", "coisa", "ai",
    "querer", "ali", "la", "questao", "ficar", "aqui", "tudo",
}


@pytest.fixture
def conversational_corpus():
    corpus = Corpus({"ucemethod": 0, "ucesize": 100})
    corpus.add_uci("**** *doc_1")
    corpus.add_uci("**** *doc_2")
    for uce_id in range(30):
        corpus.add_uce(uce_id % 2, uce_id, f"texto base do segmento {uce_id}")
    for word, freq in USER_ROWS:
        for rep in range(min(freq, 60)):
            corpus.add_word(word, gram="noun", lem=word, uce_id=rep % 30)
    for word in corpus.formes.values():
        word.act = 1
    for lem in corpus.lems.values():
        lem.act = 1
    yield corpus
    corpus.close()


def test_eligible_vocabulary_excludes_stopwords(conversational_corpus):
    """The offered vocabulary must already exclude conversational stopwords."""
    eligible = set(
        build_eligible_vocabulary(
            conversational_corpus,
            use_lemmas=False,
            active_only=True,
            min_freq=1,
            stopword_policy="aggressive_pt",
            language="pt",
        )
    )
    assert EXPECTED_CONTENT.issubset(eligible)
    assert not (EXPECTED_STOPWORDS & eligible)


def test_eligible_vocabulary_matches_analysis_matrix(conversational_corpus):
    """Dialog vocabulary and analysis vocabulary must be identical."""
    for use_lemmas in (False, True):
        for policy in ("aggressive_pt", "legacy"):
            eligible = sorted(
                build_eligible_vocabulary(
                    conversational_corpus,
                    use_lemmas=use_lemmas,
                    active_only=True,
                    min_freq=5,
                    stopword_policy=policy,
                    language="pt",
                )
            )
            matrix = build_similitude_matrix(
                corpus=conversational_corpus,
                min_freq=5,
                active_only=True,
                use_lemmas=use_lemmas,
                coefficient="cooccurrence",
                stopword_policy=policy,
                selected_words=None,
                max_terms=0,
            )
            assert eligible == sorted(matrix.vocabulary), (
                f"divergencia com use_lemmas={use_lemmas} policy={policy}"
            )


def test_eligible_vocabulary_honors_analysis_max_terms():
    """The strict IRaMuTeQ cap must select the same terms in both paths."""
    from src.analysis.similitude.matrix import STRICT_IRAMUTEQ_MAX_TERMS

    def letter_name(index: int) -> str:
        """Unique letter-only token (the content gate rejects digits)."""
        letters = "abcdefghijklmnopqrstuvwxyz"
        name = ""
        value = index
        while True:
            name = letters[value % 26] + name
            value //= 26
            if value == 0:
                break
        return f"palavra{name}"

    corpus = Corpus({"ucemethod": 0, "ucesize": 100})
    corpus.add_uci("**** *doc_1")
    total = STRICT_IRAMUTEQ_MAX_TERMS + 40
    for uce_id in range(10):
        corpus.add_uce(0, uce_id, f"segmento {uce_id}")
    for index in range(total):
        # Distinct frequencies so the ranking is deterministic.
        for _rep in range(index + 1):
            corpus.add_word(letter_name(index), gram="noun", uce_id=0)
    for word in corpus.formes.values():
        word.act = 1
    try:
        eligible = build_eligible_vocabulary(
            corpus,
            use_lemmas=False,
            active_only=True,
            min_freq=1,
            stopword_policy="aggressive_pt",
            language="pt",
            max_terms=STRICT_IRAMUTEQ_MAX_TERMS,
        )
        matrix = build_similitude_matrix(
            corpus=corpus,
            min_freq=1,
            active_only=True,
            use_lemmas=False,
            coefficient="cooccurrence",
            stopword_policy="aggressive_pt",
            selected_words=None,
            max_terms=STRICT_IRAMUTEQ_MAX_TERMS,
        )
        assert set(eligible) == set(matrix.vocabulary)
        assert len(eligible) == STRICT_IRAMUTEQ_MAX_TERMS
        # The highest-frequency terms survive; the lowest do not.
        assert letter_name(total - 1) in set(eligible)
        assert letter_name(0) not in set(eligible)
    finally:
        corpus.close()


def test_eligible_vocabulary_cap_parity_in_lemma_mode():
    """Cap parity must hold in lemma mode too (ranking uses form frequency)."""
    from src.analysis.similitude.matrix import STRICT_IRAMUTEQ_MAX_TERMS

    def letter_name(index: int) -> str:
        letters = "abcdefghijklmnopqrstuvwxyz"
        name = ""
        value = index
        while True:
            name = letters[value % 26] + name
            value //= 26
            if value == 0:
                break
        return f"termo{name}"

    corpus = Corpus({"ucemethod": 0, "ucesize": 100})
    corpus.add_uci("**** *doc_1")
    for uce_id in range(40):
        corpus.add_uce(0, uce_id, "conteudo base do segmento")

    total = STRICT_IRAMUTEQ_MAX_TERMS + 60
    for index in range(total):
        token = letter_name(index)
        lemma = letter_name(index // 2)  # pairs share a lemma on purpose
        for rep in range((index % 7) + 1):
            corpus.add_word(token, gram="noun", lem=lemma, uce_id=rep % 40)
    for word in corpus.formes.values():
        word.act = 1
    for lem in corpus.lems.values():
        lem.act = 1
    try:
        for use_lemmas in (False, True):
            eligible = sorted(
                build_eligible_vocabulary(
                    corpus,
                    use_lemmas=use_lemmas,
                    active_only=True,
                    min_freq=1,
                    stopword_policy="aggressive_pt",
                    language="pt",
                    max_terms=STRICT_IRAMUTEQ_MAX_TERMS,
                )
            )
            matrix = build_similitude_matrix(
                corpus=corpus,
                min_freq=1,
                active_only=True,
                use_lemmas=use_lemmas,
                coefficient="cooccurrence",
                stopword_policy="aggressive_pt",
                selected_words=None,
                max_terms=STRICT_IRAMUTEQ_MAX_TERMS,
            )
            assert eligible == sorted(matrix.vocabulary), (
                f"divergencia de teto com use_lemmas={use_lemmas}"
            )
    finally:
        corpus.close()


def test_dialog_selection_never_contains_words_the_engine_drops():
    """Every word offered to the user must survive the engine pipeline."""
    corpus = Corpus({"ucemethod": 0, "ucesize": 100})
    corpus.add_uci("**** *doc_1")
    for uce_id in range(12):
        corpus.add_uce(0, uce_id, f"segmento {uce_id}")
    for word, _freq in USER_ROWS:
        corpus.add_word(word, gram="noun", lem=word, uce_id=0)
    for word in corpus.formes.values():
        word.act = 1
    try:
        eligible = {
            word.lower()
            for word in build_eligible_vocabulary(
                corpus,
                use_lemmas=False,
                active_only=True,
                min_freq=1,
                stopword_policy="aggressive_pt",
                language="pt",
            )
        }
        matrix = build_similitude_matrix(
            corpus=corpus,
            min_freq=1,
            active_only=False,
            use_lemmas=False,
            coefficient="cooccurrence",
            stopword_policy="aggressive_pt",
            selected_words=None,
            max_terms=0,
        )
        assert eligible == {word.lower() for word in matrix.vocabulary}
    finally:
        corpus.close()
