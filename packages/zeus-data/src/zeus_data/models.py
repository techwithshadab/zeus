"""Pydantic output models. Their JSON Schemas are what the UI and agents rely on."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

HealthStatus = Literal["fresh", "stale", "degraded"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- shared


class Citation(_Model):
    """Link from a claim to the Source Record(s) that support it."""

    dataset_key: str
    dataset_id: str
    title: str
    url: str = Field(
        description="Record URL when exactly one record is cited, otherwise the dataset page."
    )
    record_ids: list[str] | None = Field(
        default=None, description="`_source_record_id`s of the cited rows, when known."
    )
    as_of: datetime | None = Field(
        default=None, description="When this source was last ingested into Zeus."
    )


class DataHealth(_Model):
    dataset_key: str
    status: HealthStatus = Field(
        description="`degraded` is also reported when no health row exists for the dataset."
    )
    last_ingested_at: datetime | None = None


class _Result(_Model):
    citations: list[Citation]
    data_health: list[DataHealth]
    degraded: bool = Field(
        description="True when any dataset this result depends on is not `fresh`. "
        "Answers built on a degraded result must say so."
    )
    source_mode: Literal["warehouse", "live"] | None = Field(
        default=None,
        description="`warehouse`: Zeus's pre-built, quality-checked tables. `live`: fetched just "
        "now from the official City/County open-data portal (DATA_MODE, ADR-0008).",
    )


class ErrorDetail(_Model):
    code: Literal[
        "invalid_input",
        "not_found",
        "dataset_not_allowed",
        "invalid_query",
        "timeout",
        "upstream_error",
        "database_error",
        "internal_error",
    ]
    message: str


class ErrorResult(_Model):
    error: ErrorDetail


# --------------------------------------------------------------------------- resolve_location


class CommunityAreaRef(_Model):
    number: int | None
    name: str | None


class LocationCandidate(_Model):
    address_id: str
    normalized_address: str
    building_id: str | None
    pin14: str | None
    ward: int | None
    community_area: CommunityAreaRef
    lat: float | None
    lon: float | None
    confidence: float = Field(
        ge=0,
        le=1,
        description="Text-match similarity (1.0 = exact normalized match) multiplied by the "
        "address-to-building link confidence.",
    )


class ResolveLocationResult(_Result):
    query: str
    normalized_query: str | None = Field(
        default=None, description="The normalized street address Zeus searched for."
    )
    status: Literal["resolved", "ambiguous", "not_found", "outside_chicago"]
    candidates: list[LocationCandidate] = Field(
        max_length=5,
        description="`resolved`: the match first. `ambiguous`: ask the Resident to choose.",
    )
    message: str | None = None


# --------------------------------------------------------------------------- building dossier


class TaxpayerOfRecord(_Model):
    label: Literal["Taxpayer of record"] = "Taxpayer of record"
    value: str | None
    explanation: str = Field(
        default=(
            "The name on the Cook County Assessor's tax-bill mailing record. This is who "
            "receives the tax bill; it is not necessarily the deeded owner (land trusts and "
            "LLCs can hide the owner)."
        )
    )
    source_dataset_key: Literal["cc_parcel_addresses"] = "cc_parcel_addresses"

    @classmethod
    def from_assessor_name(cls, name: str | None) -> TaxpayerOfRecord:
        """Build from the raw Assessor mailing name, withholding private individuals' names.

        Always use this (never ``TaxpayerOfRecord(value=raw)``) so the privacy rule in
        :mod:`zeus_data.privacy` applies on every path.
        """
        from zeus_data.privacy import INDIVIDUAL_WITHHELD_EXPLANATION, public_taxpayer_name

        shown = public_taxpayer_name(name)
        if shown is None and name is not None and str(name).strip():
            return cls(value=None, explanation=INDIVIDUAL_WITHHELD_EXPLANATION)
        return cls(value=shown)


class Sr311ByType(_Model):
    label: str = "311 service requests by type, 12 months ending 30 days ago"
    counts: dict[str, int]
    note: str = Field(
        default=(
            "Request types with fewer than 3 requests are not shown, to protect residents who "
            "report problems. 311 volume reflects reporting habits, not only conditions."
        )
    )


class OpenViolation(BaseModel):
    model_config = ConfigDict(extra="allow")
    violation_code: str | None = None
    description: str | None = None
    status: str | None = None
    violation_date: date | None = None
    source_record_id: str | None = None


class RecentPermit(BaseModel):
    model_config = ConfigDict(extra="allow")
    permit_number: str | None = None
    permit_type: str | None = None
    work_description: str | None = None
    issue_date: date | None = None
    source_record_id: str | None = None


class BuildingDossier(_Model):
    building_id: str
    pin10: str
    primary_address: str | None
    addresses: list[str]
    lat: float | None
    lon: float | None
    ward: int | None
    community_area_number: int | None
    community_area_name: str | None
    year_built: int | None
    building_class: str | None
    num_units: int | None
    parcel_count: int | None
    violations_total: int | None
    violations_open: int | None
    violations_last_5y: int | None
    last_violation_date: date | None
    open_violations: list[OpenViolation]
    permits_last_10y: int | None
    last_permit_date: date | None
    recent_permits: list[RecentPermit]
    is_scofflaw: bool | None
    scofflaw_list_date: date | None
    vacant_violations: int | None
    house_share_prohibited: bool | None
    sr311_12m_by_type: Sr311ByType
    taxpayer_of_record: TaxpayerOfRecord
    source_freshness: dict[str, Any]
    data_as_of: datetime | None


class ParcelSummary(_Model):
    pin14: str
    building_id: str | None
    property_class: str | None
    township_name: str | None
    year_built: int | None
    bldg_sf: int | None
    land_sf: int | None
    beds: int | None
    apts: int | None
    taxpayer_of_record: TaxpayerOfRecord
    assessor_year: int | None
    data_as_of: datetime | None


class BuildingDossierResult(_Result):
    building: BuildingDossier
    parcel: ParcelSummary | None = Field(
        default=None, description="Present when `pin14` was requested and found."
    )
    message: str | None = None


# --------------------------------------------------------------------------- area profile


class Sr311TypeCount(BaseModel):
    model_config = ConfigDict(extra="allow")
    sr_type: str
    count: int


class AreaProfile(_Model):
    community_area_number: int
    community_area_name: str | None
    buildings_count: int | None
    violations_open_per_100_buildings: float | None
    permits_new_construction_12m: int | None
    sr311_12m_top_types: list[Sr311TypeCount]
    sr311_water_in_basement_12m: int | None
    affordable_developments: int | None
    affordable_units: int | None
    reporting_caveat: str | None
    source_freshness: dict[str, Any]
    data_as_of: datetime | None


class CitywideMetric(_Model):
    metric: str
    value: float | None
    unit: str | None
    context_for: str = Field(
        description="The area_profile field this citywide figure contextualizes."
    )
    data_as_of: datetime | None


class AreaProfileResult(_Result):
    profile: AreaProfile
    citywide_context: list[CitywideMetric] = Field(
        description="Citywide figures for context only. Never rank or label areas."
    )


# --------------------------------------------------------------------------- crime facts


class CrimeFactRow(_Model):
    year: int
    category: Literal["violent", "property", "other"]
    incidents: int
    is_year_to_date: bool


class AreaCrimeFactsResult(_Result):
    community_area_number: int
    rows: list[CrimeFactRow]
    caveat: str
    cpd_data_url: str


# --------------------------------------------------------------------------- live query


class QueryDatasetResult(_Result):
    dataset_key: str
    dataset_id: str
    rows: list[dict[str, Any]]
    row_count: int
    limit: int = Field(description="The limit actually applied (clamped to 1..50).")
    live: Literal[True] = True
    degraded: Literal[True] = Field(  # type: ignore[assignment]
        default=True, description="Live rows are not AI-Ready: always label them unverified."
    )
    notice: str = (
        "Live, unverified data straight from the open-data portal. It has not been resolved, "
        "quality-checked or matched to buildings by Zeus."
    )


# --------------------------------------------------------------------------- dataset health


class DatasetHealthRow(_Model):
    dataset_key: str
    dataset_id: str | None
    portal: str | None
    last_ingested_at: datetime | None
    source_rows_updated_at: datetime | None
    row_count: int | None
    freshness_sla_hours: int | None
    status: HealthStatus


class DatasetHealthResult(_Result):
    datasets: list[DatasetHealthRow]


# --------------------------------------------------------------------------- live conditions
LiveTopic = Literal[
    "radon",
    "air_quality",
    "weather_alerts",
    "flooding",
    "extreme_temperature",
    "utility_outages",
    "insurance_costs",
]
RiskLevel = Literal["low", "moderate", "high", "unknown"]


class LiveSource(_Model):
    title: str
    url: str
    trust_level: Literal["official", "vetted", "news", "web"]
    published_at: datetime | None = None


class LiveMetric(_Model):
    name: str
    value: float
    unit: str | None = None


class LiveCondition(_Model):
    topic: LiveTopic
    scope: Literal["community_area", "zip", "citywide"] = Field(
        description="Which scope this row came from (most specific available is used)."
    )
    headline: str
    summary: str
    level: RiskLevel = Field(
        description="Set only by explicit numeric rules (contracts §5); otherwise 'unknown'."
    )
    metric: LiveMetric | None = None
    sources: list[LiveSource]
    retrieved_at: datetime
    expired: bool = Field(description="True when past its refresh window (treat as stale).")


class LiveLocation(_Model):
    community_area_number: int | None
    community_area_name: str | None
    zip: str | None


class LiveConditionsResult(_Result):
    location: LiveLocation
    conditions: list[LiveCondition]
    live: Literal[True] = True


# --------------------------------------------------------------------------- insurance providers
InsuranceLine = Literal["homeowners", "renters"]


class InsuranceProducts(_Model):
    """Set only from the insurer's own site, with evidence in `sources`; null = not stated."""

    ho3: bool | None = None
    ho6_condo: bool | None = None
    renters: bool | None = None
    sewer_backup_endorsement: bool | None = None


class InsuranceSource(_Model):
    title: str
    url: str
    trust_level: Literal["official", "vetted", "news", "web"]
    field: str | None = Field(default=None, description="Which value this source supports.")
    quote: str | None = Field(default=None, description="The text the value was read from.")


class InsuranceProvider(_Model):
    rank_by_market_share: int = Field(
        description="Position by official Illinois market share. An ordering, not a rating."
    )
    insurer_name: str
    naic_group_code: str | None = None
    market_share_pct: float | None = None
    market_share_year: int | None = None
    market_share_source_url: str
    writes_new_policies_il: Literal["yes", "no", "unknown"]
    products: InsuranceProducts
    complaint_index: float | None = Field(
        default=None,
        description="NAIC complaint index (1.00 = national average for its size). Mention only "
        "with complaint_index_year and complaint_source_url.",
    )
    complaint_index_year: int | None = None
    complaint_source_url: str | None = None
    average_premium_usd: float | None = Field(
        default=None, description="Only if an official source publishes it per insurer."
    )
    average_premium_source_url: str | None = None
    official_site_url: str | None = Field(
        default=None, description="The insurer's own homepage (no affiliate or tracking links)."
    )
    sources: list[InsuranceSource]
    retrieved_at: datetime
    expired: bool = Field(description="True when past its refresh window (treat as stale).")


class InsuranceProvidersResult(_Result):
    line: InsuranceLine
    ordering_rule: str = Field(
        description="Always display this: the list is ordered by market share, not quality."
    )
    providers: list[InsuranceProvider]
    live: Literal[True] = True
