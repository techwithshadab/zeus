"""Canonical Chicago street names: one spelling-insensitive key for names that sources and
Residents write differently ("LA SALLE" vs "LASALLE", "LAKE SHORE DR" vs "DUSABLE LAKE SHORE DR",
"KING DR" vs "DR MARTIN LUTHER KING JR DR", "ST LOUIS" vs "SAINT LOUIS").

Used on BOTH sides of an address match:

* :func:`canonical_address` / :func:`canonical_name` — compare a query with a matched record;
* :func:`street_variants` — the spellings to look up (warehouse ``= any(...)`` / SoQL ``in (...)``),
  so a record stored under any known spelling is found.

Not data: a small, curated parsing aid plus one generic rule (split name prefixes are merged).
"""

from __future__ import annotations

import re

#: Name prefixes that are written split or joined ("LA SALLE"/"LASALLE", "O BRIEN"/"OBRIEN").
#: The generic rule merges them for the canonical key; splitting back needs the alias table
#: (except "MC", which is always safe to split).
SPLIT_PREFIXES = frozenset(
    {"LA", "LE", "DE", "DU", "DES", "DEL", "DI", "MC", "MAC", "O", "VAN", "VON"}
)

#: Groups of spellings of the same street name (street type excluded). The first entry is the
#: canonical spelling; every entry is a lookup variant.
_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("LASALLE", "LA SALLE"),
    ("DEKOVEN", "DE KOVEN"),
    ("MCCLURG", "MC CLURG"),
    ("OBRIEN", "O BRIEN"),
    ("LACROSSE", "LA CROSSE"),
    ("LAPORTE", "LA PORTE"),
    ("LAVERGNE", "LA VERGNE"),
    ("LACLAIRE", "LA CLAIRE"),
    ("DESPLAINES", "DES PLAINES"),
    ("DUSABLE", "DU SABLE"),
    # Lake Shore Drive was renamed DuSable Lake Shore Drive (2021); sources use both.
    ("DUSABLE LAKE SHORE", "DU SABLE LAKE SHORE", "LAKE SHORE"),
    (
        "MARTIN LUTHER KING",
        "DR MARTIN LUTHER KING JR",
        "MARTIN LUTHER KING JR",
        "DR MARTIN LUTHER KING",
        "KING",
        "MLK",
        "M L KING",
    ),
)
_MAX_VARIANTS = 8
_SAINT = re.compile(r"^(ST|SAINT)\s+(?=\S)")
_ADDRESS = re.compile(r"^(\d+[A-Z]?(?:-\d+[A-Z]?)?)\s+(?:([NSEW])\s+)?(.+?)(?:\s+([A-Z]+))?$")

_STREET_TYPES = frozenset(
    "AVE ST BLVD DR RD PL CT PKWY TER LN HWY SQ CIR EXPY PLZ WAY ROW XING TRL PARK CRES WALK "
    "ALY".split()
)


def _norm(name: str) -> str:
    name = re.sub(r"[^\w\s]", " ", name.upper())
    return re.sub(r"\s+", " ", name).strip()


def _merge_prefixes(name: str) -> str:
    """Generic rule: "LA SALLE" → "LASALLE", "O BRIEN" → "OBRIEN" (prefix + next word)."""
    tokens = name.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in SPLIT_PREFIXES and i + 1 < len(tokens):
            out.append(t + tokens[i + 1])
            i += 2
            continue
        out.append(t)
        i += 1
    return " ".join(out)


def _saint(name: str) -> str:
    return _SAINT.sub("ST ", name)


_CANONICAL: dict[str, str] = {}
for _group in _ALIAS_GROUPS:
    for _spelling in _group:
        _CANONICAL[_merge_prefixes(_spelling)] = _merge_prefixes(_group[0])


def canonical_name(name: str) -> str:
    """Spelling-insensitive key of a street NAME (no number, direction or type)."""
    key = _merge_prefixes(_saint(_norm(name)))
    return _CANONICAL.get(key, key)


def name_variants(name: str) -> list[str]:
    """Known spellings of a street NAME to look up, the given spelling first."""
    given = _norm(name)
    key = canonical_name(given)
    out = [given, _saint(given), _merge_prefixes(_saint(given))]
    for group in _ALIAS_GROUPS:
        if _merge_prefixes(group[0]) == key:
            out.extend(group)
    # Generic split for MC ("MCCLURG" → "MC CLURG").
    out.extend(re.sub(r"\bMC(?=[A-Z]{3,})", "MC ", v) for v in list(out))
    # ST ↔ SAINT.
    out.extend(_SAINT.sub("SAINT ", v) for v in list(out) if _SAINT.match(v))
    return list(dict.fromkeys(v for v in out if v))[:_MAX_VARIANTS]


def _split(address: str) -> tuple[str, str | None, str, str | None] | None:
    m = _ADDRESS.match(_norm(address))
    if not m:
        return None
    number, direction, name, street_type = m.groups()
    if street_type and street_type not in _STREET_TYPES:
        name, street_type = f"{name} {street_type}", None
    return number, direction, name, street_type


def canonical_address(address: str | None) -> str | None:
    """``"121 N LA SALLE ST"`` and ``"121 N LASALLE ST"`` → the same key (``None`` if unparsable)."""
    if not address:
        return None
    parts = _split(address)
    if parts is None:
        return _norm(address) or None
    number, direction, name, street_type = parts
    return " ".join(p for p in (number, direction, canonical_name(name), street_type) if p)


def street_variants(street: str) -> list[str]:
    """Spellings of a normalized street address to look up, the given one first.

    ``"121 N LASALLE ST"`` → ``["121 N LASALLE ST", "121 N LA SALLE ST"]``.
    """
    parts = _split(street) if street else None
    if parts is None:
        return [street] if street else []
    number, direction, name, street_type = parts
    out = [street]
    for n in name_variants(name):
        out.append(" ".join(p for p in (number, direction, n, street_type) if p))
    return list(dict.fromkeys(out))[:_MAX_VARIANTS]
