from __future__ import annotations

from pathlib import Path

import pytest

from src.analysis.chd_reinert import CHDAnalysis, CHDAnalysisError
from src.core.r_executor import RTimeoutError


def test_timeout_is_positive_and_finite(tmp_path):
    analysis = CHDAnalysis.__new__(CHDAnalysis)
    analysis.output_dir = Path(tmp_path)
    analysis.DEFAULT_PARAMS = CHDAnalysis.DEFAULT_PARAMS
    assert analysis._resolve_timeout({"timeout_seconds": 12}) == 12.0
    assert analysis._resolve_timeout({"timeout_seconds": 0}) == 600.0
    assert analysis._resolve_timeout({"timeout_seconds": "bad"}) == 600.0


def test_execute_script_uses_configured_timeout_and_categories(tmp_path):
    class Executor:
        def __init__(self):
            self.timeout = None

        def execute(self, **kwargs):
            self.timeout = kwargs["timeout"]
            raise RTimeoutError("timed out")

    analysis = CHDAnalysis.__new__(CHDAnalysis)
    analysis.output_dir = Path(tmp_path)
    analysis.r_executor = Executor()
    analysis.DEFAULT_PARAMS = CHDAnalysis.DEFAULT_PARAMS
    with pytest.raises(CHDAnalysisError) as error:
        analysis._execute_script(tmp_path / "script.R", timeout=17)
    assert analysis.r_executor.timeout == 17.0
    assert error.value.category == "resources"


def test_progress_callback_receives_clamped_values(tmp_path):
    events = []
    analysis = CHDAnalysis.__new__(CHDAnalysis)
    analysis.output_dir = Path(tmp_path)
    analysis.DEFAULT_PARAMS = CHDAnalysis.DEFAULT_PARAMS
    analysis.progress_callback = lambda value, message: events.append((value, message))
    analysis._logger = type("Logger", (), {"debug": lambda *args, **kwargs: None})()
    analysis._emit_progress(-4, "start")
    analysis._emit_progress(140, "done")
    assert events == [(0, "start"), (100, "done")]
