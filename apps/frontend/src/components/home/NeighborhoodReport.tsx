"use client";

import { useEffect, useState } from "react";
import { getAreaReport } from "@/lib/api/client";
import { isToolError, type AreaReportResult, type HomeMode } from "@/lib/api/types";
import type { CommunityArea } from "@/lib/community-areas";
import { CloseButton } from "../Drawer";
import { openChat } from "../chat/LetsChat";
import { AreaProfilePanel } from "../panels/AreaProfilePanel";
import { BoltCard } from "../panels/BoltCard";
import { LiveConditionsPanel } from "../panels/LiveConditionsPanel";
import { PanelError } from "../panels/PanelRenderer";
import { setWalkThroughMode } from "./WalkThrough";

const RIGHTS: Record<HomeMode, string[]> = {
  rent: [
    "Get a written receipt for your security deposit.",
    "Take dated photos of every room on move-in day.",
    "Ask in writing whether the unit has open building violations or a known radon problem.",
    "Never pay or wire money for a place you haven't seen in person.",
  ],
  buy: [
    "Ask for the seller's disclosure report and radon disclosure before you offer.",
    "Make the offer depend on an inspection you choose; add a radon test and sewer scope.",
    "Ask whether the home has a lead water service line.",
    "Confirm closing wire instructions by phone at a number you already know.",
  ],
};

/** The Neighborhood home report shown in the drawer. Starts with the bolt of clarity. */
export function NeighborhoodReport({ area, mode, setMode, onClose }: {
  area: CommunityArea;
  mode: HomeMode;
  setMode: (m: HomeMode) => void;
  onClose: () => void;
}) {
  const [report, setReport] = useState<AreaReportResult | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const ctrl = new AbortController();
    setReport(null);
    setError("");
    getAreaReport(area.number, mode, ctrl.signal)
      .then(setReport)
      .catch((e: Error) => {
        if (e.name !== "AbortError") setError(e.message || "We couldn't load this report.");
      });
    return () => ctrl.abort();
  }, [area.number, mode]);

  const doing = mode === "buy" ? "buying" : "renting";

  return (
    <div>
      <div className="sticky top-0 z-10 border-b border-line bg-paper px-6 pt-5 pb-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-soft">
              {area.side} · Community Area {area.number} · Cook County
            </p>
            <h2 id="report-title" className="disp mt-1 text-[clamp(34px,6vw,44px)]">
              {area.name}
            </h2>
          </div>
          <CloseButton onClick={onClose} label="Close report" />
        </div>
        <div className="seg mt-3" role="group" aria-label="Renting or buying">
          <button type="button" aria-pressed={mode === "rent"} onClick={() => setMode("rent")}>
            Renting
          </button>
          <button type="button" aria-pressed={mode === "buy"} onClick={() => setMode("buy")}>
            Buying
          </button>
        </div>
      </div>

      <div className="grid gap-4 px-6 pt-5 pb-10" aria-busy={!report && !error}>
        {error && (
          <p role="alert" className="rounded-[16px] border border-high/40 bg-white p-4 text-high">
            {error}
          </p>
        )}
        {!report && !error && (
          <p role="status" className="text-soft">
            Loading the home report…
          </p>
        )}
        {report && (
          <>
            <BoltCard step={report.next_step} />
            {isToolError(report.live_conditions) ? (
              <PanelError title="Live conditions" error={report.live_conditions.error} />
            ) : (
              <LiveConditionsPanel data={report.live_conditions} />
            )}
            {isToolError(report.area_profile) ? (
              <PanelError title="Area Profile" error={report.area_profile.error} />
            ) : (
              <AreaProfilePanel data={report.area_profile} />
            )}
            <section aria-labelledby="rights-heading" className="rounded-[20px] border border-line bg-white p-5">
              <h3 id="rights-heading" className="text-lg font-bold">
                {mode === "buy" ? "Protect your purchase" : "Your rights as a renter"}
              </h3>
              <ul className="mt-2 divide-y divide-line">
                {RIGHTS[mode].map((r) => (
                  <li key={r} className="relative py-2 pl-7">
                    <span className="absolute top-[13px] left-0.5 h-3 w-3 rounded-[4px] bg-gold" aria-hidden="true" />
                    {r}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-sm text-soft">General information, not legal advice.</p>
            </section>
            <div className="flex flex-col gap-3 rounded-[20px] bg-night p-5 text-white">
              <p className="font-bold">Talk it through with Zeus</p>
              <p className="text-[#D6DCE4]">
                Zeus will know you&apos;re {doing} in {area.name}.
              </p>
              <button
                type="button"
                className="pill pill-light self-start"
                onClick={() => {
                  onClose();
                  openChat({ mode, areaName: area.name, question: `What should I know about ${doing} in ${area.name}?` });
                }}
              >
                Ask Zeus about {area.name}
              </button>
            </div>
            <a
              href="#checklist"
              className="pill pill-dark self-start"
              onClick={() => {
                setWalkThroughMode(mode);
                onClose();
              }}
            >
              Open the {doing} walk-through
            </a>
          </>
        )}
      </div>
    </div>
  );
}
