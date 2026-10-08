"""Localização e abertura das páginas de ajuda HTML (docs/help)."""

from __future__ import annotations

import sys
import webbrowser
from pathlib import Path
from typing import List, Optional


def help_page_candidates(page_name: str) -> List[Path]:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).parent
    else:
        base_dir = Path(__file__).resolve().parents[2]
    return [
        base_dir / "docs" / "help" / f"{page_name}.html",
        base_dir / "_internal" / "docs" / "help" / f"{page_name}.html",
    ]


def resolve_help_file(page_name: str) -> Optional[Path]:
    for candidate in help_page_candidates(page_name):
        if candidate.exists():
            return candidate
    return None


def open_help_page(page_name: str, anchor: Optional[str] = None) -> bool:
    """Abre a página no navegador padrão (na seção ``anchor``, quando o navegador aceita)."""
    html_file = resolve_help_file(page_name)
    if html_file is None:
        return False
    uri = html_file.as_uri()
    if anchor:
        uri = f"{uri}#{anchor}"
    webbrowser.open(uri, new=2)
    return True


__all__ = ["help_page_candidates", "open_help_page", "resolve_help_file"]
