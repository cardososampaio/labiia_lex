"""Shared lexical stopword policy for user-facing analyses."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Dict, Iterable, Iterator, Optional, Set

from .language_profile import normalize_language
from .lexicon import Lexicon, build_stopwords_from_lexicon
from .stopword_layers import MANDATORY_EXTRA_STOPWORDS, expand_stopword_entry


CONVERSATIONAL_PT_STOPWORDS: Set[str] = {
    "acho",
    "agora",
    "ai",
    "aí",
    "além",
    "alem",
    "ali",
    "assim",
    "aqui",
    "coisa",
    "coisas",
    "comigo",
    "conosco",
    "contigo",
    "daí",
    "dai",
    "desta",
    "deste",
    "disto",
    "entao",
    "então",
    "enquanto",
    "gente",
    "hoje",
    "la",
    "lá",
    "nao",
    "não",
    "nada",
    "ne",
    "né",
    "porque",
    "pra",
    "pro",
    "sim",
    "tipo",
    "tudo",
    "vosco",
}

CONVERSATIONAL_EN_STOPWORDS: Set[str] = {
    "actually",
    "basically",
    "guys",
    "gonna",
    "gotta",
    "kinda",
    "like",
    "literally",
    "okay",
    "ok",
    "really",
    "right",
    "sorta",
    "stuff",
    "thing",
    "things",
    "uh",
    "um",
    "wanna",
    "well",
    "yeah",
}

CONVERSATIONAL_ES_STOPWORDS: Set[str] = {
    "aja",
    "ajá",
    "bueno",
    "claro",
    "cosa",
    "cosas",
    "digamos",
    "eh",
    "entonces",
    "gente",
    "mira",
    "nada",
    "osea",
    "oye",
    "pues",
    "sea",
    "tipo",
    "vale",
    "ya",
}

CONVERSATIONAL_STOPWORDS_BY_LANGUAGE: Dict[str, Set[str]] = {
    "pt": CONVERSATIONAL_PT_STOPWORDS,
    "en": CONVERSATIONAL_EN_STOPWORDS,
    "es": CONVERSATIONAL_ES_STOPWORDS,
}

_TOKEN_CHARS = re.compile(r"^[\wÀ-ÿ_-]+$", re.UNICODE)

# Siglas que devem sobreviver ao gate visual mesmo sendo curtas. Note que
# "pt" (partido), "stf" (tribunal) e "sus" (sistema de saude) sao siglas
# BRASILEIRAS: em espanhol "sus" e o possessivo "seus" e em ingles "us" e
# afins seriam ruido. Por isso a allowlist e dividida por idioma -- sem essa
# separacao, "sus" passava como conteudo em corpus espanhol.
VISUAL_ALLOWLIST_SHARED: Set[str] = {
    "ia",
    "onu",
    "openai",
    "chatgpt",
}

# REGRA: uma sigla aqui NAO pode ser palavra funcional do proprio idioma --
# senao ela sobrepoe a lista de stopwords e volta como "conteudo". O caso
# "sus" em portugues (Sistema Unico de Saude vs. possessivo espanhol) e a
# excecao deliberada, herdada do produto. Ver o teste
# test_visual_allowlist_never_rescues_a_function_word.
VISUAL_ALLOWLIST_BY_LANGUAGE: Dict[str, Set[str]] = {
    # "ia" (Inteligencia Artificial) colide com o imperfeito de "ir" em
    # portugues. Conflito preexistente e intencional do produto.
    "pt": {"pt", "stf", "sus", "stj", "tse"},
    # "un" e "us" foram REMOVIDOS: o proprio dicionario ingles os marca como
    # palavra suplementar (sw), e "us" e o pronome. Mantê-los aqui fazia o
    # pronome voltar como termo de conteudo nas nuvens e nos topicos.
    "en": {"eu", "ai"},
    "es": {"ue", "onu", "ia"},
}

# Mantido para compatibilidade com qualquer chamador que leia a constante
# antiga diretamente; o gate usa resolve_visual_allowlist().
VISUAL_ALLOWLIST: Set[str] = VISUAL_ALLOWLIST_SHARED | VISUAL_ALLOWLIST_BY_LANGUAGE["pt"]


def resolve_visual_allowlist(language: str) -> Set[str]:
    """Siglas permitidas no gate visual para o idioma informado."""
    canonical = normalize_language(language, default="pt")
    return VISUAL_ALLOWLIST_SHARED | VISUAL_ALLOWLIST_BY_LANGUAGE.get(canonical, set())

VISUAL_EXTRA_STOPWORDS: Set[str] = {
    "ainda",
    "si",
}

CHD_N_PREFIX_ARTIFACT_SUFFIXES: Set[str] = {
    "acho",
    "palestrante",
    "terminar",
    "transcrever",
    "voce",
    "voces",
}


# Ambient language for the corpus currently being analyzed. Applies to every
# gate called inside corpus_language_scope(...) that does not receive an
# explicit language=. A ContextVar (rather than a plain global) so concurrent
# analysis workers stay isolated from one another.
_ACTIVE_CORPUS_LANGUAGE: ContextVar[str] = ContextVar(
    "labiialex_active_corpus_language", default="pt"
)


@contextmanager
def corpus_language_scope(language: str) -> Iterator[str]:
    """Set the language used by stopword gates inside the block.

    IMPORTANT: open this INSIDE the thread that runs the analysis. A
    ContextVar does not propagate into threads created after the set(), and
    analyses run on worker threads (see core/analysis_executor.py).

    Usage:
        with corpus_language_scope(get_corpus_language(corpus)):
            ...  # whole analysis
    """
    canonical = normalize_language(language, default="pt")
    token = _ACTIVE_CORPUS_LANGUAGE.set(canonical)
    try:
        yield canonical
    finally:
        _ACTIVE_CORPUS_LANGUAGE.reset(token)


def active_corpus_language() -> str:
    """Current ambient language ('pt' when no scope is open)."""
    return _ACTIVE_CORPUS_LANGUAGE.get()


def _resolve_gate_language(language: Optional[str]) -> str:
    """Precedence: explicit argument > ambient scope > 'pt'."""
    if language is None:
        return _ACTIVE_CORPUS_LANGUAGE.get()
    return normalize_language(language, default="pt")


def normalize_policy_token(value: object) -> str:
    """Normalize token for policy lookup while preserving underscores."""
    return _normalize_policy_token_cached(str(value or ""))


@lru_cache(maxsize=262144)
def _normalize_policy_token_cached(raw: str) -> str:
    # Chamado por ocorrencia de token nas analises; o cache troca trabalho
    # por ocorrencia por trabalho por tipo.
    text = raw.strip().lower()
    if not text:
        return ""
    text = text.strip(".,;:!?\"'()[]{}<>|/\\")
    text = re.sub(r"\s+", " ", text)
    return text


def fold_policy_token(value: object) -> str:
    """Accent-fold normalized token for accent-insensitive comparisons."""
    return _fold_policy_token_cached(str(value or ""))


@lru_cache(maxsize=262144)
def _fold_policy_token_cached(raw: str) -> str:
    normalized = _normalize_policy_token_cached(raw)
    if not normalized:
        return ""
    decomposed = unicodedata.normalize("NFD", normalized)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


@lru_cache(maxsize=8)
def default_stopwords(language: str = "pt") -> frozenset[str]:
    """Return the bundled stopwords for `language` plus conversational noise.

    Calling with no argument reproduces the exact Portuguese set this
    function always returned before multilingual support was added.
    """
    canonical = normalize_language(language, default="pt")
    words: Set[str] = set()
    for token in build_stopwords_from_lexicon(canonical):
        words.add(normalize_policy_token(token))
        words.add(fold_policy_token(token))
    conversational = CONVERSATIONAL_STOPWORDS_BY_LANGUAGE.get(
        canonical, CONVERSATIONAL_PT_STOPWORDS
    )
    for token in MANDATORY_EXTRA_STOPWORDS | conversational:
        for expanded in expand_stopword_entry(token):
            words.add(normalize_policy_token(expanded))
            words.add(fold_policy_token(expanded))
    return frozenset(word for word in words if word)


def resolve_stopword_policy_for_language(language: str) -> str:
    """Pick the TextProcessor stopword_policy matching a corpus language.

    Portuguese keeps the exact "aggressive_pt" behavior (zero regression risk
    for the overwhelming majority of existing corpora). Every other supported
    language routes to the generalized "aggressive_lexicon" policy.
    """
    canonical = normalize_language(language, default="pt")
    return "aggressive_pt" if canonical == "pt" else "aggressive_lexicon"


def expand_extra_stopwords(values: Optional[Iterable[object]]) -> Set[str]:
    """Normalize custom stopwords using the same policy as built-ins."""
    return set(_expanded_extra_stopwords(values))


def _expanded_extra_stopwords(values: Optional[Iterable[object]]) -> frozenset[str]:
    # O resultado so depende do conjunto de entradas; os gates chamam isto por
    # token com a mesma lista, entao a expansao fica em cache.
    if not values:
        return frozenset()
    return _expand_extra_stopwords_cached(frozenset(str(value) for value in values))


@lru_cache(maxsize=64)
def _expand_extra_stopwords_cached(values: frozenset[str]) -> frozenset[str]:
    words: Set[str] = set()
    for value in values:
        for expanded in expand_stopword_entry(value):
            words.add(normalize_policy_token(expanded))
            words.add(fold_policy_token(expanded))
    return frozenset(word for word in words if word)


# Ruído que não é vocabulário e deve ser ignorado como stopword em todas as
# análises: algarismos romanos de incisos/capítulos ("ii", "iv", "xii"),
# misturas de letra e dígito vindas de ordinais e de URLs com acento
# codificado ("1o", "a7", "c3", "a3o" de "%C3%A7%C3%A3o") e fragmentos de
# endereço web. Números puros seguem a opção "remover números".
_ROMAN_NUMERAL = re.compile(
    r"^(?=[ivxlcdm]{2,}$)m{0,4}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})$"
)
_LETTER_DIGIT_MIX = re.compile(r"^(?=.*\d)(?=.*[^\W\d_])[\w]+$")
WEB_FRAGMENT_STOPWORDS = frozenset({
    "br", "org", "gov", "edu", "com", "net", "www", "http", "https",
    "html", "htm", "php", "pdf", "url", "file", "mailto",
})


# Abreviações de documentos (meses, edição, identificador, citações, cargos).
# Ficam de fora as que também são palavras comuns: "mar", "dez", "art"(e).
ABBREVIATION_STOPWORDS = frozenset({
    # meses (pt/es/en)
    "jan", "fev", "feb", "abr", "apr", "mai", "jun", "jul", "ago", "aug",
    "set", "sep", "sept", "out", "oct", "nov", "dic", "ene",
    # referências e citações
    "ed", "eds", "ad", "am", "pm", "id", "ibid", "ibidem", "etc", "vs", "cf",
    "pp", "op", "cit", "vol", "num", "cap", "pag", "pg", "fl", "fls", "obs",
    "et", "al", "doi", "isbn", "issn", "inc", "ltda", "doc", "docs",
    # cargos e endereços
    "sr", "sra", "srs", "dr", "dra", "prof", "profa", "av", "tel",
})


def is_noise_token(token: object) -> bool:
    """True para romanos, letra+dígito, fragmentos web e abreviações (ver acima)."""
    folded = fold_policy_token(token)
    if not folded:
        return False
    return bool(
        folded in WEB_FRAGMENT_STOPWORDS
        or folded in ABBREVIATION_STOPWORDS
        or _LETTER_DIGIT_MIX.match(folded)
        or _ROMAN_NUMERAL.match(folded)
    )


def is_stopword_like(
    token: object,
    *,
    extra_stopwords: Optional[Iterable[object]] = None,
    lexicon: Optional[Lexicon] = None,
    language: Optional[str] = None,
) -> bool:
    """Return True when token should be treated as functional/noise."""
    language = _resolve_gate_language(language)
    normalized = normalize_policy_token(token)
    folded = fold_policy_token(normalized)
    if not normalized:
        return True
    if is_noise_token(normalized):
        return True
    stops = default_stopwords(language)
    if normalized in stops or folded in stops:
        return True
    extras = _expanded_extra_stopwords(extra_stopwords)
    if normalized in extras or folded in extras:
        return True
    if lexicon is not None and lexicon.is_stopword(normalized):
        return True
    return False


def is_content_term(
    token: object,
    *,
    extra_stopwords: Optional[Iterable[object]] = None,
    lexicon: Optional[Lexicon] = None,
    language: Optional[str] = None,
) -> bool:
    """Conservative content-term gate for clouds, semantic maps and keyphrases."""
    language = _resolve_gate_language(language)
    normalized = normalize_policy_token(token)
    if len(normalized) <= 1:
        return False
    if not any(ch.isalpha() for ch in normalized):
        return False
    if normalized.isdigit():
        return False
    if not _TOKEN_CHARS.match(normalized):
        return False
    if is_stopword_like(
        normalized,
        extra_stopwords=extra_stopwords,
        lexicon=lexicon,
        language=language,
    ):
        return False
    return True


@lru_cache(maxsize=8)
def _visual_stopwords(language: str) -> frozenset[str]:
    """Union reused by the visual gate; rebuilt per call before."""
    return frozenset(
        default_stopwords(language)
        | {fold_policy_token(item) for item in VISUAL_EXTRA_STOPWORDS}
    )


def _visual_parts(token: str) -> list[str]:
    return [part for part in re.split(r"[_-]+", token) if part]


def is_visual_content_term(
    token: object,
    *,
    extra_stopwords: Optional[Iterable[object]] = None,
    lexicon: Optional[Lexicon] = None,
    language: Optional[str] = None,
) -> bool:
    """Strict gate for terms displayed in charts, labels and interpretation tables."""
    language = _resolve_gate_language(language)
    normalized = normalize_policy_token(token)
    folded = fold_policy_token(normalized)
    if not normalized:
        return False
    if any(ch.isdigit() for ch in normalized):
        return False
    if is_noise_token(normalized):
        return False
    allowlist = resolve_visual_allowlist(language)
    if folded in allowlist:
        return True
    if len(normalized) < 3:
        return False
    if not any(ch.isalpha() for ch in normalized):
        return False
    if not _TOKEN_CHARS.match(normalized):
        return False
    visual_stops = _visual_stopwords(language)
    if folded in visual_stops or normalized in visual_stops:
        return False
    if language == "pt" and lexicon is not None and lexicon.repair_fused_token(normalized) is not None:
        return False

    parts = _visual_parts(normalized)
    if len(parts) >= 2:
        folded_parts = [fold_policy_token(part) for part in parts]
        if not folded_parts or folded_parts[0] in visual_stops or folded_parts[-1] in visual_stops:
            return False
        content_parts = [
            part for part in folded_parts
            if part in allowlist or (len(part) >= 3 and part not in visual_stops)
        ]
        return len(content_parts) >= max(1, len(folded_parts) - 1)

    return not is_stopword_like(
        normalized,
        extra_stopwords=extra_stopwords,
        lexicon=lexicon,
        language=language,
    )


def is_chd_visual_content_term(
    token: object,
    *,
    extra_stopwords: Optional[Iterable[object]] = None,
    lexicon: Optional[Lexicon] = None,
    language: Optional[str] = None,
) -> bool:
    """Strict visual gate for CHD profiles and AFC labels."""
    canonical_language = _resolve_gate_language(language)
    normalized = normalize_policy_token(token)
    folded = fold_policy_token(normalized)
    if not is_visual_content_term(
        normalized,
        extra_stopwords=extra_stopwords,
        lexicon=lexicon,
        language=canonical_language,
    ):
        return False
    # The "n"/"nao" prefix rules below strip Portuguese transcription
    # artifacts (e.g. "naoacho" glued by the segmenter). They are Portuguese
    # morphology and must not fire on English/Spanish words such as
    # "nature" or "naciones".
    if canonical_language != "pt":
        return True
    if folded.startswith("nao") and len(folded) > 3:
        return False
    if folded.startswith("n") and len(folded) > 1:
        suffix = folded[1:]
        if len(folded) > 4 and (
            suffix in default_stopwords(canonical_language)
            or suffix in CHD_N_PREFIX_ARTIFACT_SUFFIXES
        ):
            return False
    return True
