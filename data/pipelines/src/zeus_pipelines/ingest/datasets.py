"""Registry of curated Socrata datasets (docs/contracts.md §0).

Adding a dataset = adding one ``DatasetConfig`` entry here. Everything else
(dlt resource, Dagster asset, ingestion log, ``serving.dataset_health`` row,
dbt source freshness) is derived from this registry.

Column subsets (``select``) keep the warehouse small and leave out personal
data we never serve (permit contact names, scofflaw defendant names, …).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

Portal = Literal["chicago", "cook_county"]
Strategy = Literal["replace", "append_supersede"]

# Chicago's eight assessor townships (City triad) — used to keep Cook County
# residential characteristics to Chicago only.
CHICAGO_TOWNSHIP_CODES = ("70", "71", "72", "73", "74", "75", "76", "77")


@dataclass(frozen=True)
class MonthlyPartitioning:
    """Monthly partitions on a floating-timestamp column.

    ``start`` is the earliest partition that *exists* (older history can be
    backfilled later); ``initial_months`` is how much the initial load and the
    unpartitioned CLI path cover.
    """

    field: str
    start: date
    initial_months: int
    align_to_year: bool = False  # start the initial window on Jan 1 (e.g. "5 full years + YTD")


@dataclass(frozen=True)
class DatasetConfig:
    key: str
    dataset_id: str
    portal: Portal
    title: str
    id_field: str  # natural record id used for provenance + record URLs (":id" = Socrata row id)
    freshness_sla_hours: int
    strategy: Strategy = "replace"
    select: tuple[str, ...] = ()
    where: str | None = None  # static server-side SoQL filter
    incremental_field: str | None = None  # cursor; ":updated_at" is the Socrata system field
    partitioning: MonthlyPartitioning | None = None
    latest_year_field: str | None = None  # Cook County: keep only max(year) under `where`
    page_size: int = 50_000
    # Keyset paging (`$where key > last ORDER BY key`) on a unique text column instead of
    # $offset — needed for huge datasets where deep offsets time out server-side.
    keyset_field: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def table_name(self) -> str:
        return self.key

    @property
    def primary_key(self) -> str:
        """Column name of the record id *in the raw table*."""
        return "_socrata_id" if self.id_field == ":id" else self.id_field


DATASETS: tuple[DatasetConfig, ...] = (
    DatasetConfig(
        key="chi_building_violations",
        dataset_id="22u3-xenr",
        portal="chicago",
        title="Building Violations",
        id_field="id",
        freshness_sla_hours=48,
        strategy="append_supersede",
        incremental_field="violation_last_modified_date",
        select=(
            "id", "violation_last_modified_date", "violation_date", "violation_code",
            "violation_status", "violation_status_date", "violation_description",
            "violation_ordinance", "inspection_number", "inspection_status",
            "inspection_category", "department_bureau", "address", "street_number",
            "street_direction", "street_name", "street_type", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_building_permits",
        dataset_id="ydr8-5enu",
        portal="chicago",
        title="Building Permits",
        id_field="id",
        freshness_sla_hours=48,
        strategy="append_supersede",
        incremental_field=":updated_at",
        select=(
            "id", "permit_", "permit_status", "permit_milestone", "permit_type", "review_type",
            "application_start_date", "issue_date", "street_number", "street_direction",
            "street_name", "work_type", "work_description", "reported_cost", "total_fee",
            "residential_unit_change", "pin_list", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_311",
        dataset_id="v6vf-nfxy",
        portal="chicago",
        title="311 Service Requests",
        id_field="sr_number",
        freshness_sla_hours=48,
        strategy="append_supersede",
        incremental_field="last_modified_date",
        partitioning=MonthlyPartitioning("created_date", date(2018, 12, 1), initial_months=13),
        select=(
            "sr_number", "sr_type", "sr_short_code", "owner_department", "status", "origin",
            "created_date", "last_modified_date", "closed_date", "street_address", "zip_code",
            "street_number", "street_direction", "street_name", "street_type", "duplicate",
            "legacy_record", "parent_sr_number", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_crimes",
        dataset_id="ijzp-q8t2",
        portal="chicago",
        title="Crimes - 2001 to Present",
        id_field="id",
        freshness_sla_hours=72,
        strategy="append_supersede",
        incremental_field="updated_on",
        # 5 full years + year to date
        partitioning=MonthlyPartitioning(
            "date", date(2001, 1, 1), initial_months=60, align_to_year=True
        ),
        # No block / case number: crime is only ever served at Community Area level (D3).
        select=(
            "id", "date", "iucr", "primary_type", "description", "arrest", "domestic",
            "fbi_code", "community_area", "year", "updated_on", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_wards_2023",
        dataset_id="p293-wvbd",
        portal="chicago",
        title="Boundaries - Wards (2023-)",
        id_field="ward",
        freshness_sla_hours=24 * 30,
        select=("ward", "the_geom"),
    ),
    DatasetConfig(
        key="chi_community_areas",
        dataset_id="igwz-8jzy",
        portal="chicago",
        title="Boundaries - Community Areas",
        id_field="area_numbe",
        freshness_sla_hours=24 * 30,
        select=("area_numbe", "community", "the_geom"),
    ),
    DatasetConfig(
        key="chi_scofflaw",
        dataset_id="crg5-4zyp",
        portal="chicago",
        title="Building Code Scofflaw List",
        id_field="record_id",
        freshness_sla_hours=24 * 7,
        select=(
            "record_id", "address", "secondary_address", "tertiary_address",
            "circuit_court_case_number", "building_list_date", "owner_list_date",
            "community_area_number", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_vacant_violations",
        dataset_id="kc9i-wq85",
        portal="chicago",
        title="Vacant and Abandoned Buildings - Violations",
        id_field=":id",
        freshness_sla_hours=24 * 7,
        select=(
            "docket_number", "violation_number", "issued_date", "issuing_department",
            "last_hearing_date", "property_address", "violation_type",
            "disposition_description", "total_fines", "current_amount_due",
            "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_house_share_prohibited",
        dataset_id="7bzs-jsyj",
        portal="chicago",
        title="House Share Prohibited Buildings List",
        id_field="application_id",
        freshness_sla_hours=24 * 7,
        select=(
            "application_id", "address_number", "street_direction", "street_name",
            "street_type", "number_of_units", "pin", "vote_date", "recorded_date",
            "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="chi_affordable_rental",
        dataset_id="s6ha-ppgi",
        portal="chicago",
        title="Affordable Rental Housing Developments",
        id_field=":id",
        freshness_sla_hours=24 * 30,
        select=(
            "community_area_number", "property_type", "property_name", "address", "zip_code",
            "management_company", "units", "latitude", "longitude",
        ),
    ),
    DatasetConfig(
        key="cc_parcel_universe",
        dataset_id="nj4t-kc8j",
        portal="cook_county",
        title="Assessor - Parcel Universe",
        id_field="row_id",
        freshness_sla_hours=24 * 30,
        where="triad_name = 'City'",
        latest_year_field="year",
        page_size=10_000,
        keyset_field="pin",  # 50M-row dataset: deep $offset pages time out server-side
        select=(
            "row_id", "pin", "pin10", "year", "class", "triad_name", "township_name",
            "township_code", "nbhd_code", "zip_code", "lon", "lat", "census_tract_geoid",
        ),
    ),
    DatasetConfig(
        key="cc_parcel_addresses",
        dataset_id="3723-97qp",
        portal="cook_county",
        title="Assessor - Parcel Addresses",
        id_field="row_id",
        freshness_sla_hours=24 * 30,
        where="upper(prop_address_city_name) = 'CHICAGO'",
        latest_year_field="year",
        keyset_field="pin",
        # mail_address_name = Taxpayer of Record (not owner). Mailing addresses are not loaded.
        select=(
            "row_id", "pin", "pin10", "year", "prop_address_full", "prop_address_city_name",
            "prop_address_zipcode_1", "mail_address_name",
        ),
    ),
    DatasetConfig(
        key="cc_address_points",
        dataset_id="78yw-iddh",
        portal="cook_county",
        title="Cook County Address Points",
        id_field="objectid",
        freshness_sla_hours=24 * 90,
        where="upper(placename) = 'CHICAGO'",
        select=(
            "objectid", "add_number", "addnum_pre", "addnum_suf", "st_predir", "st_name",
            "st_postyp", "st_posdir", "post_code", "placename", "unit", "subaddtype",
            "subaddid", "cmpaddabrv", "lat", "long", "pin", "last_edited_date",
        ),
    ),
    DatasetConfig(
        key="cc_res_characteristics",
        dataset_id="x54s-btds",
        portal="cook_county",
        title="Assessor - Residential Improvement Characteristics",
        id_field="row_id",
        freshness_sla_hours=24 * 30,
        where="township_code in ({})".format(", ".join(f"'{c}'" for c in CHICAGO_TOWNSHIP_CODES)),
        latest_year_field="year",
        keyset_field="row_id",
        select=(
            "row_id", "pin", "year", "card", "class", "char_yrblt", "char_bldg_sf",
            "char_land_sf", "char_beds", "char_apts", "char_type_resd",
        ),
    ),
)

BY_KEY: dict[str, DatasetConfig] = {d.key: d for d in DATASETS}


def get(key: str) -> DatasetConfig:
    try:
        return BY_KEY[key]
    except KeyError:
        raise KeyError(f"unknown dataset key {key!r}; known: {sorted(BY_KEY)}") from None
