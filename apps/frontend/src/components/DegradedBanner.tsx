import type { DataHealthEntry } from "@/lib/api/types";
import { datasetTitle, daysSince, formatDate } from "@/lib/format";

/**
 * Degraded data banner: "City data on X last updated N days ago".
 * Pass only entries that are not `fresh`.
 */
export function DegradedBanner({ entries, now }: { entries: DataHealthEntry[]; now?: Date }) {
  if (entries.length === 0) return null;
  return (
    <div role="status" className="rounded-md border border-warn-ink/40 bg-warn-bg px-4 py-3 text-sm text-warn-ink">
      <p className="font-semibold">Some City data may be out of date</p>
      <ul className="mt-1 list-disc pl-5">
        {entries.map((e) => {
          const days = daysSince(e.last_ingested_at, now);
          return (
            <li key={e.dataset_key}>
              City data on <strong>{datasetTitle(e.dataset_key)}</strong> last updated{" "}
              {days === 0 ? "today" : `${days} day${days === 1 ? "" : "s"} ago`}{" "}
              <span className="whitespace-nowrap">({formatDate(e.last_ingested_at)})</span>. Recent changes may be missing.
            </li>
          );
        })}
      </ul>
    </div>
  );
}
