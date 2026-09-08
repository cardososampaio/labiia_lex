"""E025 tests for stable preparation revisions and selective invalidation."""

from __future__ import annotations

import pytest

from src.core.preparation_revision import DERIVED_STAGES, PreparationRevision, fingerprint


def _revision(*, preparation=None, extraction=None, source=None, analysis=None):
    return PreparationRevision.from_inputs(
        source=source or {"path": "corpus.txt", "sha256": "source-a"},
        extraction=extraction or {"format": "txt", "encoding": "utf-8"},
        preparation=preparation or {"lowercase": False, "stopwords": ["manual"]},
        analysis=analysis,
    )


def test_revision_is_order_independent_and_round_trips() -> None:
    first = _revision(
        preparation={"stopwords": ["manual"], "lowercase": False},
        extraction={"encoding": "utf-8", "format": "txt"},
    )
    second = _revision(
        preparation={"lowercase": False, "stopwords": ["manual"]},
        extraction={"format": "txt", "encoding": "utf-8"},
    )

    assert first == second
    assert first.revision_id == second.revision_id
    assert first.changed_scopes(second) == frozenset()
    assert first.invalidated_derivatives(second) == frozenset()
    assert PreparationRevision.from_dict(first.to_dict()) == first


def test_preparation_change_keeps_extraction_reusable() -> None:
    old = _revision()
    new = _revision(preparation={"lowercase": True, "stopwords": ["manual"]})

    assert old.changed_scopes(new) == frozenset({"preparation"})
    assert old.invalidated_derivatives(new) == frozenset(
        {"preparation", "analysis", "presentation"}
    )
    assert "extraction" not in old.invalidated_derivatives(new)


def test_extraction_and_source_changes_invalidate_downstream_only() -> None:
    old = _revision()
    extraction_changed = _revision(extraction={"format": "docx", "encoding": "utf-8"})
    source_changed = _revision(source={"path": "corpus.txt", "sha256": "source-b"})

    assert old.changed_scopes(extraction_changed) == frozenset({"extraction"})
    assert old.invalidated_derivatives(extraction_changed) == DERIVED_STAGES
    assert old.changed_scopes(source_changed) == frozenset({"source"})
    assert old.invalidated_derivatives(source_changed) == DERIVED_STAGES


def test_analysis_change_does_not_invalidate_preparation() -> None:
    old = _revision(analysis={"method": "chd", "seed": 1})
    new = _revision(analysis={"method": "chd", "seed": 2})

    assert old.changed_scopes(new) == frozenset({"analysis"})
    assert old.invalidated_derivatives(new) == frozenset({"analysis", "presentation"})


def test_serialization_rejects_tampered_revision_id() -> None:
    payload = _revision().to_dict()
    payload["revision_id"] = "0" * 64

    with pytest.raises(ValueError, match="revision_id"):
        PreparationRevision.from_dict(payload)


def test_fingerprint_supports_paths_dataclasses_and_sets() -> None:
    assert fingerprint({"path": "corpus.txt", "tags": {"b", "a"}}) == fingerprint(
        {"tags": {"a", "b"}, "path": "corpus.txt"}
    )
