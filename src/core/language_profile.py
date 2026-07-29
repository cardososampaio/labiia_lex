"""Canonical language registry shared across the analysis pipeline.

Single source of truth for turning any language string a caller might pass
(a full name, an ISO code, a regional locale tag) into one of the codes the
pipeline actually branches on.

Every consumer that previously hardcoded Portuguese-only behavior threads an
optional ``language`` parameter defaulting to ``"pt"``, so omitting it
reproduces the historical behavior exactly.
"""

from __future__ import annotations

from typing import Any, Dict, Optional


class UnsupportedLanguageError(ValueError):
    """Raised at entry points that must reject unknown language codes."""


# Canonical short codes the pipeline branches on.
SUPPORTED_LANGUAGES = ("pt", "en", "es", "fr")

# Every alias a caller might realistically pass, mapped to a canonical code.
# All Latin-American Spanish variants (es_AR, es_MX, es_CO, ...) intentionally
# collapse to "es": this version ships one pan-Hispanic lexicon + stopword
# list. Adding per-country overlays later needs no change here -- the regional
# code keeps normalizing to "es" and the overlay resolves separately.
_LANGUAGE_ALIASES: Dict[str, str] = {
    "pt": "pt", "portuguese": "pt", "portugues": "pt",
    "pt_br": "pt", "pt_pt": "pt",
    "en": "en", "english": "en", "ingles": "en",
    "en_us": "en", "en_gb": "en",
    "es": "es", "espanol": "es", "spanish": "es", "espanhol": "es",
    "es_419": "es", "es_ar": "es", "es_mx": "es", "es_co": "es",
    "es_cl": "es", "es_pe": "es", "es_es": "es", "es_uy": "es",
    "es_ve": "es", "es_bo": "es", "es_py": "es", "es_ec": "es",
    "es_cr": "es", "es_cu": "es", "es_do": "es", "es_gt": "es",
    "es_hn": "es", "es_ni": "es", "es_pa": "es", "es_pr": "es",
    "es_sv": "es",
    "fr": "fr", "french": "fr", "francais": "fr", "frances": "fr",
    "fr_fr": "fr",
}

# Maps the stem of a dictionaries/lexique_*.txt filename back to a language
# code, so a corpus's analysis language can be derived from whichever lexicon
# it already has loaded, without adding a new persisted field to Corpus.
LEXICON_STEM_TO_LANGUAGE: Dict[str, str] = {
    "lexique_pt": "pt",
    "lexique_en": "en",
    "lexique_sp": "es",
    "lexique_fr": "fr",
}


def normalize_language(
    value: Optional[Any],
    *,
    default: str = "pt",
    strict: bool = False,
) -> str:
    """Return one of SUPPORTED_LANGUAGES for any accepted alias.

    Empty/``None`` input resolves to ``default`` -- this is what makes every
    pre-existing call site (which never passed a language) keep working
    unchanged.

    A non-empty but unrecognized value raises ``UnsupportedLanguageError``
    when ``strict=True``; this is used only at user-facing entry points that
    must not silently fall back to Portuguese. With ``strict=False`` (the
    default) an unrecognized value also falls back to ``default``.
    """
    key = str(value or "").strip().lower().replace("-", "_")
    if not key:
        return default
    canonical = _LANGUAGE_ALIASES.get(key)
    if canonical is None:
        if strict:
            raise UnsupportedLanguageError(
                f"Idioma nao suportado: {value!r}. "
                f"Use um destes: {', '.join(SUPPORTED_LANGUAGES)}."
            )
        return default
    return canonical


def get_corpus_language(corpus: Any) -> str:
    """Derive a corpus's analysis language from its loaded lexicon.

    Falls back to 'pt' when the corpus has no lexicon or an unrecognized one,
    matching every corpus built before multilingual support existed.
    """
    lexicon = getattr(corpus, "lexicon", None)
    stem = str(getattr(lexicon, "_language_key", "") or "").lower()
    return LEXICON_STEM_TO_LANGUAGE.get(stem, "pt")
