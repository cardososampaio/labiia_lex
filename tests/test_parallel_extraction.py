"""E035 tests for bounded and deterministic collection extraction."""

from __future__ import annotations

import threading
import time

import pytest

from src.importers.folder_importer import FolderImporter
from src.importers.parallel_extraction import (
    MAX_EXTRACTORS,
    run_bounded,
    validate_max_workers,
)
from src.importers.zip_importer import ZipImporter


def test_run_bounded_limits_active_workers_and_restores_input_order() -> None:
    active = 0
    maximum = 0
    lock = threading.Lock()

    def extract(index: int) -> int:
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
        time.sleep(0.01)
        with lock:
            active -= 1
        return index

    completed: list[int] = []
    result = run_bounded(
        [lambda index=index: extract(index) for index in range(8)],
        on_complete=completed.append,
    )

    assert result == list(range(8))
    assert maximum <= MAX_EXTRACTORS
    assert sorted(completed) == list(range(8))


@pytest.mark.parametrize("value", [0, 3, 1.5, True, "2"])
def test_validate_max_workers_rejects_values_outside_integer_budget(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        validate_max_workers(value)  # type: ignore[arg-type]


def test_collection_importers_publish_parallel_budget(tmp_path) -> None:
    (tmp_path / "b.txt").write_text("B", encoding="utf-8")
    (tmp_path / "a.txt").write_text("A", encoding="utf-8")

    folder_result = FolderImporter().extract(tmp_path)

    assert folder_result.metadata["max_parallel_extractors"] == MAX_EXTRACTORS
    assert [item["filename"] for item in folder_result.metadata["documents"]] == [
        "a.txt",
        "b.txt",
    ]


def test_collection_importers_allow_a_single_worker(tmp_path) -> None:
    (tmp_path / "one.txt").write_text("um", encoding="utf-8")

    result = FolderImporter(max_workers=1).extract(tmp_path)

    assert result.metadata["max_parallel_extractors"] == 1
    assert ZipImporter(max_workers=1).max_workers == 1
