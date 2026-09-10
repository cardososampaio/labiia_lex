"""Durable stage journal for the Reinert/CHD pipeline."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Iterator


CHD_STAGE_NAMES = ("classification", "profiles", "afc", "presentation")
_ALLOWED = {"pending", "running", "completed", "failed"}


class CHDStageStore:
    """Persist one small status record per scientific CHD stage."""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path, *, stage_names: tuple[str, ...] = CHD_STAGE_NAMES) -> None:
        self.path = Path(path)
        self.stage_names = tuple(str(name) for name in stage_names)
        if not self.stage_names or len(set(self.stage_names)) != len(self.stage_names):
            raise ValueError("stage_names must be non-empty and unique")
        self._stages: dict[str, dict[str, Any]] = {
            name: {"name": name, "status": "pending", "artifacts": {}}
            for name in self.stage_names
        }

    def reset(self) -> None:
        self._stages = {
            name: {"name": name, "status": "pending", "artifacts": {}}
            for name in self.stage_names
        }
        self._write()

    def start(self, name: str) -> None:
        stage = self._stage(name)
        if stage["status"] == "running":
            raise RuntimeError(f"stage already running: {name}")
        if stage["status"] == "completed":
            raise RuntimeError(f"stage already completed: {name}")
        stage.update({"status": "running", "started_at": _now(), "error": None})
        self._write()

    def complete(self, name: str, *, artifacts: dict[str, Any] | None = None) -> None:
        stage = self._stage(name)
        if stage["status"] != "running":
            raise RuntimeError(f"stage is not running: {name}")
        stage.update({"status": "completed", "ended_at": _now(), "error": None})
        if artifacts:
            stage["artifacts"] = _json_safe(artifacts)
        self._write()

    def fail(self, name: str, error: str) -> None:
        stage = self._stage(name)
        stage.update({"status": "failed", "ended_at": _now(), "error": str(error)})
        self._write()

    @contextmanager
    def running(self, name: str) -> Iterator["CHDStageStore"]:
        self.start(name)
        try:
            yield self
        except Exception as exc:
            self.fail(name, str(exc))
            raise
        else:
            self.complete(name)

    def snapshot(self) -> dict[str, Any]:
        return {
            "schema_version": self.SCHEMA_VERSION,
            "stages": [dict(self._stages[name]) for name in self.stage_names],
        }

    def status(self, name: str) -> str:
        return str(self._stage(name)["status"])

    def _stage(self, name: str) -> dict[str, Any]:
        key = str(name)
        if key not in self._stages:
            raise KeyError(f"unknown CHD stage: {key}")
        return self._stages[key]

    def _write(self) -> None:
        payload = json.dumps(self.snapshot(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=str(self.path.parent))
        temporary = Path(temp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


__all__ = ["CHD_STAGE_NAMES", "CHDStageStore"]
