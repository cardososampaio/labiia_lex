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


def test_startup_about_and_help_pages_announce_current_version() -> None:
    root = Path(__file__).resolve().parents[1]
    main_window = (root / "src" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert 'text=f"Versão {APP_VERSION} — Análise Textual Avançada"' in main_window
    assert 'f"<labiia_lex> {APP_VERSION}' in main_window

    help_dir = root / "docs" / "help"
    for page in help_dir.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "v1.10.1" in text, page.name

    license_text = (root / "license.txt").read_text(encoding="utf-8")
    assert "<labiia_lex> 1.10.1" in license_text

    installer_script = (root / "installer" / "inno" / "LabiiaLex.iss").read_text(encoding="utf-8")
    assert '/DAppVersion="1.10.1"' in installer_script

