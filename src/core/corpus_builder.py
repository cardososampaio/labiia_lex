"""UI-free corpus construction and the application's IRaMuTeQ text parser."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import logging
import os
import re
import tempfile
from typing import Any, List, Optional, Tuple

from .corpus import Corpus, CorpusError, decouperlist
from .lexicon import resolve_expression_path
from .text_codec import normalize_literal_escapes


log = logging.getLogger(__name__)


_KEEP_CARACT = "^a-zA-Z0-9àÀâÂäÄáÁåÅãéÉèÈêÊëËìÌîÎïÏíÍóÓòÒôÔöÖõÕøØùÙûÛüÜúÚçÇßœŒ’ñÑ.:,;!?'_-"


def build_corpus_from_text(
    corpus: Corpus,
    text: str,
    strict: bool,
    *,
    remove_numbers: bool = False,
) -> None:
    """Populate ``corpus`` using the active IRaMuTeQ-compatible parser.

    ``strict`` is explicit so callers outside the UI cannot accidentally fall
    back to a window configuration object.  The algorithm is intentionally
    kept equivalent to ``MainWindow._build_corpus_from_text``.
    """
    strict_mode = bool(strict)

    # Literal escape sequences from extraction ("palavra\npalavra") would lose
    # the backslash in the strict character filter and glue an "n" to the next
    # word, so they are decoded before parsing.
    text = normalize_literal_escapes(text)

    lines = text.split("\n")
    current_uci = None
    current_txt_lines: List[str] = []
    para_counter = -1  # IRaMuTeQ para_id is global across corpus.
    strict_keep_default = _KEEP_CARACT
    strict_keep_caract = str(
        corpus.parametres.get("keep_caract", strict_keep_default)
    ).strip()
    if strict_keep_caract and not strict_keep_caract.startswith("^"):
        strict_keep_caract = f"^{strict_keep_caract}"
    strict_charact_pattern: Optional[str] = None
    if strict_keep_caract:
        strict_charact_pattern = f"[{strict_keep_caract}]+"
    strict_expression_pairs: List[Tuple[str, str]] = []
    if strict_mode and bool(corpus.parametres.get("expressions", 1)):
        lexicon = getattr(corpus, "lexicon", None)
        if lexicon is not None:
            language_key = str(getattr(lexicon, "_language_key", "") or "portuguese")
            exp_path = resolve_expression_path(language_key)
            expressions_map = lexicon.load_expressions(exp_path)
            if expressions_map:
                strict_expression_pairs = sorted(
                    expressions_map.items(),
                    key=lambda item: len(item[0]),
                    reverse=True,
                )

    # Corpus-wide reference for the fused-prefix repair: a "n"-glued token is
    # only de-fused when its remainder already appears as an independent form.
    strict_lexicon = getattr(corpus, "lexicon", None)
    reference_tokens: set[str] = set()
    if strict_lexicon is not None:
        reference_tokens = strict_lexicon.collect_reference_tokens(text)

    def _strict_clean_chunk(chunk_text: str) -> str:
        txt = str(chunk_text or "")

        # buildcleans/dolower
        txt = txt.lower()

        # buildcleans/firstclean
        txt = txt.replace("’", "'").replace("œ", "oe")
        txt = (
            txt.replace("...", " £$£ ")
            .replace("?", " ? ")
            .replace(".", " . ")
            .replace("!", " ! ")
            .replace(",", " , ")
            .replace(";", " ; ")
            .replace(":", " : ")
            .replace("…", " £$£ ")
        )

        # buildcleans/docharact using keep_caract semantics from IRaMuTeQ:
        # list_keep = "[" + keep_caract + "]+" then re.sub(list_keep, " ", txt)
        if strict_charact_pattern:
            try:
                txt = re.sub(strict_charact_pattern, " ", txt)
            except re.error:
                # fallback to known-safe default regex used in strict mode
                safe_keep = strict_keep_default
                txt = re.sub(f"[{safe_keep}]+", " ", txt)

        # buildcleans/make_expression
        for source, target in strict_expression_pairs:
            if source and source in txt:
                txt = txt.replace(source, target)

        # buildcleans/doapos + buildcleans/dotiret
        txt = txt.replace("'", " ")
        txt = txt.replace("-", " ")

        txt = " ".join(txt.split())
        return txt

    def _strict_make_uces(chunk_text: str) -> List[str]:
        cleaned = _strict_clean_chunk(chunk_text)
        if not cleaned:
            return []
        prepared = cleaned.split() + ["$"]
        ucesize = max(1, int(corpus.parametres.get("ucesize", 40)))
        max_len = ucesize + 15
        ponctuation_espace = (
            [" ", ""]
            if bool(corpus.parametres.get("keep_ponct", False))
            else [" ", ".", "£$£", ";", "?", "!", ",", ":", ""]
        )
        out: List[str] = []
        found, texte_uce, suite = decouperlist(prepared, max_len, ucesize)
        while found:
            uce = " ".join([val for val in texte_uce if val not in ponctuation_espace]).strip()
            if uce:
                out.append(uce)
            found, texte_uce, suite = decouperlist(suite, max_len, ucesize)
        uce = " ".join([val for val in texte_uce if val not in ponctuation_espace]).strip()
        if uce:
            out.append(uce)
        return out

    def _repair_fused_tokens(segment: str) -> str:
        """De-fuse ``n``-prefixed artifacts left by escaped line breaks.

        Uses the corpus lexicon when it is available; without one the segment
        is returned untouched, keeping the strict parser dependency-free.
        """
        lexicon = getattr(corpus, "lexicon", None)
        if lexicon is None or "n" not in segment.lower():
            return segment
        try:
            repaired, _replacements = lexicon.repair_fused_n_prefix(
                segment,
                reference_tokens=reference_tokens,
            )
        except Exception:
            log.debug("Falha ao reparar prefixos n colados no parser strict.", exc_info=True)
            return segment
        return repaired

    def _is_numeric_noise_token(token: str) -> bool:
        """Remove residual token noise from PDF/OCR when number cleanup is enabled."""
        tok = str(token or "").strip().lower()
        if not tok:
            return True
        if re.search(r"\d", tok):
            return True
        if re.fullmatch(r"[ivxlcdm]{1,6}", tok):
            return True
        if len(tok) <= 1:
            return True
        if len(tok) <= 2 and tok not in {"ia", "ai", "uf", "br", "pt"}:
            return True
        return False

    def _flush_current_txt() -> None:
        nonlocal para_counter, current_txt_lines, current_uci
        if current_uci is None or not current_txt_lines:
            current_txt_lines = []
            return

        para_text = " ".join(current_txt_lines).strip()
        current_txt_lines = []
        if not para_text:
            return

        if strict_mode:
            if not current_uci.paras:
                para_counter += 1
            para_id = para_counter
            segments = _strict_make_uces(para_text)
            for segment in segments:
                segment = _repair_fused_tokens(segment)
                uce = corpus.add_uce(current_uci.ident, para_id, segment)
                for token in segment.split():
                    if remove_numbers and _is_numeric_noise_token(token):
                        continue
                    corpus.add_word(token, uce_id=uce.ident)
            return

        # Legacy parser keeps historical behavior.
        segments = corpus.segment_text(para_text)
        if not segments:
            segments = [para_text]
        for segment in segments:
            seg = segment.strip()
            if not seg:
                continue
            para_counter += 1
            uce = corpus.add_uce(current_uci.ident, para_counter, seg)
            for token in re.findall(r"\b[a-zA-ZÀ-ÿ]+(?:_[a-zA-ZÀ-ÿ]+)*\b", seg.lower()):
                if remove_numbers and _is_numeric_noise_token(token):
                    continue
                if len(token) > 2:
                    corpus.add_word(token, uce_id=uce.ident)

    for raw_line in lines:
        line = raw_line.strip()
        if line.startswith("****"):
            _flush_current_txt()
            current_uci = corpus.add_uci(line)
            log.debug("Nova UCI identificada: %s", line)
            continue

        if line.startswith("-*") and current_uci is not None:
            _flush_current_txt()
            para_counter += 1
            current_uci.paras.append(line.split()[0])
            continue

        if line and current_uci is not None:
            current_txt_lines.append(line)

    _flush_current_txt()

    if len(corpus.ucis) == 0:
        current_uci = corpus.add_uci("**** *doc_1")
        current_txt_lines = [line.strip() for line in lines if line.strip()]
        _flush_current_txt()
    log.info(
        "Construcao do corpus concluida: %s UCIs, %s UCEs, %s formas",
        corpus.getucinb(),
        corpus.getucenb(),
        corpus.getwordnb(),
    )


@dataclass
class BuiltCorpus:
    """A parsed corpus and its private SQLite backing file."""

    corpus: Corpus
    db_path: Path

    def close(self) -> None:
        close_error: Optional[Exception] = None
        try:
            self.corpus.close()
        except Exception as exc:
            close_error = exc
        try:
            self.db_path.unlink(missing_ok=True)
        except OSError as exc:
            if close_error is None:
                raise
            log.error("Falha ao remover SQLite apos falha ao fechar corpus: %s", exc)
        if close_error is not None:
            raise close_error

    def __enter__(self) -> Corpus:
        return self.corpus

    def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
        self.close()


class CorpusBuilder:
    """Build a corpus without importing the UI or constructing a Tk window."""

    def __init__(
        self,
        *,
        lexicon: Any = None,
        uce_size: int = 40,
        strict: bool = True,
        prefer_portuguese_br: bool = False,
    ) -> None:
        self.lexicon = lexicon
        self.uce_size = max(20, min(200, int(uce_size or 40)))
        self.strict = bool(strict)
        self.prefer_portuguese_br = bool(prefer_portuguese_br)

    def build(self, text: str, *, remove_numbers: bool = False) -> BuiltCorpus:
        if not isinstance(text, str):
            raise TypeError("text must be str")
        fd, raw_path = tempfile.mkstemp(prefix="labiialex_corpus_", suffix=".db")
        os.close(fd)
        Path(raw_path).unlink(missing_ok=True)
        db_path = Path(raw_path)
        corpus: Optional[Corpus] = None
        try:
            if self.strict and self.lexicon is None:
                raise CorpusError(
                    what="Modo strict exige léxico português carregado.",
                    why="Não foi fornecido um léxico para lematização/gramática.",
                    how="Passe um objeto Lexicon carregado ou use strict=False para o modo legado.",
                )

            params = {
                "ucemethod": 1,
                "ucesize": self.uce_size,
                "charact": True,
                "expressions": 1,
                "keep_caract": _KEEP_CARACT,
                "prefer_portuguese_br": bool(
                    self.prefer_portuguese_br and not self.strict
                ),
                "analysis_mode": "strict" if self.strict else "legacy",
                "strict_iramuteq_clone": self.strict,
            }
            if self.lexicon is not None:
                # PDFs de duas colunas separam as metades de palavras hifenizadas
                # ("pes-" ... "quisa"); une ou descarta esses pedaços.
                from ..importers.column_fragments import repair_column_fragments

                text, fragment_repairs = repair_column_fragments(text, self.lexicon)
                if fragment_repairs:
                    log.info("%d fragmento(s) de palavra entre colunas reparado(s).", fragment_repairs)
            corpus = Corpus(parametres=params, lexicon=self.lexicon)
            corpus.connect(db_path)
            build_corpus_from_text(
                corpus,
                text,
                self.strict,
                remove_numbers=remove_numbers,
            )
        except Exception:
            if corpus is not None:
                try:
                    corpus.close()
                except Exception:
                    log.exception("Falha ao fechar corpus apos erro de construcao")
            try:
                db_path.unlink(missing_ok=True)
            except OSError:
                log.exception("Falha ao remover SQLite apos erro de construcao: %s", db_path)
            raise
        assert corpus is not None
        return BuiltCorpus(corpus=corpus, db_path=db_path)


__all__ = ["BuiltCorpus", "CorpusBuilder", "build_corpus_from_text"]
