"""CLI used by release preparation to record dependency source hashes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.core.dependency_manifest import build_dependency_snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a deterministic LabiiaLex dependency snapshot")
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    payload = build_dependency_snapshot(Path(args.project_root).resolve())
    target = Path(args.output).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(target), "python_packages": len(payload["python_packages"]), "r_packages": len(payload["r_packages"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
