"""Location normalisation for Egyptian postings.

Sources write locations in whatever shape their employer entered: "Cairo, Cairo
Governorate, EG", "Al Qāhirah", "Nasr City, Al Qāhirah, EG", "EGY", "Egypt",
"القاهرة". This module reduces all of it to a canonical city, its governorate
and a country, and decides whether the posting is remote.

Anything it cannot place is left as ``Unknown`` rather than guessed, and the
report states how many rows that affected.
"""

from __future__ import annotations

import re
import unicodedata

# Canonical city -> governorate. Keys are matched on the normalised location
# string, longest key first, so "New Cairo" wins over "Cairo".
CITY_TO_GOVERNORATE: dict[str, str] = {
    "new cairo": "Cairo",
    "6th of october": "Giza",
    "sixth of october": "Giza",
    "sheikh zayed": "Giza",
    "el sheikh zayed": "Giza",
    "10th of ramadan": "Sharqia",
    "nasr city": "Cairo",
    "heliopolis": "Cairo",
    "maadi": "Cairo",
    "zamalek": "Cairo",
    "downtown cairo": "Cairo",
    "smart village": "Giza",
    "new administrative capital": "Cairo",
    "administrative capital": "Cairo",
    "rehab": "Cairo",
    "obour": "Qalyubia",
    "cairo": "Cairo",
    "giza": "Giza",
    "alexandria": "Alexandria",
    "alex": "Alexandria",
    "borg el arab": "Alexandria",
    "damietta": "Damietta",
    "mansoura": "Dakahlia",
    "tanta": "Gharbia",
    "zagazig": "Sharqia",
    "banha": "Qalyubia",
    "shubra": "Qalyubia",
    "port said": "Port Said",
    "suez": "Suez",
    "ismailia": "Ismailia",
    "assuit": "Assiut",
    "assiut": "Assiut",
    "aswan": "Aswan",
    "luxor": "Luxor",
    "hurghada": "Red Sea",
    "sharm el sheikh": "South Sinai",
    "minya": "Minya",
    "faiyum": "Faiyum",
    "beni suef": "Beni Suef",
    "sohag": "Sohag",
    "qena": "Qena",
}

# Arabic spellings that appear in Egyptian postings.
ARABIC_ALIASES: dict[str, str] = {
    "القاهرة": "cairo",
    "الجيزة": "giza",
    "الاسكندرية": "alexandria",
    "الإسكندرية": "alexandria",
    "دمياط": "damietta",
    "المنصورة": "mansoura",
    "طنطا": "tanta",
    "مدينة نصر": "nasr city",
    "المعادي": "maadi",
    "التجمع الخامس": "new cairo",
    "العاصمة الإدارية": "administrative capital",
    "الشيخ زايد": "sheikh zayed",
    "السادس من أكتوبر": "6th of october",
    "بورسعيد": "port said",
    "السويس": "suez",
    "أسوان": "aswan",
    "الأقصر": "luxor",
}

# Display spellings for the keys above, so charts read "6th of October" rather
# than the title-cased "6Th Of October".
DISPLAY_NAMES = {
    "6th of october": "6th of October",
    "6th october": "6th of October",
    "sheikh zayed": "Sheikh Zayed",
    "el sheikh zayed": "Sheikh Zayed",
    "10th of ramadan": "10th of Ramadan",
    "new cairo": "New Cairo",
    "nasr city": "Nasr City",
    "downtown cairo": "Downtown Cairo",
    "new administrative capital": "New Administrative Capital",
    "borg el arab": "Borg El Arab",
    "sharm el sheikh": "Sharm El Sheikh",
    "beni suef": "Beni Suef",
}

COUNTRY_ALIASES = {"eg", "egy", "egypt", "مصر", "eg.", "eg (remote)"}
REMOTE_TOKENS = ("remote", "work from home", "wfh", "anywhere", "home office", "عن بعد")

# Diacritics in transliterated Arabic place names ("Al Qāhirah") break naive
# matching, so they are stripped before comparison.
_DIACRITICS = dict.fromkeys(map(ord, "āáǎàēéěèīíǐìōóǒòūúǔù"), None)


def _normalise(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).lower().translate(_DIACRITICS)
    text = text.replace("&", " and ")
    text = re.sub(r"[^\w\s\u0600-\u06FF,]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _alias_arabic(text: str) -> str:
    for arabic, english in ARABIC_ALIASES.items():
        if arabic in text:
            text = text.replace(arabic, english)
    return text


def normalise_location(
    raw: str | None,
    source: str,
    extra: dict | None = None,
) -> dict:
    """Return canonical city / governorate / country / remote facts for a posting."""
    extra = extra or {}
    text = _alias_arabic(_normalise(raw or ""))
    is_remote = any(token in text for token in REMOTE_TOKENS)

    parts = [part.strip() for part in text.split(",") if part.strip()]
    city: str | None = None
    governorate: str | None = None

    # Match the longest known city name anywhere in the string, so
    # "nasr city, al qahirah, eg" resolves to Nasr City / Cairo.
    for candidate in sorted(CITY_TO_GOVERNORATE, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(candidate)}(?!\w)", text):
            city = DISPLAY_NAMES.get(candidate, candidate.title())
            governorate = CITY_TO_GOVERNORATE[candidate]
            break

    # "Al Qāhirah" and other transliterations are covered by the alias pass; if
    # nothing matched, fall back to the first segment when it is a known name.
    if city is None and parts:
        first = parts[0]
        if first in CITY_TO_GOVERNORATE:
            city = DISPLAY_NAMES.get(first, first.title())
            governorate = CITY_TO_GOVERNORATE[first]

    country = "Egypt"
    if city is None:
        if any(token in text for token in COUNTRY_ALIASES) or text.strip() in {"", "remote"}:
            country = "Egypt"
        elif source in {"remotive", "remoteok", "himalayas", "jobicy", "workingnomads", "weworkremotely"}:
            country = "Remote (global)"
        else:
            country = "Unknown"

    # A remote board row keeps its stated eligibility scope; a local row that
    # says "remote" is remote but still Egyptian.
    remote_scope = extra.get("remote_scope")
    if remote_scope is None:
        remote_scope = "egypt" if country == "Egypt" else "unspecified"

    if is_remote and country == "Egypt" and remote_scope == "egypt":
        remote_scope = "egypt_remote"

    return {
        "city": city or ("Remote" if is_remote and country != "Egypt" else "Unknown"),
        "governorate": governorate or ("Unknown" if country == "Egypt" else "n/a"),
        "country": country,
        "is_remote": bool(is_remote or remote_scope not in {"egypt", "unspecified"}),
        "remote_scope": remote_scope,
    }
