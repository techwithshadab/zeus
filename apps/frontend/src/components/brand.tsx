/** Shared by the (client) header and the (server) footer, so it must not be a client module. */
export const NAV = [
  { href: "/#neighborhoods", label: "Neighborhoods" },
  { href: "/checklist", label: "Checklist" },
  { href: "/rules", label: "Chicago rules" },
  { href: "/insurance", label: "Insurance" },
  { href: "/about", label: "How Zeus works" },
];

export function Logo({ size = 32 }: { size?: number }) {
  return (
    <span className="flex items-center gap-2 text-ink">
      <svg viewBox="0 0 48 48" width={size} height={size} aria-hidden="true">
        <rect width="48" height="48" rx="12" fill="#2E5A93" />
        <path d="M10 22 L24 11 L38 22" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M26 18 L17 30 H23 L21 39 L31 26 H25 Z" fill="#E3B341" />
      </svg>
      <b className="font-display text-[22px] font-bold tracking-[-0.03em]">zeus</b>
    </span>
  );
}
