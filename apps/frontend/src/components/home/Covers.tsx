"use client";

import { useState } from "react";

const COVERS = [
  {
    h: "Protection",
    p: "Your rights as a renter or new owner, deposits, disclosures and the scams that target first-timers.",
    f: "Most Chicago rentals fall under the Residential Landlord and Tenant Ordinance (RLTO). Owner-occupied buildings with six units or fewer are the main exception.",
  },
  {
    h: "What to check",
    p: "A room-by-room walk-through for renting or buying, with the red flags and the questions to ask.",
    f: "Chicago's housing is old: two-flats, bungalows and greystones from the early 1900s. Basements, porches and windows are where the surprises live.",
  },
  {
    h: "Maintenance & inspections",
    p: "What a home inspection covers and what it doesn't, the specialists worth adding, and a seasonal plan.",
    f: "In older Chicago homes, add a sewer scope to the inspection: the line from the house to the street is the owner's to fix.",
  },
  {
    h: "Insurance cost",
    p: "What homeowners and renters insurance usually costs in your neighborhood, and what changes the price.",
    f: "Basement water from a sewer backup is usually not covered unless you add it. In Chicago, add it.",
  },
  {
    h: "Radon",
    p: "Your area's radon test results, what a test costs, and what happens if it's high.",
    f: "The EPA action level is 4 pCi/L. Illinois sellers must disclose known radon results and give buyers the state radon pamphlet.",
  },
];

/** "What Zeus covers": five topics, each with a Chicago fact. */
export function Covers() {
  const [active, setActive] = useState(0);
  const c = COVERS[active];
  return (
    <section id="covers" aria-labelledby="covers-heading" className="py-16 sm:py-24">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-6">
          <h2 id="covers-heading" className="disp disp-h2">
            What Zeus covers
          </h2>
          <a href="#checklist" className="font-semibold text-ink underline">
            Start the walk-through →
          </a>
        </div>
        <div className="grid gap-8 lg:grid-cols-[7fr_5fr]">
          <ul className="border-t border-ink">
            {COVERS.map((item, i) => (
              <li key={item.h}>
                <button
                  type="button"
                  aria-pressed={i === active}
                  aria-controls="cover-fact"
                  onClick={() => setActive(i)}
                  className={`grid w-full grid-cols-[44px_minmax(0,1fr)] gap-2.5 border-b border-line px-2 py-5 text-left sm:grid-cols-[70px_minmax(0,1fr)] sm:px-4 ${
                    i === active ? "rounded-[22px] border-transparent bg-white" : ""
                  }`}
                >
                  <span className="pt-2 text-sm font-semibold text-ok">{String(i + 1).padStart(2, "0")}</span>
                  <span>
                    <span className={`disp block text-[clamp(28px,3.4vw,48px)] ${i === active ? "text-ink" : "text-[#3A4350]"}`}>{item.h}</span>
                    <span className="mt-2 block max-w-[36em] text-base text-soft">{item.p}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div id="cover-fact" aria-live="polite" className="self-start rounded-[28px] bg-night p-6 text-white lg:sticky lg:top-24">
            <p className="text-xs font-bold tracking-[0.06em] text-gold uppercase">Chicago fact · {c.h}</p>
            <p className="mt-2 text-lg leading-relaxed">{c.f}</p>
            <p className="mt-4 text-sm text-night-soft">{String(active + 1).padStart(2, "0")} / 05 · General information.</p>
          </div>
        </div>
      </div>
    </section>
  );
}
