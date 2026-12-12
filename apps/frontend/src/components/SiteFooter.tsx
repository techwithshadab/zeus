import Link from "next/link";
import { Logo, NAV } from "./brand";

export const DATA_ATTRIBUTION = "Data: City of Chicago Data Portal, Cook County, EPA/Illinois sources.";
export const ADVICE_LINE = "General information, not legal, insurance or inspection advice.";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-hair bg-paper">
      <div className="mx-auto max-w-[1200px] px-4 pt-8 pb-24 sm:px-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <Link href="/" aria-label="Zeus home" className="w-fit rounded-lg">
            <Logo size={28} />
          </Link>
          <nav aria-label="Footer">
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[15px]">
              {NAV.map((n) => (
                <li key={n.href}>
                  <Link className="text-soft no-underline hover:text-ink hover:underline" href={n.href}>
                    {n.label}
                  </Link>
                </li>
              ))}
              <li>
                <a
                  className="text-soft no-underline hover:text-ink hover:underline"
                  href="https://data.cityofchicago.org"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  City of Chicago Data Portal<span className="sr-only"> (opens in a new tab)</span>
                </a>
              </li>
            </ul>
          </nav>
        </div>
        <p className="mt-6 border-t border-hair pt-4 text-[14px] text-soft">
          Home stuff, made clear. {ADVICE_LINE} {DATA_ATTRIBUTION}
        </p>
      </div>
    </footer>
  );
}
