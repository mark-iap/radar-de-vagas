"""Texto dobrado (sem acento, minúsculo) para comparar palavras-chave."""

from __future__ import annotations

import re
import unicodedata


def fold(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    without_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return without_accents.lower()


def contains_keyword(text: str, keyword: str) -> bool:
    """Casa a palavra ou frase inteira, não um pedaço no meio de outra palavra."""
    needle = fold(keyword).strip()
    if not needle:
        return False
    pattern = r"\b" + re.escape(needle).replace(r"\ ", r"\s+") + r"\b"
    return re.search(pattern, fold(text)) is not None


def contains_any(text: str, keywords: list[str] | tuple[str, ...]) -> bool:
    return any(contains_keyword(text, keyword) for keyword in keywords)
