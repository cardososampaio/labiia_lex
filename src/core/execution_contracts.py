"""Small, UI-independent envelopes used to exchange analysis work."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import re
from typing import Any, ClassVar, Mapping
from uuid import uuid4

SCHEMA_VERSION = 1
MAX_ENVELOPE_BYTES = 64 * 1024
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class ContractError(ValueError):
    """Invalid or incompatible execution contract."""


def _new_id() -> str:
    return uuid4().hex


def _new_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _validate_id(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 128 or any(char.isspace() for char in value):
        raise ContractError(f"{name} must be a short non-whitespace string")
    return value


def _validate_schema_version(value: Any) -> int:
    if type(value) is not int or value != SCHEMA_VERSION:
        raise ContractError(f"unsupported schema_version: {value!r}")
    return value


def _validate_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ContractError("created_at must be an ISO-8601 datetime with timezone")
    candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(candidate)
        offset = parsed.utcoffset()
    except (TypeError, ValueError, OverflowError) as exc:
        raise ContractError("created_at must be an ISO-8601 datetime with timezone") from exc
    if parsed.tzinfo is None or offset is None:
        raise ContractError("created_at must be an ISO-8601 datetime with timezone")
    return value


def _normalise_json_value(value: Any, name: str, seen: set[int] | None = None) -> Any:
    """Validate and copy the subset of Python values representable as JSON."""

    if type(value) in (str, int, bool) or value is None:
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ContractError(f"{name} must contain finite JSON numbers")
        return value

    if seen is None:
        seen = set()
    if isinstance(value, Mapping):
        marker = id(value)
        if marker in seen:
            raise ContractError(f"{name} must not contain cyclic values")
        seen.add(marker)
        result: dict[str, Any] = {}
        try:
            try:
                items = list(value.items())
            except Exception as exc:
                raise ContractError(f"{name} must contain JSON values") from exc
            for key, item in items:
                if not isinstance(key, str):
                    raise ContractError(f"{name} keys must be strings")
                if key in result:
                    raise ContractError(f"{name} contains duplicate keys")
                result[key] = _normalise_json_value(item, f"{name}.{key}", seen)
        finally:
            seen.remove(marker)
        return result

    if isinstance(value, (list, tuple)):
        marker = id(value)
        if marker in seen:
            raise ContractError(f"{name} must not contain cyclic values")
        seen.add(marker)
        try:
            return [_normalise_json_value(item, f"{name}[]", seen) for item in value]
        finally:
            seen.remove(marker)

    raise ContractError(f"{name} must contain JSON values")


def _json_object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError(f"{name} must be an object")
    try:
        normalised = _normalise_json_value(value, name)
    except ContractError:
        raise
    except (RecursionError, TypeError, ValueError, UnicodeError) as exc:
        raise ContractError(f"{name} must contain JSON values") from exc
    if not isinstance(normalised, dict):
        raise ContractError(f"{name} must be an object")
    return normalised


def _mapping_copy(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError(f"{name} must be an object")
    try:
        items = list(value.items())
    except Exception as exc:
        raise ContractError(f"{name} must be an object") from exc
    result: dict[str, Any] = {}
    try:
        for key, item in items:
            if not isinstance(key, str):
                raise ContractError(f"{name} keys must be strings")
            if key in result:
                raise ContractError(f"{name} contains duplicate keys")
            result[key] = item
    except ContractError:
        raise
    except Exception as exc:
        raise ContractError(f"{name} must be an object") from exc
    return result


def _reject_unknown(value: Mapping[str, Any], allowed: frozenset[str], name: str) -> dict[str, Any]:
    data = _mapping_copy(value, name)
    unknown = set(data) - allowed
    if unknown:
        raise ContractError(f"unknown {name} fields: {', '.join(sorted(unknown))}")
    return data


def _required(data: Mapping[str, Any], key: str, name: str) -> Any:
    if key not in data:
        raise ContractError(f"{name} field is required: {key}")
    return data[key]


def _artifact_tuple(value: Any, name: str) -> tuple["ArtifactRef", ...]:
    if not isinstance(value, (list, tuple)):
        raise ContractError(f"{name} must be an array of ArtifactRef")
    result: list[ArtifactRef] = []
    try:
        for item in value:
            if not isinstance(item, ArtifactRef):
                raise ContractError(f"{name} must contain ArtifactRef values")
            result.append(item)
    except ContractError:
        raise
    except Exception as exc:
        raise ContractError(f"{name} must be an array of ArtifactRef") from exc
    return tuple(result)


def _artifact_tuple_from_dict(value: Any, name: str) -> tuple["ArtifactRef", ...]:
    if not isinstance(value, (list, tuple)):
        raise ContractError(f"{name} must be an array")
    result: list[ArtifactRef] = []
    try:
        for item in value:
            result.append(ArtifactRef.from_dict(item))
    except ContractError:
        raise
    except Exception as exc:
        raise ContractError(f"{name} must be an array") from exc
    return tuple(result)


def _encode(value: Mapping[str, Any]) -> str:
    try:
        normalised = _normalise_json_value(value, "contract")
        if not isinstance(normalised, dict):
            raise ContractError("contract must be an object")
        encoded = json.dumps(
            normalised,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        encoded_size = len(encoded.encode("utf-8"))
    except ContractError:
        raise
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError) as exc:
        raise ContractError("contract must contain JSON values") from exc
    if encoded_size > MAX_ENVELOPE_BYTES:
        raise ContractError("contract exceeds 64 KiB")
    return encoded


def _reject_json_constant(value: str) -> None:
    raise ContractError(f"invalid JSON number: {value}")


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"duplicate JSON member: {key}")
        result[key] = value
    return result


def _decode(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, str):
        raise ContractError("invalid contract JSON")
    try:
        if len(value.encode("utf-8")) > MAX_ENVELOPE_BYTES:
            raise ContractError("invalid or oversized contract JSON")
    except UnicodeEncodeError as exc:
        raise ContractError("invalid contract JSON") from exc
    try:
        decoded = json.loads(
            value,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_json_constant,
        )
    except ContractError:
        raise
    except (json.JSONDecodeError, TypeError, ValueError, RecursionError) as exc:
        raise ContractError("invalid contract JSON") from exc
    if not isinstance(decoded, Mapping):
        raise ContractError("contract JSON must be an object")
    return decoded


def _check_decoded_size(value: Any) -> None:
    _encode(value.to_dict())


@dataclass(frozen=True)
class ArtifactRef:
    path: str
    kind: str = "file"
    sha256: str | None = None

    _fields: ClassVar[frozenset[str]] = frozenset({"path", "kind", "sha256"})

    def __post_init__(self) -> None:
        if not isinstance(self.path, str) or not self.path:
            raise ContractError("artifact path is required")
        if not isinstance(self.kind, str) or not self.kind:
            raise ContractError("artifact kind is required")
        if self.sha256 is not None and (
            not isinstance(self.sha256, str) or _SHA256_RE.fullmatch(self.sha256) is None
        ):
            raise ContractError("artifact sha256 must be 64 hexadecimal characters")

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "kind": self.kind, "sha256": self.sha256}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ArtifactRef":
        data = _reject_unknown(value, cls._fields, "artifact")
        return cls(path=data.get("path", ""), kind=data.get("kind", "file"), sha256=data.get("sha256"))


@dataclass(frozen=True)
class AnalysisRequest:
    operation: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    input_artifacts: tuple[ArtifactRef, ...] = ()
    request_id: str = field(default_factory=_new_id)
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=_new_timestamp)

    _fields: ClassVar[frozenset[str]] = frozenset(
        {"schema_version", "request_id", "created_at", "operation", "parameters", "input_artifacts"}
    )

    def __post_init__(self) -> None:
        _validate_schema_version(self.schema_version)
        _validate_id(self.request_id, "request_id")
        _validate_timestamp(self.created_at)
        if not isinstance(self.operation, str) or not self.operation:
            raise ContractError("operation is required")
        object.__setattr__(self, "parameters", _json_object(self.parameters, "parameters"))
        object.__setattr__(self, "input_artifacts", _artifact_tuple(self.input_artifacts, "input_artifacts"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "created_at": self.created_at,
            "operation": self.operation,
            "parameters": dict(self.parameters),
            "input_artifacts": [item.to_dict() for item in self.input_artifacts],
        }

    def to_json(self) -> str:
        return _encode(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AnalysisRequest":
        data = _reject_unknown(value, cls._fields, "request")
        try:
            result = cls(
                operation=_required(data, "operation", "request"),
                parameters=data.get("parameters", {}),
                input_artifacts=_artifact_tuple_from_dict(data.get("input_artifacts", ()), "input_artifacts"),
                request_id=_required(data, "request_id", "request"),
                schema_version=_required(data, "schema_version", "request"),
                created_at=_required(data, "created_at", "request"),
            )
            _check_decoded_size(result)
            return result
        except ContractError:
            raise
        except Exception as exc:
            raise ContractError("invalid request contract") from exc

    @classmethod
    def from_json(cls, value: str) -> "AnalysisRequest":
        return cls.from_dict(_decode(value))


@dataclass(frozen=True)
class AnalysisEvent:
    request_id: str
    event_type: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=_new_id)
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=_new_timestamp)

    _fields: ClassVar[frozenset[str]] = frozenset(
        {"schema_version", "event_id", "request_id", "created_at", "event_type", "payload"}
    )

    def __post_init__(self) -> None:
        _validate_schema_version(self.schema_version)
        _validate_id(self.request_id, "request_id")
        _validate_id(self.event_id, "event_id")
        _validate_timestamp(self.created_at)
        if not isinstance(self.event_type, str) or not self.event_type:
            raise ContractError("event_type is required")
        object.__setattr__(self, "payload", _json_object(self.payload, "payload"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "request_id": self.request_id,
            "created_at": self.created_at,
            "event_type": self.event_type,
            "payload": dict(self.payload),
        }

    def to_json(self) -> str:
        return _encode(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AnalysisEvent":
        data = _reject_unknown(value, cls._fields, "event")
        try:
            result = cls(
                request_id=_required(data, "request_id", "event"),
                event_type=_required(data, "event_type", "event"),
                payload=data.get("payload", {}),
                event_id=_required(data, "event_id", "event"),
                schema_version=_required(data, "schema_version", "event"),
                created_at=_required(data, "created_at", "event"),
            )
            _check_decoded_size(result)
            return result
        except ContractError:
            raise
        except Exception as exc:
            raise ContractError("invalid event contract") from exc

    @classmethod
    def from_json(cls, value: str) -> "AnalysisEvent":
        return cls.from_dict(_decode(value))


@dataclass(frozen=True)
class AnalysisResult:
    request_id: str
    status: str
    artifacts: tuple[ArtifactRef, ...] = ()
    metrics: Mapping[str, Any] = field(default_factory=dict)
    result_id: str = field(default_factory=_new_id)
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=_new_timestamp)

    _fields: ClassVar[frozenset[str]] = frozenset(
        {"schema_version", "result_id", "request_id", "created_at", "status", "artifacts", "metrics"}
    )

    def __post_init__(self) -> None:
        _validate_schema_version(self.schema_version)
        _validate_id(self.request_id, "request_id")
        _validate_id(self.result_id, "result_id")
        _validate_timestamp(self.created_at)
        if not isinstance(self.status, str) or self.status not in {"succeeded", "failed", "cancelled"}:
            raise ContractError("status must be succeeded, failed or cancelled")
        object.__setattr__(self, "artifacts", _artifact_tuple(self.artifacts, "artifacts"))
        object.__setattr__(self, "metrics", _json_object(self.metrics, "metrics"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "result_id": self.result_id,
            "request_id": self.request_id,
            "created_at": self.created_at,
            "status": self.status,
            "artifacts": [item.to_dict() for item in self.artifacts],
            "metrics": dict(self.metrics),
        }

    def to_json(self) -> str:
        return _encode(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AnalysisResult":
        data = _reject_unknown(value, cls._fields, "result")
        try:
            result = cls(
                request_id=_required(data, "request_id", "result"),
                status=_required(data, "status", "result"),
                artifacts=_artifact_tuple_from_dict(data.get("artifacts", ()), "artifacts"),
                metrics=data.get("metrics", {}),
                result_id=_required(data, "result_id", "result"),
                schema_version=_required(data, "schema_version", "result"),
                created_at=_required(data, "created_at", "result"),
            )
            _check_decoded_size(result)
            return result
        except ContractError:
            raise
        except Exception as exc:
            raise ContractError("invalid result contract") from exc

    @classmethod
    def from_json(cls, value: str) -> "AnalysisResult":
        return cls.from_dict(_decode(value))


__all__ = [
    "SCHEMA_VERSION",
    "MAX_ENVELOPE_BYTES",
    "ContractError",
    "ArtifactRef",
    "AnalysisRequest",
    "AnalysisEvent",
    "AnalysisResult",
]
