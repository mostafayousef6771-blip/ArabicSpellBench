from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

# Arabic Unicode ranges:
# - Basic Arabic: U+0600..U+06FF
# - Arabic Supplement: U+0750..U+077F
# - Arabic Extended-A: U+08A0..U+08FF
# - Arabic Presentation Forms-A/B: U+FB50..U+FDFF, U+FE70..U+FEFF
ARABIC_LETTER_RE = re.compile(
    r"[\u0621-\u064A\u066E-\u066F\u0671-\u06D3\u06D5\u0750-\u077F\u08A0-\u08FF]"
)

# Tashkeel & Quranic annotation diacritics
ARABIC_DIACRITICS_RE = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E4\u06E7-\u06E8\u06EA-\u06ED]"
)

# Tatweel / Kashida
TATWEEL_CHAR = "\u0640"

# Alef variants -> bare Alef ا (U+0627)
ALEF_VARIANTS_TRANS = str.maketrans({
    "\u0622": "\u0627",  # آ -> ا
    "\u0623": "\u0627",  # أ -> ا
    "\u0625": "\u0627",  # إ -> ا
    "\u0671": "\u0627",  # ٱ -> ا
})

# Alef Maksura ى (U+0649) -> Ya ي (U+064A)
YA_MAKSURA_TRANS = str.maketrans({
    "\u0649": "\u064A",
})

# Ta Marbuta ة (U+0629) -> Ha ه (U+0647)
TA_MARBUTA_TRANS = str.maketrans({
    "\u0629": "\u0647",
})

WHITESPACE_COLLAPSE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class NormalizationOptions:
    """Pure-Python representation of ArabicNormalizationProfile."""

    unicode_normalization: Optional[str] = "NFC"
    normalize_alif: bool = False
    normalize_alif_maqsura: bool = False
    normalize_ta_marbuta: bool = False
    strip_diacritics: bool = False
    strip_tatweel: bool = True
    normalize_whitespace: bool = True


def contains_arabic_letters(text: str) -> bool:
    """Return True if the string contains at least one Arabic letter codepoint."""
    return bool(ARABIC_LETTER_RE.search(text))


def normalize_arabic_text(text: str, options: NormalizationOptions) -> str:
    """
    Apply explicit, reproducible Arabic orthographic transformations.
    Never mutates the caller's original string; returns a new normalized string.
    """
    result = text

    if options.unicode_normalization in ("NFC", "NFKC", "NFD", "NFKD"):
        result = unicodedata.normalize(options.unicode_normalization, result)

    if options.strip_tatweel:
        result = result.replace(TATWEEL_CHAR, "")

    if options.strip_diacritics:
        result = ARABIC_DIACRITICS_RE.sub("", result)

    if options.normalize_alif:
        result = result.translate(ALEF_VARIANTS_TRANS)

    if options.normalize_alif_maqsura:
        result = result.translate(YA_MAKSURA_TRANS)

    if options.normalize_ta_marbuta:
        result = result.translate(TA_MARBUTA_TRANS)

    if options.normalize_whitespace:
        result = WHITESPACE_COLLAPSE_RE.sub(" ", result).strip()

    return result
