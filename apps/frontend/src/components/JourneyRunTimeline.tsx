import type { PanelType } from "@/lib/api/types";
import type { JourneyMeta } from "@/lib/journeys";

/**
 * Journey Run progress (placeholder). Real progress lasts across Conversations and comes
 * from the API in a later slice; for now a step is "started" once a matching panel arrives.
 */
export function JourneyRunTimeline({ journey, panelTypes }: { journey: JourneyMeta; panelTypes: PanelType[] }) {
  return (
    <section aria-labelledby="journey-run-heading" className="rounded-[16px] bg-paper p-4">
      <h2 id="journey-run-heading" className="text-[15px] font-semibold text-ink">
        Your {journey.name.toLowerCase()} journey
      </h2>
      <ol className="mt-3 space-y-2.5">
        {journey.steps.map((s) => {
          const started = s.panels.some((p) => panelTypes.includes(p));
          return (
            <li key={s.id} className="flex items-center gap-3 text-sm">
              <span
                aria-hidden="true"
                className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${started ? "bg-ok text-white" : "border-[1.5px] border-line"}`}
              >
                {started && (
                  <svg viewBox="0 0 16 16" width="11" height="11">
                    <path d="m3 8.5 3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                )}
              </span>
              <span className={started ? "font-medium text-ink" : "text-soft"}>
                {s.label}
                <span className="sr-only">{started ? " (started)" : " (not started)"}</span>
              </span>
            </li>
          );
        })}
      </ol>
      <p className="mt-3 text-xs text-soft">Progress is kept for this visit only, for now.</p>
    </section>
  );
}
