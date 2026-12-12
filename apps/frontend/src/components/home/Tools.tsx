import Link from "next/link";
import { Chevron } from "../icons";

export const TOOLS = [
  { href: "/checklist", h: "Walk-through checklist", p: "Tick it off on your phone when you see the place." },
  { href: "/rules", h: "Chicago rules", p: "Seven rules that most often surprise renters and buyers." },
  { href: "/insurance", h: "Insurance costs", p: "Official Illinois averages and the largest insurers." },
  { href: "/about", h: "How Zeus works", p: "Where the data comes from, and what Zeus can't do." },
];

/** Compact row of links to the dedicated tool pages. */
export function Tools() {
  return (
    <section aria-labelledby="tools-heading" className="mx-auto max-w-[1200px] px-4 pt-16 sm:px-6 sm:pt-24">
      <h2 id="tools-heading" className="h2">
        Guides and tools
      </h2>
      <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {TOOLS.map((t) => (
          <li key={t.href}>
            <Link
              href={t.href}
              className="card-quiet group flex h-full flex-col p-5 no-underline transition-colors hover:border-line"
            >
              <span className="flex items-center justify-between gap-2 font-semibold text-ink">
                {t.h}
                <span className="text-soft group-hover:text-ink">
                  <Chevron />
                </span>
              </span>
              <span className="mt-1 text-[15px] leading-snug text-soft">{t.p}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
