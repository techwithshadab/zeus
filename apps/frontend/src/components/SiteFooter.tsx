import Link from "next/link";
import { Logo } from "./SiteHeader";

export const DATA_ATTRIBUTION = "Data: City of Chicago Data Portal, Cook County, EPA/Illinois sources.";
export const ADVICE_LINE = "General information, not legal, insurance or inspection advice.";

export function SiteFooter() {
  return (
    <footer className="dark-surface bg-night pt-16 pb-10 text-[#C9CED6]">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
          <div>
            <Link href="/" aria-label="Zeus home">
              <Logo light />
            </Link>
            <p className="mt-3 max-w-[26em]">Home stuff, made clear. A plain-English guide for renters and buyers in the City of Chicago.</p>
          </div>
          <nav aria-label="Explore">
            <h2 className="mb-3 text-[13px] font-bold tracking-[0.12em] text-white uppercase">Explore</h2>
            <ul className="space-y-1.5">
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/#hoods">Neighborhoods</Link></li>
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/#checklist">Walk-through checklist</Link></li>
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/#ask">Ask Zeus</Link></li>
            </ul>
          </nav>
          <nav aria-label="Topics">
            <h2 className="mb-3 text-[13px] font-bold tracking-[0.12em] text-white uppercase">Topics</h2>
            <ul className="space-y-1.5">
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/#covers">What Zeus covers</Link></li>
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/#rules">Chicago rules</Link></li>
            </ul>
          </nav>
          <nav aria-label="About">
            <h2 className="mb-3 text-[13px] font-bold tracking-[0.12em] text-white uppercase">About</h2>
            <ul className="space-y-1.5">
              <li><Link className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="/about">How Zeus works</Link></li>
              <li>
                <a className="text-[#C9CED6] no-underline hover:text-white hover:underline" href="https://data.cityofchicago.org" target="_blank" rel="noopener noreferrer">
                  City of Chicago Data Portal<span className="sr-only"> (opens in a new tab)</span>
                </a>
              </li>
            </ul>
          </nav>
        </div>
        <p className="disp mt-14 text-[clamp(80px,17vw,250px)] leading-[0.8] text-white" aria-hidden="true">
          zeus<span className="text-gold">.</span>
        </p>
        <div className="mt-8 flex flex-wrap justify-between gap-4 border-t border-[#2A3441] pt-5 text-[13.5px]">
          <p>
            {ADVICE_LINE} {DATA_ATTRIBUTION}
          </p>
          <p>Home stuff, made clear.</p>
        </div>
      </div>
    </footer>
  );
}
