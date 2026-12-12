"use client";

import { useEffect, useState } from "react";
import { getInsuranceAverages, getInsuranceProviders } from "@/lib/api/client";
import { isToolError, type InsuranceAveragesResult, type InsuranceEstimate, type InsuranceProvidersResult, type InsuranceSource } from "@/lib/api/types";
import { money } from "@/lib/format";
import { TrustBadge } from "../TrustBadge";
import { InsuranceProvidersPanel } from "../panels/InsuranceProvidersPanel";

export interface OfficialSummary {
  homeowners_annual_usd: number | null;
  renters_monthly_usd: number | null;
  condo_annual_usd: number | null;
  data_year: number | null;
  source: InsuranceSource | null;
  basis: string | null;
}

/**
 * The statewide official figures. Older API versions only repeat the same statewide number on
 * every Community Area row; in that case it is shown once, with the row's stated basis.
 */
export function officialSummary(ins: InsuranceAveragesResult): OfficialSummary | null {
  const o = ins.official;
  if (o && (o.homeowners_annual_usd != null || o.renters_monthly_usd != null || o.condo_annual_usd != null)) {
    return {
      homeowners_annual_usd: o.homeowners_annual_usd,
      renters_monthly_usd: o.renters_monthly_usd ?? (o.renters_annual_usd != null ? Math.round(o.renters_annual_usd / 12) : null),
      condo_annual_usd: o.condo_annual_usd,
      data_year: o.data_year,
      source: o.source,
      basis: null,
    };
  }
  const rows = ins.averages;
  if (rows.length === 0) return null;
  const same = rows.every(
    (r) => r.homeowners_annual_usd === rows[0].homeowners_annual_usd && r.renters_monthly_usd === rows[0].renters_monthly_usd,
  );
  if (!same) return null;
  return {
    homeowners_annual_usd: rows[0].homeowners_annual_usd,
    renters_monthly_usd: rows[0].renters_monthly_usd,
    condo_annual_usd: null,
    data_year: null,
    source: null,
    basis: rows[0].basis ?? null,
  };
}

const LINE_LABEL: Record<InsuranceEstimate["line"], string> = { homeowners: "Homeowners", renters: "Renters", condo: "Condo" };

function hostname(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function Stat({ label, value, unit }: { label: string; value: number | null; unit: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-[15px] text-soft">{label}</dt>
      <dd className="mt-1">
        {value != null ? (
          <>
            <span className="font-display text-[34px] leading-none font-bold tracking-[-0.02em] tabular-nums">{money(value)}</span>{" "}
            <span className="text-[15px] text-soft">{unit}</span>
          </>
        ) : (
          <span className="text-[15px] text-soft">Not published</span>
        )}
      </dd>
    </div>
  );
}

/** /insurance: official Illinois averages, clearly separated web estimates, and the insurer directory. */
export function InsuranceOverview() {
  const [ins, setIns] = useState<InsuranceAveragesResult | null>(null);
  const [insError, setInsError] = useState(false);
  const [providers, setProviders] = useState<InsuranceProvidersResult | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    getInsuranceAverages(ctrl.signal)
      .then(setIns)
      .catch((e: Error) => e.name !== "AbortError" && setInsError(true));
    getInsuranceProviders("homeowners", ctrl.signal)
      .then((r) => !isToolError(r) && r.providers.length > 0 && setProviders(r))
      .catch(() => undefined); // optional section: hidden if unavailable
    return () => ctrl.abort();
  }, []);

  const summary = ins ? officialSummary(ins) : null;
  const estimates = ins?.estimates ?? [];

  return (
    <section aria-labelledby="insurance-heading" className="mx-auto max-w-[1200px] px-4 pt-10 sm:px-6 sm:pt-16">
      <div className="max-w-[720px]">
        <h1 id="insurance-heading" className="h1">
          Home insurance in Illinois
        </h1>
        <p className="lede mt-3">
          What coverage usually costs, so you know what&apos;s normal before you get quotes. In Chicago, ask for sewer backup
          coverage: most policies leave it out.
        </p>
      </div>

      <div className="mt-8 grid gap-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <section aria-labelledby="official-heading" className="card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="official-heading" className="h3">
              Official Illinois averages
            </h2>
            <TrustBadge level="official" />
          </div>
          <p className="mt-1 text-sm font-semibold text-goldtx">Averages, not quotes</p>
          {insError ? (
            <p role="status" className="mt-4 text-soft">Insurance averages aren&apos;t available right now.</p>
          ) : !ins ? (
            <p role="status" className="mt-4 text-soft">Loading insurance averages…</p>
          ) : !summary ? (
            <p role="status" className="mt-4 text-soft">{ins.note}</p>
          ) : (
            <>
              <dl className="mt-5 grid gap-5 sm:grid-cols-3">
                <Stat label="Homeowners" value={summary.homeowners_annual_usd} unit="a year" />
                <Stat label="Renters" value={summary.renters_monthly_usd} unit="a month" />
                <Stat label="Condo" value={summary.condo_annual_usd} unit="a year" />
              </dl>
              <p className="mt-5 text-sm text-soft">
                {ins.note.replace(/^Averages, not quotes\.\s*/i, "")} These are statewide figures: no official source publishes averages by neighborhood.
              </p>
              {(summary.source || summary.basis) && (
                <p className="mt-2 text-sm text-soft">
                  Source:{" "}
                  {summary.source ? (
                    <a href={summary.source.url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
                      {summary.source.title}
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  ) : (
                    summary.basis
                  )}
                  {summary.data_year != null && <> ({summary.data_year} data)</>}
                </p>
              )}
            </>
          )}
        </section>

        {estimates.length > 0 && (
          <section aria-labelledby="estimates-heading" className="card-quiet p-5 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="estimates-heading" className="h3">
                Web estimates for Chicago
              </h2>
              <TrustBadge level="web" />
            </div>
            <p className="mt-1 text-sm text-soft">Lower trust: published by quote-comparison sites, and methods vary.</p>
            <ul className="mt-4 divide-y divide-hair">
              {estimates.map((e) => (
                <li key={`${e.line}-${e.source.url}`} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5">
                  <span>
                    <span className="font-semibold">{LINE_LABEL[e.line]}</span>{" "}
                    <a href={e.source.url} target="_blank" rel="noopener noreferrer" className="text-sm text-accent underline">
                      {hostname(e.source.url)}
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  </span>
                  <span className="font-semibold tabular-nums">
                    {e.line === "renters" ? `${money(e.monthly_usd)} a month` : `${money(e.annual_usd)} a year`}
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-sm text-soft">Not a recommendation, and not a quote.</p>
          </section>
        )}
      </div>

      {providers && (
        <div className="mt-4">
          <InsuranceProvidersPanel data={providers} title="Largest home insurers in Illinois" headingLevel={2} />
        </div>
      )}
    </section>
  );
}
