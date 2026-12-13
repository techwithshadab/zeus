"""Provenance, health and address helpers shared by the live implementations."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from zeus_data import registry
from zeus_data._common import ToolError, citation
from zeus_data.models import Citation, DataHealth
from zeus_data.realtime.client import Deadline, lit, now, query
from zeus_data.street_names import name_variants

#: Street-type abbreviations as they appear in City/County address strings.
STREET_TYPES = frozenset(
    "AVE ST BLVD DR RD PL CT PKWY TER LN HWY SQ CIR EXPY PLZ WAY ROW XING TRL PARK CRES WALK "
    "ALY".split()
)
DIRECTIONS = frozenset({"N", "S", "E", "W"})


def live_health(keys: Iterable[str], failed: Iterable[str] = ()) -> list[DataHealth]:
    """Live reads are as fresh as the portal: ``fresh`` / now, ``degraded`` where a call failed."""
    failed_set = set(failed)
    stamp = now()
    return [
        DataHealth(
            dataset_key=k,
            status="degraded" if k in failed_set else "fresh",
            last_ingested_at=None if k in failed_set else stamp,
        )
        for k in dict.fromkeys(keys)
    ]


def live_citations(
    keys: Iterable[str],
    record_ids: Mapping[str, list[str | None] | None] | None = None,
    as_of: datetime | None = None,
) -> list[Citation]:
    record_ids = record_ids or {}
    stamp = as_of or now()
    return [citation(k, record_ids=record_ids.get(k), as_of=stamp) for k in dict.fromkeys(keys)]


def unwrap(value: Any) -> Any:
    """Re-raise a task's exception (for calls the result cannot do without)."""
    if isinstance(value, BaseException):
        raise value
    return value


def to_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_date(value: Any):  # noqa: ANN201
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


# --------------------------------------------------------------------------- addresses


@dataclass(frozen=True)
class AddressKey:
    """Normalized street number + direction + street name (+ type when known)."""

    number: str
    direction: str | None
    name: str
    street_type: str | None

    @property
    def full(self) -> str:
        return " ".join(p for p in (self.number, self.direction, self.name, self.street_type) if p)

    @property
    def prefix(self) -> str:
        """``"5142 W BELMONT"`` — matches strings with or without the street type."""
        return " ".join(p for p in (self.number, self.direction, self.name) if p)


_RANGE_RE = re.compile(r"^(\d+)[A-Z]?(?:-\d+[A-Z]?)?$")


def address_key(address: str | None) -> AddressKey | None:
    """Parse ``"5142 W BELMONT AVE"`` (or ``"5142-5146 W BELMONT AVE"``) into its parts."""
    if not address:
        return None
    tokens = re.sub(r"[^\w\s-]", " ", str(address).upper()).split()
    if len(tokens) < 2:
        return None
    m = _RANGE_RE.match(tokens[0])
    if not m:
        return None
    number, rest = m.group(1), tokens[1:]
    direction = None
    if len(rest) >= 2 and rest[0] in DIRECTIONS:
        direction, rest = rest[0], rest[1:]
    street_type = None
    if len(rest) >= 2 and rest[-1] in STREET_TYPES:
        street_type, rest = rest[-1], rest[:-1]
    if not rest:
        return None
    return AddressKey(number, direction, " ".join(rest), street_type)


def soql_in(field: str, values: Iterable[str]) -> str:
    """``field='a'`` or ``field in ('a', 'b')`` — every value escaped with :func:`lit`."""
    vals = list(dict.fromkeys(values))
    if not vals:
        raise ToolError("invalid_input", "No value to match.")
    if len(vals) == 1:
        return f"{field}={lit(vals[0])}"
    return f"{field} in (" + ", ".join(lit(v) for v in vals) + ")"


def soql_match_components(keys: Iterable[AddressKey], *, name_has_type: bool = False) -> str:
    """``(street_number=.. AND street_direction=.. AND street_name=..) OR ...``.

    City datasets split addresses into parts; Building Permits keeps the type inside
    ``street_name`` (``"BELMONT AVE"``), hence ``name_has_type``. Every known spelling of the
    street name is matched (``street_names.name_variants``: "LA SALLE" / "LASALLE", ...).
    """
    clauses = []
    for k in keys:
        names = name_variants(k.name)
        parts = [f"street_number={lit(k.number)}"]
        if k.direction:
            parts.append(f"street_direction={lit(k.direction)}")
        if name_has_type:
            if k.street_type:
                parts.append(soql_in("street_name", [f"{n} {k.street_type}" for n in names]))
            else:
                parts.append(
                    "("
                    + " OR ".join(f"starts_with(street_name, {lit(n + ' ')})" for n in names)
                    + ")"
                )
        else:
            parts.append(soql_in("street_name", names))
        clauses.append("(" + " AND ".join(parts) + ")")
    if not clauses:
        raise ToolError("not_found", "No street address is known for this building.")
    return " OR ".join(clauses)


def soql_match_string(field: str, keys: Iterable[AddressKey]) -> str:
    """Match a single free-text address column by ``number dir name`` with or without type."""
    clauses = []
    col = f"upper(trim({field}))"
    for k in keys:
        for name in name_variants(k.name):
            prefix = " ".join(p for p in (k.number, k.direction, name) if p)
            clauses.append(f"{col}={lit(prefix)}")
            clauses.append(f"starts_with({col}, {lit(prefix + ' ')})")
    if not clauses:
        raise ToolError("not_found", "No street address is known for this building.")
    return " OR ".join(clauses)


# --------------------------------------------------------------------------- boundaries


def ward_at(lat: float, lon: float, deadline: Deadline) -> int | None:
    rows = query(
        registry.get("chi_wards_2023"),
        {
            "select": "ward",
            "where": f"intersects(the_geom, 'POINT({lon:.7f} {lat:.7f})')",
            "limit": 1,
        },
        deadline,
    )
    return to_int(rows[0].get("ward")) if rows else None


def community_area_at(lat: float, lon: float, deadline: Deadline) -> tuple[int | None, str | None]:
    rows = query(
        registry.get("chi_community_areas"),
        {
            "select": "area_numbe, community",
            "where": f"intersects(the_geom, 'POINT({lon:.7f} {lat:.7f})')",
            "limit": 1,
        },
        deadline,
    )
    if not rows:
        return None, None
    name = rows[0].get("community")
    return to_int(rows[0].get("area_numbe")), (str(name).upper() if name else None)
