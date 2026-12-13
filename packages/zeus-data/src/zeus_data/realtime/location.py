"""Live ``resolve_location``: Cook County Address Points + Assessor Parcel Addresses, with Ward
and Community Area from Socrata spatial queries on the City boundary datasets."""

from __future__ import annotations

import math
from difflib import SequenceMatcher
from typing import Any

from zeus_data import registry
from zeus_data._common import ToolError, collapse_same_address, guarded
from zeus_data.location import (
    _CHI_LAT,
    _CHI_LON,
    _COORD_RE,
    MAX_CANDIDATES,
    MAX_QUERY_LEN,
    MIN_SIMILARITY,
    RESOLVE_MARGIN,
    RESOLVE_SIMILARITY,
    SNAP_METRES,
    ParsedAddress,
    parse_address,
)
from zeus_data.models import CommunityAreaRef, LocationCandidate, ResolveLocationResult
from zeus_data.realtime.client import Deadline, lit, parallel, query, ttl_cached
from zeus_data.realtime.common import (
    address_key,
    community_area_at,
    live_citations,
    live_health,
    soql_in,
    to_float,
    ward_at,
)
from zeus_data.street_names import canonical_address, name_variants, street_variants

KEYS = ("cc_address_points", "cc_parcel_addresses", "chi_wards_2023", "chi_community_areas")
_POINT_COLS = "objectid, cmpaddabrv, add_number, post_code, lat, long, pin"
_CHICAGO_POINTS = "upper(inc_muni)='CHICAGO'"
#: Fuzzy pass: same street, house numbers within this distance.
_NEIGHBOUR_SPAN = 40


def _points(where: str, deadline: Deadline, limit: int = 50) -> list[dict[str, Any]]:
    return query(
        registry.get("cc_address_points"),
        {"select": _POINT_COLS, "where": f"({where}) AND {_CHICAGO_POINTS}", "limit": limit},
        deadline,
    )


def _parcel_addresses(streets: list[str], deadline: Deadline) -> list[dict[str, Any]]:
    rows = query(
        registry.get("cc_parcel_addresses"),
        {
            "select": "pin, year, prop_address_full, prop_address_zipcode_1",
            "where": f"{soql_in('prop_address_full', streets)} "
            "AND prop_address_city_name='CHICAGO'",
            "order": "year DESC",
            "limit": 50,
        },
        deadline,
    )
    latest = max((r.get("year") or "" for r in rows), default="")
    return [r for r in rows if (r.get("year") or "") == latest]


def _parcel_coords(pins: list[str], deadline: Deadline) -> dict[str, tuple[float, float]]:
    if not pins:
        return {}
    rows = query(
        registry.get("cc_parcel_universe"),
        {
            "select": "pin, year, lat, lon",
            "where": "pin in (" + ", ".join(lit(p) for p in pins) + ")",
            "order": "year DESC",
            "limit": 50,
        },
        deadline,
    )
    out: dict[str, tuple[float, float]] = {}
    for r in rows:
        lat, lon = to_float(r.get("lat")), to_float(r.get("lon"))
        if r.get("pin") and lat is not None and lon is not None:
            out.setdefault(r["pin"], (lat, lon))
    return out


def _row(
    address_id: str, address: str, pin: str | None, zip_code: str | None, lat, lon, score: float
) -> dict[str, Any]:
    pin = pin if pin and len(pin) == 14 and pin.isdigit() else None
    return {
        "address_id": address_id,
        "normalized_address": address,
        "pin14": pin,
        "building_id": pin[:10] if pin else None,
        "zip": zip_code,
        "lat": lat,
        "lon": lon,
        "score": score,
    }


def _from_point(p: dict[str, Any], score: float) -> dict[str, Any]:
    return _row(
        f"cc_address_points:{p.get('objectid')}",
        str(p.get("cmpaddabrv") or "").upper(),
        p.get("pin"),
        p.get("post_code"),
        to_float(p.get("lat")),
        to_float(p.get("long")),
        score,
    )


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out = []
    for r in rows:
        key = r["building_id"] or f"addr:{r['normalized_address']}"
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def _with_geography(
    rows: list[dict[str, Any]], deadline: Deadline, failed: set[str]
) -> list[LocationCandidate]:
    """Ward + Community Area by spatial query, concurrently for every candidate."""
    tasks = {}
    for i, r in enumerate(rows):
        if r["lat"] is not None and r["lon"] is not None:
            lat, lon = r["lat"], r["lon"]
            tasks[f"w{i}"] = lambda lat=lat, lon=lon: ward_at(lat, lon, deadline)
            tasks[f"c{i}"] = lambda lat=lat, lon=lon: community_area_at(lat, lon, deadline)
    got = parallel(tasks, deadline)
    errors = [v for v in got.values() if isinstance(v, BaseException)]
    if errors and len(errors) == len(got):
        raise errors[0]
    for name, v in got.items():
        if isinstance(v, BaseException):
            failed.add("chi_wards_2023" if name.startswith("w") else "chi_community_areas")
    out = []
    for i, r in enumerate(rows):
        ward = got.get(f"w{i}")
        ca = got.get(f"c{i}")
        ward = None if isinstance(ward, BaseException) else ward
        number, name = (None, None) if not isinstance(ca, tuple) else ca
        out.append(
            LocationCandidate(
                address_id=r["address_id"],
                normalized_address=r["normalized_address"],
                building_id=r["building_id"],
                pin14=r["pin14"],
                ward=ward,
                community_area=CommunityAreaRef(number=number, name=name),
                lat=r["lat"],
                lon=r["lon"],
                confidence=round(max(0.0, min(1.0, r["score"])), 4),
            )
        )
    return out


def _exact(parsed: ParsedAddress, deadline: Deadline, failed: set[str]) -> list[dict[str, Any]]:
    # Every known spelling of the street name ("LA SALLE" / "LASALLE", ...): street_names.
    streets = street_variants(parsed.street)
    got = parallel(
        {
            "points": lambda: _points(soql_in("cmpaddabrv", streets), deadline),
            "parcels": lambda: _parcel_addresses(streets, deadline),
        },
        deadline,
    )
    points, parcels = got["points"], got["parcels"]
    if isinstance(points, BaseException) and isinstance(parcels, BaseException):
        raise points
    if isinstance(points, BaseException):
        failed.add("cc_address_points")
    if isinstance(parcels, BaseException):
        failed.add("cc_parcel_addresses")
    rows = [] if isinstance(points, BaseException) else [_from_point(p, 1.0) for p in points]
    seen_pins = {r["pin14"] for r in rows if r["pin14"]}
    extra = [
        p
        for p in ([] if isinstance(parcels, BaseException) else parcels)
        if p.get("pin") and p["pin"] not in seen_pins
    ]
    if extra:
        coords = _parcel_coords([p["pin"] for p in extra][:MAX_CANDIDATES], deadline)
        for p in extra:
            lat, lon = coords.get(p["pin"], (None, None))
            rows.append(
                _row(
                    f"cc_parcel_addresses:{p['pin']}",
                    str(p.get("prop_address_full") or "").upper(),
                    p["pin"],
                    p.get("prop_address_zipcode_1"),
                    lat,
                    lon,
                    1.0,
                )
            )
    if parsed.zip:
        in_zip = [r for r in rows if r["zip"] == parsed.zip]
        rows = in_zip or rows
    return _dedupe(rows)


def _fuzzy(parsed: ParsedAddress, deadline: Deadline) -> list[dict[str, Any]]:
    key = address_key(parsed.street)
    if key is None:
        return []
    n = int(key.number)
    same_street = soql_in("st_name", name_variants(key.name))
    if key.direction:
        same_street += f" AND lst_predir={lit(key.direction)}"
    tasks = {
        "neighbours": lambda: _points(
            f"{same_street} AND add_number between {max(0, n - _NEIGHBOUR_SPAN)} "
            f"and {n + _NEIGHBOUR_SPAN}",
            deadline,
        ),
        # Typo in the street name: same house number, street starting with the same letters.
        "same_number": lambda: _points(
            f"add_number={n} AND starts_with(st_name, {lit(key.name[:3])})", deadline
        ),
    }
    got = parallel(tasks, deadline)
    found = [p for v in got.values() if not isinstance(v, BaseException) for p in v]
    if not found and all(isinstance(v, BaseException) for v in got.values()):
        raise next(iter(got.values()))
    scored = []
    want = canonical_address(parsed.street) or parsed.street
    for p in found:
        addr = str(p.get("cmpaddabrv") or "").upper()
        # Compare canonical forms: a spelling difference alone ("LA SALLE") is not a typo.
        sim = SequenceMatcher(None, want, canonical_address(addr) or addr).ratio()
        if sim >= MIN_SIMILARITY:
            scored.append((sim, addr, p))
    scored.sort(key=lambda t: (-t[0], abs((to_float(t[2].get("add_number")) or 0) - n), t[1]))
    return _dedupe([_from_point(p, sim) for sim, _, p in scored])


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@ttl_cached
@guarded
def resolve_location_live(
    query_text: str, *, timeout_seconds: float | None = None
) -> ResolveLocationResult:
    """Live twin of :func:`zeus_data.location.resolve_location` (same output model)."""
    if not isinstance(query_text, str) or not query_text.strip():
        raise ToolError("invalid_input", "Provide an address, e.g. '1234 N Example Ave'.")
    if len(query_text) > MAX_QUERY_LEN:
        raise ToolError("invalid_input", f"Address text is limited to {MAX_QUERY_LEN} characters.")
    deadline = Deadline(timeout_seconds)
    failed: set[str] = set()
    citations = live_citations(KEYS)

    def result(status, candidates, normalized=None, message=None) -> ResolveLocationResult:
        return ResolveLocationResult(
            query=query_text,
            normalized_query=normalized,
            status=status,
            candidates=candidates,
            message=message,
            citations=citations if candidates else [],
            data_health=live_health(KEYS, failed),
            degraded=bool(failed),
            source_mode="live",
        )

    coords = _COORD_RE.match(query_text)
    if coords:
        lat, lon = float(coords.group(1)), float(coords.group(2))
        if not (_CHI_LAT[0] <= lat <= _CHI_LAT[1] and _CHI_LON[0] <= lon <= _CHI_LON[1]):
            return result("outside_chicago", [], message="These coordinates are outside Chicago.")
        points = _points(f"within_circle(the_geom, {lat:.7f}, {lon:.7f}, {SNAP_METRES})", deadline)
        dist = []
        for p in points:
            plat, plon = to_float(p.get("lat")), to_float(p.get("long"))
            if plat is not None and plon is not None:
                dist.append((_haversine_m(lat, lon, plat, plon), p))
        dist.sort(key=lambda t: t[0])
        rows = _dedupe([_from_point(p, max(0.0, 1.0 - d / SNAP_METRES)) for d, p in dist])
        if not rows:
            return result(
                "not_found", [], message="No Chicago address found near these coordinates."
            )
        rows = rows[:MAX_CANDIDATES]
        top = dist[0][0]
        dists = [d for d, p in dist if _from_point(p, 0)["building_id"] != rows[0]["building_id"]]
        gap = (dists[0] - top) if dists else SNAP_METRES
        status = "resolved" if top <= 20 and gap >= 10 else "ambiguous"
        return result(status, _with_geography(rows, deadline, failed))

    parsed = parse_address(query_text)
    if parsed.outside_reason:
        return result(
            "outside_chicago",
            [],
            parsed.street,
            f"{parsed.outside_reason} Zeus covers the City of Chicago only.",
        )
    if not parsed.street:
        raise ToolError("invalid_input", "Provide a street address, e.g. '1234 N Example Ave'.")

    rows = _exact(parsed, deadline, failed)
    if rows:
        status = "resolved" if len(rows) == 1 else "ambiguous"
    else:
        rows = _fuzzy(parsed, deadline)
        if not rows:
            status = "not_found"
        else:
            top = rows[0]
            runner_up = rows[1]["score"] if len(rows) > 1 else 0.0
            top_key = address_key(top["normalized_address"])
            same_number = (
                parsed.house_number is not None
                and top_key is not None
                and top_key.number == parsed.house_number
            )
            resolved = (
                same_number
                and top["score"] >= RESOLVE_SIMILARITY
                and top["score"] - runner_up >= RESOLVE_MARGIN
            )
            status = "resolved" if resolved else "ambiguous"
    candidates = _with_geography(rows[:MAX_CANDIDATES], deadline, failed) if rows else []
    status, parcels_note = collapse_same_address(status, candidates)
    message = parcels_note or {
        "not_found": "No matching Chicago address. Check the house number and street name.",
        "ambiguous": "Several addresses match. Ask the Resident which one they mean.",
    }.get(status)
    return result(status, candidates, parsed.street, message)
