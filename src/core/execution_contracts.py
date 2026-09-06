"""Small, UI-independent envelopes used to exchange analysis work.

The envelopes deliberately carry references to files instead of corpus text or
large matrices.  They are strict and deterministic so a future worker can
reject an incompatible message before doing scientific work.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from typing import Any, ClassVar, Mapping
from uuid import uuid4

SCHEMA_VERSION = 1
MAX_ENVELOPE_BYTES = 64 * 1024


class ContractError(ValueError):
    """Invalid or incompatible execution contract."""


def _id(value: str | None) -> str:
    result = value or uuid4().hex
    if not result or len(result) > 128 or any(ch.isspace() for ch in result):
        raise ContractError("id must be a short non-whitespace string")
    return result


def _timestamp(value: str | None) -> str:
    if value is not None:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ContractError("created_at must be ISO-8601") from exc
        return value
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_object(value: Mapping[str, Any], name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError(f"{name} must be an object")
    result = dict(value)
    try:
        json.dumps(result, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ContractError(f"{name} must contain JSON values") from exc
    return result


@dataclass(frozen=True)
class ArtifactRef:
    path: str
    kind: str = "file"
    sha256: str | None = None

    _fields: ClassVar[frozenset[str]] = frozenset({"path", "kind", "sha256"})

    def __post_init__(self) -> None:
        if not self.path or not isinstance(self.path, str):
            raise ContractError("artifact path is required")
        if not self.kind or not isinstance(self.kind, str):
            raise ContractError("artifact kind is required")

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "kind": self.kind, "sha256": self.sha256}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ArtifactRef":
        _reject_unknown(value, cls._fields, "artifact")
        return cls(path=value.get("path", ""), kind=value.get("kind", "file"), sha256=value.get("sha256"))


@dataclass(frozen=True)
class AnalysisRequest:
    operation: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    input_artifacts: tuple[ArtifactRef, ...] = ()
    request_id: str = field(default_factory=lambda: _id(None))
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=lambda: _timestamp(None))

    _fields: ClassVar[frozenset[str]] = frozenset({"schema_version", "request_id", "created_at", "operation", "parameters", "input_artifacts"})

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"unsupported schema_version: {self.schema_version}")
        _id(self.request_id)
        if not self.operation or not isinstance(self.operation, str):
            raise ContractError("operation is required")
        _json_object(self.parameters, "parameters")
        object.__setattr__(self, "input_artifacts", tuple(self.input_artifacts))

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "request_id": self.request_id, "created_at": self.created_at, "operation": self.operation, "parameters": dict(self.parameters), "input_artifacts": [item.to_dict() for item in self.input_artifacts]}

    def to_json(self) -> str:
        return _encode(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AnalysisRequest":
        _reject_unknown(value, cls._fields, "request")
        return cls(operation=value.get("operation", ""), parameters=value.get("parameters", {}), input_artifacts=tuple(ArtifactRef.from_dict(item) for item in value.get("input_artifacts", [])), request_id=value.get("request_id", ""), schema_version=value.get("schema_version", 0), created_at=value.get("created_at", ""))

    @classmethod
    def from_json(cls, value: str) -> "AnalysisRequest":
        return cls.from_dict(_decode(value))


@dataclass(frozen=True)
class AnalysisEvent:
    request_id: str
    event_type: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: _id(None))
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=lambda: _timestamp(None))

    _fields: ClassVar[frozenset[str]] = frozenset({"schema_version", "event_id", "request_id", "created_at", "event_type", "payload"})

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"unsupported schema_version: {self.schema_version}")
        _id(self.request_id); _id(self.event_id)
        if not self.event_type or not isinstance(self.event_type, str):
            raise ContractError("event_type is required")
        _json_object(self.payload, "payload")

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "event_id": self.event_id, "request_id": self.request_id, "created_at": self.created_at, "event_type": self.event_type, "payload": dict(self.payload)}

    def to_json(self) -> str:
        return _encode(self.to_dict())


@dataclass(frozen=True)
class AnalysisResult:
    request_id: str
    status: str
    artifacts: tuple[ArtifactRef, ...] = ()
    metrics: Mapping[str, Any] = field(default_factory=dict)
    result_id: str = field(default_factory=lambda: _id(None))
    schema_version: int = SCHEMA_VERSION
    created_at: str = field(default_factory=lambda: _timestamp(None))

    _fields: ClassVar[frozenset[str]] = frozenset({"schema_version", "result_id", "request_id", "created_at", "status", "artifacts", "metrics"})

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"unsupported schema_version: {self.schema_version}")
        _id(self.request_id); _id(self.result_id)
        if self.status not in {"succeeded", "failed", "cancelled"}:
            raise ContractError("status must be succeeded, failed or cancelled")
        _json_object(self.metrics, "metrics")
        object.__setattr__(self, "artifacts", tuple(self.artifacts))

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "result_id": self.result_id, "request_id": self.request_id, "created_at": self.created_at, "status": self.status, "artifacts": [item.to_dict() for item in self.artifacts], "metrics": dict(self.metrics)}

    def to_json(self) -> str:
        return _encode(self.to_dict())


def _reject_unknown(value: Mapping[str, Any], allowed: frozenset[str], name: str) -> None:
    if not isinstance(value, Mapping):
        raise ContractError(f"{name} must be an object")
    unknown = set(value) - allowed
    if unknown:
        raise ContractError(f"unknown {name} fields: {', '.join(sorted(unknown))}")


def _encode(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_ENVELOPE_BYTES:
        raise ContractError("contract exceeds 64 KiB")
    return encoded


def _decode(value: str) -> Mapping[str, Any]:
    if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_ENVELOPE_BYTES:
        raise ContractError("invalid or oversized contract JSON")
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ContractError("invalid contract JSON") from exc
    if not isinstance(decoded, Mapping):
        raise ContractError("contract JSON must be an object")
    return decoded


__all__ = ["SCHEMA_VERSION", "MAX_ENVELOPE_BYTES", "ContractError", "ArtifactRef", "AnalysisRequest", "AnalysisEvent", "AnalysisResult"]
