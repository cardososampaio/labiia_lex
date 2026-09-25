"""Focused tests for the stdlib-only E007 performance meter."""

from __future__ import annotations

import json
import os
from pathlib import Path
import threading

import pytest

from src.core.performance_meter import (
    MeterLimits,
    PerformanceMeter,
    ProcessInfo,
)


class FakeClock:
    def __init__(self) -> None:
        self.wall = 100.0
        self.cpu = 10.0

    def monotonic(self) -> float:
        return self.wall

    def process_time(self) -> float:
        return self.cpu

    def advance(self, *, wall: float = 0.0, cpu: float = 0.0) -> None:
        self.wall += wall
        self.cpu += cpu


class FakeProcessProvider:
    def __init__(self, processes: list[ProcessInfo]) -> None:
        self.processes = processes

    def list_processes(self) -> list[ProcessInfo]:
        return list(self.processes)


def test_default_provider_reports_current_process() -> None:
    meter = PerformanceMeter(task_id="current-process")

    snapshot = meter.sample()
    report = meter.finish()

    assert snapshot.process_tree.root_pid == os.getpid()
    assert os.getpid() in {item.pid for item in snapshot.process_tree.nodes}
    assert report["root_pid"] == os.getpid()
    assert report["cpu_seconds"] >= 0
    assert report["process_tree"]["root_pid"] == os.getpid()
    if os.name == "nt":
        assert snapshot.rss_bytes is not None and snapshot.rss_bytes > 0
        assert snapshot.process_tree.process_cpu_seconds is not None
        assert snapshot.process_tree.root_identity == "matched"


def test_simulated_descendants_are_tree_owned_and_aggregated() -> None:
    provider = FakeProcessProvider(
        [
            ProcessInfo(200, 1, "worker", rss_bytes=10, cpu_user_seconds=1.0, cpu_system_seconds=0.5),
            ProcessInfo(201, 200, "rscript", rss_bytes=20, cpu_user_seconds=2.0, cpu_system_seconds=0.25),
            ProcessInfo(202, 201, "java", rss_bytes=30, cpu_user_seconds=3.0, cpu_system_seconds=0.75),
            ProcessInfo(203, 999, "unrelated", rss_bytes=100, cpu_user_seconds=99.0, cpu_system_seconds=1.0),
        ]
    )
    meter = PerformanceMeter(
        task_id="tree",
        root_pid=200,
        process_provider=provider,
    )

    snapshot = meter.sample()
    tree = snapshot.process_tree.to_dict()

    assert [item.pid for item in snapshot.process_tree.nodes] == [200, 201, 202]
    assert snapshot.rss_bytes == 60
    assert snapshot.process_cpu_seconds == pytest.approx(7.5)
    assert [child["pid"] for child in tree["tree"]["children"]] == [201]
    assert tree["tree"]["children"][0]["children"][0]["pid"] == 202


def test_reused_pid_is_rejected_and_finished_child_cpu_is_retained() -> None:
    clock = FakeClock()
    provider = FakeProcessProvider(
        [
            ProcessInfo(210, None, "worker", cpu_user_seconds=1.0, cpu_system_seconds=0.0, create_time_ns=10),
            ProcessInfo(211, 210, "rscript", cpu_user_seconds=4.0, cpu_system_seconds=1.0, create_time_ns=11),
        ]
    )
    meter = PerformanceMeter(
        task_id="identity",
        root_pid=210,
        process_provider=provider,
        monotonic=clock.monotonic,
        process_time=clock.process_time,
    )
    assert meter.sample().process_cpu_seconds == pytest.approx(6.0)

    provider.processes = [
        ProcessInfo(210, None, "worker", cpu_user_seconds=2.0, cpu_system_seconds=0.0, create_time_ns=10),
        ProcessInfo(211, 210, "java", cpu_user_seconds=1.0, cpu_system_seconds=0.0, create_time_ns=12),
    ]
    snapshot = meter.sample()

    assert [item.pid for item in snapshot.process_tree.nodes] == [210]
    assert snapshot.process_cpu_seconds == pytest.approx(7.0)
    assert snapshot.process_tree.root_identity == "matched"


def test_reused_root_pid_does_not_become_the_task() -> None:
    provider = FakeProcessProvider(
        [ProcessInfo(219, None, "worker", create_time_ns=20)]
    )
    meter = PerformanceMeter(task_id="root-identity", root_pid=219, process_provider=provider)

    provider.processes = [
        ProcessInfo(219, None, "reused", create_time_ns=21),
        ProcessInfo(220, 219, "child", create_time_ns=22),
    ]
    snapshot = meter.sample()

    assert snapshot.process_tree.nodes == ()
    assert snapshot.process_tree.root_identity == "mismatch"


def test_configured_memory_limit_stops_when_rss_is_unavailable() -> None:
    meter = PerformanceMeter(
        task_id="unavailable",
        root_pid=220,
        process_provider=FakeProcessProvider([ProcessInfo(220, None, "worker")]),
        limits=MeterLimits(max_memory_bytes=100),
    )

    result = meter.check_limits()

    assert result.should_stop is True
    assert result.reason == "measurement_unavailable"
    assert result.unavailable == ("memory",)


def test_finish_records_unavailable_configured_limit_without_explicit_poll() -> None:
    meter = PerformanceMeter(
        task_id="finish-unavailable",
        root_pid=221,
        process_provider=FakeProcessProvider([ProcessInfo(221, None, "worker")]),
        limits=MeterLimits(max_memory_bytes=100),
    )

    report = meter.finish()

    assert report["status"] == "measurement_unavailable"
    assert report["measurement_unavailable"] == ["memory"]


def test_finished_process_keeps_last_observed_budget_measurement() -> None:
    provider = FakeProcessProvider(
        [ProcessInfo(222, None, "worker", rss_bytes=200, peak_rss_bytes=240)]
    )
    meter = PerformanceMeter(
        task_id="finished-process",
        root_pid=222,
        process_provider=provider,
        limits=MeterLimits(max_memory_bytes=500),
    )
    assert meter.check_limits().should_stop is False

    provider.processes = []
    report = meter.finish()

    assert report["measurement_unavailable"] == []
    assert report["rss_bytes"] is None
    assert report["rss_peak_bytes"] == 200
    assert report["status"] == "completed"


def test_limits_are_reported_without_killing_processes(tmp_path: Path) -> None:
    clock = FakeClock()
    provider = FakeProcessProvider(
        [ProcessInfo(300, None, "worker", rss_bytes=200, cpu_user_seconds=1.0)]
    )
    cancel_event = threading.Event()
    meter = PerformanceMeter(
        task_id="limits",
        root_pid=300,
        process_provider=provider,
        limits=MeterLimits(
            max_wall_seconds=5,
            max_memory_bytes=100,
            max_disk_bytes=3,
        ),
        disk_path=tmp_path,
        cancellation_event=cancel_event,
        monotonic=clock.monotonic,
        process_time=clock.process_time,
    )

    (tmp_path / "artifact.bin").write_bytes(b"1234")
    clock.advance(wall=6, cpu=2)
    result = meter.check_limits()

    assert result.should_stop is True
    assert result.cancelled is False
    assert {item.kind for item in result.violations} == {"wall", "memory", "disk"}
    assert meter.stop_requested is True

    cancel_event.set()
    cancelled = meter.check_limits()
    assert cancelled.cancelled is True
    assert cancelled.should_stop is True
    assert cancelled.reason == "cancelled"


def test_json_is_deterministic_and_published_atomically(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    meter = PerformanceMeter(task_id="json", process_provider=FakeProcessProvider([ProcessInfo(400, None, "worker")]))
    target = tmp_path / "reports" / "performance.json"

    with meter.stage("prepare"):
        pass

    first_path = meter.write_json(target)
    first_text = target.read_text(encoding="utf-8")
    second_path = meter.write_json(target)
    second_text = target.read_text(encoding="utf-8")

    assert first_path == second_path == target
    payload = json.loads(first_text)
    assert payload["schema_version"] == 1
    assert payload["stages"][0]["name"] == "prepare"
    assert first_text == second_text
    assert first_text.endswith("\n")
    assert list(target.parent.glob(f".{target.name}.*.tmp")) == []

    target.write_text("previous", encoding="utf-8")

    def fail_replace(_source: str | os.PathLike[str], _destination: str | os.PathLike[str]) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        meter.write_json(target)

    assert target.read_text(encoding="utf-8") == "previous"
    assert list(target.parent.glob(f".{target.name}.*.tmp")) == []
