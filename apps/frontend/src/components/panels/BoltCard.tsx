import type { NextStep } from "@/lib/api/types";

export function BoltIcon({ className = "h-11 w-11" }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true" className={`shrink-0 ${className}`}>
      <rect width="48" height="48" rx="12" fill="#2E5A93" />
      <path d="M26 9 L14 27 H22 L19 39 L33 21 H25 Z" fill="#E3B341" />
    </svg>
  );
}

/**
 * "Bolt of clarity": the single most important next step. Every report and answer starts with it.
 * Rendered for `next_step` panels and at the top of each Neighborhood report.
 */
export function BoltCard({ step, label = "Your bolt of clarity", compact = false }: { step: NextStep; label?: string; compact?: boolean }) {
  const external = step.action?.url && /^https?:/.test(step.action.url);
  return (
    <div
      className={`flex gap-4 rounded-[20px] border-l-[6px] border-gold bg-sky2 ${compact ? "p-3" : "p-4 sm:p-5"}`}
      data-testid="bolt-card"
    >
      <BoltIcon className={compact ? "h-9 w-9" : "h-11 w-11"} />
      <div className="min-w-0">
        <p className="text-xs font-bold tracking-[0.08em] text-accent uppercase">{label}</p>
        <p className={`mt-1 font-semibold leading-snug text-ink ${compact ? "text-base" : "text-lg"}`}>{step.title}</p>
        {step.detail && <p className="mt-1 text-sm text-soft">{step.detail}</p>}
        {step.action && (
          step.action.url ? (
            <a
              href={step.action.url}
              {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
              className="mt-2 inline-block text-sm font-semibold text-accent underline"
            >
              {step.action.label}
              {external && <span className="sr-only"> (opens in a new tab)</span>}
            </a>
          ) : (
            <p className="mt-2 text-sm font-semibold text-ink">{step.action.label}</p>
          )
        )}
      </div>
    </div>
  );
}
