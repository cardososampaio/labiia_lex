from __future__ import annotations

import json

import pytest

from src.analysis.reinert.reference import CHDReference, reference_from_manifest


def test_reference_serialization_is_deterministic():
    reference = CHDReference(
        mode="double",
        parameters={"min_freq": 2, "svd_method": "irlba"},
        matrix_shape=(12, 7),
        class_sizes={2: 5, 1: 7},
        assignments_sha256="a" * 64,
    )
    assert reference.to_dict()["class_sizes"] == {"1": 7, "2": 5}
    assert json.dumps(reference.to_dict(), sort_keys=True) == json.dumps(reference.to_dict(), sort_keys=True)


def test_reference_from_manifest_captures_shape_and_assignments(tmp_path):
    assignments = tmp_path / "class_assignments.csv"
    assignments.write_text("uce_id,class_id\n1,1\n2,2\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({
            "summary": {"n_uces": 2, "n_terms": 9, "class_sizes": {"1": 1, "2": 1}},
            "files": {"class_assignments": str(assignments)},
        }),
        encoding="utf-8",
    )
    reference = reference_from_manifest(manifest, mode="document", parameters={"nb_classes": 2})
    assert reference.matrix_shape == (2, 9)
    assert reference.class_sizes == {1: 1, 2: 1}
    assert len(reference.assignments_sha256) == 64


def test_reference_rejects_unknown_mode():
    with pytest.raises(ValueError):
        CHDReference("other", {}, (1, 1), {}, "a" * 64)
