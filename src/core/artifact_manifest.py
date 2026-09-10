"""Portable manifests and recovery helpers for analysis artifacts.

The UI and each analysis may produce a different set of CSV, JSON and image
files.  This module gives all of them one small, dependency-free contract:
paths are relative to the manifest, publication is atomic, and a consumer can
inspect or repair presentation files without rerunning the scientific step.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..analysis.large_corpus import atomic_write_json


SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class ArtifactSpec:
    """One named file in an analysis result."""

    name: str
    path: Path
    role: str = "artifact"
    required: bool = True
    sha256: str = ""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_manifest(
    manifest_path: str | Path,
    *,
    analysis_type: str,
    artifacts: Mapping[str, str | Path | ArtifactSpec],
    metadata: Mapping[str, Any] | None = None,
    hash_files: bool = False,
) -> Path:
    """Publish an artifact manifest with paths portable within its directory.

    Existing files are described at publication time.  Missing optional files
    are allowed so a later presentation step can fill them in.
    """

    target = Path(manifest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows: dict[str, dict[str, Any]] = {}
    for raw_name, raw_spec in artifacts.items():
        name = str(raw_name).strip()
        if not name:
            raise ValueError("artifact name must not be empty")
        if isinstance(raw_spec, ArtifactSpec):
            spec = raw_spec
            path = Path(spec.path)
            role = spec.role
            required = bool(spec.required)
            expected_hash = spec.sha256
        else:
            path = Path(raw_spec)
            role = "artifact"
            required = True
            expected_hash = ""
        try:
            relative = path.resolve().relative_to(target.parent.resolve())
            stored = relative.as_posix()
        except (OSError, ValueError):
            stored = str(path)
        exists = path.is_file()
        rows[name] = {
            "path": stored,
            "role": str(role),
            "required": required,
            "size_bytes": int(path.stat().st_size) if exists else 0,
            "sha256": (_sha256(path) if exists and hash_files else expected_hash),
        }
    payload = {
        "schema_version": SCHEMA_VERSION,
        "analysis_type": str(analysis_type).strip().lower(),
        "metadata": dict(metadata or {}),
        "artifacts": rows,
    }
    return atomic_write_json(target, payload)


def _resolve_path(manifest_path: Path, value: Any) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value)
    return path if path.is_absolute() else manifest_path.parent / path


def validate_manifest(
    manifest_path: str | Path,
    *,
    verify_hash: bool = False,
    require_nonempty: bool = True,
) -> dict[str, Any]:
    """Validate one manifest without importing an analysis or the UI."""

    manifest = Path(manifest_path)
    result: dict[str, Any] = {
        "ok": False,
        "manifest": str(manifest),
        "checked": [],
        "missing": [],
        "empty": [],
        "hash_mismatch": [],
        "errors": [],
    }
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or int(payload.get("schema_version", 0)) != SCHEMA_VERSION:
            raise ValueError("unsupported artifact manifest schema")
        artifacts = payload.get("artifacts")
        if not isinstance(artifacts, dict):
            raise ValueError("manifest artifacts must be an object")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        result["errors"].append(str(exc))
        return result

    for name, raw in artifacts.items():
        if not isinstance(raw, dict):
            result["errors"].append(f"invalid artifact entry: {name}")
            continue
        path = _resolve_path(manifest, raw.get("path"))
        result["checked"].append(str(path) if path else str(name))
        required = bool(raw.get("required", True))
        if path is None or not path.is_file():
            if required:
                result["missing"].append(str(path or name))
            continue
        size = int(path.stat().st_size)
        if require_nonempty and required and size == 0:
            result["empty"].append(str(path))
        expected = str(raw.get("sha256", "") or "").strip().lower()
        if verify_hash and expected:
            actual = _sha256(path)
            if actual != expected:
                result["hash_mismatch"].append({"path": str(path), "expected": expected, "actual": actual})
    result["ok"] = not any(result[key] for key in ("missing", "empty", "hash_mismatch", "errors"))
    return result


def recover_missing_artifacts(
    manifest_path: str | Path,
    writer: Callable[[Path, Mapping[str, Any]], Any],
) -> dict[str, Any]:
    """Call ``writer`` only for missing/empty required artifacts.

    The callback receives the resolved target and its manifest metadata.  A
    caller can regenerate images or exports while leaving cached analysis
    artifacts untouched.
    """

    manifest = Path(manifest_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    artifacts = payload.get("artifacts", {})
    if not isinstance(artifacts, dict):
        raise ValueError("manifest artifacts must be an object")
    repaired: list[str] = []
    skipped: list[str] = []
    for name, raw in artifacts.items():
        if not isinstance(raw, dict):
            continue
        path = _resolve_path(manifest, raw.get("path"))
        if path is None:
            skipped.append(str(name))
            continue
        if path.is_file() and path.stat().st_size > 0:
            skipped.append(str(name))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        writer(path, raw)
        if not path.is_file() or path.stat().st_size == 0:
            raise IOError(f"artifact writer did not publish a non-empty file: {path}")
        repaired.append(str(name))
    return {"manifest": str(manifest), "repaired": repaired, "skipped": skipped, "validation": validate_manifest(manifest)}


__all__ = ["ArtifactSpec", "SCHEMA_VERSION", "create_manifest", "recover_missing_artifacts", "validate_manifest"]
