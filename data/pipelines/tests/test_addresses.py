import pytest
from zeus_pipelines.addresses import normalize_address, parse_address

# Same cases as dbt_project/tests/assert_address_normalization.sql (the SQL mirror).
CASES = [
    ("1763 West Wellington Avenue", "1763 W WELLINGTON AVE", None),
    ("3414 W. Diversey Ave.", "3414 W DIVERSEY AVE", None),
    ("1133-1155 S State St", "1133 S STATE ST", None),
    ("2400 N Milwaukee Ave Apt 3R", "2400 N MILWAUKEE AVE", "3R"),
    ("1101 S STATE ST 1481", "1101 S STATE ST", "1481"),
    ("3300 W BELMONT AVE, CHICAGO, IL 60618", "3300 W BELMONT AVE", None),
    ("5 N Wabash Ave #400", "5 N WABASH AVE", "400"),
    ("9332 S LASALLE ", "9332 S LASALLE", None),
    ("1234 N Lake Shore Drive Unit 12B", "1234 N LAKE SHORE DR", "12B"),
    ("100 W Randolph Street Floor 9", "100 W RANDOLPH ST", "9"),
    ("4612 S CALIFORNIA AVENUE", "4612 S CALIFORNIA AVE", None),
    ("6000 N BROADWAY", "6000 N BROADWAY", None),
    ("2000 S MARTIN LUTHER KING JR DRIVE", "2000 S MARTIN LUTHER KING JR DR", None),
    ("N MICHIGAN AVE", "N MICHIGAN AVE", None),
]


@pytest.mark.parametrize(("raw", "expected", "unit"), CASES)
def test_normalize_matches_sql_cases(raw, expected, unit):
    assert normalize_address(raw) == expected
    assert parse_address(raw).unit == unit


def test_components():
    p = parse_address("3300 West Belmont Avenue")
    assert (p.number, p.direction, p.name, p.street_type) == ("3300", "W", "BELMONT", "AVE")


def test_empty_inputs():
    assert normalize_address(None) is None
    assert normalize_address("   ") is None


def test_direction_only_stripped_when_followed_by_name():
    # "N" alone is the street name, not a direction
    assert normalize_address("100 N") == "100 N"
