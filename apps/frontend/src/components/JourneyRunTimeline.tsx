import type { PanelType } from "@/lib/api/types";
import type { JourneyMeta } from "@/lib/journeys";

/**
 * Journey Run timeline (placeholder). Real progress lasts across Conversations and comes
 * from the API in a later slice; for now a step is "started" once a matching panel arrives.
 */
export function JourneyRunTimeline({ journey, panelTypes }: { journey: JourneyMeta; panelTypes: PanelType[] }) {
  return (
    <section aria-labelledby="journey-run-heading" className="rounded-lg border border-line bg-white p-4">
      <h2 id="journey-run-heading" className="text-base font-semibold">
        Your {journey.name} Journey
      </h2>
      <ol className="mt-3 space-y-2">
        {journey.steps.map((s, i) => {
          const started = s.panels.some((p) => panelTypes.includes(p));
          return (
            <li key={s.id} className="flex items-center gap-3 text-sm">
              <span
                aria-hidden="true"
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold ${
                  started ? "border-ok bg-ok text-white" : "border-muted text-muted"
                }`}
              >
                {started ? "✓" : i + 1}
              </span>
              <span className={started ? "text-ink" : "text-muted"}>
                {s.label}
                <span className="sr-only">{started ? " (started)" : " (not started)"}</span>
              </span>
            </li>
          );
        })}
      </ol>
      <p className="mt-3 text-xs text-muted">Progress is kept for this visit only, for now.</p>
    </section>
  );
}
