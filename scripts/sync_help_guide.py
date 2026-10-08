"""Atualiza o "Guia de cada teste" nas páginas de ajuda a partir de src/core/analysis_guide.py.

Uso: venv\\Scripts\\python.exe scripts\\sync_help_guide.py
Reescreve só o trecho entre <!-- guia:inicio --> e <!-- guia:fim --> de
docs/help/analises.html e docs/help/matriz.html.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.analysis_guide import sync_help_page  # noqa: E402

PAGES = {"analises": ROOT / "docs" / "help" / "analises.html", "matriz": ROOT / "docs" / "help" / "matriz.html"}


def main() -> int:
    for page, path in PAGES.items():
        raw = path.read_bytes()
        crlf = b"\r\n" in raw
        text = raw.decode("utf-8").replace("\r\n", "\n")
        updated = sync_help_page(text, page)
        if crlf:
            updated = updated.replace("\n", "\r\n")
        if updated.encode("utf-8") != raw:
            path.write_bytes(updated.encode("utf-8"))
            print(f"atualizado: {path.relative_to(ROOT)}")
        else:
            print(f"sem mudanças: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
