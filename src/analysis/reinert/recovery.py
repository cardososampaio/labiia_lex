"""Recovery and validation of persisted CHD presentation artifacts.

Recovery intentionally starts *after* classification.  It reads the existing
manifest and invokes an injected presentation writer only for missing outputs;
it never calls the classifier or rebuilds profiles implicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Callable, Iterable


PRESENTATION_KEYS = (
    "dendrogram",
    "profile_afc",
    "afc_graph",
    "colored_corpus",
)


@dataclass(slots=True)
class PresentationRecovery:
    output_dir: Path
    manifest_path: Path | None
    checked: list[Path] = field(default_factory=list)
    missing: list[Path] = field(default_factory=list)
    recovered: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing

    def to_dict(self) -> dict[str, object]:
        return {
            "output_dir": str(self.output_dir),
            "manifest_path": str(self.manifest_path) if self.manifest_path else None,
            "checked": [str(p) for p in self.checked],
            "missing": [str(p) for p in self.missing],
            "recovered": [str(p) for p in self.recovered],
            "warnings": list(self.warnings),
            "ok": self.ok,
        }


def validate_presentation_artifacts(
    output_dir: str | Path,
    *,
    required_keys: Iterable[str] = PRESENTATION_KEYS,
) -> PresentationRecovery:
    """Inspect a CHD manifest and report missing presentation files."""
    root = Path(output_dir)
    manifest_path = root / "manifest.json"
    result = PresentationRecovery(root, manifest_path if manifest_path.is_file() else None)
    if not manifest_path.is_file():
        result.warnings.append("manifest.json não encontrado")
        return result
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        result.warnings.append(f"manifest.json inválido: {exc}")
        return result
    files = payload.get("files", {}) if isinstance(payload, dict) else {}
    # Native CHD 1.10 manifests call this section ``artifacts`` and keep the
    # primary AFC paths at the top level.  Accept both schemas so recovery can
    # be used across the upgrade boundary.
    if not isinstance(files, dict) or not files:
        files = payload.get("artifacts", {}) if isinstance(payload, dict) else {}
    if not isinstance(files, dict):
        result.warnings.append("manifest sem seção files")
        return result
    for key in required_keys:
        raw = files.get(str(key))
        if not raw and isinstance(payload, dict):
            raw = payload.get(f"{key}_path")
        if not raw and str(key) == "profile_afc" and isinstance(payload, dict):
            raw = payload.get("profile_afc_primary") or files.get("afc2dl") or files.get("afc2dcl")
        if not raw and str(key) == "afc_graph" and isinstance(payload, dict):
            raw = files.get("afc2dcl") or files.get("afc2dl") or files.get("afc2dsl")
        if not raw:
            continue
        candidate = Path(str(raw))
        if not candidate.is_absolute():
            candidate = root / candidate
        candidate = candidate.resolve()
        result.checked.append(candidate)
        if not candidate.is_file() or candidate.stat().st_size <= 0:
            result.missing.append(candidate)
    return result


def recover_presentation_artifacts(
    output_dir: str | Path,
    *,
    writer: Callable[[Path, list[Path]], Iterable[str | Path] | None] | None = None,
    required_keys: Iterable[str] = PRESENTATION_KEYS,
) -> PresentationRecovery:
    """Validate and optionally regenerate only missing presentation files.

    ``writer`` receives the output directory and missing paths.  It may return
    paths it created; returning ``None`` makes the function re-scan the files.
    """
    result = validate_presentation_artifacts(output_dir, required_keys=required_keys)
    if result.missing and writer is not None:
        try:
            created = writer(result.output_dir, list(result.missing))
            if created is not None:
                result.recovered.extend(Path(path) for path in created)
        except Exception as exc:  # recovery must report, not hide, failures
            result.warnings.append(f"falha na recuperação da apresentação: {exc}")
    after = validate_presentation_artifacts(output_dir, required_keys=required_keys)
    result.checked = after.checked
    result.missing = after.missing
    result.warnings.extend(after.warnings)
    result.recovered = [path for path in result.recovered if path.is_file()]
    return result


__all__ = [
    "PRESENTATION_KEYS",
    "PresentationRecovery",
    "recover_presentation_artifacts",
    "validate_presentation_artifacts",
]
