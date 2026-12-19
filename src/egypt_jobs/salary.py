"""Salary parsing and currency normalisation.

Only amounts the posting actually states are parsed. Where a source gives a
structured salary field (``$170k - $200k``) that is used directly; for free-text
postings a deliberately narrow pattern set looks for an explicit salary label or
an amount followed by a period word, because "we manage a 2 million EGP budget"
is not a salary.

Everything is converted to a yearly USD figure so salaries from different
countries can share one axis. The FX table is the one fetched during collection
and cached in ``data/raw/fx/rates.json``; the conversion is therefore a
documented, reproducible approximation, not a market quote.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .config import FALLBACK_FX_PER_USD

CURRENCY_SYMBOLS = {
    "$": "USD",
    "us$": "USD",
    "€": "EUR",
    "£": "GBP",
    "egp": "EGP",
    "le": "EGP",
    "ج.م": "EGP",
    "aed": "AED",
    "sar": "SAR",
    "usd": "USD",
    "eur": "EUR",
    "gbp": "GBP",
    "cad": "CAD",
    "inr": "INR",
    "pln": "PLN",
    "php": "PHP",
}

PERIOD_MULTIPLIER = {  # to yearly
    "hour": 2080,
    "day": 260,
    "week": 52,
    "month": 12,
    "year": 1,
}

PERIOD_WORDS = {
    "hour": r"hour|hr",
    "day": r"day|daily",
    "week": r"week|weekly",
    "month": r"month|monthly|mo\b|/mo",
    "year": r"year|yearly|annual|annum|yr",
}

_NUMBER = r"(\d{1,3}(?:[,\s]\d{3})+|\d+(?:\.\d+)?)"
_K_SUFFIX = r"\s?([kK])?"
_CURRENCY_TOKEN = r"(?P<cur>US\$|USD|EUR|GBP|EGP|AED|SAR|CAD|INR|PLN|PHP|\$|€|£|ج\.م|LE)"
_PERIOD_TOKEN = r"(?:per|/|a|an)?\s*(?P<period>hour|hr|day|week|month|mo|year|yr|annum|annual|monthly|yearly)?"

RANGE_RE = re.compile(
    _CURRENCY_TOKEN
    + r"\s*"
    + _NUMBER
    + _K_SUFFIX
    + r"(?:\s*(?:-|–|to|—)\s*"
    + _CURRENCY_TOKEN.replace("?P<cur>", "?P<cur2>")
    + r"?\s*"
    + _NUMBER
    + _K_SUFFIX
    + r")?"
    + r"(?:\s*" + _PERIOD_TOKEN + r")?",
    re.IGNORECASE,
)

# Free-text fallback: "Salary: 25,000 EGP monthly", "compensation 60k USD per year"
LABELLED_RE = re.compile(
    r"(?:salary|compensation|package|pay|remuneration)\s*(?:range|is|of)?\s*[:\-]?\s*"
    + _CURRENCY_TOKEN
    + r"?\s*"
    + _NUMBER
    + _K_SUFFIX
    + r"(?:\s*(?:-|–|to)\s*"
    + _NUMBER
    + _K_SUFFIX
    + r")?"
    + r"\s*(?P<period>hour|hr|day|week|month|mo|year|yr|annum|annual|monthly|yearly|per month|per year)?",
    re.IGNORECASE,
)


@dataclass
class Salary:
    """A parsed salary, with the yearly USD equivalent when convertible."""

    min_amount: float | None
    max_amount: float | None
    currency: str | None
    period: str | None
    usd_annual_min: float | None = None
    usd_annual_max: float | None = None

    @property
    def is_present(self) -> bool:
        return self.min_amount is not None and self.currency is not None


def load_fx_rates(path: Path) -> dict[str, float]:
    """Load the cached FX table, falling back to the documented constants."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        rates = {code.upper(): float(value) for code, value in payload.get("rates", {}).items()}
        if rates.get("USD") and len(rates) > 5:
            return rates
    except (OSError, ValueError, TypeError):
        pass
    return dict(FALLBACK_FX_PER_USD)


def _to_number(raw: str, k_suffix: str | None) -> float | None:
    if raw is None:
        return None
    value = float(raw.replace(",", "").replace(" ", ""))
    if k_suffix:
        value *= 1000
    return value


def _normalise_period(text: str | None) -> str | None:
    if not text:
        return None
    value = text.lower().strip()
    if "hour" in value or value == "hr":
        return "hour"
    if "day" in value:
        return "day"
    if "week" in value:
        return "week"
    if "month" in value or value == "mo":
        return "month"
    if any(token in value for token in ("year", "yr", "annum", "annual")):
        return "year"
    return None


def _currency_from(token: str | None) -> str | None:
    if not token:
        return None
    return CURRENCY_SYMBOLS.get(token.lower().strip())


def parse_salary(raw: str | None, default_currency: str | None = None) -> Salary | None:
    """Parse a salary string such as ``$120k - $150k per year``."""
    if not raw:
        return None
    text = str(raw)
    for regex in (RANGE_RE, LABELLED_RE):
        match = regex.search(text)
        if not match:
            continue
        groups = match.groupdict()
        currency = _currency_from(groups.get("cur")) or _currency_from(groups.get("cur2")) or default_currency
        numbers = [g for g in match.groups() if g and re.fullmatch(r"[\d,.\s]+", g)]
        if not numbers or currency is None:
            continue
        amounts: list[float] = []
        ks = [g for g in match.groups() if g and re.fullmatch(r"[kK]", g)]
        for index, number in enumerate(numbers[:2]):
            amount = _to_number(number, ks[index] if index < len(ks) else None)
            if amount is not None:
                amounts.append(amount)
        if not amounts:
            continue
        # Guard against parsing a year ("2026") or an ID as a salary.
        if max(amounts) < 100 and _normalise_period(groups.get("period")) is None:
            continue
        period = _normalise_period(groups.get("period")) or ("year" if max(amounts) >= 1000 else None)
        return Salary(
            min_amount=min(amounts),
            max_amount=max(amounts),
            currency=currency,
            period=period,
        )
    return None


def annualise(amount: float | None, period: str | None) -> float | None:
    """Convert an amount to a yearly figure."""
    if amount is None:
        return None
    if period is None:
        period = "year"
    multiplier = PERIOD_MULTIPLIER.get(period)
    if multiplier is None:
        return None
    return amount * multiplier


def to_usd(amount: float | None, currency: str | None, rates: dict[str, float]) -> float | None:
    """Convert an amount in ``currency`` to USD using a per-USD rate table."""
    if amount is None or currency is None:
        return None
    rate = rates.get(currency.upper())
    if not rate:
        return None
    return amount / rate


def enrich_salary(
    raw: str | None,
    rates: dict[str, float],
    description: str | None = None,
    default_currency: str | None = None,
) -> dict:
    """Parse a salary from the salary field, then (cautiously) from the text.

    Returns a dict of columns ready for the tidy dataset. ``salary_source``
    records which of the two produced the number, so the report can state how
    many salaries were read out of prose rather than a structured field.
    """
    parsed = parse_salary(raw, default_currency)
    source = "field"
    if parsed is None and description:
        parsed = parse_salary(description, default_currency)
        source = "description"
    if parsed is None:
        return {
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": None,
            "salary_usd_annual_min": None,
            "salary_usd_annual_max": None,
            "salary_source": None,
        }
    annual_min = annualise(parsed.min_amount, parsed.period)
    annual_max = annualise(parsed.max_amount, parsed.period)
    return {
        "salary_min": parsed.min_amount,
        "salary_max": parsed.max_amount,
        "salary_currency": parsed.currency,
        "salary_period": parsed.period,
        "salary_usd_annual_min": to_usd(annual_min, parsed.currency, rates),
        "salary_usd_annual_max": to_usd(annual_max, parsed.currency, rates),
        "salary_source": source,
    }
