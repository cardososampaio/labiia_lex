import pytest

from src.core.execution_contracts import (
    AnalysisEvent,
    AnalysisRequest,
    AnalysisResult,
    ArtifactRef,
    ContractError,
)


TIMESTAMP = "2026-09-06T12:00:00Z"
SHA256 = "a" * 64


def test_request_round_trip_is_small_and_deterministic() -> None:
    request = AnalysisRequest(
        operation="chd",
        parameters={"seed": 42, "n_classes": 5},
        input_artifacts=(ArtifactRef("corpus.db", "sqlite", SHA256),),
        request_id="req-1",
        created_at=TIMESTAMP,
    )
    restored = AnalysisRequest.from_json(request.to_json())
    assert restored == request
    assert request.to_json() == request.to_json()
    assert "corpus.db" in request.to_json()


def test_event_and_result_round_trip_through_dict_and_json() -> None:
    event = AnalysisEvent(
        "req-1",
        "progress",
        {"stage": "matrix", "percent": 25},
        event_id="evt-1",
        created_at=TIMESTAMP,
    )
    result = AnalysisResult(
        "req-1",
        "succeeded",
        (ArtifactRef("result.json", "json", SHA256),),
        {"elapsed_seconds": 1.2},
        result_id="res-1",
        created_at=TIMESTAMP,
    )

    assert AnalysisEvent.from_dict(event.to_dict()) == event
    assert AnalysisEvent.from_json(event.to_json()) == event
    assert AnalysisResult.from_dict(result.to_dict()) == result
    assert AnalysisResult.from_json(result.to_json()) == result


def test_constructors_keep_defaults_for_optional_values_and_owned_ids() -> None:
    request = AnalysisRequest("chd")
    event = AnalysisEvent("req-1", "started")
    result = AnalysisResult("req-1", "succeeded")

    assert request.request_id
    assert event.event_id
    assert result.result_id
    assert request.parameters == {}
    assert request.input_artifacts == ()
    assert event.payload == {}
    assert result.artifacts == ()
    assert result.metrics == {}
    for timestamp in (request.created_at, event.created_at, result.created_at):
        assert timestamp.endswith("Z")


def test_unknown_fields_versions_and_oversized_payloads_are_rejected() -> None:
    with pytest.raises(ContractError):
        AnalysisRequest.from_dict(
            {
                "schema_version": 1,
                "request_id": "r",
                "created_at": TIMESTAMP,
                "operation": "x",
                "parameters": {},
                "input_artifacts": [],
                "future": True,
            }
        )
    with pytest.raises(ContractError):
        AnalysisResult("r", "succeeded", schema_version=2)
    with pytest.raises(ContractError):
        AnalysisEvent("r", "progress", {"blob": "x" * 70000}).to_json()


@pytest.mark.parametrize("factory", (
    lambda value: AnalysisRequest("x", {"value": value}),
    lambda value: AnalysisEvent("r", "progress", {"value": value}),
    lambda value: AnalysisResult("r", "succeeded", metrics={"value": value}),
))
@pytest.mark.parametrize("value", (set(), object(), b"bytes"))
def test_invalid_json_values_are_rejected_as_contract_errors(factory, value) -> None:
    with pytest.raises(ContractError):
        factory(value)


def test_non_string_json_keys_are_rejected_as_contract_errors() -> None:
    with pytest.raises(ContractError):
        AnalysisRequest("x", {1: "non-string key"})


def test_invalid_status_is_rejected_as_contract_error() -> None:
    with pytest.raises(ContractError):
        AnalysisResult("r", "running")
    with pytest.raises(ContractError):
        AnalysisResult("r", [])


@pytest.mark.parametrize("factory", (
    lambda: AnalysisRequest("x", request_id=""),
    lambda: AnalysisEvent("", "progress"),
    lambda: AnalysisEvent("r", "progress", event_id=""),
    lambda: AnalysisResult("", "succeeded"),
    lambda: AnalysisResult("r", "succeeded", result_id=""),
))
def test_empty_correlation_and_envelope_ids_are_rejected(factory) -> None:
    with pytest.raises(ContractError):
        factory()


@pytest.mark.parametrize("factory", (
    lambda: AnalysisRequest("x", schema_version=True),
    lambda: AnalysisEvent("r", "progress", schema_version=True),
    lambda: AnalysisResult("r", "succeeded", schema_version=True),
))
def test_boolean_schema_version_is_not_an_integer_version(factory) -> None:
    with pytest.raises(ContractError):
        factory()


@pytest.mark.parametrize("factory", (
    lambda timestamp: AnalysisRequest("x", created_at=timestamp),
    lambda timestamp: AnalysisEvent("r", "progress", created_at=timestamp),
    lambda timestamp: AnalysisResult("r", "succeeded", created_at=timestamp),
))
@pytest.mark.parametrize(
    "timestamp",
    ("2026-09-06T12:00:00", "2026-09-06", "not-a-timestamp", None, 1),
)
def test_timestamps_require_an_iso_datetime_with_timezone(factory, timestamp) -> None:
    with pytest.raises(ContractError):
        factory(timestamp)


def test_timestamps_accept_iso_datetime_with_numeric_timezone() -> None:
    request = AnalysisRequest("x", created_at="2026-09-06T12:00:00-03:00")
    assert request.created_at == "2026-09-06T12:00:00-03:00"


@pytest.mark.parametrize("sha256", ("abc", "g" * 64, 123, True))
def test_artifact_hash_must_be_64_hex_characters_when_provided(sha256) -> None:
    with pytest.raises(ContractError):
        ArtifactRef("result.json", sha256=sha256)


@pytest.mark.parametrize("field", ("path", "kind"))
@pytest.mark.parametrize("value", (None, 1, [], {}))
def test_artifact_path_and_kind_require_strings(field, value) -> None:
    kwargs = {"path": "result.json", "kind": "json"}
    kwargs[field] = value
    with pytest.raises(ContractError):
        ArtifactRef(**kwargs)


def test_missing_correlation_ids_are_not_generated_when_decoding() -> None:
    cases = (
        (
            AnalysisRequest.from_dict,
            AnalysisRequest("x", request_id="req-1", created_at=TIMESTAMP).to_dict(),
            "request_id",
        ),
        (
            AnalysisEvent.from_dict,
            AnalysisEvent("req-1", "progress", event_id="evt-1", created_at=TIMESTAMP).to_dict(),
            "request_id",
        ),
        (
            AnalysisResult.from_dict,
            AnalysisResult("req-1", "succeeded", result_id="res-1", created_at=TIMESTAMP).to_dict(),
            "request_id",
        ),
    )
    for decoder, value, missing_key in cases:
        missing = dict(value)
        missing.pop(missing_key)
        with pytest.raises(ContractError):
            decoder(missing)

    event = AnalysisEvent("req-1", "progress", event_id="evt-1", created_at=TIMESTAMP).to_dict()
    event.pop("event_id")
    with pytest.raises(ContractError):
        AnalysisEvent.from_dict(event)

    result = AnalysisResult("req-1", "succeeded", result_id="res-1", created_at=TIMESTAMP).to_dict()
    result.pop("result_id")
    with pytest.raises(ContractError):
        AnalysisResult.from_dict(result)


def test_json_rejects_nonfinite_numbers_and_duplicate_members() -> None:
    for token in ("NaN", "Infinity", "-Infinity"):
        value = (
            '{"schema_version":1,"request_id":"req-1",'
            f'"created_at":"{TIMESTAMP}","operation":"x",'
            '"parameters":{"value":' + token + '},"input_artifacts":[]}'
        )
        with pytest.raises(ContractError):
            AnalysisRequest.from_json(value)

    duplicate_top_level = (
        '{"schema_version":1,"request_id":"req-1",'
        f'"created_at":"{TIMESTAMP}","operation":"x",'
        '"parameters":{},"parameters":{},"input_artifacts":[]}'
    )
    with pytest.raises(ContractError):
        AnalysisRequest.from_json(duplicate_top_level)

    duplicate_nested = (
        '{"schema_version":1,"request_id":"req-1",'
        f'"created_at":"{TIMESTAMP}","operation":"x",'
        '"parameters":{"x":1,"x":2},"input_artifacts":[]}'
    )
    with pytest.raises(ContractError):
        AnalysisRequest.from_json(duplicate_nested)


def test_deep_or_unencodable_json_values_raise_contract_errors() -> None:
    deep: list[object] = []
    cursor = deep
    for _ in range(2500):
        child: list[object] = []
        cursor.append(child)
        cursor = child
    with pytest.raises(ContractError):
        AnalysisRequest("x", {"deep": deep})

    with pytest.raises(ContractError):
        AnalysisRequest("x", {"bad": "\ud800"}).to_json()


def test_from_dict_enforces_64_kibibytes_by_utf8_size() -> None:
    oversized = "é" * 33000
    cases = (
        (
            AnalysisRequest.from_dict,
            {
                "schema_version": 1,
                "request_id": "req-1",
                "created_at": TIMESTAMP,
                "operation": "x",
                "parameters": {"blob": oversized},
                "input_artifacts": [],
            },
        ),
        (
            AnalysisEvent.from_dict,
            {
                "schema_version": 1,
                "event_id": "evt-1",
                "request_id": "req-1",
                "created_at": TIMESTAMP,
                "event_type": "progress",
                "payload": {"blob": oversized},
            },
        ),
        (
            AnalysisResult.from_dict,
            {
                "schema_version": 1,
                "result_id": "res-1",
                "request_id": "req-1",
                "created_at": TIMESTAMP,
                "status": "succeeded",
                "artifacts": [],
                "metrics": {"blob": oversized},
            },
        ),
    )
    for decoder, value in cases:
        with pytest.raises(ContractError):
            decoder(value)
