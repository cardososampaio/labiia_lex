"""Regressoes do artifacto "n" colado por escapes literais.

O corpus importado pode trazer ``"palavra\\npalavra"`` em vez de uma quebra de
linha real. Ao remover a barra invertida como caractere proibido, o "n" restante
cola na palavra seguinte e produz formas como ``npalestrante``, ``nrafael`` ou
``n23``. Estes testes cobrem a normalizacao dos escapes, o reparo conservador
com guarda de lexico e a protecao contra falsos positivos.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.lexicon import Lexicon, resolve_lexicon_path
from src.core.text_codec import has_literal_escape, normalize_literal_escapes


# ---------------------------------------------------------------------------
# text_codec
# ---------------------------------------------------------------------------

def test_normalize_glued_escapes_turns_them_into_spaces() -> None:
    raw = r"reunião\n23 maio 2023\n1h 3m 51s\nRafael Cardoso Sampaio\n06 transcrição"
    assert normalize_literal_escapes(raw) == (
        "reunião 23 maio 2023 1h 3m 51s Rafael Cardoso Sampaio 06 transcrição"
    )


def test_normalize_escapes_leaves_real_text_and_paths_untouched() -> None:
    assert normalize_literal_escapes("texto normal sem escapes") == "texto normal sem escapes"
    assert normalize_literal_escapes("linha1\nlinha2") == "linha1\nlinha2"
    assert (
        normalize_literal_escapes(r"C:\Users\cardo\Desktop\labiia_lex")
        == r"C:\Users\cardo\Desktop\labiia_lex"
    )


def test_normalize_double_escape_becomes_paragraph_break() -> None:
    assert normalize_literal_escapes(r"paragrafo\n\nseguinte") == "paragrafo\n\nseguinte"


def test_normalize_tab_and_hex_escapes() -> None:
    assert normalize_literal_escapes(r"100\t200 valor") == "100 200 valor"
    assert normalize_literal_escapes(r"fim\x0a") == "fim\n"


def test_has_literal_escape_detects_the_artifact_source() -> None:
    assert has_literal_escape(r"Rafael\nPalestrante") is True
    assert has_literal_escape("Rafael Palestrante") is False


# ---------------------------------------------------------------------------
# Lexicon.repair_fused_token
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def pt_lexicon() -> Lexicon:
    lexicon = Lexicon()
    loaded = lexicon.load(resolve_lexicon_path("pt"))
    assert loaded > 0
    return lexicon


@pytest.mark.parametrize(
    "artifact,expected",
    [
        ("npalestrante", "palestrante"),
        ("nrafael", "rafael"),
        ("nfabricio", "fabricio"),
        ("ncristiano", "cristiano"),
        ("ntranscrever", "transcrever"),
        ("nparticipação", "participação"),
        ("nnão", "não"),
        ("NPalestrante", "Palestrante"),
    ],
)
def test_repair_fused_token_fixes_unescaped_break_artifacts(
    pt_lexicon: Lexicon, artifact: str, expected: str
) -> None:
    assert pt_lexicon.repair_fused_token(artifact) == expected


def test_repair_fused_token_needs_reference_for_legal_onsets(
    pt_lexicon: Lexicon,
) -> None:
    """`nentrevista` comeca com onset legal ("ne"), entao so a referencia o autoriza."""
    assert pt_lexicon.repair_fused_token("nentrevista") is None
    assert (
        pt_lexicon.repair_fused_token(
            "nentrevista", reference_tokens={"entrevista"}
        )
        == "entrevista"
    )


@pytest.mark.parametrize(
    "legit",
    [
        "novo",
        "nova",
        "nada",
        "noite",
        "nome",
        "nomes",
        "nosso",
        "nossa",
        "normal",
        "nunca",
        "niterói",
        "número",
        "níveis",
        "notícia",
        "negócio",
        "narrativas",
        "nacional",
        "nativamente",
        "necessário",
        "núcleo",
        "nature",
        "native",
        "name",
    ],
)
def test_repair_fused_token_never_touches_real_words(
    pt_lexicon: Lexicon, legit: str
) -> None:
    assert pt_lexicon.repair_fused_token(legit) is None


def test_repair_fused_token_skips_short_remainders(pt_lexicon: Lexicon) -> None:
    # "nmas"/"nque" sao artefatos reais, mas o remainder tem menos de 5 letras
    # e nao esta na lista curta: preserva o comportamento conservador.
    assert pt_lexicon.repair_fused_token("nmas") is None
    assert pt_lexicon.repair_fused_token("nope") is None
    assert pt_lexicon.repair_fused_token("nvoce") == "voce"


def test_repair_fused_n_prefix_only_rewrites_known_artifacts(
    pt_lexicon: Lexicon,
) -> None:
    text = "npalestrante falou com nrafael sobre o novo projeto e a noite"
    repaired, replacements = pt_lexicon.repair_fused_n_prefix(text)
    assert repaired == "palestrante falou com rafael sobre o novo projeto e a noite"
    assert replacements == 2


def test_repair_fused_n_prefix_reference_gate_is_conservative(
    pt_lexicon: Lexicon,
) -> None:
    # Com referencia, a base precisa aparecer no corpus para autorizar o reparo.
    text = "nreuniao aconteceu ontem e a reuniao foi longa"
    repaired, replacements = pt_lexicon.repair_fused_n_prefix(
        text,
        reference_tokens={"reuniao", "aconteceu", "ontem", "foi", "longa"},
    )
    assert replacements == 1
    assert repaired.startswith("reuniao")


def test_collect_reference_tokens_folds_accents_and_case() -> None:
    tokens = Lexicon.collect_reference_tokens("Análise RÁPIDa café")
    assert {"analise", "rapida", "cafe"} <= tokens


# ---------------------------------------------------------------------------
# CorpusCleaner (pipeline do produto)
# ---------------------------------------------------------------------------

def test_corpus_cleaner_decodes_escapes_before_stripping_backslash() -> None:
    from src.importers.corpus_cleaner import CorpusCleaner

    cleaned = CorpusCleaner(usar_expressoes_padrao=False).limpar(
        r"Rafael\nPalestrante falou"
    )
    assert "npalestrante" not in cleaned.lower()
    assert "nRafael" not in cleaned
    assert "Rafael Palestrante" in cleaned


def test_corpus_cleaner_repairs_legacy_fused_corpus() -> None:
    from src.importers.corpus_cleaner import CorpusCleaner

    cleaned = CorpusCleaner(usar_expressoes_padrao=False).limpar(
        "npalestrante falou com nrafael e nfabricio sobre o novo projeto"
    )
    assert "npalestrante" not in cleaned
    assert "nrafael" not in cleaned
    assert "nfabricio" not in cleaned
    assert "novo projeto" in cleaned


def test_corpus_cleaner_keeps_real_portuguese_n_words() -> None:
    from src.importers.corpus_cleaner import CorpusCleaner

    cleaned = CorpusCleaner(usar_expressoes_padrao=False).limpar(
        "a noite em niterói o número é normal e nada novo"
    )
    for token in ("noite", "niterói", "número", "normal", "nada", "novo"):
        assert token in cleaned


def test_limpar_texto_decodes_literal_escapes() -> None:
    from src.importers.text_cleaning import limpar_texto

    extracted = limpar_texto(r"reuniao\n23 maio 2023\nRafael Cardoso Sampaio")
    assert "n23" not in extracted
    assert "nRafael" not in extracted
    assert "Rafael Cardoso Sampaio" in extracted


def test_minimal_text_preparator_decodes_literal_escapes() -> None:
    from src.importers.minimal_text_preparator import MinimalTextPreparator

    prepared = MinimalTextPreparator().prepare_text(r"Rafael\nPalestrante")
    assert prepared == "rafael palestrante"


# ---------------------------------------------------------------------------
# Parser strict (build_corpus_from_text)
# ---------------------------------------------------------------------------

def test_strict_parser_repairs_fused_tokens_with_lexicon() -> None:
    from src.core.corpus import Corpus
    from src.core.corpus_builder import build_corpus_from_text

    lexicon = Lexicon()
    assert lexicon.load(resolve_lexicon_path("pt")) > 0
    text = (
        "**** *doc_1\n"
        + "Arquivo audio nentrevista marco konopack mp3 npalestrante nrafael\n"
        + r"Rafael\nPalestrante falou sobre o novo projeto e a noite"
    )
    corpus = Corpus(
        {
            "ucemethod": 1,
            "ucesize": 40,
            "charact": True,
            "expressions": 0,
            "keep_caract": "^a-zA-Z0-9àÀâÂäÄáÁåÅãéÉèÈêÊëËìÌîÎïÏíÍóÓòÒôÔöÖõÕøØùÙûÛüÜúÚçÇßœŒ’ñÑ.:,;!?_'_-",
            "analysis_mode": "strict",
            "strict_iramuteq_clone": True,
        },
        lexicon=lexicon,
    )
    corpus.connect(":memory:")
    build_corpus_from_text(corpus, text, True)

    formes = set(corpus.formes)
    assert "palestrante" in formes
    assert "rafael" in formes
    assert "nfabricio" not in formes
    assert "npalestrante" not in formes
    assert "nrafael" not in formes
    # palavras legitimas sobrevivem
    assert {"novo", "noite", "projeto"} <= formes


def test_strict_parser_repair_is_noop_without_lexicon() -> None:
    from src.core.corpus import Corpus
    from src.core.corpus_builder import build_corpus_from_text

    corpus = Corpus(
        {
            "ucemethod": 1,
            "ucesize": 40,
            "charact": True,
            "expressions": 0,
            "keep_caract": "^a-zA-Z0-9àÀâÂäÄáÁåÅãéÉèÈêÊëËìÌîÎïÏíÍóÓòÒôÔöÖõÕøØùÙûÛüÜúÚçÇßœŒ’ñÑ.:,;!?_'_-",
            "analysis_mode": "strict",
            "strict_iramuteq_clone": True,
        },
        lexicon=None,
    )
    corpus.connect(":memory:")
    build_corpus_from_text(corpus, "**** *doc_1\nnpalestrante falou", True)
    assert "npalestrante" in set(corpus.formes)


# ---------------------------------------------------------------------------
# Gate visual CHD
# ---------------------------------------------------------------------------

def test_chd_visual_gate_rejects_lexicon_backed_fused_artifacts(
    pt_lexicon: Lexicon,
) -> None:
    from src.core.stopword_policy import is_chd_visual_content_term

    for artifact in ("nrafael", "npalestrante", "nfabricio", "nparticipação"):
        assert is_chd_visual_content_term(artifact, lexicon=pt_lexicon) is False
    for legit in ("governo", "noite", "niterói"):
        assert is_chd_visual_content_term(legit, lexicon=pt_lexicon) is True


def test_repair_numeric_prefixes_in_legacy_corpus(pt_lexicon: Lexicon) -> None:
    for artifact, expected in (("n23", "23"), ("n1h", "1h"), ("n06", "06"), ("N1h", "1h")):
        assert pt_lexicon.repair_fused_token(artifact) == expected
    text, count = pt_lexicon.repair_fused_n_prefix("reunião n23 maio n1h n06 normal 23 1h")
    assert text == "reunião 23 maio 1h 06 normal 23 1h"
    assert count == 3


@pytest.mark.parametrize("language,words,stops", [
    ("en", "nature native name nparticipation n23", "the and with"),
    ("es", "naciones nacional naturaleza ncultura n23", "la del para"),
])
def test_repair_is_portuguese_only(language: str, words: str, stops: str) -> None:
    from src.core.stopword_policy import is_chd_visual_content_term, is_visual_content_term

    lexicon = Lexicon()
    assert lexicon.load(resolve_lexicon_path(language)) > 0
    assert lexicon.repair_fused_n_prefix(words) == (words, 0)
    for word in words.split():
        assert lexicon.repair_fused_token(word) is None
    for word in words.split()[:2]:
        assert is_chd_visual_content_term(word, lexicon=lexicon, language=language)
    for stop in stops.split():
        assert not is_visual_content_term(stop, lexicon=lexicon, language=language)


def test_general_visual_gate_uses_conservative_repair(pt_lexicon: Lexicon) -> None:
    from src.core.stopword_policy import is_visual_content_term

    for artifact in ("nrafael", "npalestrante", "nfabricio"):
        assert not is_visual_content_term(artifact, lexicon=pt_lexicon)
    # The broader gate does not inherit CHD's blanket nao-prefix rule.
    assert is_visual_content_term("naoexperimental", lexicon=pt_lexicon)
    assert is_visual_content_term("nativamente", lexicon=pt_lexicon)


def test_enhanced_dendrogram_receives_corpus_lexicon(pt_lexicon: Lexicon, tmp_path: Path) -> None:
    import json
    from types import SimpleNamespace
    from src.analysis.chd_reinert import CHDAnalysis

    analysis = CHDAnalysis(SimpleNamespace(lexicon=pt_lexicon), tmp_path)
    profiles = {
        1: [("nrafael", 20.0, 3, 100.0, "+"), ("governo", 10.0, 3, 100.0, "+")],
        2: [("nfabricio", 20.0, 3, 100.0, "+"), ("tecnologia", 10.0, 3, 100.0, "+")],
    }
    assert analysis._generate_enhanced_dendrogram(profiles, {1: 3, 2: 3}, {}) is not None
    layout = json.loads((tmp_path / "chd_dendrogram_layout.json").read_text(encoding="utf-8"))
    serialized = json.dumps(layout)
    assert "nrafael" not in serialized and "nfabricio" not in serialized
    assert "governo" in serialized and "tecnologia" in serialized


def test_contextual_visual_helpers_receive_lexicon(pt_lexicon: Lexicon) -> None:
    from types import SimpleNamespace
    from src.analysis._extras_common import tokenize_text
    from src.analysis.similarity import SimilarityAnalysis
    from src.analysis.thematic_chd_analysis import ThematicCHDAnalysis

    corpus = SimpleNamespace(lexicon=pt_lexicon)
    assert tokenize_text("governo nrafael nfabricio", remove_stopwords=True, corpus=corpus) == ["governo"]
    stops = ThematicCHDAnalysis._build_stopword_list(["governo nrafael"], "pt", lexicon=pt_lexicon)
    assert stops == ["nrafael"]
    config = SimilarityAnalysis.sanitize_params({"selected_words": ["governo", "nrafael"]}, lexicon=pt_lexicon)
    assert config["selected_words"] == ["governo"]


def test_similitude_binary_matrix_filters_legacy_artifacts(pt_lexicon: Lexicon) -> None:
    from src.core.corpus import Corpus
    from src.analysis.similitude.matrix import build_binary_matrix

    corpus = Corpus(lexicon=pt_lexicon)
    corpus.connect(":memory:")
    try:
        uci = corpus.add_uci("**** *doc_1")
        corpus.add_uce(uci.ident, 0, "governo nrafael")
        vocabulary = ["governo", "nrafael"]
        matrix, _ = build_binary_matrix(corpus, vocabulary, {word: i for i, word in enumerate(vocabulary)}, use_lemmas=False)
        assert matrix.toarray().tolist() == [[1, 0]]
    finally:
        corpus.close()


def test_afc_exports_filter_artifacts_without_changing_raw_profiles(pt_lexicon: Lexicon, tmp_path: Path, monkeypatch) -> None:
    import csv
    from types import SimpleNamespace
    from src.analysis.chd_reinert import CHDAnalysis

    analysis = CHDAnalysis(SimpleNamespace(lexicon=pt_lexicon), tmp_path)
    profiles = {1: [("nrafael", 20.0, 3, 100.0, "+"), ("governo", 10.0, 3, 100.0, "+")],
                2: [("nfabricio", 20.0, 3, 100.0, "+"), ("tecnologia", 10.0, 3, 100.0, "+")]}
    monkeypatch.setattr(analysis, "_execute_script", lambda *args, **kwargs: None)
    analysis._run_post_chd_afc(profiles, {})
    for filename, delimiter, expected in (
        ("chd_profile_matrix.csv", ";", [["governo", "3", "0"], ["tecnologia", "0", "3"]]),
        ("chd_profile_chi2.csv", ",", [["governo", "10.0", "0.0"], ["tecnologia", "0.0", "10.0"]]),
    ):
        with (tmp_path / filename).open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream, delimiter=delimiter))
        assert rows[1:] == expected
    assert profiles[1][0][0] == "nrafael" and profiles[2][0][0] == "nfabricio"
