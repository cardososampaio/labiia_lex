"""Stable revision fingerprints and selective invalidation for corpus stages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, FrozenSet, Mapping


REVISION_SCHEMA = 1
DERIVED_STAGES = frozenset({"extraction", "preparation", "analysis", "presentation"})


@dataclass(frozen=True)
class PreparationRevision:
    """Immutable fingerprints for the source and processing stages.

    A revision is deliberately independent of a UI object or a cache file.
    Callers provide JSON-like source signatures and option payloads; the
    resulting digests can therefore be persisted in project metadata and used
    by workers in a later process.  ``invalidated_derivatives`` is called on a
    previously accepted revision with the newer revision.
    """

    source_digest: str
    extraction_digest: str
    preparation_digest: str
    analysis_digest: str = ""
    revision_schema: int = REVISION_SCHEMA

    @classmethod
    def from_inputs(
        cls,
        *,
        source: Any,
        extraction: Any,
        preparation: Any,
        analysis: Any = None,
    ) -> "PreparationRevision":
        """Create a revision from stable, JSON-like stage inputs."""
        return cls(
            source_digest=fingerprint(source),
            extraction_digest=fingerprint(extraction),
            preparation_digest=fingerprint(preparation),
            analysis_digest=fingerprint(analysis),
        )

    @property
    def revision_id(self) -> str:
        """Return one stable identifier for the complete revision."""
        return fingerprint(
            {
                "revision_schema": self.revision_schema,
                "source": self.source_digest,
                "extraction": self.extraction_digest,
                "preparation": self.preparation_digest,
                "analysis": self.analysis_digest,
            }
        )

    def changed_scopes(self, newer: "PreparationRevision") -> FrozenSet[str]:
        """Return the stage fingerprints that differ in ``newer``."""
        if not isinstance(newer, PreparationRevision):
            raise TypeError("newer deve ser uma PreparationRevision")
        changed = set()
        if self.revision_schema != newer.revision_schema:
            changed.add("schema")
        if self.source_digest != newer.source_digest:
            changed.add("source")
        if self.extraction_digest != newer.extraction_digest:
            changed.add("extraction")
        if self.preparation_digest != newer.preparation_digest:
            changed.add("preparation")
        if self.analysis_digest != newer.analysis_digest:
            changed.add("analysis")
        return frozenset(changed)

    def invalidated_derivatives(self, newer: "PreparationRevision") -> FrozenSet[str]:
        """Return only derived stages that cannot be reused by ``newer``.

        Source or extraction changes invalidate every downstream stage.
        Preparation changes retain extraction, while analysis changes retain
        both extraction and preparation.  Presentation is downstream of every
        scientific result and is always invalidated when a result changes.
        """
        changed = self.changed_scopes(newer)
        if not changed:
            return frozenset()
        if {"schema", "source", "extraction"}.intersection(changed):
            return DERIVED_STAGES
        if "preparation" in changed:
            return frozenset({"preparation", "analysis", "presentation"})
        if "analysis" in changed:
            return frozenset({"analysis", "presentation"})
        return frozenset({"presentation"})

    def to_dict(self) -> dict[str, Any]:
        """Serialize the revision and its self-checking identifier."""
        return {
            "revision_schema": self.revision_schema,
            "source_digest": self.source_digest,
            "extraction_digest": self.extraction_digest,
            "preparation_digest": self.preparation_digest,
            "analysis_digest": self.analysis_digest,
            "revision_id": self.revision_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PreparationRevision":
        """Load a revision and reject malformed or tampered metadata."""
        if not isinstance(payload, Mapping):
            raise ValueError("revisao deve ser um objeto")
        try:
            revision = cls(
                source_digest=_require_digest(payload, "source_digest"),
                extraction_digest=_require_digest(payload, "extraction_digest"),
                preparation_digest=_require_digest(payload, "preparation_digest"),
                analysis_digest=_require_digest(payload, "analysis_digest", allow_empty=True),
                revision_schema=int(payload.get("revision_schema", 0)),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("revisao invalida") from exc
        if revision.revision_schema != REVISION_SCHEMA:
            raise ValueError("schema de revisao incompatível")
        stored_id = payload.get("revision_id")
        if stored_id is not None and str(stored_id) != revision.revision_id:
            raise ValueError("revision_id não corresponde aos fingerprints")
        return revision


def fingerprint(value: Any) -> str:
    """Hash a JSON-like value using deterministic UTF-8 serialization."""
    canonical = _canonical(value)
    raw = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _canonical(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value):
        return _canonical(asdict(value))
    if isinstance(value, Mapping):
        return {
            str(key): _canonical(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, (set, frozenset)):
        items = [_canonical(item) for item in value]
        return sorted(items, key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True))
    raise TypeError(f"valor não serializável para revisão: {type(value).__name__}")


def _require_digest(payload: Mapping[str, Any], key: str, *, allow_empty: bool = False) -> str:
    value = payload.get(key)
    if allow_empty and value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{key} inválido")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{key} inválido") from exc
    return value


__all__ = ["DERIVED_STAGES", "PreparationRevision", "REVISION_SCHEMA", "fingerprint"]
