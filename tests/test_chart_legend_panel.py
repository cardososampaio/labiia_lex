"""Testes geometricos do painel de legenda compartilhado (chart_theme).

Regressao: o espacamento vertical de cada item era calculado como
"usable / n_itens", ignorando quantas LINHAS o rotulo ocupava depois do
word-wrap. Com muitos itens e rotulos de 2-3 linhas (ex.: 24 comunidades do
Mapa Temático), cada item recebia a altura de uma unica linha e os textos de
itens vizinhos se sobrepunham na imagem final.

Os testes medem as caixas reais dos textos renderizados, em vez de inspecionar
o codigo, para que qualquer mudanca futura que reintroduza colisao falhe.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import pytest

from src.core.chart_theme import create_figure, draw_legend_panel, ggplot_hue

LONG_LABELS = [
    "cambio / confianza / definir",
    "autor / elemento / entender",
    "democracy / internacional / open",
    "argentino / atender / chile",
    "cifra / directo / eleccion",
    "internacional / comparable / comunicar",
    "federico / ignacio / labaqui",
    "control / debatir / impacto",
    "foco / minoria / poblacion",
    "civil / principal / sociedad",
    "alternativa / democratico / desconsolidacion",
    "espacio / situacion / tan",
    "elaboracion / fuente / propio",
    "efectivo / decision / tomar",
    "colaboracion / objetivo / transparencia",
    "comparar / estudio / europa",
    "movil / telefono",
    "europeo / union",
    "avance / pensar",
    "solicitud / tramite",
    "administracion / publico",
    "red / social",
    "comenzar / construccion",
    "administrativo / gestion",
]


def _label_boxes(n_entries: int, labels: list[str]):
    """Renderiza o painel e devolve as caixas dos textos de rotulo, de cima para baixo."""
    entries = [(f"C{i}", labels[i]) for i in range(n_entries)]
    colors = ggplot_hue(n_entries)

    fig, ax, ax_leg = create_figure(
        8, 6, with_legend_panel=True, legend_entries=entries
    )
    ax.scatter([0, 1], [0, 1])
    draw_legend_panel(ax_leg, entries, colors, title="Comunidades")

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()

    # Compara apenas os ROTULOS entre si. Os codigos ("C0", "C1"...) ficam na
    # mesma linha, a esquerda, e por isso compartilham a faixa vertical do
    # rotulo -- incluí-los aqui acusaria colisao onde nao existe.
    wanted = {label for _, label in entries}
    label_texts = [
        t for t in ax_leg.texts
        if t.get_text().replace("\n", " ") in {w.replace("\n", " ") for w in wanted}
    ]
    boxes = [t.get_window_extent(renderer=renderer) for t in label_texts]
    boxes.sort(key=lambda b: -b.y1)  # de cima para baixo

    try:
        return boxes, entries
    finally:
        matplotlib.pyplot.close(fig)


@pytest.mark.parametrize("n_entries", [6, 12, 24])
def test_legend_labels_never_overlap_vertically(n_entries: int):
    boxes, entries = _label_boxes(n_entries, LONG_LABELS)

    assert len(boxes) >= n_entries, "faltam textos renderizados no painel"

    for upper, lower in zip(boxes, boxes[1:]):
        # A base do item de cima nao pode invadir o topo do item de baixo.
        assert upper.y0 >= lower.y1 - 0.5, (
            f"legenda sobreposta com {n_entries} itens: "
            f"base={upper.y0:.1f} invade topo={lower.y1:.1f}"
        )


def test_legend_labels_stay_inside_the_panel():
    """Os rotulos nao podem transbordar a caixa do painel."""
    entries = [(f"C{i}", LONG_LABELS[i]) for i in range(24)]
    colors = ggplot_hue(24)

    fig, ax, ax_leg = create_figure(
        8, 6, with_legend_panel=True, legend_entries=entries
    )
    ax.scatter([0, 1], [0, 1])
    draw_legend_panel(ax_leg, entries, colors, title="Comunidades")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()

    panel = ax_leg.get_window_extent(renderer=renderer)
    try:
        for text in ax_leg.texts:
            box = text.get_window_extent(renderer=renderer)
            assert box.y0 >= panel.y0 - 2, f"rotulo {text.get_text()!r} abaixo do painel"
            assert box.y1 <= panel.y1 + 2, f"rotulo {text.get_text()!r} acima do painel"
    finally:
        matplotlib.pyplot.close(fig)


def test_small_legend_keeps_the_full_font_size():
    """Guarda anti-regressao: poucos itens nao devem ter a fonte reduzida."""
    entries = [("T1", "nuevas / digital"), ("T2", "uno / informacion")]
    colors = ggplot_hue(2)

    fig, ax, ax_leg = create_figure(
        8, 5, with_legend_panel=True, legend_entries=entries
    )
    ax.scatter([0, 1], [0, 1])
    draw_legend_panel(ax_leg, entries, colors)
    fig.canvas.draw()

    try:
        label_sizes = [
            t.get_fontsize()
            for t in ax_leg.texts
            if t.get_text() not in {"Tópicos"}
        ]
        assert label_sizes, "nenhum rotulo renderizado"
        assert max(label_sizes) >= 9.0, f"fonte reduzida sem necessidade: {label_sizes}"
    finally:
        matplotlib.pyplot.close(fig)
