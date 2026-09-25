"""Normalize literal escape sequences that survive text extraction.

Imported corpora frequently carry escaped line breaks (``"palavra\\npalavra"``)
instead of real ones. The corpus cleaner later strips the backslash as a
forbidden character, so the remaining ``n`` glues itself to the next word and
produces tokens such as ``npalestrante``, ``nrafael`` or ``n23``.
"""

from __future__ import annotations

import re

# Escapes that mean whitespace when they appear glued between word characters.
_GLUED_ESCAPE_PATTERN = re.compile(r"(?<=[\wÀ-ÿ])\\[nr](?=[\wÀ-ÿ])")
# A run of escapes between word characters: "\n\n" -> paragraph break.
_GLUED_ESCAPE_RUN_PATTERN = re.compile(r"(?<=[\wÀ-ÿ])[\\][nrtv](?:[\\][nrtv])+(?=[\wÀ-ÿ])")
# Isolated escapes (surrounded by real whitespace or string boundaries).
_ISOLATED_ESCAPE_PATTERN = re.compile(r"(?P<break>\\[nr])|(?P<space>\\[tfv])")
_HEX_ESCAPE_PATTERN = re.compile(r"\\(?:x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4})")


def has_literal_escape(text: str) -> bool:
    """True when `text` contains a backslash-escaped whitespace sequence."""
    return "\\" in str(text or "")


def normalize_literal_escapes(text: str) -> str:
    """Convert literal ``\\n``/``\\r``/``\\t`` escapes into real whitespace.

    Only whitespace escapes are decoded; every other backslash sequence
    (Windows paths, LaTeX macros, regex snippets) is left untouched so the
    corpus text is not rewritten beyond the reported artifact.
    """
    value = str(text or "")
    if "\\" not in value:
        return value

    # 1. Runs between word characters become a paragraph break.
    value = _GLUED_ESCAPE_RUN_PATTERN.sub("\n\n", value)
    # 2. A single escape glued between word characters becomes a space.
    value = _GLUED_ESCAPE_PATTERN.sub(" ", value)
    # 3. The remaining escapes are isolated: line-break ones become newlines,
    #    tab-like ones become plain spaces.
    value = _ISOLATED_ESCAPE_PATTERN.sub(
        lambda match: "\n" if match.group("break") else " ",
        value,
    )
    # 4. Hex escapes such as \x0a used as whitespace.
    value = _HEX_ESCAPE_PATTERN.sub(_replace_hex_whitespace, value)
    return value


def _replace_hex_whitespace(match: re.Match[str]) -> str:
    body = match.group(0)[1:]
    try:
        char = chr(int(body[1:], 16))
    except ValueError:
        return match.group(0)
    return char if char.isspace() else match.group(0)


__all__ = ["has_literal_escape", "normalize_literal_escapes"]
