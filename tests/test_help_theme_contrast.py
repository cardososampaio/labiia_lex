"""Contraste minimo das paginas de ajuda.

Regressao: ao converter a ajuda do tema escuro para o tema claro do
aplicativo, o hero passou a ser azul-marinho, mas a tira de letras do
glossario continuou usando var(--text) -- que deixou de ser quase branco e
virou azul-escuro. O resultado foi texto escuro sobre fundo escuro, com
contraste de 1.04:1 (ilegivel).

Os testes calculam o contraste real (WCAG 2.1) a partir do CSS, em vez de
depender de inspecao visual.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

HELP_DIR = Path(__file__).resolve().parents[1] / "docs" / "help"
CSS_PATH = HELP_DIR / "styles.css"

# Limite AA da WCAG 2.1 para texto normal.
MIN_CONTRAST = 4.5


def _relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        for c in channels
    ]
    r, g, b = linear
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str) -> float:
    high, low = sorted((_relative_luminance(fg), _relative_luminance(bg)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _root_var(name: str) -> str:
    css = CSS_PATH.read_text(encoding="utf-8")
    match = re.search(rf"--{name}:\s*(#[0-9A-Fa-f]{{6}})", css)
    assert match, f"variavel --{name} nao encontrada em styles.css"
    return match.group(1)


@pytest.mark.parametrize(
    "foreground, background, onde",
    [
        ("on-rail", "rail", "texto sobre a barra lateral / hero azul-marinho"),
        ("text", "background", "texto principal sobre o fundo da pagina"),
        ("text", "surface", "texto principal sobre os cartoes brancos"),
        ("text-muted", "surface", "texto secundario sobre os cartoes"),
    ],
)
def test_help_palette_meets_minimum_contrast(foreground: str, background: str, onde: str):
    fg, bg = _root_var(foreground), _root_var(background)
    ratio = _contrast(fg, bg)
    assert ratio >= MIN_CONTRAST, (
        f"{onde}: --{foreground} ({fg}) sobre --{background} ({bg}) "
        f"da apenas {ratio:.2f}:1, abaixo de {MIN_CONTRAST}:1"
    )


def test_dark_text_over_the_navy_hero_would_be_rejected():
    """Prova que o teste acima detecta o defeito que existiu de fato."""
    ratio = _contrast(_root_var("text"), _root_var("rail"))
    assert ratio < MIN_CONTRAST, (
        "se --text passar a ter contraste suficiente sobre o marinho, "
        "esta guarda perdeu o sentido e deve ser revista"
    )


def test_glossary_alphabet_strip_uses_light_text_on_the_hero():
    """A tira de letras vive dentro do hero marinho e precisa de texto claro."""
    html = (HELP_DIR / "glossario.html").read_text(encoding="utf-8")

    match = re.search(r"\.alphabet-strip a \{(.*?)\}", html, re.S)
    assert match, "regra .alphabet-strip a nao encontrada"
    rule = match.group(1)

    assert "var(--on-rail)" in rule, (
        "as letras do glossario precisam usar --on-rail; "
        f"regra atual: {rule.strip()}"
    )
    assert "var(--text)" not in rule, (
        "--text e azul-escuro e fica ilegivel sobre o hero marinho"
    )
