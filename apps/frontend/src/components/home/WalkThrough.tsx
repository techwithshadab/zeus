"use client";

import { useEffect, useState } from "react";
import type { HomeMode } from "@/lib/api/types";
import { BoltCard } from "../panels/BoltCard";

type Group = [string, [string, string][]];

export const WALKTHROUGH: Record<HomeMode, Group[]> = {
  rent: [
    ["Outside & entry", [["Front door and deadbolt lock properly", "Bring a key and try it"], ["Hallway and stair lights work", ""], ["Back porch feels solid, railings tight", "Chicago porches get inspected for a reason"]]],
    ["Kitchen & bath", [["Hot water arrives in under a minute", ""], ["No drips under the sinks", "Look with your phone light"], ["Outlets near water have test buttons", "Press: they should click off"]]],
    ["Rooms & safety", [["Every window opens, closes and locks", ""], ["Smoke and carbon monoxide alarms present", ""], ["Heat works: ask them to turn it on", "Even in summer"], ["No signs of pests: droppings, traps", ""]]],
    ["Paperwork", [["Deposit receipt promised in writing", ""], ["Asked about open violations and radon", ""], ["Repair contact written down", ""]]],
  ],
  buy: [
    ["Outside", [["Roof age known", "Over 20 years: budget for it"], ["Gutters carry water away from the house", ""], ["Porch and stairs solid", ""]]],
    ["Basement", [["No water marks or white crust on walls", "Sign of water getting in"], ["Sump pump present and runs", ""], ["Asked about sewer backup history", ""], ["Water service pipe: lead or copper?", "Lead is soft, dull and silver when scratched"]]],
    ["Systems", [["Furnace and water heater ages known", "Label on the side"], ["Electrical panel: breakers, no scorch marks", ""], ["Outlets near water have test buttons", ""]]],
    ["Paperwork", [["Seller's disclosure report received", ""], ["Radon disclosure received", ""], ["Inspection booked, with radon test and sewer scope", ""]]],
  ],
};

export const STORAGE_KEY = "zeus-walkthrough-v1";
const MODE_EVENT = "zeus:walkthrough-mode";

interface Saved {
  mode?: HomeMode;
  ticks?: Partial<Record<HomeMode, Record<string, boolean>>>;
}

function load(): Saved {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}") as Saved;
  } catch {
    return {};
  }
}
function save(s: Saved) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  } catch {
    /* storage may be unavailable (private mode); ticks just won't persist */
  }
}

/** Switch the walk-through to renting/buying from elsewhere (e.g. a Neighborhood report). */
export function setWalkThroughMode(mode: HomeMode) {
  save({ ...load(), mode });
  window.dispatchEvent(new CustomEvent<HomeMode>(MODE_EVENT, { detail: mode }));
}

const itemId = (g: number, i: number) => `g${g}i${i}`;

/** Walk-through checklist with a Renting/Buying toggle; ticks persist in localStorage. */
export function WalkThrough() {
  const [mode, setMode] = useState<HomeMode>("rent");
  const [ticks, setTicks] = useState<Record<string, boolean>>({});
  const [toast, setToast] = useState("");

  useEffect(() => {
    const s = load();
    const m = s.mode === "buy" ? "buy" : "rent";
    setMode(m);
    setTicks(s.ticks?.[m] ?? {});
    const onMode = (e: Event) => {
      const next = (e as CustomEvent<HomeMode>).detail;
      setMode(next);
      setTicks(load().ticks?.[next] ?? {});
    };
    window.addEventListener(MODE_EVENT, onMode);
    return () => window.removeEventListener(MODE_EVENT, onMode);
  }, []);

  function switchMode(m: HomeMode) {
    const s = load();
    save({ ...s, mode: m });
    setMode(m);
    setTicks(s.ticks?.[m] ?? {});
  }

  function toggle(id: string, checked: boolean) {
    const next = { ...ticks, [id]: checked };
    setTicks(next);
    const s = load();
    save({ ...s, ticks: { ...s.ticks, [mode]: next } });
  }

  const groups = WALKTHROUGH[mode];
  const all = groups.flatMap(([, items], g) => items.map((_, i) => itemId(g, i)));
  const done = all.filter((id) => ticks[id]).length;
  const finished = done === all.length;
  const doing = mode === "buy" ? "buying" : "renting";

  async function copy() {
    const lines = groups.flatMap(([title, items], g) => [
      title,
      ...items.map(([text], i) => `${ticks[itemId(g, i)] ? "[x]" : "[ ]"} ${text}`),
    ]);
    try {
      await navigator.clipboard.writeText(`Zeus walk-through (${doing})\n${lines.join("\n")}`);
      setToast("Checklist copied.");
    } catch {
      setToast("Copying isn't allowed here.");
    }
  }

  function reset() {
    const s = load();
    if (s.ticks) delete s.ticks[mode];
    save(s);
    setTicks({});
    setToast("Cleared. Start at the front door.");
  }

  return (
    <section id="checklist" aria-labelledby="checklist-heading" className="py-16 sm:py-24">
      <div className="mx-auto grid max-w-[1320px] gap-10 px-5 lg:grid-cols-[4fr_8fr]">
        <div className="lg:sticky lg:top-24 lg:self-start">
          <h2 id="checklist-heading" className="disp text-[clamp(44px,5vw,76px)]">
            The walk-through
          </h2>
          <p className="mt-4 text-soft">Take it on your phone when you see the place. Tick as you go; it stays in this browser.</p>
          <div className="seg my-4" role="group" aria-label="Renting or buying">
            <button type="button" aria-pressed={mode === "rent"} onClick={() => switchMode("rent")}>
              Renting
            </button>
            <button type="button" aria-pressed={mode === "buy"} onClick={() => switchMode("buy")}>
              Buying
            </button>
          </div>
          <div
            className="h-2 overflow-hidden rounded-full bg-[#E2DACB]"
            role="progressbar"
            aria-label="Walk-through progress"
            aria-valuemin={0}
            aria-valuemax={all.length}
            aria-valuenow={done}
          >
            <span className="block h-full bg-accent" style={{ width: `${(done / all.length) * 100}%` }} />
          </div>
          <p className="mt-1.5 text-sm text-soft" aria-live="polite">
            {done === 0 ? "Nothing checked yet. Start at the front door." : finished ? "All done. Nice work." : `${done} of ${all.length} checked`}
          </p>
          <div className="mt-4 flex flex-wrap gap-2.5">
            <button type="button" className="pill" onClick={copy}>
              Copy my list
            </button>
            <button type="button" className="pill" onClick={reset}>
              Start over
            </button>
          </div>
          <p className="mt-2 min-h-6 text-sm font-semibold text-ink" role="status">
            {toast}
          </p>
          {finished && (
            <div className="mt-3">
              <BoltCard
                label="Bolt of clarity"
                step={{
                  title:
                    mode === "buy"
                      ? "You've checked what a first look can catch. Now let a licensed inspector confirm it."
                      : "You've checked the place. Keep this list and your move-in photos until your deposit comes back.",
                  detail: "",
                  action: null,
                }}
              />
            </div>
          )}
        </div>
        <div className="grid gap-5 md:grid-cols-2">
          {groups.map(([title, items], g) => (
            <fieldset key={title} className="rounded-[22px] bg-white px-4 py-5">
              <legend className="sr-only">{title}</legend>
              <p className="disp mb-1.5 text-[22px]" aria-hidden="true">
                {title}
              </p>
              {items.map(([text, hint], i) => {
                const id = itemId(g, i);
                return (
                  <label key={id} htmlFor={`wt-${mode}-${id}`} className="flex cursor-pointer items-start gap-3 rounded-[12px] px-2 py-2.5 hover:bg-bg">
                    <input
                      id={`wt-${mode}-${id}`}
                      type="checkbox"
                      checked={Boolean(ticks[id])}
                      onChange={(e) => toggle(id, e.target.checked)}
                      className="mt-0.5 h-[22px] w-[22px] shrink-0 accent-accent"
                    />
                    <span className={ticks[id] ? "text-soft line-through" : ""}>
                      {text}
                      {hint && <small className="block text-[13.5px] text-soft">{hint}</small>}
                    </span>
                  </label>
                );
              })}
            </fieldset>
          ))}
        </div>
      </div>
    </section>
  );
}
