"""Structural validation for the R environment lock used by the installer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Iterable, Mapping


def _version_tuple(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", str(value or ""))
    return tuple(int(number) for number in numbers[:4]) or (0,)


def validate_r_lock(path: str | Path, *, r_version: str | None = None, installed_packages: Iterable[str] | None = None) -> dict:
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
        packages = [str(item).strip() for item in payload.get("packages", [])]
        minimum = str(payload.get("r_version_min", "4.0.0"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"ok": False, "path": str(target), "errors": [str(exc)]}
    errors = []
    if not packages:
        errors.append("empty R package list")
    duplicates = sorted({item for item in packages if packages.count(item) > 1})
    if duplicates:
        errors.append("duplicate R packages: " + ", ".join(duplicates))
    if r_version is not None and _version_tuple(r_version) < _version_tuple(minimum):
        errors.append(f"R {r_version} < required {minimum}")
    missing = []
    if installed_packages is not None:
        installed = {str(item).lower() for item in installed_packages}
        missing = sorted(item for item in packages if item.lower() not in installed)
    return {
        "ok": not errors and not missing,
        "path": str(target),
        "r_version_min": minimum,
        "package_count": len(packages),
        "duplicates": duplicates,
        "missing_packages": missing,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest")
    parser.add_argument("--r-version")
    args = parser.parse_args()
    result = validate_r_lock(args.manifest, r_version=args.r_version)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
