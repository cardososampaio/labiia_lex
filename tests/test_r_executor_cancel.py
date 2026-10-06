from __future__ import annotations

import subprocess
import threading

import pytest


def test_r_executor_kills_running_process_when_cancelled(monkeypatch, tmp_path):
    import src.core.r_executor as r_executor_module
    from src.core.r_executor import RExecutionCancelledError, RExecutor

    cancel_event = threading.Event()

    class _Process:
        killed = False
        communicate_calls = 0

        def communicate(self, timeout=None):
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                cancel_event.set()
                raise subprocess.TimeoutExpired("Rscript", timeout)
            return "", ""

        def kill(self):
            self.killed = True

    process = _Process()
    monkeypatch.setattr(r_executor_module.subprocess, "Popen", lambda *args, **kwargs: process)

    executor = RExecutor.__new__(RExecutor)
    executor.r_path = "Rscript"
    executor._build_r_env = lambda: {}
    script = tmp_path / "noop.R"
    script.write_text("", encoding="utf-8")

    with pytest.raises(RExecutionCancelledError):
        executor.execute_with_args(
            str(script),
            timeout=None,
            cancel_event=cancel_event,
        )

    assert process.killed
    assert process.communicate_calls == 2
