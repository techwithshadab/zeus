"use client";

import { useRef } from "react";

export const RULES = [
  { h: "Most rentals follow the RLTO", p: "Chicago's Residential Landlord and Tenant Ordinance covers most apartments. It sets rules for deposits, repairs and notices. Owner-occupied buildings with six units or fewer are the main exception.", s: "Chicago Residential Landlord and Tenant Ordinance (RLTO)" },
  { h: "Get a deposit receipt", p: "Under the RLTO a landlord must give you a receipt for your security deposit. Keep it with your lease and your move-in photos.", s: "Chicago Residential Landlord and Tenant Ordinance (RLTO)" },
  { h: "Heat is required", p: "From September 15 to June 1, Chicago requires heat of at least 68°F from 8:30 a.m. to 10:30 p.m. and 66°F overnight. No heat? Tell the landlord in writing, then call 311.", s: "Chicago heat ordinance" },
  { h: "Radon must be disclosed", p: "Illinois sellers must disclose known radon test results and give buyers the state's radon pamphlet before the sale.", s: "Illinois Radon Awareness Act" },
  { h: "Lead service lines", p: "Many older Chicago homes get water through a lead service line. The City offers free lead-in-water test kits: request one through 311.", s: "City of Chicago Department of Water Management" },
  { h: "Sewer backup isn't automatic", p: "Most home and renters policies exclude water that backs up from the sewer unless you add a rider. In Chicago basements, ask for it.", s: "Standard HO-3 / HO-4 policy terms" },
  { h: "Wire fraud at closing", p: "Scammers send fake closing instructions by email. Before you wire, call your lawyer or title company at a number you already know.", s: "General consumer guidance" },
];

/** "Chicago rules worth knowing": scrollable cards, each naming its rule. */
export function Rules() {
  const row = useRef<HTMLUListElement>(null);
  const step = (d: number) => {
    const el = row.current;
    if (!el) return;
    const card = el.querySelector("li");
    const reduce = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ left: d * ((card?.clientWidth ?? 380) + 22), behavior: reduce ? "auto" : "smooth" });
  };
  return (
    <section id="rules" aria-labelledby="rules-heading" className="py-16 sm:py-24">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
          <h2 id="rules-heading" className="disp disp-h2">
            Chicago rules
            <br />
            worth knowing
          </h2>
          <div className="flex gap-2.5">
            <button type="button" aria-label="Previous rules" onClick={() => step(-1)} aria-controls="rules-row" className="grid h-[52px] w-[52px] place-items-center rounded-full border-[1.5px] border-ink">
              ←
            </button>
            <button type="button" aria-label="Next rules" onClick={() => step(1)} aria-controls="rules-row" className="grid h-[52px] w-[52px] place-items-center rounded-full border-[1.5px] border-ink">
              →
            </button>
          </div>
        </div>
        <ul
          id="rules-row"
          ref={row}
          tabIndex={0}
          aria-label="Chicago rules"
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") step(1);
            if (e.key === "ArrowLeft") step(-1);
          }}
          className="flex snap-x snap-mandatory gap-5 overflow-x-auto pb-3"
        >
          {RULES.map((r, i) => (
            <li key={r.h} className="flex min-h-[320px] flex-[0_0_min(400px,84vw)] snap-start flex-col rounded-[24px] bg-white p-7">
              <span className="disp text-[54px] leading-none text-goldtx" aria-hidden="true">
                {String(i + 1).padStart(2, "0")}
              </span>
              <h3 className="disp mt-3.5 mb-2.5 text-[28px]">{r.h}</h3>
              <p className="text-base text-[#3A4350]">{r.p}</p>
              <p className="mt-auto border-t border-line pt-2.5 text-[13px] text-soft">
                <span className="font-semibold">Rule:</span> {r.s}
              </p>
            </li>
          ))}
        </ul>
        <p className="mt-3.5 text-sm text-soft">General information, not legal advice. Each card names the rule so you can look it up.</p>
      </div>
    </section>
  );
}
