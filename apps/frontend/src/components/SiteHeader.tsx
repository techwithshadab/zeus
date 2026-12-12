"use client";

import Link from "next/link";
import { useState } from "react";

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className={`flex items-center gap-2.5 ${light ? "text-white" : "text-ink"}`}>
      <svg viewBox="0 0 48 48" width="38" height="38" aria-hidden="true">
        <rect width="48" height="48" rx="12" fill="#2E5A93" />
        <path d="M10 22 L24 11 L38 22" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M26 18 L17 30 H23 L21 39 L31 26 H25 Z" fill="#E3B341" />
      </svg>
      <b className="text-[26px] font-bold tracking-[-0.03em]">zeus</b>
    </span>
  );
}

export const NAV = [
  { href: "/#covers", label: "What we cover" },
  { href: "/#hoods", label: "Neighborhoods" },
  { href: "/#checklist", label: "Checklist" },
  { href: "/#rules", label: "Chicago rules" },
  { href: "/#ask", label: "Ask Zeus" },
];

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-bg/95 backdrop-blur">
      <div className="relative mx-auto flex h-[76px] max-w-[1320px] items-center gap-6 px-5">
        <Link href="/" aria-label="Zeus home">
          <Logo />
        </Link>
        <button
          type="button"
          className="ml-auto grid h-11 w-11 place-items-center rounded-full border-[1.5px] border-ink lg:hidden"
          aria-label="Menu"
          aria-expanded={open}
          aria-controls="site-nav"
          onClick={() => setOpen((o) => !o)}
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
        <nav
          id="site-nav"
          aria-label="Main"
          className={`${open ? "flex" : "hidden"} absolute top-[76px] right-4 left-4 flex-col gap-3 rounded-[20px] bg-paper p-5 text-lg shadow-xl lg:static lg:mx-auto lg:flex lg:flex-row lg:gap-6 lg:bg-transparent lg:p-0 lg:text-[15px] lg:shadow-none`}
        >
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className="font-medium text-ink no-underline hover:underline" onClick={() => setOpen(false)}>
              {n.label}
            </Link>
          ))}
        </nav>
        <Link href="/#hoods" className="pill hidden min-h-11 text-[15px] lg:inline-flex">
          Explore Chicago
        </Link>
      </div>
    </header>
  );
}
