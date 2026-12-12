from zeus_pipelines.insurance_averages import estimate_from_text, naic_state_averages

# Synthetic text with the same shape as the NAIC report's extracted PDF text.
NAIC = (
    "Table 1 Illinois 23,804.1 0.6 2,710,514.3 69.7 1,155,880.7 29.7 3,890,199.1 100.0 "
    "Indiana 7,143.8 0.3 1,643,298.7 78.9 432,338.3 20.8 2,082,780.7 100.0 "
    "Table 2 Illinois 23,804.1 0.6 185.7 0.0 301,403.5 7.7 2,084,303.6 53.6 686,871.8 17.7 "
    "Illinois 318,808.1 8.2 469,008.8 12.1 5,813.5 0.1 3,890,199.1 100.0 "
    # an interleaved Indiana tenant row right after an Illinois header (must not be used)
    "Illinois HO-4 % HO-6 % Total % Table 5 Total Exposure 379,309.6 87.7 53,028.7 12.3 432,338.3 100.0 "
    "Premium 63,875,623 74.9 21,376,461 25.1 85,252,084 100.0 Average $168 $403 $197 "
    "Total Exposure 23,804.1 0.9 185.7 0.0 301,403.5 11.0 2,084,303.6 76.2 Premium 17,448,673 0.5 "
    "138,749 0.0 397,613,092 10.6 2,799,851,185 74.9 Average $733 $747 $1,319 $1,343 "
    "Total Exposure 686,871.8 59.4 469,008.8 40.6 1,155,880.7 100.0 Premium 103,926,158 33.3 "
    "207,699,925 66.7 311,626,083 100.0 Average $151 $443 $270 "
)


def test_illinois_averages_verified_by_recomputation():
    assert naic_state_averages(NAIC, "Illinois") == {"HO-3": 1343.0, "HO-4": 151.0, "HO-6": 443.0}


def test_inconsistent_row_is_never_published():
    broken = NAIC.replace("Average $733 $747 $1,319 $1,343", "Average $733 $747 $1,319 $999")
    assert "HO-3" not in naic_state_averages(broken, "Illinois")


def test_marketplace_estimates_need_chicago_average_and_plausible_range():
    assert (
        estimate_from_text(
            "homeowners", "The average cost of home insurance in Chicago is $2,832 per year."
        )
        == 2832
    )
    assert (
        estimate_from_text(
            "renters", "In Chicago, renters pay an average of $15/month for coverage."
        )
        == 180
    )
    assert (
        estimate_from_text("renters", "Chicago renters average $5,000 per year.") is None
    )  # implausible
    assert (
        estimate_from_text("homeowners", "Nationally the average is $2,100 per year.") is None
    )  # not Chicago
