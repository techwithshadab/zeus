"""The ONE mapping from CPD ``primary_type`` to Zeus's broad crime categories.

Used by live ``get_area_crime_facts`` (DATA_MODE=live/auto). The pipeline's
``serving.area_crime_facts`` model must use the same mapping (contracts §2): when the dbt
model is written, mirror this table there (or seed it from this module).

* ``violent``  — offenses against a person: homicide, criminal sexual assault, robbery,
  assault, battery, kidnapping, human trafficking.
* ``property`` — burglary, theft, motor vehicle theft, arson, criminal damage.
* ``other``    — every other ``primary_type`` (narcotics, weapons, deceptive practice,
  trespass, public-peace offenses, ...), including types CPD adds in future.

Matching is on the upper-cased, whitespace-trimmed ``primary_type``.
"""

from __future__ import annotations

from typing import Literal

CrimeCategory = Literal["violent", "property", "other"]

VIOLENT_TYPES = frozenset(
    {
        "HOMICIDE",
        "CRIMINAL SEXUAL ASSAULT",
        "CRIM SEXUAL ASSAULT",  # pre-2019 spelling
        "ROBBERY",
        "ASSAULT",
        "BATTERY",
        "KIDNAPPING",
        "HUMAN TRAFFICKING",
    }
)
PROPERTY_TYPES = frozenset({"BURGLARY", "THEFT", "MOTOR VEHICLE THEFT", "ARSON", "CRIMINAL DAMAGE"})


def crime_category(primary_type: str | None) -> CrimeCategory:
    t = " ".join(str(primary_type or "").upper().split())
    if t in VIOLENT_TYPES:
        return "violent"
    if t in PROPERTY_TYPES:
        return "property"
    return "other"
