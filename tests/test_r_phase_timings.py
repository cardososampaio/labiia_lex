from __future__ import annotations

from src.core.r_script_generator import RScriptGenerator


PHASES = ("classification", "division_search", "reallocation", "postprocessing", "afc", "presentation")


def test_native_chd_script_contains_phase_timing_artifact_and_all_phases(tmp_path):
    script = RScriptGenerator().generate_chd_native_script({"pathout": str(tmp_path)})
    assert '"phase_timings.csv"' in script
    for phase in PHASES:
        assert f'"{phase}"' in script
    assert "write.csv(.lexi_phase_rows" in script


def test_reinert_profile_script_contains_phase_timing_artifact(tmp_path):
    script = RScriptGenerator().generate_chd_reinert_profiles_script({"pathout": str(tmp_path)})
    assert '"phase_timings.csv"' in script
    assert '"postprocessing"' in script
    assert '"afc"' in script
    assert "write.csv(.lexi_phase_rows" in script
