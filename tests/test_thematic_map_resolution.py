"""Parametro de resolucao das comunidades do Mapa Temático.

A rede de coocorrencia deste teste e esparsa (grau medio ~2-3). Nesse regime
a maximizacao de modularidade sofre do limite de resolucao (Fortunato &
Barthelemy, 2007) e fragmenta temas legitimos: o caso relatado gerou 24
comunidades, boa parte delas quase desconectada.

O parametro gamma (Reichardt & Bornholdt, 2006) controla isso sem trocar o
algoritmo nem descartar dados. Estes testes fixam: o valor padrao, os limites,
o efeito real sobre a contagem de comunidades e o registro do valor usado nos
metadados -- sem o qual o resultado nao seria reprodutivel.
"""

from __future__ import annotations

import json

import pytest

from src.analysis.thematic_map_analysis import ThematicMapAnalysis, ThematicMapParams
from src.core.corpus import Corpus
from src.core.lexicon import Lexicon, resolve_lexicon_path

TEXT = (
    "el gobierno anuncio una nueva politica economica para la region del pais "
    "los ministros explicaron que la politica busca mejorar la economia local "
    "la reforma educativa transforma las escuelas publicas del pais "
    "los docentes reclaman mejores salarios y capacitacion permanente "
    "el sistema de salud publica atraviesa una situacion critica "
    "los medicos denunciaron la falta de insumos en el hospital central "
    "el cambio climatico representa uno de los desafios mas urgentes "
    "la deforestacion y la contaminacion afectan los ecosistemas de la region "
    "la inteligencia artificial transforma los sectores productivos "
    "los algoritmos procesan volumenes enormes de informacion "
    "el transporte urbano es un problema en las grandes ciudades "
    "la congestion vehicular afecta la calidad de vida de los habitantes "
)


def _corpus() -> Corpus:
    lexicon = Lexicon(strict_mode=True)
    lexicon.load(resolve_lexicon_path("es"))
    corpus = Corpus(lexicon=lexicon)
    words = TEXT.split()
    uce_id = 0
    for start in range(0, len(words), 12):
        chunk = words[start:start + 12]
        if len(chunk) < 4:
            continue
        corpus.add_uci(f"**** *doc_{uce_id}")
        corpus.add_uce(uce_id, uce_id, " ".join(chunk))
        for word in chunk:
            corpus.add_word(word, uce_id=uce_id)
        uce_id += 1
    return corpus


def test_default_resolution_is_below_one():
    """Padrao 0.5: em 1.0 a rede esparsa fragmenta demais."""
    assert ThematicMapParams().resolution == 0.5


def test_resolution_is_clamped_to_a_sane_range():
    assert ThematicMapParams(resolution=9.0).resolution == 3.0
    assert ThematicMapParams(resolution=0.0).resolution == 0.1
    assert ThematicMapParams(resolution=0.75).resolution == pytest.approx(0.75)


def test_lower_resolution_never_yields_more_communities(tmp_path):
    """Monotonicidade: agrupar mais nao pode fragmentar mais."""
    corpus = _corpus()

    counts = {}
    for resolution in (1.0, 0.5, 0.25):
        result = ThematicMapAnalysis().run(
            corpus,
            tmp_path / f"r{resolution}",
            ThematicMapParams(min_freq=1, resolution=resolution),
        )
        counts[resolution] = result.community_count

    assert counts[0.5] <= counts[1.0], counts
    assert counts[0.25] <= counts[0.5], counts


def test_resolution_and_algorithm_are_recorded_for_reproducibility(tmp_path):
    """Sem registrar o valor usado, a contagem de comunidades nao e reprodutivel."""
    result = ThematicMapAnalysis().run(
        corpus := _corpus(),
        tmp_path / "rec",
        ThematicMapParams(min_freq=1, resolution=0.4),
    )
    assert corpus is not None

    summary = json.loads(
        (tmp_path / "rec" / "thematic_map_summary.json").read_text(encoding="utf-8")
    )
    assert summary["community_resolution"] == pytest.approx(0.4)
    assert summary["community_algorithm"] == "greedy_modularity"
    assert summary["community_count"] == result.community_count
