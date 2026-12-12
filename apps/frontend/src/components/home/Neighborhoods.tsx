"use client";

import { useEffect, useState } from "react";
import { getInsuranceAverages, getInsuranceProviders } from "@/lib/api/client";
import { isToolError, type HomeMode, type InsuranceAveragesResult, type InsuranceProvidersResult } from "@/lib/api/types";
import { COMMUNITY_AREAS, FEATURED_AREAS, SIDES, communityArea, type CommunityArea } from "@/lib/community-areas";
import { money } from "@/lib/format";
import { Drawer } from "../Drawer";
import { NeighborhoodReport } from "./NeighborhoodReport";
import { InsuranceProvidersPanel } from "../panels/InsuranceProvidersPanel";

const PAL: [string, string][] = [
  ["#C46F4E", "#8C3F2B"],
  ["#5E7590", "#3F5670"],
  ["#B2563C", "#6E3A2A"],
  ["#7F9AB8", "#4F6782"],
  ["#A9866A", "#6E5A48"],
  ["#6E8F7A", "#46604F"],
];

function HoodArt({ i }: { i: number }) {
  const [a, b] = PAL[i % PAL.length];
  return (
    <svg viewBox="0 0 400 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true" className="block h-40 w-full">
      <rect width="400" height="200" fill="#2A3A4C" />
      <ellipse cx={80 + i * 40} cy="40" rx="70" ry="14" fill="#3C5068" />
      <rect x="0" y="100" width="70" height="100" fill={b} />
      <rect x="74" y="70" width="90" height="130" fill={a} />
      <path d="M168 200 V90 L214 60 L260 90 V200Z" fill={b} />
      <rect x="264" y="80" width="70" height="120" fill={a} />
      <rect x="338" y="110" width="62" height="90" fill={b} />
      <g fill="#F3D58A" opacity=".85">
        <rect x="90" y="90" width="16" height="20" />
        <rect x="128" y="90" width="16" height="20" />
        <rect x="280" y="100" width="14" height="18" />
        <rect x="200" y="110" width="14" height="20" />
      </g>
    </svg>
  );
}

/** Dark "Chicago neighborhoods" band: area picker, featured cards, insurance averages and the report drawer. */
export function Neighborhoods() {
  const [selected, setSelected] = useState<number>(FEATURED_AREAS[0]);
  const [openArea, setOpenArea] = useState<CommunityArea | null>(null);
  const [mode, setMode] = useState<HomeMode>("rent");
  const [insKind, setInsKind] = useState<"home" | "rent">("home");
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

  const insFor = (n: number) => ins?.averages.find((a) => a.community_area_number === n);
  const open = (n: number, m?: HomeMode) => {
    const a = communityArea(n);
    if (!a) return;
    if (m) setMode(m);
    setOpenArea(a);
  };
  const rows = [...(ins?.averages ?? [])].sort((a, b) => a.community_area_name.localeCompare(b.community_area_name));

  return (
    <section id="hoods" aria-labelledby="hoods-heading" className="dark-surface bg-night py-20 text-bg sm:py-28">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
          <h2 id="hoods-heading" className="disp disp-h2 text-white">
            Chicago
            <br />
            neighborhoods
          </h2>
          <p className="m-0 max-w-[26em] text-sm text-night-soft">
            Pick any of the 77 community areas for its home report: radon, live conditions, insurance, what neighbors report to 311
            and your next step.
          </p>
        </div>

        <form
          className="mb-8 flex flex-col gap-3 rounded-[26px] bg-night2 p-5 sm:flex-row sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            open(selected);
          }}
        >
          <div className="flex-1">
            <label htmlFor="area-picker" className="mb-1 block text-sm font-semibold text-white">
              Community area
            </label>
            <select
              id="area-picker"
              value={selected}
              onChange={(e) => setSelected(Number(e.target.value))}
              className="h-12 w-full rounded-[12px] border-[1.5px] border-night-soft bg-paper px-3 text-ink"
            >
              {SIDES.map((side) => (
                <optgroup key={side} label={side}>
                  {COMMUNITY_AREAS.filter((a) => a.side === side)
                    .sort((a, b) => a.name.localeCompare(b.name))
                    .map((a) => (
                      <option key={a.number} value={a.number}>
                        {a.name}
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </div>
          <button type="submit" className="pill pill-light" aria-haspopup="dialog">
            Open home report
          </button>
        </form>

        <div className="mb-8 rounded-[26px] bg-night2 p-5 sm:p-7">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
            <h3 className="disp text-3xl text-white">Average insurance cost by neighborhood</h3>
            <div className="seg seg-dark" role="group" aria-label="Insurance type">
              <button type="button" aria-pressed={insKind === "home"} onClick={() => setInsKind("home")}>
                Homeowners
              </button>
              <button type="button" aria-pressed={insKind === "rent"} onClick={() => setInsKind("rent")}>
                Renters
              </button>
            </div>
          </div>
          <p className="mb-3 text-sm font-semibold text-gold">Averages, not quotes</p>
          {insError ? (
            <p role="status" className="text-night-soft">Insurance averages aren&apos;t available right now.</p>
          ) : !ins ? (
            <p role="status" className="text-night-soft">Loading insurance averages…</p>
          ) : ins.averages.length === 0 ? (
            <p role="status" className="text-night-soft">{ins.note}</p>
          ) : (
            <div className="max-h-[26rem] overflow-y-auto rounded-[14px]" tabIndex={0} role="region" aria-label="Insurance averages table">
              <table className="w-full text-left text-[15px]">
                <caption className="sr-only">
                  Average {insKind === "home" ? "homeowners insurance per year" : "renters insurance per month"} by community area. Averages,
                  not quotes.
                </caption>
                <thead className="sticky top-0 bg-night2">
                  <tr className="border-b border-[#2A3441] text-night-soft">
                    <th scope="col" className="py-2 pr-3 font-semibold">Community area</th>
                    <th scope="col" className="py-2 pr-3 text-right font-semibold">
                      {insKind === "home" ? "Homeowners, per year" : "Renters, per month"}
                      {rows[0]?.basis && (
                        <span className="block text-xs font-normal text-night-soft">{rows[0].basis}</span>
                      )}
                    </th>
                    <th scope="col" className="py-2 text-right font-semibold">
                      <span className="sr-only">Report</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.community_area_number} className="border-b border-[#2A3441] last:border-0">
                      <th scope="row" className="py-1.5 pr-3 font-medium text-[#E6E9EE]">{r.community_area_name}</th>
                      <td className="py-1.5 pr-3 text-right font-semibold text-white tabular-nums">
                        {insKind === "home" ? `${money(r.homeowners_annual_usd)} /yr` : `${money(r.renters_monthly_usd)} /mo`}
                      </td>
                      <td className="py-1.5 text-right">
                        <button
                          type="button"
                          className="text-sm text-gold underline"
                          aria-haspopup="dialog"
                          onClick={() => open(r.community_area_number, insKind === "home" ? "buy" : "rent")}
                        >
                          Report<span className="sr-only"> for {r.community_area_name}</span>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {ins && ins.averages.length > 0 && <p className="mt-3 text-sm text-night-soft">{ins.note}</p>}
          {ins?.official?.source && (
            <p className="mt-1 text-xs text-night-soft">
              Official source:{" "}
              <a href={ins.official.source.url} target="_blank" rel="noopener noreferrer" className="text-gold underline">
                {ins.official.source.title}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            </p>
          )}
          {(() => {
            const est = (ins?.estimates ?? []).filter((e) => e.line === (insKind === "home" ? "homeowners" : "renters"));
            if (est.length === 0) return null;
            return (
              <div className="mt-4 rounded-[14px] border border-[#2A3441] p-3">
                <p className="text-sm font-semibold text-[#E6E9EE]">
                  Chicago estimates from comparison sites{" "}
                  <span className="ml-1 rounded border border-night-soft px-1.5 py-0.5 text-xs font-normal text-night-soft">
                    Web estimate · lower trust
                  </span>
                </p>
                <ul className="mt-2 space-y-1 text-sm text-[#E6E9EE]">
                  {est.map((e) => (
                    <li key={e.source.url} className="flex flex-wrap items-baseline gap-x-2">
                      <span className="font-semibold tabular-nums text-white">
                        {insKind === "home" ? `${money(e.annual_usd)} /yr` : `${money(e.monthly_usd)} /mo`}
                      </span>
                      <a href={e.source.url} target="_blank" rel="noopener noreferrer" className="text-gold underline">
                        {new URL(e.source.url).hostname.replace(/^www\./, "")}
                        <span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-xs text-night-soft">
                  Published by quote-comparison sites; methods vary. Not a recommendation, and not a quote.
                </p>
              </div>
            );
          })()}
          {providers && (
            <div className="mt-6 rounded-[14px] border border-[#2A3441] p-4 text-[#E6E9EE]">
              <h3 className="text-lg font-semibold text-white">Largest home insurers in Illinois</h3>
              <InsuranceProvidersPanel data={providers} dark />
            </div>
          )}
        </div>

        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURED_AREAS.map((n, i) => {
            const a = communityArea(n)!;
            const avg = insFor(n);
            return (
              <li key={n}>
                <button
                  type="button"
                  aria-haspopup="dialog"
                  onClick={() => open(n)}
                  className="flex h-full w-full flex-col overflow-hidden rounded-[26px] bg-night2 text-left text-inherit transition-transform hover:-translate-y-1"
                >
                  <HoodArt i={i} />
                  <span className="relative mx-3.5 -mt-12 mb-3.5 flex flex-1 flex-col rounded-[20px] bg-paper/95 p-4 text-ink">
                    <span className="font-serif text-[28px] leading-tight">{a.name}</span>
                    <span className="font-serif text-[15px] text-soft italic">{a.side}</span>
                    <span className="mt-3 grid grid-cols-2 gap-2.5 border-t border-line pt-3">
                      <span className="rounded-[14px] bg-sky2 px-3 py-2">
                        <span className="block text-[11px] font-bold tracking-[0.1em] text-accent uppercase">Homeowners avg.</span>
                        <span className="disp block text-2xl">{avg ? money(avg.homeowners_annual_usd) : "—"}</span>
                        <span className="text-xs text-soft">a year</span>
                      </span>
                      <span className="rounded-[14px] bg-sky2 px-3 py-2">
                        <span className="block text-[11px] font-bold tracking-[0.1em] text-accent uppercase">Renters avg.</span>
                        <span className="disp block text-2xl">{avg ? money(avg.renters_monthly_usd) : "—"}</span>
                        <span className="text-xs text-soft">a month</span>
                      </span>
                    </span>
                    <span className="mt-4 flex items-center justify-between font-semibold">
                      Open home report
                      <span className="grid h-9 w-9 place-items-center rounded-full bg-ink text-white" aria-hidden="true">
                        →
                      </span>
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      <Drawer open={openArea !== null} onClose={() => setOpenArea(null)} labelledBy="report-title" testId="report-drawer">
        {openArea && <NeighborhoodReport area={openArea} mode={mode} setMode={setMode} onClose={() => setOpenArea(null)} />}
      </Drawer>
    </section>
  );
}
