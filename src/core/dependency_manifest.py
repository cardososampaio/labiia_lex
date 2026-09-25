"""Deterministic dependency inventory used by development and installers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import re
from typing import Any, Iterable, Mapping


_NAME_RE = re.compile(r"^([A-Za-z0-9_.-]+)")


def package_name(spec: str) -> str:
    match = _NAME_RE.match(str(spec).strip())
    return match.group(1).lower().replace("_", "-") if match else str(spec).strip().lower()


def read_package_specs(path: str | Path) -> list[str]:
    target = Path(path)
    if not target.is_file():
        return []
    if target.suffix.lower() == ".json":
        payload = json.loads(target.read_text(encoding="utf-8"))
        return [str(value) for value in payload.get("packages", [])] if isinstance(payload, dict) else []
    return [line.strip() for line in target.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]


def build_dependency_snapshot(project_root: str | Path) -> dict[str, Any]:
    """Collect requirements and installer manifests without resolving packages."""

    root = Path(project_root)
    files = [
        root / "requirements.txt",
        root / "installer" / "manifests" / "python_packages_core.json",
        root / "installer" / "manifests" / "python_packages_optional.json",
        root / "installer" / "manifests" / "r_packages_core.json",
        root / "installer" / "manifests" / "r_packages_optional.json",
        root / "installer" / "manifests" / "r_environment_lock.json",
    ]
    entries: dict[str, list[str]] = {}
    file_hashes: dict[str, str] = {}
    for path in files:
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        entries[relative] = read_package_specs(path)
        file_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    python_specs = sorted({spec for key, specs in entries.items() if key.endswith(".txt") or "python_packages" in key for spec in specs})
    r_specs = sorted({spec for key, specs in entries.items() if "r_packages" in key or "r_environment_lock" in key for spec in specs})
    return {
        "schema_version": 1,
        "python": platform.python_version(),
        "python_specs": python_specs,
        "python_packages": sorted({package_name(spec) for spec in python_specs}),
        "r_packages": r_specs,
        "source_files": file_hashes,
        "files": entries,
    }


def compare_dependency_snapshots(reference: Mapping[str, Any], candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Report package drift without deciding whether an upgrade is safe."""

    ref = set(str(v) for v in reference.get("python_packages", []) or [])
    got = set(str(v) for v in candidate.get("python_packages", []) or [])
    return {
        "missing_python_packages": sorted(ref - got),
        "additional_python_packages": sorted(got - ref),
        "python_changed": str(reference.get("python", "")) != str(candidate.get("python", "")),
        "source_files_changed": reference.get("source_files", {}) != candidate.get("source_files", {}),
    }


__all__ = ["build_dependency_snapshot", "compare_dependency_snapshots", "package_name", "read_package_specs"]
