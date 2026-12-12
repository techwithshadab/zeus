"""Insurance providers directory (top 10 by Illinois market share), refreshed by the pipeline.

Reads ``serving.insurance_providers`` (contracts §6, ADR-0005). A neutral directory: rows are
ordered by official market share and the ordering rule is always returned for display. It is
live web data (Tavily from official sources), so it is always ``degraded: true`` and
``live: true``; expired rows are flagged.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from zeus_data._common import ToolError, apply_statement_timeout, guarded, parse_json
from zeus_data.models import (
    Citation,
    DataHealth,
    InsuranceProducts,
    InsuranceProvider,
    InsuranceProvidersResult,
    InsuranceSource,
)

LINES: tuple[str, ...] = ("homeowners", "renters")
_TRUST = {"official", "vetted", "news", "web"}
_PRODUCT_KEYS = ("ho3", "ho6_condo", "renters", "sewer_backup_endorsement")


def ordering_rule(year: int | None) -> str:
    when = f"NAIC {year}" if year else "NAIC"
    return f"By Illinois market share ({when}); not a recommendation"


def _products(raw) -> InsuranceProducts:
    data = parse_json(raw, {}) or {}
    return InsuranceProducts(
        **{k: data.get(k) if isinstance(data.get(k), bool) else None for k in _PRODUCT_KEYS}
    )


def _sources(raw) -> list[InsuranceSource]:
    return [
        InsuranceSource(
            title=str(s.get("title") or s["url"])[:200],
            url=s["url"],
            trust_level=s.get("trust_level") if s.get("trust_level") in _TRUST else "web",
            field=s.get("field"),
            quote=s.get("quote"),
        )
        for s in (parse_json(raw, []) or [])
        if isinstance(s, dict) and s.get("url")
    ]


@guarded
def get_insurance_providers(
    conn: Connection,
    line: str = "homeowners",
    *,
    timeout_seconds: float | None = None,
) -> InsuranceProvidersResult:
    """Insurer groups for one line of business, ordered by official Illinois market share."""
    line = (line or "homeowners").strip().lower()
    if line not in LINES:
        raise ToolError("invalid_input", "line must be 'homeowners' or 'renters'.")
    apply_statement_timeout(conn, timeout_seconds)
    if not conn.execute(text("select to_regclass('serving.insurance_providers')")).scalar():
        raise ToolError("not_found", "The insurance providers directory has not been built yet.")
    rows = (
        conn.execute(
            text(
                "select * from serving.insurance_providers where line = :line "
                "order by rank_by_market_share, insurer_name"
            ),
            {"line": line},
        )
        .mappings()
        .all()
    )
    if not rows:
        raise ToolError(
            "not_found",
            f"No official Illinois market-share ranking is available for {line} insurance. "
            "NAIC reports renters (tenant) policies inside homeowners multiple peril, so no "
            "separate renters ranking is published."
            if line == "renters"
            else f"No official Illinois market-share ranking is available for {line} insurance.",
        )

    now = datetime.now(UTC)
    providers: list[InsuranceProvider] = []
    citations: dict[str, Citation] = {}
    for r in rows:
        sources = _sources(r["sources"])
        expires_at = r.get("expires_at")
        providers.append(
            InsuranceProvider(
                rank_by_market_share=r["rank_by_market_share"],
                insurer_name=r["insurer_name"],
                naic_group_code=r.get("naic_group_code"),
                market_share_pct=r.get("market_share_pct"),
                market_share_year=r.get("market_share_year"),
                market_share_source_url=r["market_share_source_url"],
                writes_new_policies_il=r["writes_new_policies_il"]
                if r["writes_new_policies_il"] in ("yes", "no")
                else "unknown",
                products=_products(r["products"]),
                complaint_index=r.get("complaint_index"),
                complaint_index_year=r.get("complaint_index_year"),
                complaint_source_url=r.get("complaint_source_url"),
                average_premium_usd=r.get("average_premium_usd"),
                average_premium_source_url=r.get("average_premium_source_url"),
                official_site_url=r.get("official_site_url"),
                sources=sources,
                retrieved_at=r["retrieved_at"],
                expired=bool(expires_at and expires_at < now),
            )
        )
        for s in sources:
            citations.setdefault(
                s.url,
                Citation(
                    dataset_key="insurance_providers",
                    dataset_id="tavily",
                    title=s.title,
                    url=s.url,
                    record_ids=None,
                    as_of=r["retrieved_at"],
                ),
            )

    years = [p.market_share_year for p in providers if p.market_share_year]
    any_expired = any(p.expired for p in providers)
    return InsuranceProvidersResult(
        line=line,  # type: ignore[arg-type]
        ordering_rule=ordering_rule(max(years) if years else None),
        providers=providers,
        citations=list(citations.values()),
        data_health=[
            DataHealth(
                dataset_key="insurance_providers",
                status="stale" if any_expired else "fresh",
                last_ingested_at=max(p.retrieved_at for p in providers),
            )
        ],
        degraded=True,  # live web data is never treated as verified (contracts §5/§6)
    )
