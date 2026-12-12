import json

from zeus_agent_worker.grounding import SourceRegistry, StreamFilter, trust_level_for

VIOL = "https://data.cityofchicago.org/resource/22u3-xenr.json?id=1"
TAV = "https://www.chicago.gov/city/en/depts/bldgs.html"


def _registry() -> SourceRegistry:
    reg = SourceRegistry()
    mcp_blocks = [
        {
            "type": "text",
            "text": json.dumps(
                {
                    "citations": [
                        {"url": VIOL, "title": "Building Violations", "as_of": "2026-12-11"}
                    ]
                }
            ),
        }
    ]
    reg.register_tool_result("mcp__chicago-data__get_building_dossier", mcp_blocks)
    reg.register_tool_result(
        "mcp__tavily__tavily_search", {"results": [{"url": TAV, "title": "Dept. of Buildings"}]}
    )
    return reg


def test_registered_urls_become_numbered_footnotes():
    reg = _registry()
    f = StreamFilter(reg)
    text = f"Two open violations [[{VIOL}]]. DOB inspects porches [[{TAV}]].\n<<OUTCOME:resolved>>"
    out = "".join(f.feed(text[i : i + 7]) for i in range(0, len(text), 7)) + f.flush()
    assert out == "Two open violations [^c1]. DOB inspects porches [^c2].\n"
    assert f.outcome == "resolved"
    assert [c.trust_level for c in reg.cited()] == ["official", "official"]


def test_unregistered_url_is_dropped_and_flagged():
    reg = _registry()
    f = StreamFilter(reg)
    out = f.feed("Rent is capped [[https://made-up.example/rent]].") + f.flush()
    assert "[" not in out and "made-up" not in out
    assert reg.ungrounded == ["https://made-up.example/rent"]


def test_marker_split_across_chunks_is_held_back():
    reg = _registry()
    f = StreamFilter(reg)
    first = f.feed("Done. <<OUTCO")
    assert "<<" not in first
    rest = f.feed("ME:escalated>>") + f.flush()
    assert "OUTCOME" not in first + rest and f.outcome == "escalated"


def test_trust_levels():
    assert trust_level_for("https://www.cookcountyassessor.com/exemptions") == "official"
    assert trust_level_for("https://www.legalaidchicago.org/x") == "vetted"
    assert trust_level_for("https://chicago.suntimes.com/x") == "news"
    assert trust_level_for("https://randomblog.example/x") == "web"


def test_text_after_outcome_marker_is_discarded():
    f = StreamFilter(_registry())
    out = f.feed('Answer.\n<<OUTCOME:resolved>>\n\n"') + f.feed("more junk") + f.flush()
    assert out == "Answer.\n" and f.outcome == "resolved"


def test_next_step_marker_is_captured_and_hidden():
    f = StreamFilter(_registry())
    out = f.feed(
        "<<NEXT_STEP: Test the home for radon | 16% of local tests were high.>>\nAns"
    ) + f.feed("wer.\n<<OUTCOME:resolved>>")
    out += f.flush()
    assert out == "\nAnswer.\n"
    assert f.next_step == {
        "title": "Test the home for radon",
        "detail": "16% of local tests were high.",
        "action": None,
    }


def test_tool_citations_are_labelled_by_their_real_domain():
    reg = SourceRegistry()
    payload = {
        "citations": [
            {"url": "https://www.comed.com/outages/check-outage-status", "title": "Outage map"},
            {"url": "https://content.naic.org/report.pdf", "title": "NAIC"},
            {
                "url": "https://data.cityofchicago.org/resource/22u3-xenr.json?id=1",
                "title": "Violations",
            },
        ]
    }
    reg.register_tool_result("mcp__chicago-data__get_live_conditions", payload)
    labels = {c.title: c.trust_level for c in reg.by_url.values()}
    assert labels == {"Outage map": "vetted", "NAIC": "official", "Violations": "official"}


def test_nested_row_sources_from_chicago_data_are_citable():
    reg = SourceRegistry()
    reg.register_tool_result(
        "mcp__chicago-data__get_insurance_providers",
        {
            "citations": [{"url": "https://content.naic.org/x.pdf", "title": "NAIC"}],
            "providers": [
                {"insurer_name": "A", "sources": [{"url": "https://www.a.com/home", "title": "A"}]},
                {"insurer_name": "B", "sources": [{"url": "javascript:alert(1)", "title": "x"}]},
            ],
        },
    )
    assert reg.cite("https://www.a.com/home") and reg.cite("https://content.naic.org/x.pdf")
    assert reg.cite("javascript:alert(1)") is None
