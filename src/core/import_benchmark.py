"""Reproducible, UI-independent import and scalability measurements."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any, Callable, Iterable, Sequence

from .performance_meter import MeterLimits, PerformanceMeter


@dataclass(frozen=True)
class ImportBenchmarkResult:
    """Counts and resource measurements for one import run."""

    source_paths: tuple[str, ...]
    requested_count: int
    imported_count: int
    failed_count: int
    document_count: int
    character_count: int
    word_count: int
    wall_seconds: float
    rss_bytes: int | None
    rss_peak_bytes: int | None
    status: str
    errors: tuple[str, ...] = field(default_factory=tuple)
    performance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_count": self.character_count,
            "document_count": self.document_count,
            "errors": list(self.errors),
            "failed_count": self.failed_count,
            "imported_count": self.imported_count,
            "performance": self.performance,
            "requested_count": self.requested_count,
            "rss_bytes": self.rss_bytes,
            "rss_peak_bytes": self.rss_peak_bytes,
            "source_paths": list(self.source_paths),
            "status": self.status,
            "wall_seconds": self.wall_seconds,
            "word_count": self.word_count,
        }


def benchmark_import(
    paths: Sequence[str | Path],
    *,
    limits: MeterLimits | None = None,
    progress_callback: Callable[[float, str], None] | None = None,
) -> ImportBenchmarkResult:
    """Import paths and record counts/resources without constructing the UI.

    Each source is handed to the same public importer resolver used by the
    application.  Failed sources are retained in the report instead of being
    silently dropped, making corpus-scale comparisons auditable.
    """
    source_paths = tuple(str(Path(path).resolve()) for path in paths)
    meter = PerformanceMeter(
        task_id="import-benchmark",
        limits=limits,
    )
    errors: list[str] = []
    imported_count = 0
    document_count = 0
    character_count = 0
    word_count = 0
    meter.start_stage("extraction")
    started = time.perf_counter()
    try:
        from ..importers import get_importer_for_file

        total = max(1, len(source_paths))
        for index, source in enumerate(source_paths, start=1):
            if progress_callback is not None:
                progress_callback((index - 1) / total, f"Importando {Path(source).name} ({index}/{len(source_paths)})")
            try:
                result = get_importer_for_file(source).extract(source)
                imported_count += 1
                metadata = dict(result.metadata or {})
                document_count += int(metadata.get("document_count", 1) or 1)
                text = str(result.text or "")
                character_count += len(text)
                word_count += len(text.split())
            except Exception as exc:  # preserve per-source failure evidence
                errors.append(f"{source}: {exc}")
        status = "completed" if not errors else "completed_with_errors"
    except Exception as exc:
        errors.append(str(exc))
        status = "failed"
    finally:
        meter.end_stage(
            "extraction",
            status="completed" if status != "failed" else "failed",
            error=errors[-1] if status == "failed" and errors else None,
        )

    if progress_callback is not None:
        progress_callback(1.0, "Importação medida.")
    performance = meter.finish(status=status)
    return ImportBenchmarkResult(
        source_paths=source_paths,
        requested_count=len(source_paths),
        imported_count=imported_count,
        failed_count=len(errors),
        document_count=document_count,
        character_count=character_count,
        word_count=word_count,
        wall_seconds=max(0.0, time.perf_counter() - started),
        rss_bytes=performance.get("rss_bytes"),
        rss_peak_bytes=performance.get("rss_peak_bytes"),
        status=status,
        errors=tuple(errors),
        performance=performance,
    )


def compare_import_counts(
    reference: ImportBenchmarkResult,
    candidate: ImportBenchmarkResult,
) -> dict[str, Any]:
    """Compare document and text counts without declaring performance equality."""
    fields = ("requested_count", "imported_count", "failed_count", "document_count", "character_count", "word_count")
    equal = {field: getattr(reference, field) == getattr(candidate, field) for field in fields}
    return {
        "counts_equal": all(equal.values()),
        "fields": equal,
        "reference_wall_seconds": reference.wall_seconds,
        "candidate_wall_seconds": candidate.wall_seconds,
        "reference_rss_peak_bytes": reference.rss_peak_bytes,
        "candidate_rss_peak_bytes": candidate.rss_peak_bytes,
    }

