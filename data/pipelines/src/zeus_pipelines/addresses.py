"""Chicago street-address normalization (Python mirror of the SQL function).

The warehouse uses ``clean.parse_address`` / ``clean.normalize_address``
(created by the dbt macro ``create_address_functions``). This module implements
the same rules so query-time code (e.g. ``resolve_location``) normalizes user
input exactly the way the warehouse normalized the data. Both are tested
against the same cases.

Canonical form: ``"<number> <dir> <name> <type>"`` — uppercase, directional as
one letter, USPS street-type abbreviation, no unit / city / state / ZIP, and
an address range reduced to its first number ("1133-1155" → "1133").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DIRECTIONS = {"N": "N", "S": "S", "E": "E", "W": "W",
              "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}

STREET_TYPES = {
    "AVENUE": "AVE", "AVE": "AVE", "AV": "AVE", "AVN": "AVE",
    "STREET": "ST", "STR": "ST", "ST": "ST",
    "BOULEVARD": "BLVD", "BLVD": "BLVD", "BLV": "BLVD", "BL": "BLVD",
    "ROAD": "RD", "RD": "RD",
    "DRIVE": "DR", "DR": "DR", "DRV": "DR",
    "PLACE": "PL", "PL": "PL",
    "COURT": "CT", "CT": "CT",
    "PARKWAY": "PKWY", "PKWY": "PKWY", "PKY": "PKWY",
    "TERRACE": "TER", "TERR": "TER", "TER": "TER",
    "LANE": "LN", "LN": "LN",
    "HIGHWAY": "HWY", "HWY": "HWY",
    "EXPRESSWAY": "EXPY", "EXPY": "EXPY",
    "SQUARE": "SQ", "SQ": "SQ",
    "CIRCLE": "CIR", "CIR": "CIR",
    "PLAZA": "PLZ", "PLZ": "PLZ",
    "TRAIL": "TRL", "TRL": "TRL",
    "WAY": "WAY", "WY": "WAY",
    "ROW": "ROW",
}

_CITY_STATE_ZIP = re.compile(r"\s+CHICAGO(\s+IL(LINOIS)?)?(\s+\d{5}(-\d{4})?)?\s*$")
_ZIP = re.compile(r"\s+(IL(LINOIS)?\s+)?\d{5}(-\d{4})?\s*$")
_UNIT = re.compile(
    r"\s(?:#\s*|(?:APT|APARTMENT|UNIT|STE|SUITE|FLOOR|FL|RM|ROOM)\b\s*#?\s*)([A-Z0-9-]*).*$"
)
_NUMBER = re.compile(r"^(\d+)[A-Z]?(-\d+[A-Z]?)?$")


@dataclass(frozen=True)
class ParsedAddress:
    number: str | None
    direction: str | None
    name: str | None
    street_type: str | None
    unit: str | None

    @property
    def normalized(self) -> str | None:
        parts = [p for p in (self.number, self.direction, self.name, self.street_type) if p]
        return " ".join(parts) or None


def parse_address(raw: str | None) -> ParsedAddress:
    if raw is None:
        return ParsedAddress(None, None, None, None, None)
    s = raw.upper().strip()
    s = re.sub(r"[.,]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = _CITY_STATE_ZIP.sub("", s)
    s = _ZIP.sub("", s)
    unit = None
    m = _UNIT.search(s)
    if m:
        unit = m.group(1) or None
        s = s[: m.start()]
    s = re.sub(r"[^A-Z0-9 /-]", " ", s)
    tokens = s.split()
    if not tokens:
        return ParsedAddress(None, None, None, None, unit)
    number = None
    m = _NUMBER.match(tokens[0])
    if m:
        number = m.group(1)
        tokens = tokens[1:]
    direction = None
    if len(tokens) > 1 and tokens[0] in DIRECTIONS:
        direction = DIRECTIONS[tokens[0]]
        tokens = tokens[1:]
    # Assessor style trailing unit: "1101 S STATE ST 1481" -> unit 1481
    if (
        unit is None
        and len(tokens) > 2
        and re.search(r"\d", tokens[-1])
        and tokens[-2] in STREET_TYPES
    ):
        unit = tokens[-1]
        tokens = tokens[:-1]
    street_type = None
    if len(tokens) > 1 and tokens[-1] in STREET_TYPES:
        street_type = STREET_TYPES[tokens[-1]]
        tokens = tokens[:-1]
    name = " ".join(tokens) or None
    return ParsedAddress(number, direction, name, street_type, unit)


def normalize_address(raw: str | None) -> str | None:
    return parse_address(raw).normalized
