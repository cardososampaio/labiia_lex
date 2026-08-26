from pathlib import Path

from src.core.version import APP_VERSION, FALLBACK_VERSION


def test_app_version_matches_version_file() -> None:
    version_file = Path(__file__).resolve().parents[1] / "VERSION"
    assert version_file.exists()
    assert APP_VERSION == version_file.read_text(encoding="utf-8").strip()


def test_release_line_is_1_10_1() -> None:
    assert APP_VERSION == "1.10.1"
    assert FALLBACK_VERSION == APP_VERSION


def test_readme_announces_1_10_1() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(
        encoding="utf-8"
    )
    assert "version-1.10.1-blue" in readme
    assert "## Novidades da 1.10.1" in readme

