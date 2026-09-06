import pytest

from src.core.execution_contracts import (
    AnalysisEvent,
    AnalysisRequest,
    AnalysisResult,
    ArtifactRef,
    ContractError,
)


def test_request_round_trip_is_small_and_deterministic() -> None:
    request = AnalysisRequest(
        operation="chd",
        parameters={"seed": 42, "n_classes": 5},
        input_artifacts=(ArtifactRef("corpus.db", "sqlite", "abc"),),
        request_id="req-1",
        created_at="2026-09-06T12:00:00Z",
    )
    restored = AnalysisRequest.from_json(request.to_json())
    assert restored == request
    assert request.to_json() == request.to_json()
    assert "corpus.db" in request.to_json()


def test_event_and_result_carry_references_not_large_payloads() -> None:
    event = AnalysisEvent("req-1", "progress", {"stage": "matrix", "percent": 25}, event_id="evt-1", created_at="2026-09-06T12:00:00Z")
    result = AnalysisResult("req-1", "succeeded", (ArtifactRef("result.json", "json"),), {"elapsed_seconds": 1.2}, result_id="res-1", created_at="2026-09-06T12:00:00Z")
    assert event.to_dict()["payload"]["stage"] == "matrix"
    assert result.to_dict()["artifacts"][0]["path"] == "result.json"


def test_unknown_fields_versions_and_oversized_payloads_are_rejected() -> None:
    with pytest.raises(ContractError):
        AnalysisRequest.from_dict({"schema_version": 1, "request_id": "r", "created_at": "2026-09-06T12:00:00Z", "operation": "x", "parameters": {}, "input_artifacts": [], "future": True})
    with pytest.raises(ContractError):
        AnalysisResult("r", "succeeded", schema_version=2)
    with pytest.raises(ContractError):
        AnalysisEvent("r", "progress", {"blob": "x" * 70000}).to_json()


def test_invalid_status_and_non_json_values_are_rejected() -> None:
    with pytest.raises(ContractError):
        AnalysisResult("r", "running")
    with pytest.raises(ContractError):
        AnalysisRequest("x", {"value": float("nan")})
