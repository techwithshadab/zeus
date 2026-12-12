import type { StatusEventData, StatusStage } from "@/lib/api/types";

const STAGES: { stage: StatusStage; label: string }[] = [
  { stage: "safety", label: "Safety check" },
  { stage: "routing", label: "Routing" },
  { stage: "tools", label: "Looking up records" },
  { stage: "writing", label: "Writing" },
  { stage: "verifying", label: "Checking sources" },
];

/** Compact progress through the answer stages, with the current label announced politely. */
export function StatusStages({ status, seen }: { status: StatusEventData | null; seen: StatusStage[] }) {
  return (
    <div className="mb-2">
      <ol className="flex flex-wrap gap-1.5 text-xs" aria-label="Answer progress">
        {STAGES.filter((s) => seen.includes(s.stage) || s.stage === status?.stage).map((s) => {
          const current = s.stage === status?.stage;
          return (
            <li
              key={s.stage}
              aria-current={current ? "step" : undefined}
              className={`rounded-full border px-2 py-0.5 ${current ? "border-lake bg-lake-light font-medium text-lake" : "border-line text-muted"}`}
            >
              {s.label}
              {!current && <span className="sr-only"> (done)</span>}
            </li>
          );
        })}
      </ol>
      <p className="mt-1 text-sm text-muted" role="status" aria-live="polite">
        {status?.label ? `${status.label}…` : ""}
      </p>
    </div>
  );
}
