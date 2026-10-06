from __future__ import annotations

import math

from src.analysis.keyword_associations_analysis import (
    dunning_log_likelihood,
    parse_focal_terms,
    rank_collocates,
)


def test_parse_focal_terms_dedupes_and_caps_at_six():
    assert parse_focal_terms("Ética, plágio; dados\nética, a, b, c, d") == ["ética", "plágio", "dados", "a", "b", "c"]
    assert parse_focal_terms(["x", " y ", ""]) == ["x", "y"]


def test_log_likelihood_zero_without_association_and_positive_with():
    # Independência perfeita: 10 de 100 com foco, termo em 50% de ambos os grupos.
    assert abs(dunning_log_likelihood(5, 5, 45, 45)) < 1e-9
    assert dunning_log_likelihood(10, 0, 0, 90) > 30


def test_rank_collocates_keeps_only_attraction_ordered_by_strength():
    segments = (
        [{"plágio", "autoria", "fraude"}] * 6
        + [{"plágio", "comum"}] * 2
        + [{"comum", "outro"}] * 30
        + [{"autoria", "outro"}] * 2
    )
    ranked = rank_collocates(segments, "plágio", top_n=5, min_joint=1)
    terms = [item.term for item in ranked]
    assert terms[0] in {"fraude", "autoria"}
    assert "comum" not in terms  # aparece menos com "plágio" do que no geral
    assert all(item.log_likelihood > 0 for item in ranked)
    assert ranked[0].joint == 6 and ranked[0].focal_segments == 8
