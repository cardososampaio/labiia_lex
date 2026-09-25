"""Validate bundled JRE/Gephi resources before or after packaging."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def validate_resource_manifest(root: str | Path, manifest: str | Path) -> dict[str, Any]:
    """Return deterministic integrity evidence for each required resource."""

    base = Path(root)
    manifest_path = Path(manifest)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = payload.get("resources", []) if isinstance(payload, dict) else []
    missing: list[str] = []
    mismatched: list[dict[str, str]] = []
    checked: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        rel = str(row.get("path", ""))
        path = base / rel
        expected = str(row.get("sha256", "")).lower()
        if not path.is_file():
            missing.append(rel)
            continue
        actual = _digest(path)
        size = path.stat().st_size
        checked.append({"path": rel, "size_bytes": size, "sha256": actual})
        if expected and actual != expected:
            mismatched.append({"path": rel, "expected": expected, "actual": actual})
        if row.get("size_bytes") is not None and int(row["size_bytes"]) != size:
            mismatched.append({"path": rel, "expected_size": str(row["size_bytes"]), "actual_size": str(size)})
    return {"ok": not missing and not mismatched and bool(rows), "manifest": str(manifest_path), "checked": checked, "missing": missing, "mismatched": mismatched}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("manifest")
    args = parser.parse_args()
    result = validate_resource_manifest(args.root, args.manifest)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
