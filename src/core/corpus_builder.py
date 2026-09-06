"""UI-free adapter for the application's existing IRaMuTeQ text parser."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tempfile
import os
from types import SimpleNamespace
from typing import Any

from .corpus import Corpus


_KEEP_CARACT = "^a-zA-Z0-9àÀâÂäÄáÁåÅãéÉèÈêÊëËìÌîÎïÏíÍóÓòÒôÔöÖõÕøØùÙûÛüÜúÚçÇßœŒ’ñÑ.:,;!?'_-"


@dataclass
class BuiltCorpus:
    """A parsed corpus and its private SQLite backing file."""

    corpus: Corpus
    db_path: Path

    def close(self) -> None:
        self.corpus.close()
        try:
            self.db_path.unlink(missing_ok=True)
        except OSError:
            pass

    def __enter__(self) -> Corpus:
        return self.corpus

    def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
        self.close()


class CorpusBuilder:
    """Build a corpus with the same parser used by ``MainWindow``.

    The UI class is imported only when ``build`` is called, and no Tk window
    is instantiated.  This preserves the active scientific parser while making
    the operation callable from a future worker process.
    """

    def __init__(self, *, lexicon: Any = None, uce_size: int = 40, strict: bool = True) -> None:
        self.lexicon = lexicon
        self.uce_size = max(20, min(200, int(uce_size)))
        self.strict = bool(strict)

    def build(self, text: str, *, remove_numbers: bool = False) -> BuiltCorpus:
        if not isinstance(text, str):
            raise TypeError("text must be str")
        fd, raw_path = tempfile.mkstemp(prefix="labiialex_corpus_", suffix=".db")
        os.close(fd)
        Path(raw_path).unlink(missing_ok=True)
        db_path = Path(raw_path)
        params = {
            "ucemethod": 1,
            "ucesize": self.uce_size,
            "charact": True,
            "expressions": 1,
            "keep_caract": _KEEP_CARACT,
            "prefer_portuguese_br": False,
            "analysis_mode": "strict" if self.strict else "legacy",
            "strict_iramuteq_clone": self.strict,
        }
        corpus = Corpus(parametres=params, lexicon=self.lexicon)
        corpus.connect(db_path)
        harness = SimpleNamespace(corpus=corpus, _loaded_lexicon=self.lexicon, config=None)
        try:
            from ..ui.main_window import MainWindow

            MainWindow._build_corpus_from_text(harness, text, remove_numbers=remove_numbers)
        except Exception:
            corpus.close()
            db_path.unlink(missing_ok=True)
            raise
        return BuiltCorpus(corpus=corpus, db_path=db_path)


__all__ = ["BuiltCorpus", "CorpusBuilder"]
