"""Small, deterministic reference records for CHD regression fixtures."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


VALID_MODES = {"simple", "double", "document"}


@dataclass(frozen=True)
class CHDReference:
    """Public, data-free fingerprint of a CHD/AFC reference run."""

    mode: str
    parameters: dict[str, Any]
    matrix_shape: tuple[int, int]
    class_sizes: dict[int, int]
    assignments_sha256: str
    engine: str = "reinert-python"

    def __post_init__(self) -> None:
        if self.mode not in VALID_MODES:
            raise ValueError(f"Unsupported CHD reference mode: {self.mode}")
        if len(self.matrix_shape) != 2 or any(int(value) < 0 for value in self.matrix_shape):
            raise ValueError("matrix_shape must contain two non-negative values")
        if len(self.assignments_sha256) != 64:
            raise ValueError("assignments_sha256 must be a SHA-256 hex digest")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "mode": self.mode,
            "parameters": _json_safe(self.parameters),
            "matrix_shape": [int(value) for value in self.matrix_shape],
            "class_sizes": {str(key): int(value) for key, value in sorted(self.class_sizes.items())},
            "assignments_sha256": self.assignments_sha256,
            "engine": self.engine,
        }


def reference_from_manifest(
    manifest: str | Path,
    *,
    mode: str,
    parameters: Mapping[str, Any] | None = None,
    engine: str = "reinert-python",
) -> CHDReference:
    """Build a reference fingerprint from a canonical Reinert manifest."""
    if mode not in VALID_MODES:
        raise ValueError(f"Unsupported CHD reference mode: {mode}")
    manifest_path = Path(manifest)
    if manifest_path.is_dir():
        manifest_path = manifest_path / "manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    summary = payload.get("summary", {})
    files = payload.get("files", {})
    assignments_path = Path(str(files.get("class_assignments", "")))
    if not assignments_path.is_absolute():
        assignments_path = manifest_path.parent / assignments_path
    assignments_bytes = assignments_path.read_bytes()
    shape = (int(summary.get("n_uces", 0)), int(summary.get("n_terms", 0)))
    class_sizes = {int(key): int(value) for key, value in dict(summary.get("class_sizes", {})).items()}
    return CHDReference(
        mode=mode,
        parameters=dict(parameters or {}),
        matrix_shape=shape,
        class_sizes=class_sizes,
        assignments_sha256=hashlib.sha256(assignments_bytes).hexdigest(),
        engine=engine,
    )


def _json_safe(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


__all__ = ["CHDReference", "VALID_MODES", "reference_from_manifest"]
