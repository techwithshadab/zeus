"""zeus-data: the one read-only query library behind the chicago-data MCP server and the API.

Every public function takes a SQLAlchemy ``Connection`` first and returns either a
typed result model (with ``citations``, ``data_health`` and ``degraded``) or an
``ErrorResult`` (``{"error": {"code", "message"}}``). They never raise.
"""

from zeus_data.area import CRIME_CAVEAT, get_area_crime_facts, get_area_profile
from zeus_data.building import get_building_dossier
from zeus_data.db import create_readonly_engine, read_connection
from zeus_data.health import list_dataset_health
from zeus_data.insurance import get_insurance_providers
from zeus_data.live import query_dataset
from zeus_data.live_conditions import get_live_conditions
from zeus_data.location import resolve_location
from zeus_data.models import (
    AreaCrimeFactsResult,
    AreaProfileResult,
    BuildingDossierResult,
    Citation,
    DataHealth,
    DatasetHealthResult,
    ErrorResult,
    InsuranceProvidersResult,
    LiveConditionsResult,
    QueryDatasetResult,
    ResolveLocationResult,
)

__all__ = [
    "CRIME_CAVEAT",
    "AreaCrimeFactsResult",
    "AreaProfileResult",
    "LiveConditionsResult",
    "BuildingDossierResult",
    "Citation",
    "DataHealth",
    "DatasetHealthResult",
    "ErrorResult",
    "InsuranceProvidersResult",
    "QueryDatasetResult",
    "ResolveLocationResult",
    "create_readonly_engine",
    "get_area_crime_facts",
    "get_area_profile",
    "get_live_conditions",
    "get_building_dossier",
    "get_insurance_providers",
    "list_dataset_health",
    "query_dataset",
    "read_connection",
    "resolve_location",
]
