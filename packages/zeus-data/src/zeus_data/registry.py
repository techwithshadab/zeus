"""The single registry of source datasets (contracts §0).

This is the ONLY module allowed to hold Socrata dataset ids. Everything else
refers to datasets by their stable ``dataset_key``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import quote, urlencode


class Portal(StrEnum):
    CHICAGO = "data.cityofchicago.org"
    COOK_COUNTY = "datacatalog.cookcountyil.gov"


@dataclass(frozen=True, slots=True)
class Dataset:
    key: str
    dataset_id: str
    portal: Portal
    title: str
    # Socrata field that ``_source_record_id`` refers to; ``None`` = no per-record URL.
    id_field: str | None = None
    # May the agent query this dataset live via ``query_dataset``? See ``LIVE_QUERY_EXCLUSIONS``.
    live_query: bool = True

    @property
    def page_url(self) -> str:
        """Human-readable dataset page on the portal."""
        return f"https://{self.portal.value}/d/{self.dataset_id}"

    def resource_url(self, domain: str | None = None) -> str:
        """SODA resource endpoint (``domain`` overrides the portal host, e.g. from settings)."""
        return f"https://{domain or self.portal.value}/resource/{self.dataset_id}.json"

    def record_url(self, record_id: str) -> str:
        """Contracts §0 record URL pattern; falls back to the dataset page."""
        if not self.id_field:
            return self.page_url
        return f"{self.resource_url()}?{urlencode({self.id_field: record_id}, quote_via=quote)}"


_DATASETS: tuple[Dataset, ...] = (
    Dataset("chi_building_violations", "22u3-xenr", Portal.CHICAGO, "Building Violations", "id"),
    Dataset("chi_building_permits", "ydr8-5enu", Portal.CHICAGO, "Building Permits", "id"),
    Dataset("chi_311", "v6vf-nfxy", Portal.CHICAGO, "311 Service Requests", "sr_number"),
    # Crimes: Community-Area aggregates only (D3). Live access would expose block-level
    # incidents and invite area comparisons, so it is excluded from query_dataset.
    Dataset(
        "chi_crimes",
        "ijzp-q8t2",
        Portal.CHICAGO,
        "Crimes - 2001 to Present",
        "id",
        live_query=False,
    ),
    Dataset("chi_wards_2023", "p293-wvbd", Portal.CHICAGO, "Boundaries - Wards (2023-)"),
    Dataset("chi_community_areas", "igwz-8jzy", Portal.CHICAGO, "Boundaries - Community Areas"),
    Dataset("chi_scofflaw", "crg5-4zyp", Portal.CHICAGO, "Building Code Scofflaw List"),
    Dataset(
        "chi_vacant_violations",
        "kc9i-wq85",
        Portal.CHICAGO,
        "Vacant and Abandoned Buildings - Violations",
    ),
    Dataset(
        "chi_house_share_prohibited",
        "7bzs-jsyj",
        Portal.CHICAGO,
        "House Share Prohibited Buildings List",
    ),
    Dataset(
        "chi_affordable_rental",
        "s6ha-ppgi",
        Portal.CHICAGO,
        "Affordable Rental Housing Developments",
    ),
    Dataset("cc_parcel_universe", "nj4t-kc8j", Portal.COOK_COUNTY, "Assessor - Parcel Universe"),
    # Taxpayer names: live free-text search would enable people-search (architecture §10:
    # no profiling of private individuals). Served only via the building dossier.
    Dataset(
        "cc_parcel_addresses",
        "3723-97qp",
        Portal.COOK_COUNTY,
        "Assessor - Parcel Addresses",
        live_query=False,
    ),
    Dataset("cc_address_points", "78yw-iddh", Portal.COOK_COUNTY, "Cook County Address Points"),
    Dataset(
        "cc_res_characteristics",
        "x54s-btds",
        Portal.COOK_COUNTY,
        "Assessor - Residential Improvement Characteristics",
    ),
)

DATASETS: dict[str, Dataset] = {d.key: d for d in _DATASETS}

#: Keys accepted by ``query_dataset``.
LIVE_QUERY_ALLOWLIST: frozenset[str] = frozenset(d.key for d in _DATASETS if d.live_query)
LIVE_QUERY_EXCLUSIONS: frozenset[str] = frozenset(d.key for d in _DATASETS if not d.live_query)

#: Datasets each function depends on; any of them not ``fresh`` => ``degraded: true``.
REQUIRED: dict[str, tuple[str, ...]] = {
    "resolve_location": ("cc_address_points", "chi_wards_2023", "chi_community_areas"),
    "get_building_dossier": (
        "chi_building_violations",
        "chi_building_permits",
        "chi_311",
        "chi_scofflaw",
        "chi_vacant_violations",
        "chi_house_share_prohibited",
        "cc_parcel_universe",
        "cc_parcel_addresses",
        "cc_res_characteristics",
        "cc_address_points",
    ),
    "get_area_profile": (
        "chi_building_violations",
        "chi_building_permits",
        "chi_311",
        "chi_affordable_rental",
        "chi_community_areas",
        "cc_parcel_universe",
    ),
    "get_area_crime_facts": ("chi_crimes", "chi_community_areas"),
}


#: Socrata "computed region" boundary layers (DATA_MODE=live only). Not citable sources and not
#: in ``DATASETS``: they map a ``:@computed_region_<id>`` value on City rows back to a Community
#: Area number for datasets that carry no ``community_area`` column (e.g. Building Violations).
COMPUTED_REGIONS: dict[str, Dataset] = {
    "community_areas": Dataset(
        "chi_community_areas_region",
        "vrxf-vc4k",
        Portal.CHICAGO,
        "Community Areas (computed region)",
        live_query=False,
    ),
}


def get(key: str) -> Dataset:
    return DATASETS[key]
