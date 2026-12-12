"""Private individuals' names are withheld from ``taxpayer_of_record`` (privacy decision)."""

import pytest
from zeus_data import get_building_dossier
from zeus_data.models import TaxpayerOfRecord
from zeus_data.privacy import INDIVIDUAL_WITHHELD_EXPLANATION, is_organisation


@pytest.mark.parametrize(
    "name",
    [
        "EXAMPLE PROPERTY HOLDINGS LLC",
        "Example Holdings L.L.C.",
        "ACME INC",
        "ACME CORP",
        "ACME CORPORATION",
        "ACME COMPANY",
        "SMITH & CO",
        "SMITH AND CO",
        "ACME LP",
        "ACME LLP",
        "ACME LTD",
        "SMITH TRUST",
        "J Q SAMPLE TRUST",
        "CHICAGO TITLE LAND TR",
        "JOHN DOE TRUSTEE",
        "FIRST BANK OF CHICAGO",
        "SAMPLE CONDOMINIUM ASSN",
        "SAMPLE CONDO ASSOC",
        "LAKEVIEW HOMEOWNERS ASSOCIATION",
        "SAMPLE HOA",
        "ACME PROPERTIES",
        "ACME PROPERTY MGMT",
        "ACME MANAGEMENT",
        "ACME REALTY",
        "ACME PARTNERS",
        "ACME INVESTMENTS",
        "ACME FUND I",
        "ST SAMPLE CHURCH",
        "SAMPLE MINISTRIES",
        "SAMPLE UNIVERSITY",
        "SAMPLE COLLEGE",
        "SAMPLE HOSPITAL",
        "SAMPLE FOUNDATION",
        "CITY OF CHICAGO",
        "CHICAGO HOUSING AUTHORITY",
        "COOK COUNTY LAND BANK",
        "STATE OF ILLINOIS",
        "CHICAGO BOARD OF EDUCATION",
        "SAMPLE HOUSING COOPERATIVE",
        "acme llc",  # case-insensitive
    ],
)
def test_organisations_are_shown(name):
    assert is_organisation(name)
    t = TaxpayerOfRecord.from_assessor_name(name)
    assert t.value == name.strip()
    assert "not necessarily the deeded owner" in t.explanation


@pytest.mark.parametrize(
    "name",
    [
        "JOHN SMITH",
        "JANE Q RESIDENT",
        "JOHN CO",  # "CO" alone is ambiguous → withheld
        "COLLINS MARY",  # tokens must be whole words (CO, COLLEGE…)
        "TRACY BANKS",  # BANKS ≠ BANK
        "INCE PETER",  # INC must be a whole word
        "CORPUZ ANA",
        "TRUSTY JOE",
        "HOLDINGSWORTH ANN",
        "CURRENT OWNER",
        "TAXPAYER",
        "SMITH, JOHN & MARY",
    ],
)
def test_individuals_are_withheld(name):
    assert not is_organisation(name)
    t = TaxpayerOfRecord.from_assessor_name(name)
    assert t.value is None
    assert t.label == "Taxpayer of record"
    assert t.explanation == INDIVIDUAL_WITHHELD_EXPLANATION
    assert name.split()[0] not in t.model_dump_json()


@pytest.mark.parametrize("name", [None, "", "   "])
def test_missing_name_keeps_default_explanation(name):
    t = TaxpayerOfRecord.from_assessor_name(name)
    assert t.value is None
    assert "not necessarily the deeded owner" in t.explanation


def test_warehouse_dossier_withholds_individual(serving_conn):
    r = get_building_dossier(serving_conn, "1626600004")
    assert r.building.taxpayer_of_record.value is None
    assert r.building.taxpayer_of_record.explanation == INDIVIDUAL_WITHHELD_EXPLANATION
    assert "JOHN Q EXAMPLE" not in r.model_dump_json()


def test_warehouse_parcel_keeps_trust_name(serving_conn):
    r = get_building_dossier(serving_conn, "1432200002", "14322000021001")
    assert r.building.taxpayer_of_record.value == "SAMPLE CONDOMINIUM ASSN"
    assert r.parcel.taxpayer_of_record.value == "J Q SAMPLE TRUST"
