"""Location Resolution: free text (or "lat, lon") -> Address -> Building / Ward / Community Area."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from zeus_data import registry
from zeus_data._common import (
    ToolError,
    apply_statement_timeout,
    as_of_for,
    citation,
    collapse_same_address,
    guarded,
    is_degraded,
    load_health,
)
from zeus_data.models import CommunityAreaRef, LocationCandidate, ResolveLocationResult
from zeus_data.modes import data_mode
from zeus_data.street_names import canonical_address, street_variants

MAX_CANDIDATES = 5
MAX_QUERY_LEN = 200
#: Fuzzy match must reach this similarity (and share the house number) to auto-resolve.
RESOLVE_SIMILARITY = 0.6
#: ...and beat the runner-up (a different building) by this margin.
RESOLVE_MARGIN = 0.1
#: pg_trgm candidate floor.
MIN_SIMILARITY = 0.3
#: Coordinate queries snap to the nearest address within this many metres.
SNAP_METRES = 60

# Chicago's ZIPs (606xx plus O'Hare). 60707 and 60827 straddle the city line and are allowed.
_CHICAGO_ZIPS = frozenset({f"606{n:02d}" for n in range(1, 62)} | {"60666", "60707", "60827"})
# Generous bounding box of the City of Chicago.
_CHI_LAT = (41.64, 42.03)
_CHI_LON = (-87.95, -87.52)

# Municipalities around Chicago that Residents commonly type. (Not data: a parsing aid.)
_NON_CHICAGO_PLACES = frozenset(
    {
        "EVANSTON",
        "OAK PARK",
        "CICERO",
        "BERWYN",
        "SKOKIE",
        "OAK LAWN",
        "EVERGREEN PARK",
        "BLUE ISLAND",
        "CALUMET CITY",
        "HARVEY",
        "DOLTON",
        "RIVERDALE",
        "BURNHAM",
        "NORRIDGE",
        "HARWOOD HEIGHTS",
        "ELMWOOD PARK",
        "RIVER FOREST",
        "FOREST PARK",
        "MAYWOOD",
        "NILES",
        "PARK RIDGE",
        "LINCOLNWOOD",
        "ROSEMONT",
        "SCHILLER PARK",
        "DES PLAINES",
        "BURBANK",
        "BRIDGEVIEW",
        "SUMMIT",
        "STICKNEY",
        "LYONS",
        "ALSIP",
        "MERRIONETTE PARK",
        "WILMETTE",
        "NAPERVILLE",
        "SCHAUMBURG",
        "AURORA",
        "JOLIET",
        "GARY",
        "HAMMOND",
    }
)
_US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC INDIANA WISCONSIN MICHIGAN IOWA "
    "MISSOURI".split()
)
_DIRECTIONS = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}
_SUFFIXES = {
    "AVENUE": "AVE",
    "AV": "AVE",
    "STREET": "ST",
    "STR": "ST",
    "BOULEVARD": "BLVD",
    "DRIVE": "DR",
    "ROAD": "RD",
    "PLACE": "PL",
    "COURT": "CT",
    "PARKWAY": "PKWY",
    "TERRACE": "TER",
    "LANE": "LN",
    "HIGHWAY": "HWY",
    "SQUARE": "SQ",
    "CIRCLE": "CIR",
    "EXPRESSWAY": "EXPY",
    "PLAZA": "PLZ",
    "WAY": "WAY",
}
_UNIT_RE = re.compile(r"\s(?:APT|APARTMENT|UNIT|STE|SUITE|FL|FLOOR|#)\s*[\w-]+$")
_ZIP_RE = re.compile(r"\b(\d{5})(?:-\d{4})?$")
_COORD_RE = re.compile(r"^\s*(-?\d{1,3}\.\d+)\s*[, ]\s*(-?\d{1,3}\.\d+)\s*$")


@dataclass(frozen=True)
class ParsedAddress:
    street: str  # normalized "1234 N EXAMPLE AVE"
    house_number: str | None
    zip: str | None
    outside_reason: str | None


def _clean(s: str) -> str:
    s = s.upper().replace(".", " ").replace("#", " # ")
    s = re.sub(r"[^\w\s#,-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _normalize_street(street: str) -> str:
    street = _UNIT_RE.sub("", " " + street).strip()
    street = re.sub(r"\s+#$", "", street)
    tokens = street.replace(",", " ").split()
    if len(tokens) >= 3 and tokens[0].isdigit() and tokens[1] in _DIRECTIONS:
        tokens[1] = _DIRECTIONS[tokens[1]]
    if len(tokens) >= 2 and tokens[-1] in _SUFFIXES:
        tokens[-1] = _SUFFIXES[tokens[-1]]
    return " ".join(tokens)


def parse_address(query: str) -> ParsedAddress:
    """Split free text into a normalized street + ZIP and spot non-Chicago signals."""
    s = _clean(query)
    zip_code = None
    outside = None

    m = _ZIP_RE.search(s)
    if m:
        zip_code = m.group(1)
        s = s[: m.start()].strip(" ,")
        if zip_code not in _CHICAGO_ZIPS:
            outside = f"ZIP {zip_code} is not a Chicago ZIP code."

    parts = [p.strip() for p in s.split(",") if p.strip()]
    street = parts[0] if parts else ""
    for extra in parts[1:]:
        words = extra.split()
        # "IL", "ILLINOIS", "CHICAGO", "CHICAGO IL", "OAK PARK IL", "GARY IN" ...
        if words and words[-1] in {"IL", "ILLINOIS"}:
            words = words[:-1]
        elif words and words[-1] in _US_STATES:
            outside = outside or f"'{extra.title()}' is outside Illinois."
            words = words[:-1]
        place = " ".join(words)
        if place and place != "CHICAGO" and place in _NON_CHICAGO_PLACES:
            outside = outside or f"{place.title()} is not part of the City of Chicago."

    if len(parts) <= 1:
        # No commas: peel trailing "CHICAGO IL" / "<SUBURB> IL" off the street text.
        words = street.split()
        if words and words[-1] in {"IL", "ILLINOIS"}:
            words = words[:-1]
        tail = " ".join(words)
        for place in sorted(_NON_CHICAGO_PLACES | {"CHICAGO"}, key=len, reverse=True):
            if tail.endswith(" " + place):
                if place != "CHICAGO":
                    outside = outside or f"{place.title()} is not part of the City of Chicago."
                words = tail[: -len(place)].split()
                break
        street = " ".join(words)

    street = _normalize_street(street)
    first = street.split(" ", 1)[0] if street else ""
    return ParsedAddress(
        street=street,
        house_number=first if first.isdigit() else None,
        zip=zip_code,
        outside_reason=outside,
    )


# --------------------------------------------------------------------------- SQL

_COLUMNS = (
    "address_id, normalized_address, street_number, zip, lat, lon, building_id, pin14, ward, "
    "community_area_number, community_area_name, match_confidence"
)


def _candidate(row, similarity: float) -> LocationCandidate:
    link = row["match_confidence"]
    link = 1.0 if link is None else float(link)
    return LocationCandidate(
        address_id=row["address_id"],
        normalized_address=row["normalized_address"],
        building_id=row["building_id"],
        pin14=row["pin14"],
        ward=row["ward"],
        community_area=CommunityAreaRef(
            number=row["community_area_number"], name=row["community_area_name"]
        ),
        lat=row["lat"],
        lon=row["lon"],
        confidence=round(max(0.0, min(1.0, similarity * link)), 4),
    )


def _dedupe_by_building(rows: list) -> list:
    """One candidate per Building (address ranges/units collapse); keep first (best) row."""
    seen: set[str] = set()
    out = []
    for r in rows:
        key = r["building_id"] or f"addr:{r['address_id']}"
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def _resolve_text(conn: Connection, parsed: ParsedAddress) -> tuple[str, list[LocationCandidate]]:
    # Every known spelling of the street name ("LA SALLE" / "LASALLE", ...): street_names.
    exact = list(
        conn.execute(
            text(
                f"select {_COLUMNS}, 1.0::float8 as sim from serving.address_index "  # noqa: S608
                "where normalized_address = any(:qs) "
                "order by (zip = :zip) desc nulls last, match_confidence desc nulls last, "
                "address_id limit 25"
            ),
            {"qs": street_variants(parsed.street), "zip": parsed.zip},
        ).mappings()
    )
    if exact:
        if parsed.zip:
            in_zip = [r for r in exact if r["zip"] == parsed.zip]
            exact = in_zip or exact
        rows = _dedupe_by_building(exact)
        status = "resolved" if len(rows) == 1 else "ambiguous"
        return status, [_candidate(r, 1.0) for r in rows[:MAX_CANDIDATES]]

    fuzzy = list(
        conn.execute(
            text(
                f"select {_COLUMNS}, similarity(normalized_address, :q) as sim "  # noqa: S608
                "from serving.address_index "
                "where normalized_address % :q and similarity(normalized_address, :q) >= :floor "
                "order by sim desc, (zip = :zip) desc nulls last, address_id limit 25"
            ),
            {"q": parsed.street, "zip": parsed.zip, "floor": MIN_SIMILARITY},
        ).mappings()
    )
    # A spelling the alias table does not list yet but the generic rule does ("DE KOVEN" vs
    # "DEKOVEN"): same canonical address on both sides counts as an exact match.
    want = canonical_address(parsed.street)
    same = [r for r in fuzzy if canonical_address(r["normalized_address"]) == want]
    if same:
        rows = _dedupe_by_building(same)
        status = "resolved" if len(rows) == 1 else "ambiguous"
        return status, [_candidate(r, 1.0) for r in rows[:MAX_CANDIDATES]]
    rows = _dedupe_by_building(fuzzy)
    if not rows:
        return "not_found", []
    candidates = [_candidate(r, float(r["sim"])) for r in rows[:MAX_CANDIDATES]]
    top = rows[0]
    runner_up = float(rows[1]["sim"]) if len(rows) > 1 else 0.0
    same_number = parsed.house_number is not None and top["street_number"] == parsed.house_number
    if (
        same_number
        and float(top["sim"]) >= RESOLVE_SIMILARITY
        and float(top["sim"]) - runner_up >= RESOLVE_MARGIN
    ):
        return "resolved", candidates
    return "ambiguous", candidates


def _resolve_coords(
    conn: Connection, lat: float, lon: float
) -> tuple[str, list[LocationCandidate]]:
    rows = list(
        conn.execute(
            text(
                f"select {_COLUMNS}, "  # noqa: S608
                "ST_Distance(geom::geography, p.pt::geography) as dist "
                "from serving.address_index, "
                "(select ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) as pt) p "
                "where ST_DWithin(geom::geography, p.pt::geography, :m) "
                "order by geom <-> p.pt limit 25"
            ),
            {"lat": lat, "lon": lon, "m": SNAP_METRES},
        ).mappings()
    )
    rows = _dedupe_by_building(rows)
    if not rows:
        return "not_found", []
    cands = [
        _candidate(r, max(0.0, 1.0 - float(r["dist"]) / SNAP_METRES)) for r in rows[:MAX_CANDIDATES]
    ]
    top = float(rows[0]["dist"])
    gap = float(rows[1]["dist"]) - top if len(rows) > 1 else SNAP_METRES
    return ("resolved" if top <= 20 and gap >= 10 else "ambiguous"), cands


# --------------------------------------------------------------------------- public


@data_mode("resolve_location")
@guarded
def resolve_location(
    conn: Connection, query: str, *, timeout_seconds: float | None = None
) -> ResolveLocationResult:
    """Resolve a Resident's free-text address (or ``"lat, lon"``) to Location candidates."""
    if not isinstance(query, str) or not query.strip():
        raise ToolError("invalid_input", "Provide an address, e.g. '1234 N Example Ave'.")
    if len(query) > MAX_QUERY_LEN:
        raise ToolError("invalid_input", f"Address text is limited to {MAX_QUERY_LEN} characters.")

    apply_statement_timeout(conn, timeout_seconds)
    required = registry.REQUIRED["resolve_location"]
    health = load_health(conn, required)
    citations = [citation(k, as_of=as_of_for(k, health)) for k in required]

    def result(status, candidates, normalized=None, message=None) -> ResolveLocationResult:
        return ResolveLocationResult(
            query=query,
            normalized_query=normalized,
            status=status,
            candidates=candidates,
            message=message,
            citations=citations if candidates else [],
            data_health=health,
            degraded=is_degraded(health),
        )

    coords = _COORD_RE.match(query)
    if coords:
        lat, lon = float(coords.group(1)), float(coords.group(2))
        if not (_CHI_LAT[0] <= lat <= _CHI_LAT[1] and _CHI_LON[0] <= lon <= _CHI_LON[1]):
            return result("outside_chicago", [], message="These coordinates are outside Chicago.")
        status, cands = _resolve_coords(conn, lat, lon)
        msg = None if cands else "No Chicago address found near these coordinates."
        return result(status, cands, message=msg)

    parsed = parse_address(query)
    if parsed.outside_reason:
        return result(
            "outside_chicago",
            [],
            parsed.street,
            f"{parsed.outside_reason} Zeus covers the City of Chicago only.",
        )
    if not parsed.street:
        raise ToolError("invalid_input", "Provide a street address, e.g. '1234 N Example Ave'.")

    status, cands = _resolve_text(conn, parsed)
    status, parcels_note = collapse_same_address(status, cands)
    message = parcels_note or {
        "not_found": "No matching Chicago address. Check the house number and street name.",
        "ambiguous": "Several addresses match. Ask the Resident which one they mean.",
    }.get(status)
    return result(status, cands, parsed.street, message)
