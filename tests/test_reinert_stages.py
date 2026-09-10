from __future__ import annotations

import json

import pytest

from src.analysis.reinert.stages import CHDStageStore


def test_stage_store_writes_atomic_resume_manifest(tmp_path):
    path = tmp_path / "stages.json"
    store = CHDStageStore(path)
    store.reset()
    store.start("classification")
    store.complete("classification", artifacts={"classes": 3})
    store.start("profiles")
    store.fail("profiles", "profile error")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert [stage["status"] for stage in payload["stages"]] == ["completed", "failed", "pending", "pending"]
    assert payload["stages"][0]["artifacts"] == {"classes": 3}
    assert payload["stages"][1]["error"] == "profile error"


def test_stage_store_context_marks_failure_and_rejects_unknown(tmp_path):
    store = CHDStageStore(tmp_path / "stages.json")
    with pytest.raises(RuntimeError, match="boom"):
        with store.running("afc"):
            raise RuntimeError("boom")
    assert store.status("afc") == "failed"
    with pytest.raises(KeyError):
        store.start("missing")
