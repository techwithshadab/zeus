from zeus_data._common import collapse_same_address


def test_same_address_multiple_parcels_resolves_with_note():
    cands = [{"normalized_address": "121 N LA SALLE ST"} for _ in range(4)]
    status, note = collapse_same_address("ambiguous", cands)
    assert status == "resolved" and "4 tax parcels" in note


def test_different_addresses_stay_ambiguous():
    cands = [
        {"normalized_address": "5134 W BELMONT AVE"},
        {"normalized_address": "5142 W BELMONT AVE"},
    ]
    assert collapse_same_address("ambiguous", cands) == ("ambiguous", None)


def test_other_statuses_untouched():
    assert collapse_same_address("not_found", []) == ("not_found", None)
