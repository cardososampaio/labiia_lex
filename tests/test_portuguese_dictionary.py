"""Pinagem do dicionario oficial ``lexique_pt.txt``.

O arquivo passou a ser o dicionario oficial do IRaMuTeQ (sem linhas em branco,
LF, 142.622 entradas). Estes testes travam as correcoes que motivaram a troca:
verbos suplementares, plurais irregulares e quantificadores que antes vazavam
como termos de conteudo.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.lexicon import Lexicon, resolve_lexicon_path


@pytest.fixture(scope="module")
def pt_lexicon() -> Lexicon:
    lexicon = Lexicon(strict_mode=True)
    assert lexicon.load(resolve_lexicon_path("pt")) == 142622
    return lexicon


@pytest.mark.parametrize(
    "word,gram",
    [
        ("deve", "ver_sup"),
        ("devem", "ver_sup"),
        ("deverá", "ver_sup"),
        ("horas", "nom_sup"),
        ("milhões", "adj_num"),
        ("pessoas", "nom_sup"),
        ("vários", "pro_ind"),
        ("várias", "pro_ind"),
        ("acerca", "ver_sup"),
        ("daqui", "pre"),
        ("dali", "pre"),
    ],
)
def test_official_dictionary_marks_supplementary_grammars(
    pt_lexicon: Lexicon, word: str, gram: str
) -> None:
    assert pt_lexicon.lookup(word) == (pt_lexicon.lookup(word)[0], gram)
    assert pt_lexicon.is_stopword(word) is True


@pytest.mark.parametrize(
    "word",
    [
        "outro", "outros", "outra", "outras",
        "desse", "dessa", "desses", "dessas",
        "nesse", "nessa", "nesses", "nessas",
        "todo", "toda", "todos", "todas",
        "muito", "muitos", "muita", "muitas",
        "vários", "várias",
    ],
)
def test_app_stopword_gate_filters_every_reported_leak(
    pt_lexicon: Lexicon, word: str
) -> None:
    """O gate real do produto combina o lexico com o fallback politico."""
    from src.core.stopword_policy import is_stopword_like

    assert (pt_lexicon.is_stopword(word) or is_stopword_like(word, lexicon=pt_lexicon)) is True


@pytest.mark.parametrize(
    "word",
    ["governo", "democracia", "participação", "projeto", "tecnologia"],
)
def test_official_dictionary_keeps_content_terms_active(
    pt_lexicon: Lexicon, word: str
) -> None:
    entry = pt_lexicon.lookup(word)
    assert entry is not None
    assert pt_lexicon.is_active(entry[1]) is True
    assert pt_lexicon.is_stopword(word) is False


def test_official_dictionary_file_has_no_blank_lines() -> None:
    """O arquivo oficial nao tem linhas vazias.

    O terminador de linha depende do `core.autocrlf` da maquina (o blob no Git
    esta em LF, igual ao original do IRaMuTeQ; o checkout no Windows vira CRLF,
    como os demais dicionarios do repositorio). O que importa para o carregador
    e nao haver linhas em branco e a contagem bater.
    """
    path = resolve_lexicon_path("pt")
    text = Path(path).read_text(encoding="utf-8")
    assert "\n\n" not in text
    assert text.count("\n") == 142622
