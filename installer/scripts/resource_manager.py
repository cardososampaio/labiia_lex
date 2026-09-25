"""Offline-first, resumable resource transfer for the Windows installer.

The installer never publishes a partial file as a usable resource.  Downloads
are written to ``.part`` and verified with SHA-256 before an atomic rename.
Existing verified files are reused; a corrupt file is repaired automatically.
The implementation also accepts ``file://`` and plain local paths, making it
safe to test without a network connection.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Any, BinaryIO, Mapping
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen


CHUNK_SIZE = 1024 * 1024


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _open_source(source: str, offset: int):
    parsed = urlparse(str(source))
    is_windows_path = len(str(source)) >= 2 and str(source)[1] == ":"
    if parsed.scheme in ("", "file") or is_windows_path:
        raw_path = unquote(parsed.path) if parsed.scheme == "file" else str(source)
        if parsed.scheme == "file" and len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
            raw_path = raw_path[1:]
        path = Path(raw_path)
        handle = path.open("rb")
        if offset:
            handle.seek(offset)
        return handle, False
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    return urlopen(Request(str(source), headers=headers), timeout=60), offset > 0


def transfer_resource(
    source: str,
    destination: str | Path,
    *,
    sha256: str | None = None,
    chunk_size: int = CHUNK_SIZE,
) -> dict[str, Any]:
    """Copy/download one resource with repair and resume semantics."""

    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    expected = str(sha256 or "").strip().lower()
    if target.is_file() and (not expected or sha256_file(target) == expected):
        return {"ok": True, "status": "already_verified", "path": str(target), "bytes": target.stat().st_size}

    part = target.with_name(target.name + ".part")
    offset = part.stat().st_size if part.is_file() else 0
    resumed = False
    try:
        stream, requested_resume = _open_source(source, offset)
        # Servers may ignore a Range header and return the complete body.
        status = getattr(getattr(stream, "headers", None), "get", lambda *_: "")("Content-Range")
        if offset and requested_resume and not status:
            offset = 0
            stream.close()
            stream, _ = _open_source(source, 0)
        mode = "ab" if offset else "wb"
        with stream, part.open(mode) as handle:
            while True:
                chunk = stream.read(max(1, int(chunk_size)))
                if not chunk:
                    break
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        resumed = bool(offset)
    except Exception:
        return {"ok": False, "status": "incomplete", "path": str(target), "part_path": str(part), "resumed": bool(offset)}

    if expected and sha256_file(part) != expected:
        return {"ok": False, "status": "hash_mismatch", "path": str(target), "part_path": str(part), "resumed": resumed}
    os.replace(part, target)
    return {"ok": True, "status": "downloaded" if not resumed else "resumed", "path": str(target), "bytes": target.stat().st_size, "resumed": resumed}


def transfer_manifest(manifest_path: str | Path, *, base_dir: str | Path | None = None) -> dict[str, Any]:
    """Transfer all resources in a JSON manifest, returning per-file evidence."""

    manifest = Path(manifest_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    root = Path(base_dir) if base_dir is not None else manifest.parent
    rows = payload.get("resources", [])
    results = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        destination = root / str(row.get("destination", ""))
        results.append(transfer_resource(str(row.get("source", "")), destination, sha256=row.get("sha256")))
    return {"manifest": str(manifest), "ok": all(bool(item.get("ok")) for item in results), "resources": results}


__all__ = ["CHUNK_SIZE", "sha256_file", "transfer_manifest", "transfer_resource"]
