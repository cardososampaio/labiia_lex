"""Exit-policy tests for R process finalisation and check_packages parsers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core import r_exit_policy
from src.core.r_executor import RExecutionError, RExecutor, RTimeoutError
from src.visualization.r_integration.r_bridge import RBridge


ACCESS_VIOLATION = 3221225477
UNKNOWN_CODE = 12345


def _executor_without_detection() -> RExecutor:
    executor = RExecutor.__new__(RExecutor)
    executor.warnings = []
    executor._logger = SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: executor.warnings.append(" ".join(str(x) for x in a)),
        error=lambda *a, **k: None,
        debug=lambda *a, **k: None,
    )
    executor.r_path = "Rscript.exe"
    executor._r_libs_user = ""
    executor._r_runtime_info = None
    return executor


class _FakeProcess:
    def __init__(self, return_code: int, stdout: str, stderr: str) -> None:
        self.returncode = return_code
        self._stdout = stdout
        self._stderr = stderr
        self.killed = False

    def communicate(self, timeout=None):  # noqa: ARG002
        return self._stdout, self._stderr

    def kill(self) -> None:
        self.killed = True


def _patch_popen(monkeypatch, process: _FakeProcess):
    def fake_popen(*args, **kwargs):  # noqa: ARG001
        return process

    monkeypatch.setattr("src.core.r_executor.subprocess.Popen", fake_popen)


def _script(tmp_path: Path) -> str:
    script = tmp_path / "script.R"
    script.write_text("cat('OK')\n", encoding="utf-8")
    return str(script)


def test_exit_zero_is_normal_success(monkeypatch, tmp_path):
    process = _FakeProcess(0, "OK\n", "")
    _patch_popen(monkeypatch, process)
    result = _executor_without_detection().execute(_script(tmp_path))
    assert result.return_code == 0
    assert "OK" in result.stdout


def test_anomalous_exit_with_artifact_is_accepted(monkeypatch, tmp_path):
    artifact = tmp_path / "output.csv"
    artifact.write_text("done", encoding="utf-8")
    process = _FakeProcess(ACCESS_VIOLATION, "OK\n", "")
    _patch_popen(monkeypatch, process)

    executor = _executor_without_detection()
    result = executor.execute(
        _script(tmp_path),
        expected_artifact=lambda: artifact.is_file() and artifact.stat().st_size > 0,
    )
    assert result.return_code == ACCESS_VIOLATION
    assert any("codigo anomalo" in message for message in executor.warnings)


def test_anomalous_exit_with_sentinel_is_accepted(monkeypatch, tmp_path):
    process = _FakeProcess(ACCESS_VIOLATION, "linha\nOK\n", "")
    _patch_popen(monkeypatch, process)

    executor = _executor_without_detection()
    result = executor.execute(_script(tmp_path), success_sentinel="OK")
    assert result.return_code == ACCESS_VIOLATION
    assert any("codigo anomalo" in message for message in executor.warnings)


def test_anomalous_exit_without_artifact_or_sentinel_rejects(monkeypatch, tmp_path):
    process = _FakeProcess(ACCESS_VIOLATION, "partial output\n", "")
    _patch_popen(monkeypatch, process)
    with pytest.raises(RExecutionError):
        _executor_without_detection().execute(_script(tmp_path))


def test_unknown_exit_code_rejects_even_with_sentinel(monkeypatch, tmp_path):
    process = _FakeProcess(UNKNOWN_CODE, "OK\n", "")
    _patch_popen(monkeypatch, process)
    with pytest.raises(RExecutionError):
        _executor_without_detection().execute(_script(tmp_path), success_sentinel="OK")


def test_stderr_real_error_rejects_even_with_artifact(monkeypatch, tmp_path):
    artifact = tmp_path / "output.csv"
    artifact.write_text("done", encoding="utf-8")
    process = _FakeProcess(
        ACCESS_VIOLATION,
        "OK\n",
        "Error in library(topicmodels): there is no package called 'topicmodels'\n",
    )
    _patch_popen(monkeypatch, process)
    with pytest.raises(RExecutionError):
        _executor_without_detection().execute(
            _script(tmp_path),
            expected_artifact=lambda: artifact.is_file(),
            success_sentinel="OK",
        )


def test_locale_warning_does_not_reject(monkeypatch, tmp_path):
    artifact = tmp_path / "output.csv"
    artifact.write_text("done", encoding="utf-8")
    process = _FakeProcess(
        ACCESS_VIOLATION,
        "OK\n",
        "During startup - Warning: unable to set locale to 'pt_BR.UTF-8'\n",
    )
    _patch_popen(monkeypatch, process)
    result = _executor_without_detection().execute(
        _script(tmp_path),
        expected_artifact=lambda: artifact.is_file(),
    )
    assert result.return_code == ACCESS_VIOLATION


def test_accept_anomalous_exit_false_disables_policy(monkeypatch, tmp_path):
    artifact = tmp_path / "output.csv"
    artifact.write_text("done", encoding="utf-8")
    process = _FakeProcess(ACCESS_VIOLATION, "OK\n", "")
    _patch_popen(monkeypatch, process)
    with pytest.raises(RExecutionError):
        _executor_without_detection().execute(
            _script(tmp_path),
            expected_artifact=lambda: artifact.is_file(),
            accept_anomalous_exit=False,
        )


def test_timeout_still_raises(monkeypatch, tmp_path):
    class _TimeoutProcess(_FakeProcess):
        def communicate(self, timeout=None):
            if timeout is not None and not self.killed:
                raise subprocess.TimeoutExpired(cmd="Rscript", timeout=timeout)
            return "", ""

    process = _TimeoutProcess(0, "", "")
    _patch_popen(monkeypatch, process)
    with pytest.raises(RTimeoutError):
        _executor_without_detection().execute(_script(tmp_path), timeout=1)


def test_execute_with_args_applies_same_policy(monkeypatch, tmp_path):
    process = _FakeProcess(ACCESS_VIOLATION, "work done\nOK\n", "")
    _patch_popen(monkeypatch, process)
    result = _executor_without_detection().execute_with_args(
        _script(tmp_path),
        args=["x"],
        success_sentinel="OK",
    )
    assert result.return_code == ACCESS_VIOLATION


def test_policy_helpers():
    assert r_exit_policy.is_anomalous_exit_code(ACCESS_VIOLATION)
    assert not r_exit_policy.is_anomalous_exit_code(0)
    assert not r_exit_policy.is_anomalous_exit_code(UNKNOWN_CODE)
    assert r_exit_policy.stderr_has_real_r_error("Error: object 'x' not found")
    assert not r_exit_policy.stderr_has_real_r_error(
        "During startup - Warning: unable to set locale to 'pt_BR.UTF-8'"
    )
    assert r_exit_policy.stdout_has_sentinel("a\nOK\n", "OK")
    assert not r_exit_policy.stdout_has_sentinel("OK extra\n", "OK")


def test_check_packages_all_true(monkeypatch):
    bridge = RBridge()
    bridge._r_available = True
    monkeypatch.setattr(
        bridge,
        "_run_r_code",
        lambda code, timeout=60: (True, "ape=TRUE,igraph=TRUE", ""),
    )
    assert bridge.check_packages(["ape", "igraph"]) == {"ape": True, "igraph": True}


def test_check_packages_partial_stdout_with_anomalous_exit(monkeypatch):
    bridge = RBridge()
    bridge._r_available = True
    monkeypatch.setattr(
        bridge,
        "_run_r_code",
        lambda code, timeout=60: (False, "ape=TRUE,igraph=FALSE", "crash"),
    )
    assert bridge.check_packages(["ape", "igraph"]) == {"ape": True, "igraph": False}


def test_check_packages_missing_line_marks_false(monkeypatch):
    bridge = RBridge()
    bridge._r_available = True
    monkeypatch.setattr(
        bridge,
        "_run_r_code",
        lambda code, timeout=60: (False, "ape=TRUE", "crash"),
    )
    assert bridge.check_packages(["ape", "igraph"]) == {"ape": True, "igraph": False}


def test_check_packages_empty_stdout_anomalous(monkeypatch, caplog):
    bridge = RBridge()
    bridge._r_available = True
    monkeypatch.setattr(
        bridge,
        "_run_r_code",
        lambda code, timeout=60: (False, "", "crash"),
    )
    with caplog.at_level("WARNING"):
        status = bridge.check_packages(["ape"])
    assert status == {"ape": False}
    assert any("sem stdout" in record.message.lower() or "stdout" in record.message.lower() for record in caplog.records)


def test_check_packages_r_unavailable(monkeypatch):
    bridge = RBridge()
    bridge._r_available = False
    assert bridge.check_packages(["ape"]) == {"ape": False}
