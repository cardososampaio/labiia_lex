"""Run reproducible release benchmarks against a local corpus.

The script deliberately measures import separately from the scientific CHD
pipeline.  It records the exact relative file list and the process metrics
reported by :mod:`src.core.import_benchmark`, without copying or modifying the
corpus.
"""

from __future__ import annotations

import argparse
import gc
import json
import platform
import sys
import time
from collections import Counter
from pathlib import Path

from src.core.import_benchmark import benchmark_import


SUPPORTED_SUFFIXES = frozenset(
    {".txt", ".md", ".doc", ".docx", ".odt", ".rtf", ".pdf", ".xlsx", ".csv"}
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="corpus root to measure")
    parser.add_argument("--output", type=Path, required=True, help="JSON output path")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--max-files", type=int, default=0)
    args = parser.parse_args()

    corpus = args.corpus.resolve()
    if not corpus.is_dir():
        raise SystemExit(f"Corpus inexistente: {corpus}")
    if args.repetitions < 1:
        raise SystemExit("--repetitions deve ser >= 1")

    files = sorted(
        path
        for path in corpus.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    if args.max_files:
        files = files[: args.max_files]
    if not files:
        raise SystemExit("Nenhum arquivo suportado encontrado no corpus")

    started = time.perf_counter()
    runs = []
    for _ in range(args.repetitions):
        gc.collect()
        result = benchmark_import(files)
        run = result.to_dict()
        # Do not persist absolute paths or user supplied filenames in a
        # versioned evidence artifact.  Counts and resource metrics are enough
        # to reproduce the measurement against the same local corpus.
        run.pop("source_paths", None)
        runs.append(run)
    payload = {
        "schema": 1,
        "benchmark": "import_release",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "corpus_root_name": corpus.name,
        "corpus_file_count": len(files),
        "corpus_total_bytes": sum(path.stat().st_size for path in files),
        "corpus_extensions": dict(sorted(Counter(path.suffix.lower() for path in files).items())),
        "corpus_supported_suffixes": sorted(SUPPORTED_SUFFIXES),
        "repetitions": args.repetitions,
        "runs": runs,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "elapsed_wall_seconds": time.perf_counter() - started,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"output": str(args.output.resolve()), "runs": runs}, ensure_ascii=False))
    return 0 if all(run["status"] == "completed" for run in runs) else 2


if __name__ == "__main__":
    raise SystemExit(main())
