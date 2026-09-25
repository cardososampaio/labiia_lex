"""E037 characterization tests for cursor-based UCE segmentation."""

from __future__ import annotations

from src.core.corpus import Corpus


def _legacy_segment(corpus: Corpus, text: str) -> list[str]:
    """Reference implementation of the pre-E037 slicing loop."""
    if corpus._uce_method == 1:
        txt = " ".join(str(text or "").split())
        if not txt:
            return []
        punctuation = (
            [" ", ""]
            if bool(corpus.parametres.get("keep_ponct", False))
            else [" ", ".", "£$£", ";", "?", "!", ",", ":", ""]
        )
        prepared = corpus._prep_txt(txt)
        out: list[str] = []
        max_len = int(corpus._uce_size) + 15
        opt_len = int(corpus._uce_size)
        found, segment, remainder = corpus._decouper(prepared, max_len, opt_len)
        while found:
            value = " ".join(item for item in segment if item not in punctuation).strip()
            if value:
                out.append(value)
            found, segment, remainder = corpus._decouper(remainder, max_len, opt_len)
        value = " ".join(item for item in segment if item not in punctuation).strip()
        if value:
            out.append(value)
        return out

    segments: list[str] = []
    prepared = corpus._prep_txt(text)
    maximum = int(corpus._uce_size * 1.5)
    optimal = corpus._uce_size
    while prepared:
        if corpus._uce_method == 0:
            if len(prepared) <= maximum:
                segments.append(prepared.rstrip("$").strip())
                break
        else:
            if len(prepared) <= maximum:
                value = " ".join(prepared).rstrip("$").strip()
                if value:
                    segments.append(value)
                break
        found, segment, remainder = corpus._decouper(prepared, maximum, optimal)
        if found:
            value = segment.strip() if corpus._uce_method == 0 else " ".join(segment).strip()
            if value and value != "$":
                segments.append(value)
            prepared = remainder
        else:
            value = prepared.rstrip("$").strip() if corpus._uce_method == 0 else " ".join(prepared).rstrip("$").strip()
            if value:
                segments.append(value)
            break
    return segments


def test_word_cursor_matches_previous_slicing_algorithm() -> None:
    texts = [
        "Primeiro período. Segundo período, com vírgula; e uma parte final! " * 5,
        "palavra " * 70,
        "A: B? C! D; E, F. " * 8,
    ]
    for keep_punctuation in (False, True):
        for text in texts:
            corpus = Corpus({"ucemethod": 1, "ucesize": 10, "keep_ponct": keep_punctuation})
            assert corpus.segment_text(text) == _legacy_segment(corpus, text)


def test_character_cursor_matches_previous_slicing_algorithm() -> None:
    texts = [
        "Primeiro período. Segundo período, com vírgula; e uma parte final! " * 8,
        "palavra " * 120,
        "A: B? C! D; E, F. " * 20,
    ]
    for text in texts:
        corpus = Corpus({"ucemethod": 0, "ucesize": 50})
        assert corpus.segment_text(text) == _legacy_segment(corpus, text)
