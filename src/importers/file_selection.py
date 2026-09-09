"""Shared, deterministic file discovery and selection helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


SUPPORTED_COLLECTION_EXTENSIONS = frozenset(
    {".txt", ".md", ".json", ".net", ".pdf", ".docx", ".odt"}
)
IGNORED_DIRECTORY_NAMES = frozenset(
    {".git", "__pycache__", ".vscode", "node_modules", "__MACOSX"}
)


@dataclass(frozen=True, slots=True)
class FileSelection:
    """A complete selection with explicit accounting for rejected paths."""

    selected: tuple[Path, ...]
    requested_count: int
    ignored_count: int = 0

    @property
    def selected_count(self) -> int:
        return len(self.selected)

    @property
    def complete(self) -> bool:
        return self.ignored_count == 0 and self.selected_count == self.requested_count

    def to_metadata(self) -> dict[str, int | bool]:
        """Return stable counters suitable for an import manifest."""
        return {
            "requested_file_count": int(self.requested_count),
            "selected_file_count": int(self.selected_count),
            "ignored_file_count": int(self.ignored_count),
            "selection_complete": bool(self.complete),
            "truncated_file_count": 0,
        }


def discover_folder_files(folder: Path) -> FileSelection:
    """Discover every supported collection file below ``folder``.

    The walk is deterministic and has no arbitrary maximum.  Callers decide
    whether an individual extraction failure is fatal, but discovery itself
    never drops a supported file silently.
    """
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"pasta inválida: {root}")
    selected: list[Path] = []
    ignored = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative_parts = path.relative_to(root).parts
        if any(
            part in IGNORED_DIRECTORY_NAMES
            or part.startswith(".")
            or part.startswith("._")
            for part in relative_parts[:-1]
        ):
            ignored += 1
            continue
        if path.name.startswith((".", "._")):
            ignored += 1
            continue
        if path.suffix.lower() in SUPPORTED_COLLECTION_EXTENSIONS:
            selected.append(path)
        else:
            ignored += 1
    return FileSelection(
        selected=tuple(selected),
        requested_count=len(selected),
        ignored_count=ignored,
    )


def normalize_selected_files(
    paths: Sequence[Path | str],
    *,
    supported_extensions: Iterable[str] = SUPPORTED_COLLECTION_EXTENSIONS,
) -> FileSelection:
    """Normalize a user file selection without changing its order.

    Duplicate paths and missing/unsupported paths are accounted for in
    ``ignored_count`` instead of being silently removed from the request.
    """
    selected: list[Path] = []
    allowed_extensions = frozenset(
        str(extension).lower() for extension in supported_extensions
    )
    seen: set[Path] = set()
    requested_count = 0
    ignored = 0
    for raw_path in paths:
        requested_count += 1
        path = Path(raw_path)
        try:
            resolved = path.resolve()
        except OSError:
            ignored += 1
            continue
        if (
            not resolved.is_file()
            or resolved.suffix.lower() not in allowed_extensions
            or resolved in seen
        ):
            ignored += 1
            continue
        seen.add(resolved)
        selected.append(resolved)
    return FileSelection(
        selected=tuple(selected),
        requested_count=requested_count,
        ignored_count=ignored,
    )


def is_supported_collection_name(name: str | Path) -> bool:
    """Return whether a file name is supported inside a collection."""
    return Path(name).suffix.lower() in SUPPORTED_COLLECTION_EXTENSIONS


__all__ = [
    "FileSelection",
    "IGNORED_DIRECTORY_NAMES",
    "SUPPORTED_COLLECTION_EXTENSIONS",
    "discover_folder_files",
    "is_supported_collection_name",
    "normalize_selected_files",
]
