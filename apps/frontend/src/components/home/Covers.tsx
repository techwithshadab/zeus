const ICON_PROPS = {
  viewBox: "0 0 24 24",
  width: 22,
  height: 22,
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

const COVERS = [
  {
    h: "Your rights",
    p: "Deposits, repairs, disclosures and the scams that target first-timers.",
    icon: <svg {...ICON_PROPS}><path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6z" /><path d="m9 12 2 2 4-4" /></svg>,
  },
  {
    h: "What to check",
    p: "A room-by-room walk-through, red flags and questions to ask.",
    icon: <svg {...ICON_PROPS}><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4V3h6v1M9 11l2 2 4-4M9 17h6" /></svg>,
  },
  {
    h: "Building records",
    p: "Violations, permits and 311 history for a specific address.",
    icon: <svg {...ICON_PROPS}><path d="M4 21V9l8-5 8 5v12" /><path d="M9 21v-6h6v6M3 21h18" /></svg>,
  },
  {
    h: "Insurance cost",
    p: "What coverage usually costs and what changes the price.",
    icon: <svg {...ICON_PROPS}><path d="M3 12a9 9 0 0 1 18 0z" /><path d="M12 12v6a2 2 0 0 0 4 0" /></svg>,
  },
  {
    h: "Radon & conditions",
    p: "Area radon results, air quality and flooding, checked live.",
    icon: <svg {...ICON_PROPS}><path d="M12 3s6 6.4 6 11a6 6 0 0 1-12 0c0-4.6 6-11 6-11z" /></svg>,
  },
];

/** "What Zeus covers": five compact topics. */
export function Covers() {
  return (
    <section aria-labelledby="covers-heading" className="mx-auto max-w-[1200px] px-4 pt-10 sm:px-6">
      <h2 id="covers-heading" className="h3 text-soft">
        What Zeus covers
      </h2>
      <ul className="mt-4 grid grid-cols-1 gap-x-6 gap-y-5 min-[480px]:grid-cols-2 lg:grid-cols-5">
        {COVERS.map((c) => (
          <li key={c.h} className="flex gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-[12px] bg-sky2 text-accent">{c.icon}</span>
            <span>
              <span className="block font-semibold text-ink">{c.h}</span>
              <span className="mt-0.5 block text-[15px] leading-snug text-soft">{c.p}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
