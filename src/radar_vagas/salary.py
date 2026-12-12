"""Lê o texto de salário que vem no anúncio. A nota só olha se há número."""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar_vagas.textutil import fold

_NUMBER = re.compile(r"(\d+(?:[.,]\d+)*)(?:\s*([kKmM]))?")


@dataclass(frozen=True)
class Salary:
    text: str | None
    min_value: float | None
    max_value: float | None
    currency: str | None
    period: str | None


def parse_salary(text: str | None) -> Salary:
    cleaned = (text or "").strip()
    if not cleaned:
        return Salary(None, None, None, None, None)

    currency = _currency(cleaned)
    period = _period(cleaned)
    values = [_to_float(token, suffix) for token, suffix in _NUMBER.findall(cleaned)]
    if not values:
        return Salary(cleaned, None, None, currency, period)

    low = min(values)
    high = max(values)
    if period == "unknown" and currency == "BRL":
        # No Brasil o anúncio costuma falar o valor mensal quando não diz o período.
        period = "month"
    elif period == "unknown" and any(suffix for _, suffix in _NUMBER.findall(cleaned)):
        period = "year"
    return Salary(cleaned, low, high, currency, period)


def _currency(text: str) -> str | None:
    upper = text.upper()
    if "R$" in text or re.search(r"\bBRL\b", upper):
        return "BRL"
    if "€" in text or re.search(r"\bEUR\b", upper):
        return "EUR"
    if "£" in text or re.search(r"\bGBP\b", upper):
        return "GBP"
    if "$" in text or re.search(r"\bUSD\b", upper):
        return "USD"
    return None


def _period(text: str) -> str:
    folded = fold(text)
    if re.search(r"\b(hour|hora|hourly)\b", folded):
        return "hour"
    if re.search(r"\b(month|monthly|mes|mensal)\b", folded):
        return "month"
    if re.search(r"\b(year|yearly|annual|ano|anual)\b", folded):
        return "year"
    return "unknown"


def _to_float(token: str, suffix: str | None) -> float:
    if "," in token and "." in token:
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "," in token:
        left, right = token.split(",", 1)
        if len(right) == 3 and right.isdigit():
            token = left + right
        else:
            token = left + "." + right
    elif token.count(".") > 1:
        token = token.replace(".", "")
    elif "." in token:
        left, right = token.split(".", 1)
        if len(right) == 3 and right.isdigit():
            token = left + right

    value = float(token)
    if suffix:
        factor = {"k": 1_000, "m": 1_000_000}[suffix.lower()]
        value *= factor
    return value
