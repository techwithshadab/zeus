"""Privacy rules for Assessor taxpayer names (product decision 2026-12-12).

The Assessor's tax-bill mailing name is shown only when it is clearly an organisation
(LLC, trust, bank, church, public body, ...). Any other name is treated as a private
individual and withheld: ``value`` becomes ``None`` and the explanation points to the
Assessor's public website instead. When unsure, the name is withheld.
"""

from __future__ import annotations

import re

INDIVIDUAL_WITHHELD_EXPLANATION = (
    "A private individual (name withheld for privacy). You can look up public property "
    "records on the Cook County Assessor's website."
)

# Whole-word, case-insensitive organisation markers. "L.L.C" and "L.P." style dotted forms are
# matched after dots are removed (see ``_normalise``).
_ORG_TOKENS = (
    "LLC",
    "INC",
    "INCORPORATED",
    "CORP",
    "CORPORATION",
    "COMPANY",
    "LP",
    "LLP",
    "LTD",
    "TRUST",
    "TRUSTEE",
    "TRUSTEES",
    "TR",
    "BANK",
    "ASSOC",
    "ASSN",
    "ASSOCIATION",
    "CONDO",
    "CONDOMINIUM",
    "CONDOMINIUMS",
    "HOA",
    "PROPERTIES",
    "PROPERTY",
    "MGMT",
    "MANAGEMENT",
    "REALTY",
    "HOLDINGS",
    "PARTNERS",
    "PARTNERSHIP",
    "INVESTMENTS",
    "FUND",
    "CHURCH",
    "MINISTRIES",
    "UNIVERSITY",
    "COLLEGE",
    "HOSPITAL",
    "FOUNDATION",
    "HOUSING",
)
_ORG_PHRASES = (
    "CITY OF CHICAGO",
    "CHICAGO HOUSING AUTH",
    "COOK COUNTY",
    "STATE OF ILLINOIS",
    "BOARD OF EDUCATION",
)
_ORG_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(t) for t in _ORG_TOKENS) + r")\b"
    r"|" + "|".join(re.escape(p).replace(r"\ ", r"\s+") for p in _ORG_PHRASES),
    re.IGNORECASE,
)
# "CO" alone is too ambiguous ("JOHN CO" may be a person). It only counts as a company marker
# in the conventional company phrase "& CO" / "AND CO" (e.g. "SMITH & CO", "SMITH AND CO").
_CO_RE = re.compile(r"(?:&|\bAND)\s*CO\b", re.IGNORECASE)


def _normalise(name: str) -> str:
    # "L.L.C." -> "LLC", "L.P." -> "LP"; other punctuation becomes a word break.
    return re.sub(r"(?<=\b[A-Za-z])\.(?=[A-Za-z]\b)", "", name).replace(".", " ")


def is_organisation(name: str | None) -> bool:
    """True only when the name clearly belongs to an organisation."""
    if not name or not name.strip():
        return False
    text = _normalise(name)
    return bool(_ORG_RE.search(text) or _CO_RE.search(text))


def public_taxpayer_name(name: str | None) -> str | None:
    """The name if it may be shown (organisation), else ``None``."""
    if name is None:
        return None
    cleaned = str(name).strip()
    return cleaned if cleaned and is_organisation(cleaned) else None
