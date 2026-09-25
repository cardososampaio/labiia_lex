"""Small, UI-independent performance measurement for baseline runs.

The meter deliberately uses only the Python standard library.  On Windows it
reads process relationships and metrics through Toolhelp/PSAPI; no WMI query,
third-party process library, or process termination is involved.  Limits are
cooperative: callers poll :meth:`PerformanceMeter.check_limits` and decide how
to stop their own work.
"""

from __future__ import annotations

from collections import defaultdict
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Callable, Iterable, Optional, Protocol


def _validated_limit(value: object, *, integer: bool, name: str) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a non-negative number or None")
    if not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a non-negative number or None")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return int(number) if integer else number


@dataclass(frozen=True, slots=True)
class MeterLimits:
    """Optional protective budgets for one measured task."""

    max_wall_seconds: float | None = None
    max_memory_bytes: int | None = None
    max_disk_bytes: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "max_wall_seconds",
            _validated_limit(self.max_wall_seconds, integer=False, name="max_wall_seconds"),
        )
        object.__setattr__(
            self,
            "max_memory_bytes",
            _validated_limit(self.max_memory_bytes, integer=True, name="max_memory_bytes"),
        )
        object.__setattr__(
            self,
            "max_disk_bytes",
            _validated_limit(self.max_disk_bytes, integer=True, name="max_disk_bytes"),
        )

    @property
    def max_rss_bytes(self) -> int | None:
        """Alias matching the operating-system RSS terminology."""

        return self.max_memory_bytes

    def to_dict(self) -> dict[str, float | int | None]:
        return {
            "max_disk_bytes": self.max_disk_bytes,
            "max_memory_bytes": self.max_memory_bytes,
            "max_wall_seconds": self.max_wall_seconds,
        }


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    """One process observation obtained from the local process provider."""

    pid: int
    parent_pid: int | None
    name: str | None = None
    rss_bytes: int | None = None
    peak_rss_bytes: int | None = None
    cpu_user_seconds: float | None = None
    cpu_system_seconds: float | None = None
    create_time_ns: int | None = None

    def __post_init__(self) -> None:
        if int(self.pid) <= 0:
            raise ValueError("pid must be positive")
        object.__setattr__(self, "pid", int(self.pid))
        if self.parent_pid is not None:
            if int(self.parent_pid) < 0:
                raise ValueError("parent_pid must be non-negative or None")
            object.__setattr__(self, "parent_pid", int(self.parent_pid))
        for field_name in ("rss_bytes", "peak_rss_bytes", "create_time_ns"):
            value = getattr(self, field_name)
            if value is not None:
                if int(value) < 0:
                    raise ValueError(f"{field_name} must be non-negative or None")
                object.__setattr__(self, field_name, int(value))
        for field_name in ("cpu_user_seconds", "cpu_system_seconds"):
            value = getattr(self, field_name)
            if value is not None:
                number = float(value)
                if not math.isfinite(number) or number < 0:
                    raise ValueError(f"{field_name} must be finite and non-negative or None")
                object.__setattr__(self, field_name, number)

    @property
    def ppid(self) -> int | None:
        """Short alias used by some operating-system APIs."""

        return self.parent_pid

    @property
    def cpu_seconds(self) -> float | None:
        if self.cpu_user_seconds is None or self.cpu_system_seconds is None:
            return None
        return self.cpu_user_seconds + self.cpu_system_seconds

    def to_dict(self) -> dict[str, object]:
        return {
            "cpu_system_seconds": self.cpu_system_seconds,
            "cpu_user_seconds": self.cpu_user_seconds,
            "create_time_ns": self.create_time_ns,
            "name": self.name,
            "parent_pid": self.parent_pid,
            "peak_rss_bytes": self.peak_rss_bytes,
            "pid": self.pid,
            "rss_bytes": self.rss_bytes,
        }


class ProcessProvider(Protocol):
    """Minimal injectable interface used for process snapshots and tests."""

    def list_processes(self) -> Iterable[ProcessInfo]:
        ...


@dataclass(frozen=True, slots=True)
class ProcessTree:
    """A root process and only descendants connected to that root."""

    root_pid: int
    nodes: tuple[ProcessInfo, ...]
    root_identity: str = "unknown"

    @property
    def rss_bytes(self) -> int | None:
        if not self.nodes or any(item.rss_bytes is None for item in self.nodes):
            return None
        return sum(int(item.rss_bytes) for item in self.nodes if item.rss_bytes is not None)

    @property
    def peak_rss_bytes(self) -> int | None:
        if not self.nodes or any(item.peak_rss_bytes is None for item in self.nodes):
            return None
        return sum(int(item.peak_rss_bytes) for item in self.nodes if item.peak_rss_bytes is not None)

    @property
    def process_cpu_seconds(self) -> float | None:
        values = [item.cpu_seconds for item in self.nodes]
        if not values or any(value is None for value in values):
            return None
        return sum(float(value) for value in values if value is not None)

    def to_dict(self) -> dict[str, object]:
        by_pid = {item.pid: item for item in self.nodes}
        children: dict[int, list[ProcessInfo]] = defaultdict(list)
        for item in self.nodes:
            if item.pid != self.root_pid and item.parent_pid in by_pid:
                children[int(item.parent_pid)].append(item)
        for values in children.values():
            values.sort(key=lambda item: item.pid)

        def nested(item: ProcessInfo, ancestors: frozenset[int]) -> dict[str, object]:
            payload = item.to_dict()
            if item.pid in ancestors:
                payload["children"] = []
                return payload
            payload["children"] = [
                nested(child, ancestors | {item.pid}) for child in children.get(item.pid, [])
            ]
            return payload

        root = by_pid.get(self.root_pid)
        return {
            "nodes": [item.to_dict() for item in sorted(self.nodes, key=lambda item: item.pid)],
            "root_identity": self.root_identity,
            "root_pid": self.root_pid,
            "tree": nested(root, frozenset()) if root is not None else None,
        }


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    """A point-in-time observation used by stage and task reports."""

    elapsed_seconds: float
    cpu_seconds: float
    process_cpu_seconds: float | None
    rss_bytes: int | None
    disk_bytes: int | None
    process_tree: ProcessTree


@dataclass(frozen=True, slots=True)
class LimitViolation:
    kind: str
    observed: float | int
    limit: float | int

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind, "limit": self.limit, "observed": self.observed}


@dataclass(frozen=True, slots=True)
class LimitResult:
    snapshot: ResourceSnapshot
    violations: tuple[LimitViolation, ...]
    cancelled: bool
    reason: str | None
    unavailable: tuple[str, ...] = ()

    @property
    def should_stop(self) -> bool:
        return self.cancelled or bool(self.violations) or bool(self.unavailable)

    @property
    def wall_seconds(self) -> float:
        return self.snapshot.elapsed_seconds

    @property
    def memory_bytes(self) -> int | None:
        return self.snapshot.rss_bytes

    @property
    def disk_bytes(self) -> int | None:
        return self.snapshot.disk_bytes

    def to_dict(self) -> dict[str, object]:
        return {
            "cancelled": self.cancelled,
            "reason": self.reason,
            "should_stop": self.should_stop,
            "unavailable": list(self.unavailable),
            "violations": [item.to_dict() for item in self.violations],
        }


@dataclass(slots=True)
class _ActiveStage:
    name: str
    start: ResourceSnapshot
    rss_peak_bytes: int | None
    disk_peak_bytes: int | None


class PerformanceMeter:
    """Measure one task without owning or terminating any process."""

    SCHEMA_VERSION = 1

    def __init__(
        self,
        task_id: str,
        *,
        limits: MeterLimits | None = None,
        root_pid: int | None = None,
        process_provider: ProcessProvider | None = None,
        disk_path: str | os.PathLike[str] | None = None,
        cancellation_event: threading.Event | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        process_time: Callable[[], float] = time.process_time,
    ) -> None:
        self.task_id = str(task_id)
        if not self.task_id:
            raise ValueError("task_id must not be empty")
        self.root_pid = int(root_pid if root_pid is not None else os.getpid())
        self.limits = limits or MeterLimits()
        self._process_provider = process_provider or _StdlibProcessProvider()
        self.disk_path = Path(disk_path).expanduser().resolve() if disk_path is not None else None
        self._cancel_event = cancellation_event or threading.Event()
        self._monotonic = monotonic
        self._process_time = process_time
        self._start_monotonic = float(self._monotonic())
        self._start_cpu = float(self._process_time())
        self._samples: list[ResourceSnapshot] = []
        self._stage_reports: list[dict[str, object]] = []
        self._active_stage: _ActiveStage | None = None
        self._rss_peak_bytes: int | None = None
        self._disk_peak_bytes: int | None = None
        # A process can disappear between the last sample and ``finish``.
        # Keep the last usable observations so that a successful run is not
        # relabelled as unavailable merely because its PID has exited.
        self._last_observed_rss_bytes: int | None = None
        self._last_observed_disk_bytes: int | None = None
        self._limit_checks: list[LimitResult] = []
        self._limit_violations: dict[str, LimitViolation] = {}
        self._measurement_unavailable: set[str] = set()
        self._process_identities: dict[int, int] = {}
        self._process_cpu_observed: dict[tuple[int, int | None], float] = {}
        self._root_create_time_ns: int | None = None
        self._stop_requested = False
        self._status: str | None = None
        self._final_snapshot: ResourceSnapshot | None = None
        initial = self._capture_sample()
        root = next((item for item in initial.process_tree.nodes if item.pid == self.root_pid), None)
        if root is not None:
            self._root_create_time_ns = root.create_time_ns

    @property
    def stop_requested(self) -> bool:
        return self._stop_requested or self._cancel_event.is_set()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def request_cancel(self) -> None:
        """Request cooperative cancellation; no process is touched."""

        self._cancel_event.set()
        self._stop_requested = True

    def sample(self) -> ResourceSnapshot:
        """Capture current task resources and refresh observed peaks."""

        if self._final_snapshot is not None:
            return self._final_snapshot
        return self._capture_sample()

    def start_stage(self, name: str) -> None:
        self._ensure_open()
        if self._active_stage is not None:
            raise RuntimeError(f"stage already active: {self._active_stage.name}")
        stage_name = str(name).strip()
        if not stage_name:
            raise ValueError("stage name must not be empty")
        start = self.sample()
        self._active_stage = _ActiveStage(stage_name, start, start.rss_bytes, start.disk_bytes)

    def end_stage(
        self,
        name: str | None = None,
        *,
        status: str | None = None,
        error: str | None = None,
    ) -> dict[str, object]:
        self._ensure_open()
        active = self._active_stage
        if active is None:
            raise RuntimeError("no stage is active")
        if name is not None and str(name) != active.name:
            raise ValueError(f"active stage is {active.name!r}, not {name!r}")
        end = self.sample()
        if status is None:
            if error:
                status = "failed"
            elif self._limit_checks and self._limit_checks[-1].should_stop:
                status = self._limit_checks[-1].reason or "stopped"
            else:
                status = "completed"
        report = {
            "cpu_seconds": _non_negative(end.cpu_seconds - active.start.cpu_seconds),
            "disk_bytes": end.disk_bytes,
            "disk_peak_bytes": active.disk_peak_bytes,
            "error": error,
            "name": active.name,
            "process_cpu_seconds": _delta_optional(
                end.process_cpu_seconds,
                active.start.process_cpu_seconds,
            ),
            "process_tree": end.process_tree.to_dict(),
            "rss_bytes": end.rss_bytes,
            "rss_peak_bytes": active.rss_peak_bytes,
            "status": str(status),
            "wall_seconds": _non_negative(end.elapsed_seconds - active.start.elapsed_seconds),
        }
        self._stage_reports.append(report)
        self._active_stage = None
        return report

    def stage(self, name: str) -> "_StageContext":
        """Return a context manager that records one named stage."""

        return _StageContext(self, name)

    def check_limits(self) -> LimitResult:
        """Sample resources and return a cooperative stop decision."""

        snapshot = self.sample()
        violations: list[LimitViolation] = []
        unavailable: list[str] = []
        if (
            self.limits.max_wall_seconds is not None
            and snapshot.elapsed_seconds >= self.limits.max_wall_seconds
        ):
            violations.append(
                LimitViolation("wall", snapshot.elapsed_seconds, self.limits.max_wall_seconds)
            )
        observed_memory = (
            snapshot.rss_bytes
            if snapshot.rss_bytes is not None
            else self._last_observed_rss_bytes
        )
        if self.limits.max_memory_bytes is not None and observed_memory is None:
            unavailable.append("memory")
        elif (
            self.limits.max_memory_bytes is not None
            and observed_memory is not None
            and observed_memory >= self.limits.max_memory_bytes
        ):
            violations.append(
                LimitViolation("memory", observed_memory, self.limits.max_memory_bytes)
            )
        observed_disk = (
            snapshot.disk_bytes
            if snapshot.disk_bytes is not None
            else self._last_observed_disk_bytes
        )
        if self.limits.max_disk_bytes is not None and observed_disk is None:
            unavailable.append("disk")
        elif (
            self.limits.max_disk_bytes is not None
            and observed_disk is not None
            and observed_disk >= self.limits.max_disk_bytes
        ):
            violations.append(
                LimitViolation("disk", observed_disk, self.limits.max_disk_bytes)
            )
        cancelled = self._cancel_event.is_set()
        reason = (
            "cancelled"
            if cancelled
            else ("limit_exceeded" if violations else ("measurement_unavailable" if unavailable else None))
        )
        result = LimitResult(snapshot, tuple(violations), cancelled, reason, tuple(unavailable))
        self._limit_checks.append(result)
        for violation in violations:
            previous = self._limit_violations.get(violation.kind)
            if previous is None or violation.observed > previous.observed:
                self._limit_violations[violation.kind] = violation
        self._measurement_unavailable.update(unavailable)
        if result.should_stop:
            self._stop_requested = True
        return result

    def finish(self, *, status: str | None = None) -> dict[str, object]:
        """Close the report and return its JSON-ready mapping."""

        if self._final_snapshot is not None:
            return self.to_dict()
        if self._active_stage is not None:
            self.end_stage(status="interrupted")
        limits_configured = any(
            value is not None
            for value in (
                self.limits.max_wall_seconds,
                self.limits.max_memory_bytes,
                self.limits.max_disk_bytes,
            )
        )
        if limits_configured or self._cancel_event.is_set():
            final = self.check_limits().snapshot
        else:
            final = self.sample()
        if status is None:
            if self._cancel_event.is_set():
                status = "cancelled"
            elif self._limit_violations:
                status = "limit_exceeded"
            elif self._measurement_unavailable:
                status = "measurement_unavailable"
            else:
                status = "completed"
        self._status = str(status)
        self._final_snapshot = final
        return self.to_dict()

    def to_dict(self) -> dict[str, object]:
        if self._final_snapshot is None:
            self.finish()
        final = self._final_snapshot
        if final is None:  # pragma: no cover - defensive for type checkers
            raise RuntimeError("performance report has no final snapshot")
        return {
            "capabilities": self._capabilities(final),
            "cancelled": self._cancel_event.is_set(),
            "cpu_seconds": final.cpu_seconds,
            "disk_bytes": final.disk_bytes,
            "disk_peak_bytes": self._disk_peak_bytes,
            "limit_checks": [item.to_dict() for item in self._limit_checks],
            "limit_violations": [
                self._limit_violations[key].to_dict() for key in sorted(self._limit_violations)
            ],
            "limits": self.limits.to_dict(),
            "measurement_unavailable": sorted(self._measurement_unavailable),
            "process_cpu_seconds": final.process_cpu_seconds,
            "process_cpu_seconds_source": "retained_max_observed",
            "process_tree": final.process_tree.to_dict(),
            "root_pid": self.root_pid,
            "rss_bytes": final.rss_bytes,
            "rss_os_peak_bytes": final.process_tree.peak_rss_bytes,
            "rss_peak_bytes": self._rss_peak_bytes,
            "stages": list(self._stage_reports),
            "status": self._status or "running",
            "stop_requested": self.stop_requested,
            "task_id": self.task_id,
            "wall_seconds": final.elapsed_seconds,
            "schema_version": self.SCHEMA_VERSION,
        }

    def write_json(self, path: str | os.PathLike[str]) -> Path:
        """Publish a finished report with an atomic same-directory replace."""

        target = Path(path)
        payload = self.finish()
        text = json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                prefix=f".{target.name}.",
                suffix=".tmp",
                dir=target.parent,
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
            temporary = None
            _fsync_directory(target.parent)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink()
                except OSError:
                    pass
        return target

    def _capture_sample(self) -> ResourceSnapshot:
        now = _safe_float(self._monotonic(), fallback=self._start_monotonic)
        cpu_now = _safe_float(self._process_time(), fallback=self._start_cpu)
        tree = _collect_process_tree(
            self._process_provider,
            self.root_pid,
            expected_create_time_ns=self._root_create_time_ns,
        )
        tree = self._filter_process_identities(tree)
        disk = _measure_disk_bytes(self.disk_path) if self.disk_path is not None else None
        snapshot = ResourceSnapshot(
            elapsed_seconds=_non_negative(now - self._start_monotonic),
            cpu_seconds=_non_negative(cpu_now - self._start_cpu),
            process_cpu_seconds=self._observe_process_cpu(tree),
            rss_bytes=tree.rss_bytes,
            disk_bytes=disk,
            process_tree=tree,
        )
        self._samples.append(snapshot)
        if snapshot.rss_bytes is not None:
            self._last_observed_rss_bytes = snapshot.rss_bytes
            self._rss_peak_bytes = max(self._rss_peak_bytes or 0, snapshot.rss_bytes)
        if snapshot.disk_bytes is not None:
            self._last_observed_disk_bytes = snapshot.disk_bytes
            self._disk_peak_bytes = max(self._disk_peak_bytes or 0, snapshot.disk_bytes)
        if self._active_stage is not None:
            if snapshot.rss_bytes is not None:
                self._active_stage.rss_peak_bytes = max(
                    self._active_stage.rss_peak_bytes or 0,
                    snapshot.rss_bytes,
                )
            if snapshot.disk_bytes is not None:
                self._active_stage.disk_peak_bytes = max(
                    self._active_stage.disk_peak_bytes or 0,
                    snapshot.disk_bytes,
                )
        return snapshot

    def _filter_process_identities(self, tree: ProcessTree) -> ProcessTree:
        """Drop a PID whose creation identity changed while it was observed."""

        if not tree.nodes or tree.root_identity in {"mismatch", "unavailable"}:
            return tree
        by_pid = {item.pid: item for item in tree.nodes}
        children: dict[int, list[int]] = defaultdict(list)
        for item in tree.nodes:
            if item.parent_pid in by_pid and item.pid != tree.root_pid:
                children[int(item.parent_pid)].append(item.pid)
        for values in children.values():
            values.sort()
        accepted: list[ProcessInfo] = []
        rejected: set[int] = set()

        def visit(pid: int) -> None:
            item = by_pid[pid]
            known = self._process_identities.get(item.pid)
            if (
                known is not None
                and item.create_time_ns is not None
                and known != item.create_time_ns
            ):
                rejected.add(item.pid)
                return
            accepted.append(item)
            if item.create_time_ns is not None:
                self._process_identities.setdefault(item.pid, item.create_time_ns)
            for child_pid in children.get(item.pid, []):
                visit(child_pid)

        visit(tree.root_pid)
        return ProcessTree(tree.root_pid, tuple(sorted(accepted, key=lambda item: item.pid)), tree.root_identity)

    def _observe_process_cpu(self, tree: ProcessTree) -> float | None:
        for item in tree.nodes:
            value = item.cpu_seconds
            if value is None:
                continue
            if item.create_time_ns is not None and (item.pid, None) in self._process_cpu_observed:
                unknown_value = self._process_cpu_observed.pop((item.pid, None))
                self._process_cpu_observed[(item.pid, item.create_time_ns)] = unknown_value
            key = (item.pid, item.create_time_ns)
            self._process_cpu_observed[key] = max(
                value,
                self._process_cpu_observed.get(key, 0.0),
            )
        return (
            sum(self._process_cpu_observed.values())
            if self._process_cpu_observed
            else None
        )

    def _capabilities(self, final: ResourceSnapshot) -> dict[str, object]:
        provider_name = type(self._process_provider).__name__
        if isinstance(self._process_provider, _StdlibProcessProvider):
            provider_name = "windows-toolhelp" if os.name == "nt" else "procfs-or-current"
        return {
            "disk": self.disk_path is not None and final.disk_bytes is not None,
            "process_provider": provider_name,
            "psutil": False,
            "rss": final.rss_bytes is not None,
            "rss_peak": self._rss_peak_bytes is not None,
            "wmi": False,
        }

    def _ensure_open(self) -> None:
        if self._final_snapshot is not None:
            raise RuntimeError("performance report is already finished")


class _StageContext:
    def __init__(self, meter: PerformanceMeter, name: str) -> None:
        self._meter = meter
        self._name = name

    def __enter__(self) -> PerformanceMeter:
        self._meter.start_stage(self._name)
        return self._meter

    def __exit__(self, exc_type, _exc_value, _traceback) -> bool:
        self._meter.end_stage(
            self._name,
            status="failed" if exc_type is not None else None,
            error=exc_type.__name__ if exc_type is not None else None,
        )
        return False


def _delta_optional(end: float | None, start: float | None) -> float | None:
    if end is None or start is None:
        return None
    return _non_negative(end - start)


def _safe_float(value: object, *, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return number if math.isfinite(number) else fallback


def _non_negative(value: float) -> float:
    return max(0.0, float(value)) if math.isfinite(float(value)) else 0.0


def _collect_process_tree(
    provider: ProcessProvider,
    root_pid: int,
    *,
    expected_create_time_ns: int | None = None,
) -> ProcessTree:
    try:
        values = list(provider.list_processes())
    except Exception:
        values = []
    by_pid: dict[int, ProcessInfo] = {}
    for item in values:
        if not isinstance(item, ProcessInfo):
            continue
        by_pid.setdefault(item.pid, item)
    if expected_create_time_ns is not None:
        root = by_pid.get(root_pid)
        if root is None:
            return ProcessTree(root_pid, tuple(), "unavailable")
        if root.create_time_ns is None:
            return ProcessTree(root_pid, tuple(), "unavailable")
        if root.create_time_ns != expected_create_time_ns:
            return ProcessTree(root_pid, tuple(), "mismatch")
    if root_pid not in by_pid:
        by_pid[root_pid] = _fallback_process_info(root_pid)

    children: dict[int, list[int]] = defaultdict(list)
    for item in by_pid.values():
        if item.pid != root_pid and item.parent_pid in by_pid:
            children[int(item.parent_pid)].append(item.pid)
    for values in children.values():
        values.sort()

    reachable: set[int] = set()

    def visit(pid: int, ancestors: frozenset[int]) -> None:
        if pid in ancestors or pid in reachable:
            return
        reachable.add(pid)
        for child_pid in children.get(pid, []):
            visit(child_pid, ancestors | {pid})

    visit(root_pid, frozenset())
    nodes = tuple(by_pid[pid] for pid in sorted(reachable))
    root = by_pid[root_pid]
    identity = "matched" if root.create_time_ns is not None else "unknown"
    return ProcessTree(root_pid=root_pid, nodes=nodes, root_identity=identity)


def _fallback_process_info(pid: int) -> ProcessInfo:
    name = Path(os.path.basename(os.environ.get("PYTHON_EXECUTABLE", ""))).name or None
    if pid == os.getpid():
        name = Path(os.path.basename(os.sys.executable)).name or name
    return ProcessInfo(pid=pid, parent_pid=None, name=name)


def _measure_disk_bytes(path: Path | None) -> int | None:
    if path is None:
        return None
    try:
        if not path.exists():
            return 0
        if path.is_file():
            return int(path.stat().st_size)
    except OSError:
        return None

    total = 0
    pending = [path]
    while pending:
        current = pending.pop()
        try:
            with os.scandir(current) as iterator:
                entries = sorted(iterator, key=lambda item: item.name)
        except OSError:
            return None
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    total += int(entry.stat(follow_symlinks=False).st_size)
            except OSError:
                return None
    return total


class _StdlibProcessProvider:
    def list_processes(self) -> list[ProcessInfo]:
        if os.name == "nt":
            processes = _windows_processes()
        else:
            processes = _procfs_processes()
        return processes or [_fallback_process_info(os.getpid())]


def _procfs_processes() -> list[ProcessInfo]:
    proc_root = Path("/proc")
    if not proc_root.exists():
        return []
    try:
        clock_ticks = os.sysconf("SC_CLK_TCK")
        page_size = os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return []
    result: list[ProcessInfo] = []
    try:
        entries = sorted(proc_root.iterdir(), key=lambda item: item.name)
    except OSError:
        return []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text(encoding="utf-8")
            closing = raw.rfind(")")
            if closing < 0:
                continue
            parts = raw[closing + 2 :].split()
            pid = int(entry.name)
            parent_pid = int(parts[1])
            user = int(parts[11]) / float(clock_ticks)
            system = int(parts[12]) / float(clock_ticks)
            start_ticks = int(parts[19])
            rss_pages = int(parts[21])
            result.append(
                ProcessInfo(
                    pid=pid,
                    parent_pid=parent_pid,
                    name=raw[raw.find("(") + 1 : closing],
                    rss_bytes=max(0, rss_pages * int(page_size)),
                    cpu_user_seconds=user,
                    cpu_system_seconds=system,
                    create_time_ns=start_ticks * 1_000_000_000 // int(clock_ticks),
                )
            )
        except (OSError, IndexError, ValueError, ZeroDivisionError):
            continue
    return result


class _FileTime(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _ProcessEntry32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _filetime_seconds(value: _FileTime) -> float:
    ticks = (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)
    return ticks / 10_000_000.0


def _windows_processes() -> list[ProcessInfo]:
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        _configure_windows_api(kernel32, psapi)
    except (AttributeError, OSError):
        return []
    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        return []
    try:
        entry = _ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return []
        result: list[ProcessInfo] = []
        while True:
            pid = int(entry.th32ProcessID)
            if pid > 0:
                result.append(
                    _windows_process_info(
                        kernel32,
                        psapi,
                        pid,
                        int(entry.th32ParentProcessID),
                        str(entry.szExeFile) or None,
                    )
                )
            next_entry = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
            if not next_entry:
                break
        return result
    finally:
        kernel32.CloseHandle(snapshot)


def _windows_process_info(kernel32, psapi, pid: int, parent_pid: int, name: str | None) -> ProcessInfo:
    handle = kernel32.OpenProcess(0x1000 | 0x0010, False, pid)
    if not handle:
        return ProcessInfo(pid=pid, parent_pid=parent_pid, name=name)
    rss = peak_rss = None
    user = system = None
    create_ns = None
    try:
        creation = _FileTime()
        exit_time = _FileTime()
        kernel_time = _FileTime()
        user_time = _FileTime()
        if kernel32.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exit_time),
            ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        ):
            system = _filetime_seconds(kernel_time)
            user = _filetime_seconds(user_time)
            raw_creation = (int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)
            create_ns = raw_creation * 100
        counters = _ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            rss = int(counters.WorkingSetSize)
            peak_rss = int(counters.PeakWorkingSetSize)
    finally:
        kernel32.CloseHandle(handle)
    return ProcessInfo(
        pid=pid,
        parent_pid=parent_pid,
        name=name,
        rss_bytes=rss,
        peak_rss_bytes=peak_rss,
        cpu_user_seconds=user,
        cpu_system_seconds=system,
        create_time_ns=create_ns,
    )


def _configure_windows_api(kernel32, psapi) -> None:
    """Set 64-bit-safe signatures before calling Win32 APIs through ctypes."""

    handle = ctypes.c_void_p
    boolean = wintypes.BOOL
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = handle
    kernel32.Process32FirstW.argtypes = [handle, ctypes.POINTER(_ProcessEntry32W)]
    kernel32.Process32FirstW.restype = boolean
    kernel32.Process32NextW.argtypes = [handle, ctypes.POINTER(_ProcessEntry32W)]
    kernel32.Process32NextW.restype = boolean
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, boolean, wintypes.DWORD]
    kernel32.OpenProcess.restype = handle
    kernel32.GetProcessTimes.argtypes = [
        handle,
        ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime),
    ]
    kernel32.GetProcessTimes.restype = boolean
    kernel32.CloseHandle.argtypes = [handle]
    kernel32.CloseHandle.restype = boolean
    psapi.GetProcessMemoryInfo.argtypes = [
        handle,
        ctypes.POINTER(_ProcessMemoryCounters),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = boolean


def _fsync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


__all__ = [
    "LimitResult",
    "LimitViolation",
    "MeterLimits",
    "PerformanceMeter",
    "ProcessInfo",
    "ProcessProvider",
    "ProcessTree",
    "ResourceSnapshot",
]
