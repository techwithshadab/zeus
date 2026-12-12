"use client";

import { useState } from "react";
import type { HomeMode } from "@/lib/api/types";
import { COMMUNITY_AREAS, FEATURED_AREAS, SIDES, communityArea, type CommunityArea } from "@/lib/community-areas";
import { Drawer } from "../Drawer";
import { Chevron } from "../icons";
import { NeighborhoodReport } from "./NeighborhoodReport";

/** Neighborhood explorer: pick any Community Area (or a featured one) to open its home report in a drawer. */
export function Neighborhoods() {
  const [selected, setSelected] = useState<number>(FEATURED_AREAS[0]);
  const [openArea, setOpenArea] = useState<CommunityArea | null>(null);
  const [mode, setMode] = useState<HomeMode>("rent");

  const open = (n: number) => {
    const a = communityArea(n);
    if (a) setOpenArea(a);
  };

  return (
    <section id="neighborhoods" aria-labelledby="hoods-heading" className="mx-auto max-w-[1200px] px-4 pt-16 sm:px-6 sm:pt-24">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-end">
        <div>
          <h2 id="hoods-heading" className="h2">
            Explore a neighborhood
          </h2>
          <p className="mt-2 max-w-[34em] text-soft">
            Each of Chicago&apos;s 77 community areas has a home report: radon, live conditions, what neighbors report to 311, and
            your next step.
          </p>
        </div>
        <form
          className="flex flex-col gap-2 sm:flex-row sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            open(selected);
          }}
        >
          <div className="min-w-0 flex-1">
            <label htmlFor="area-picker" className="mb-2 block text-[15px] font-semibold">
              Community area
            </label>
            <select id="area-picker" value={selected} onChange={(e) => setSelected(Number(e.target.value))} className="field">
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
          <button type="submit" className="btn btn-secondary min-h-12" aria-haspopup="dialog">
            Open home report
          </button>
        </form>
      </div>

      <h3 className="sr-only">Featured neighborhoods</h3>
      <ul className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURED_AREAS.map((n) => {
          const a = communityArea(n)!;
          return (
            <li key={n}>
              <button
                type="button"
                aria-haspopup="dialog"
                onClick={() => open(n)}
                className="card group flex w-full items-center gap-4 p-4 text-left transition-shadow hover:shadow-[var(--shadow-float)] sm:p-5"
              >
                <span aria-hidden="true" className="grid h-11 w-11 shrink-0 place-items-center rounded-[12px] bg-bg font-display text-[15px] font-bold text-soft tabular-nums">
                  {a.number}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[17px] font-semibold text-ink">{a.name}</span>
                  <span className="block text-[14.5px] text-soft">
                    {a.side}
                    <span className="sr-only">, community area {a.number}. Open home report</span>
                  </span>
                </span>
                <span className="text-soft group-hover:text-ink">
                  <Chevron />
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      <Drawer open={openArea !== null} onClose={() => setOpenArea(null)} labelledBy="report-title" testId="report-drawer">
        {openArea && <NeighborhoodReport area={openArea} mode={mode} setMode={setMode} onClose={() => setOpenArea(null)} />}
      </Drawer>
    </section>
  );
}
