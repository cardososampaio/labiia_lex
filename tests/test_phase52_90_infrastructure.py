"""Regression tests for the bounded/recoverable E052-E090 infrastructure."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

from src.core.artifact_manifest import ArtifactSpec, create_manifest, recover_missing_artifacts, validate_manifest
from src.core.dependency_manifest import build_dependency_snapshot, compare_dependency_snapshots, package_name
from src.core.analysis_capabilities import capability_for, capability_manifest
from src.core.pagination import iter_pages, page
from src.core.resource_lifecycle import managed_resource


def _load_resource_manager():
    path = Path(__file__).parents[1] / "installer" / "scripts" / "resource_manager.py"
    spec = importlib.util.spec_from_file_location("labiia_resource_manager", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_installer_module(name: str):
    path = Path(__file__).parents[1] / "installer" / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"labiia_{name}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_artifact_manifest_is_portable_and_recovers_only_missing(tmp_path: Path):
    table = tmp_path / "table.csv"
    table.write_text("a;b\n1;2\n", encoding="utf-8")
    missing = tmp_path / "plot.png"
    manifest = create_manifest(
        tmp_path / "manifest.json",
        analysis_type="frequency",
        artifacts={
            "table": ArtifactSpec("table", table, role="data"),
            "plot": ArtifactSpec("plot", missing, role="presentation"),
        },
        hash_files=True,
    )
    before = validate_manifest(manifest, verify_hash=True)
    assert not before["ok"] and str(missing) in before["missing"]
    calls = []

    def writer(path, _meta):
        calls.append(path.name)
        path.write_bytes(b"png")

    repaired = recover_missing_artifacts(manifest, writer)
    assert calls == ["plot.png"]
    assert repaired["validation"]["ok"]
    assert validate_manifest(manifest, verify_hash=True)["ok"]


def test_pagination_never_exceeds_requested_page_size():
    result = page((value for value in range(10)), offset=3, limit=4)
    assert result.items == (3, 4, 5, 6)
    assert result.total == 10 and result.has_more
    pages = list(iter_pages(range(7), page_size=3))
    assert [p.items for p in pages] == [(0, 1, 2), (3, 4, 5), (6,)]
    assert pages[-1].has_more is False


def test_dependency_snapshot_detects_source_drift(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("NumPy>=1.0\n", encoding="utf-8")
    manifest_dir = tmp_path / "installer" / "manifests"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "python_packages_core.json").write_text(json.dumps({"packages": ["numpy>=1.0"]}), encoding="utf-8")
    first = build_dependency_snapshot(tmp_path)
    assert package_name("scikit_learn>=1") == "scikit-learn"
    (tmp_path / "requirements.txt").write_text("NumPy>=1.0\nPandas>=2\n", encoding="utf-8")
    second = build_dependency_snapshot(tmp_path)
    drift = compare_dependency_snapshots(first, second)
    assert drift["source_files_changed"]
    assert "pandas" in drift["additional_python_packages"]


def test_resource_transfer_supports_offline_source_and_hash(tmp_path: Path):
    manager = _load_resource_manager()
    source = tmp_path / "source.bin"
    source.write_bytes(b"labiialex-resource" * 100)
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    target = tmp_path / "nested" / "target.bin"
    result = manager.transfer_resource(str(source), target, sha256=expected, chunk_size=11)
    assert result["ok"] and result["status"] == "downloaded"
    again = manager.transfer_resource(str(source), target, sha256=expected)
    assert again["status"] == "already_verified"


def test_managed_resource_closes_on_error():
    class Resource:
        closed = False

        def close(self):
            self.closed = True

    resource = Resource()
    try:
        with managed_resource(resource):
            raise RuntimeError("expected")
    except RuntimeError:
        pass
    assert resource.closed


def test_r_lock_validator_reports_runtime_and_missing_packages():
    validator = _load_installer_module("validate_r_manifest")
    lock = Path(__file__).parents[1] / "installer" / "manifests" / "r_environment_lock.json"
    ok = validator.validate_r_lock(lock, r_version="4.6.0", installed_packages=["XML", "MASS"] + json.loads(lock.read_text(encoding="utf-8"))["packages"])
    assert ok["ok"] and ok["package_count"] > 20
    missing = validator.validate_r_lock(lock, r_version="3.6.0", installed_packages=[])
    assert not missing["ok"] and missing["missing_packages"]


def test_active_capability_catalog_keeps_r_and_future_ai_boundaries_explicit():
    chd = capability_for("chd")
    assert chd.requires_r and chd.bounded_transport and chd.artifact_recovery
    catalog = capability_manifest(["chd", "lda", "wordfish_extra"])
    assert catalog["ia_enabled"] is False
    assert {row["operation"] for row in catalog["analyses"]} == {"chd", "lda", "wordfish_extra"}


def test_bundled_gephi_and_jre_integrity_manifest_is_current():
    validator = _load_installer_module("validate_resources")
    root = Path(__file__).parents[1]
    result = validator.validate_resource_manifest(root, root / "installer" / "manifests" / "resources_integrity.json")
    assert result["ok"], result
    assert {row["path"] for row in result["checked"]} == {
        "resources/gephi_runner/gephi-runner.jar",
        "resources/jre17/bin/java.exe",
        "resources/jre17/bin/server/jvm.dll",
    }
