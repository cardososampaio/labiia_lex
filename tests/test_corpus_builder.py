from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

import pytest

from src.core.corpus import Corpus, CorpusError
from src.core.corpus_builder import CorpusBuilder
from src.core.lexicon import Lexicon


# Snapshot copied from the pre-extraction MainWindow parser on 891397b.
KEEP_CARACT_REFERENCE = "^a-zA-Z0-9àÀâÂäÄáÁåÅãéÉèÈêÊëËìÌîÎïÏíÍóÓòÒôÔöÖõÕøØùÙûÛüÜúÚçÇßœŒ’ñÑ.:,;!?'_-"
REFERENCE_TEXT = "\n".join(
    [
        "**** *doc_alpha *grupo_um",
        "Cães correm; 123 inteligência artificial!",
        "-* tema_a",
        "Os cães correm 45 vezes. AÇÃO's?",
        "-* tema_b",
        "Pássaros e gatos: voam... IV.",
        "**** *doc_beta *grupo_dois",
        "Segundo 2º texto: cães correm, 42nd!",
    ]
)


@pytest.fixture
def controlled_dictionary(tmp_path: Path):
    lexicon_path = tmp_path / "lexique_pt.txt"
    lexicon_path.write_text(
        "cães\tcão\tnom\n"
        "correm\tcorrer\tver\n"
        "os\to\tart_def\n"
        "vezes\tvez\tnom\n"
        "ação\tação\tnom\n"
        "pássaros\tpássaro\tnom\n"
        "gatos\tgato\tnom\n"
        "voam\tvoar\tver\n"
        "segundo\tsegundo\tadj\n"
        "texto\ttexto\tnom\n"
        "inteligencia_artificial\tinteligencia_artificial\tnom\n",
        encoding="utf-8",
    )
    expression_path = tmp_path / "expression_pt.txt"
    expression_path.write_text(
        "inteligência artificial\tinteligencia_artificial\n",
        encoding="utf-8",
    )
    return lexicon_path, expression_path


def _load_controlled_lexicon(path: Path, *, strict_mode: bool) -> Lexicon:
    lexicon = Lexicon(strict_mode=strict_mode)
    assert lexicon.load(path) == 11
    return lexicon


def _snapshot(corpus):
    return {
        "params": dict(corpus.parametres),
        "stats": {
            "ucis": corpus.getucinb(),
            "uces": corpus.getucenb(),
            "ucisize": corpus.getucisize(),
            "formes": corpus.getwordnb(),
            "tokens": corpus.gettokennb(),
            "etoiles": sorted(corpus.make_etoiles()),
        },
        "ucis": [
            {
                "ident": uci.ident,
                "etoiles": list(uci.etoiles),
                "paras": list(uci.paras),
                "uces": [
                    {
                        "ident": uce.ident,
                        "para": uce.para,
                        "uci": uce.uci,
                        "text": dict(corpus.getconcorde([uce.ident]))[uce.ident],
                    }
                    for uce in uci.uces
                ],
            }
            for uci in corpus.ucis
        ],
        "formes": {
            key: (word.ident, word.lem, word.gram, word.freq, word.act)
            for key, word in corpus.formes.items()
        },
        "lems": {
            key: (lem.gram, dict(lem.formes), lem.freq, lem.act)
            for key, lem in corpus.lems.items()
        },
        "idformesuces": {
            forme_id: dict(uce_map)
            for forme_id, uce_map in corpus.idformesuces.items()
        },
        "lexique": corpus.make_lexique(),
        "lem_uces": {key: corpus.getlemuces(key) for key in corpus.lems},
        "lem_uce_freq": {
            key: corpus.getlemuceseff(key) for key in corpus.lems
        },
        "lexitable": corpus.make_lexitable(
            1, ["*grupo_um", "*grupo_dois"]
        ),
        "efftype": corpus.make_efftype_from_etoiles(
            ["*grupo_um", "*grupo_dois"]
        ),
    }


def test_builder_reuses_iramuteq_parser_without_tk_window():
    text = (
        "**** *doc_1 *grupo_a\n"
        "Primeiro parágrafo com palavras.\n"
        "-* seção\n"
        "Outra frase de teste.\n"
        "**** *doc_2\n"
        "Segundo documento."
    )
    built = CorpusBuilder(strict=False).build(text)
    try:
        assert built.corpus.getucinb() == 2
        assert built.corpus.getucenb() >= 2
        assert built.corpus.getwordnb() > 0
        assert built.corpus.parametres["ucemethod"] == 1
        assert built.corpus.parametres["ucesize"] == 40
        assert built.db_path.exists()
    finally:
        built.close()
    assert not built.db_path.exists()


def test_builder_handles_plain_text_with_same_fallback_document() -> None:
    built = CorpusBuilder(strict=False, uce_size=20).build(
        "Texto sem marcador com números 123.", remove_numbers=True
    )
    try:
        assert built.corpus.getucinb() == 1
        assert all("123" not in word for word in built.corpus.formes)
    finally:
        built.close()


def test_builder_strict_requires_lexicon():
    with pytest.raises(CorpusError, match="Modo strict exige"):
        CorpusBuilder().build("**** *doc\nTexto")


def test_builder_legacy_preserves_zero_uce_default_and_ptbr_flag(
    controlled_dictionary,
):
    lexicon_path, _expression_path = controlled_dictionary
    lexicon = _load_controlled_lexicon(lexicon_path, strict_mode=False)

    built = CorpusBuilder(
        lexicon=lexicon,
        strict=False,
        uce_size=0,
        prefer_portuguese_br=True,
    ).build("**** *doc\nCães correm.")
    try:
        assert built.corpus.parametres["ucesize"] == 40
        assert built.corpus.parametres["prefer_portuguese_br"] is True
        assert built.corpus.parametres["analysis_mode"] == "legacy"
    finally:
        built.close()


def test_builder_cleans_sqlite_after_parser_failure(tmp_path, monkeypatch):
    fd, raw_path = tempfile.mkstemp(dir=tmp_path, suffix=".db")
    parser_error = ValueError("synthetic parser failure")

    def failing_mkstemp(*_args, **_kwargs):
        return fd, raw_path

    def failing_parser(*_args, **_kwargs):
        raise parser_error

    monkeypatch.setattr("src.core.corpus_builder.tempfile.mkstemp", failing_mkstemp)
    monkeypatch.setattr(
        "src.core.corpus_builder.build_corpus_from_text",
        failing_parser,
    )
    with pytest.raises(ValueError, match="synthetic parser failure"):
        CorpusBuilder(strict=False).build("**** *doc\nTexto")
    assert not Path(raw_path).exists()


def test_builder_cleans_open_sqlite_after_connect_failure(monkeypatch):
    observed = {}
    original_connect = Corpus.connect

    def failing_connect(corpus, path):
        observed["corpus"] = corpus
        observed["path"] = Path(path)
        original_connect(corpus, path)
        raise RuntimeError("synthetic connection failure")

    monkeypatch.setattr(Corpus, "connect", failing_connect)
    with pytest.raises(RuntimeError, match="synthetic connection failure"):
        CorpusBuilder(strict=False).build("**** *doc\nTexto")

    assert observed["corpus"]._conn is None
    assert not observed["path"].exists()


def test_builder_strict_snapshot_matches_pre_extraction_reference(
    controlled_dictionary, monkeypatch
):
    lexicon_path, expression_path = controlled_dictionary
    monkeypatch.setattr(
        "src.core.corpus_builder.resolve_expression_path",
        lambda _language: expression_path,
    )
    lexicon = _load_controlled_lexicon(lexicon_path, strict_mode=True)

    built = CorpusBuilder(lexicon=lexicon, uce_size=20, strict=True).build(
        REFERENCE_TEXT, remove_numbers=False
    )
    try:
        actual = _snapshot(built.corpus)
        assert actual["params"] == {
            "ucemethod": 1,
            "ucesize": 20,
            "charact": True,
            "expressions": 1,
            "keep_caract": KEEP_CARACT_REFERENCE,
            "prefer_portuguese_br": False,
            "analysis_mode": "strict",
            "strict_iramuteq_clone": True,
        }
        assert actual["stats"] == {
            "ucis": 2,
            "uces": 4,
            "ucisize": [3, 1],
            "formes": 18,
            "tokens": 22,
            "etoiles": ["*doc_alpha", "*doc_beta", "*grupo_dois", "*grupo_um"],
        }
        assert actual["ucis"] == [
            {
                "ident": 0,
                "etoiles": ["****", "*doc_alpha", "*grupo_um"],
                "paras": ["-*", "-*"],
                "uces": [
                    {"ident": 0, "para": 0, "uci": 0, "text": "cães correm 123 inteligencia_artificial"},
                    {"ident": 1, "para": 1, "uci": 0, "text": "os cães correm 45 vezes ação s"},
                    {"ident": 2, "para": 2, "uci": 0, "text": "pássaros e gatos voam iv"},
                ],
            },
            {
                "ident": 1,
                "etoiles": ["****", "*doc_beta", "*grupo_dois"],
                "paras": [],
                "uces": [
                    {"ident": 3, "para": 3, "uci": 1, "text": "segundo 2 texto cães correm 42nd"},
                ],
            },
        ]
        assert actual["formes"] == {
            "cães": (0, "cão", "nom", 3, 1),
            "correm": (1, "correr", "ver", 3, 1),
            "123": (2, "123", "num", 1, 2),
            "inteligencia_artificial": (3, "inteligencia_artificial", "nom", 1, 1),
            "os": (4, "o", "art_def", 1, 2),
            "45": (5, "45", "num", 1, 2),
            "vezes": (6, "vez", "nom", 1, 1),
            "ação": (7, "ação", "nom", 1, 1),
            "s": (8, "s", "nr", 1, 1),
            "pássaros": (9, "pássaro", "nom", 1, 1),
            "e": (10, "e", "nr", 1, 1),
            "gatos": (11, "gato", "nom", 1, 1),
            "voam": (12, "voar", "ver", 1, 1),
            "iv": (13, "iv", "nr", 1, 1),
            "segundo": (14, "segundo", "adj", 1, 1),
            "2": (15, "2", "num", 1, 2),
            "texto": (16, "texto", "nom", 1, 1),
            "42nd": (17, "42nd", "nr", 1, 1),
        }
        assert actual["lems"] == {
            "cão": ("nom", {0: 3}, 3, 1),
            "correr": ("ver", {1: 3}, 3, 1),
            "123": ("num", {2: 1}, 1, 2),
            "inteligencia_artificial": ("nom", {3: 1}, 1, 1),
            "o": ("art_def", {4: 1}, 1, 2),
            "45": ("num", {5: 1}, 1, 2),
            "vez": ("nom", {6: 1}, 1, 1),
            "ação": ("nom", {7: 1}, 1, 1),
            "s": ("nr", {8: 1}, 1, 1),
            "pássaro": ("nom", {9: 1}, 1, 1),
            "e": ("nr", {10: 1}, 1, 1),
            "gato": ("nom", {11: 1}, 1, 1),
            "voar": ("ver", {12: 1}, 1, 1),
            "iv": ("nr", {13: 1}, 1, 1),
            "segundo": ("adj", {14: 1}, 1, 1),
            "2": ("num", {15: 1}, 1, 2),
            "texto": ("nom", {16: 1}, 1, 1),
            "42nd": ("nr", {17: 1}, 1, 1),
        }
        assert actual["idformesuces"] == {
            0: {0: 1, 1: 1, 3: 1},
            1: {0: 1, 1: 1, 3: 1},
            2: {0: 1},
            3: {0: 1},
            4: {1: 1},
            5: {1: 1},
            6: {1: 1},
            7: {1: 1},
            8: {1: 1},
            9: {2: 1},
            10: {2: 1},
            11: {2: 1},
            12: {2: 1},
            13: {2: 1},
            14: {3: 1},
            15: {3: 1},
            16: {3: 1},
            17: {3: 1},
        }
        assert actual["lexique"] == {
            "cães": (3, "cão", "nom"),
            "correm": (3, "correr", "ver"),
            "123": (1, "123", "num"),
            "inteligencia_artificial": (1, "inteligencia_artificial", "nom"),
            "os": (1, "o", "art_def"),
            "45": (1, "45", "num"),
            "vezes": (1, "vez", "nom"),
            "ação": (1, "ação", "nom"),
            "s": (1, "s", "nr"),
            "pássaros": (1, "pássaro", "nom"),
            "e": (1, "e", "nr"),
            "gatos": (1, "gato", "nom"),
            "voam": (1, "voar", "ver"),
            "iv": (1, "iv", "nr"),
            "segundo": (1, "segundo", "adj"),
            "2": (1, "2", "num"),
            "texto": (1, "texto", "nom"),
            "42nd": (1, "42nd", "nr"),
        }
        assert actual["lem_uces"] == {
            "cão": [0, 1, 3],
            "correr": [0, 1, 3],
            "123": [0],
            "inteligencia_artificial": [0],
            "o": [1],
            "45": [1],
            "vez": [1],
            "ação": [1],
            "s": [1],
            "pássaro": [2],
            "e": [2],
            "gato": [2],
            "voar": [2],
            "iv": [2],
            "segundo": [3],
            "2": [3],
            "texto": [3],
            "42nd": [3],
        }
        assert actual["lem_uce_freq"] == {
            "cão": {0: 1, 1: 1, 3: 1},
            "correr": {0: 1, 1: 1, 3: 1},
            "123": {0: 1},
            "inteligencia_artificial": {0: 1},
            "o": {1: 1},
            "45": {1: 1},
            "vez": {1: 1},
            "ação": {1: 1},
            "s": {1: 1},
            "pássaro": {2: 1},
            "e": {2: 1},
            "gato": {2: 1},
            "voar": {2: 1},
            "iv": {2: 1},
            "segundo": {3: 1},
            "2": {3: 1},
            "texto": {3: 1},
            "42nd": {3: 1},
        }
        assert actual["lexitable"] == [
            ["", "*grupo_um", "*grupo_dois"],
            ["cão", 2, 1],
            ["correr", 2, 1],
            ["123", 1, 0],
            ["inteligencia_artificial", 1, 0],
            ["o", 1, 0],
            ["45", 1, 0],
            ["vez", 1, 0],
            ["ação", 1, 0],
            ["s", 1, 0],
            ["pássaro", 1, 0],
            ["e", 1, 0],
            ["gato", 1, 0],
            ["voar", 1, 0],
            ["iv", 1, 0],
            ["segundo", 0, 1],
            ["2", 0, 1],
            ["texto", 0, 1],
            ["42nd", 0, 1],
        ]
        assert actual["efftype"] == [
            ["", "*grupo_um", "*grupo_dois"],
            ["adj", 0, 1],
            ["art_def", 1, 0],
            ["nom", 7, 2],
            ["nr", 3, 1],
            ["num", 2, 1],
            ["ver", 3, 1],
        ]
    finally:
        built.close()


def test_builder_legacy_snapshot_preserves_original_segmentation_and_metadata(
    controlled_dictionary, monkeypatch
):
    lexicon_path, expression_path = controlled_dictionary
    monkeypatch.setattr(
        "src.core.corpus_builder.resolve_expression_path",
        lambda _language: expression_path,
    )
    lexicon = _load_controlled_lexicon(lexicon_path, strict_mode=False)

    built = CorpusBuilder(lexicon=lexicon, uce_size=20, strict=False).build(
        REFERENCE_TEXT, remove_numbers=False
    )
    try:
        actual = _snapshot(built.corpus)
        assert actual["params"] == {
            "ucemethod": 1,
            "ucesize": 20,
            "charact": True,
            "expressions": 1,
            "keep_caract": KEEP_CARACT_REFERENCE,
            "prefer_portuguese_br": False,
            "analysis_mode": "legacy",
            "strict_iramuteq_clone": False,
        }
        assert actual["stats"] == {
            "ucis": 2,
            "uces": 4,
            "ucisize": [3, 1],
            "formes": 11,
            "tokens": 15,
            "etoiles": ["*doc_alpha", "*doc_beta", "*grupo_dois", "*grupo_um"],
        }
        assert actual["ucis"] == [
            {
                "ident": 0,
                "etoiles": ["****", "*doc_alpha", "*grupo_um"],
                "paras": ["-*", "-*"],
                "uces": [
                    {"ident": 0, "para": 0, "uci": 0, "text": "Cães correm; 123 inteligência artificial!"},
                    {"ident": 1, "para": 2, "uci": 0, "text": "Os cães correm 45 vezes. AÇÃO's?"},
                    {"ident": 2, "para": 4, "uci": 0, "text": "Pássaros e gatos: voam... IV."},
                ],
            },
            {
                "ident": 1,
                "etoiles": ["****", "*doc_beta", "*grupo_dois"],
                "paras": [],
                "uces": [
                    {"ident": 3, "para": 5, "uci": 1, "text": "Segundo 2º texto: cães correm, 42nd!"},
                ],
            },
        ]
        assert actual["formes"] == {
            "cães": (0, "cão", "nom", 3, 1),
            "correm": (1, "correr", "ver", 3, 1),
            "inteligência": (2, "inteligência", "nr", 1, 1),
            "artificial": (3, "artificial", "nr", 1, 1),
            "vezes": (4, "vez", "nom", 1, 1),
            "ação": (5, "ação", "nom", 1, 1),
            "pássaros": (6, "pássaro", "nom", 1, 1),
            "gatos": (7, "gato", "nom", 1, 1),
            "voam": (8, "voar", "ver", 1, 1),
            "segundo": (9, "segundo", "adj", 1, 1),
            "texto": (10, "texto", "nom", 1, 1),
        }
        assert actual["lems"] == {
            "cão": ("nom", {0: 3}, 3, 1),
            "correr": ("ver", {1: 3}, 3, 1),
            "inteligência": ("nr", {2: 1}, 1, 1),
            "artificial": ("nr", {3: 1}, 1, 1),
            "vez": ("nom", {4: 1}, 1, 1),
            "ação": ("nom", {5: 1}, 1, 1),
            "pássaro": ("nom", {6: 1}, 1, 1),
            "gato": ("nom", {7: 1}, 1, 1),
            "voar": ("ver", {8: 1}, 1, 1),
            "segundo": ("adj", {9: 1}, 1, 1),
            "texto": ("nom", {10: 1}, 1, 1),
        }
        assert actual["idformesuces"] == {
            0: {0: 1, 1: 1, 3: 1},
            1: {0: 1, 1: 1, 3: 1},
            2: {0: 1},
            3: {0: 1},
            4: {1: 1},
            5: {1: 1},
            6: {2: 1},
            7: {2: 1},
            8: {2: 1},
            9: {3: 1},
            10: {3: 1},
        }
        assert actual["lexique"] == {
            "cães": (3, "cão", "nom"),
            "correm": (3, "correr", "ver"),
            "inteligência": (1, "inteligência", "nr"),
            "artificial": (1, "artificial", "nr"),
            "vezes": (1, "vez", "nom"),
            "ação": (1, "ação", "nom"),
            "pássaros": (1, "pássaro", "nom"),
            "gatos": (1, "gato", "nom"),
            "voam": (1, "voar", "ver"),
            "segundo": (1, "segundo", "adj"),
            "texto": (1, "texto", "nom"),
        }
        assert actual["lem_uces"] == {
            "cão": [0, 1, 3],
            "correr": [0, 1, 3],
            "inteligência": [0],
            "artificial": [0],
            "vez": [1],
            "ação": [1],
            "pássaro": [2],
            "gato": [2],
            "voar": [2],
            "segundo": [3],
            "texto": [3],
        }
        assert actual["lem_uce_freq"] == {
            "cão": {0: 1, 1: 1, 3: 1},
            "correr": {0: 1, 1: 1, 3: 1},
            "inteligência": {0: 1},
            "artificial": {0: 1},
            "vez": {1: 1},
            "ação": {1: 1},
            "pássaro": {2: 1},
            "gato": {2: 1},
            "voar": {2: 1},
            "segundo": {3: 1},
            "texto": {3: 1},
        }
        assert actual["lexitable"] == [
            ["", "*grupo_um", "*grupo_dois"],
            ["cão", 2, 1],
            ["correr", 2, 1],
            ["inteligência", 1, 0],
            ["artificial", 1, 0],
            ["vez", 1, 0],
            ["ação", 1, 0],
            ["pássaro", 1, 0],
            ["gato", 1, 0],
            ["voar", 1, 0],
            ["segundo", 0, 1],
            ["texto", 0, 1],
        ]
        assert actual["efftype"] == [
            ["", "*grupo_um", "*grupo_dois"],
            ["adj", 0, 1],
            ["nom", 6, 2],
            ["nr", 2, 0],
            ["ver", 3, 1],
        ]
    finally:
        built.close()


def test_builder_remove_numbers_changes_only_lexical_maps(
    controlled_dictionary, monkeypatch
):
    lexicon_path, expression_path = controlled_dictionary
    monkeypatch.setattr(
        "src.core.corpus_builder.resolve_expression_path",
        lambda _language: expression_path,
    )
    lexicon = _load_controlled_lexicon(lexicon_path, strict_mode=True)

    with_numbers = CorpusBuilder(lexicon=lexicon, strict=True, uce_size=20).build(
        REFERENCE_TEXT, remove_numbers=False
    )
    without_numbers = CorpusBuilder(lexicon=lexicon, strict=True, uce_size=20).build(
        REFERENCE_TEXT, remove_numbers=True
    )
    try:
        before = _snapshot(with_numbers.corpus)
        after = _snapshot(without_numbers.corpus)
        before_uces = [
            (uce["ident"], uce["para"], uce["uci"], uce["text"])
            for uci in before["ucis"]
            for uce in uci["uces"]
        ]
        after_uces = [
            (uce["ident"], uce["para"], uce["uci"], uce["text"])
            for uci in after["ucis"]
            for uce in uci["uces"]
        ]
        assert before_uces == after_uces
        assert {"123", "45", "2"}.issubset(before["formes"])
        assert {"123", "45", "2"}.isdisjoint(after["formes"])
        assert after["stats"]["tokens"] == 14
        assert before["stats"]["tokens"] == 22
    finally:
        with_numbers.close()
        without_numbers.close()


def test_builder_import_and_build_subprocess_without_ui(controlled_dictionary):
    lexicon_path, _expression_path = controlled_dictionary
    script = r"""
import json
import sys
from pathlib import Path

from src.core.corpus_builder import CorpusBuilder
from src.core.lexicon import Lexicon

lexicon = Lexicon(strict_mode=True)
assert lexicon.load(Path(sys.argv[1])) == 11
built = CorpusBuilder(lexicon=lexicon, strict=True).build("**** *doc\nCães correm.")
try:
    modules = [
        name for name in sys.modules
        if name.startswith(("src.ui", "tkinter", "customtkinter"))
    ]
    print(json.dumps({
        "modules": modules,
        "ucis": built.corpus.getucinb(),
        "uces": built.corpus.getucenb(),
        "formes": built.corpus.getwordnb(),
    }))
finally:
    built.close()
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    result = subprocess.run(
        [sys.executable, "-c", script, str(lexicon_path)],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["modules"] == []
    assert payload["ucis"] == 1
    assert payload["uces"] == 1
    assert payload["formes"] == 2
