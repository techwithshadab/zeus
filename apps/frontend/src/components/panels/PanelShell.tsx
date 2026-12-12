import { useId } from "react";
import type { DataCitation, DataHealthEntry } from "@/lib/api/types";
import { datasetTitle, formatDate, unhealthy } from "@/lib/format";
import { TrustBadge } from "../TrustBadge";

interface Props {
  title: string;
  subtitle?: string;
  dataAsOf?: string;
  citations?: DataCitation[];
  dataHealth?: DataHealthEntry[];
  degraded?: boolean;
  children: React.ReactNode;
  /** Extra attributes for the outer section (e.g. print target). */
  sectionProps?: React.HTMLAttributes<HTMLElement> & Record<`data-${string}`, string>;
  actions?: React.ReactNode;
}

/** Common frame for every Capability panel: heading, data-updated date, sources, degraded note. */
export function PanelShell({ title, subtitle, dataAsOf, citations, dataHealth, degraded, children, sectionProps, actions }: Props) {
  const headingId = useId();
  const stale = unhealthy(dataHealth ?? []);
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-line bg-white p-4 sm:p-5" {...sectionProps}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={headingId} className="text-lg font-semibold text-ink">
            {title}
          </h3>
          {subtitle && <p className="text-sm text-muted">{subtitle}</p>}
        </div>
        {actions}
      </div>
      {(degraded || stale.length > 0) && (
        <p className="mt-2 rounded border border-warn-ink/40 bg-warn-bg px-2 py-1 text-sm text-warn-ink">
          Degraded data:{" "}
          {stale.length
            ? stale.map((s) => `${datasetTitle(s.dataset_key)} last updated ${formatDate(s.last_ingested_at)}`).join("; ")
            : "some sources are out of date"}
          .
        </p>
      )}
      <div className="mt-3 text-sm text-ink">{children}</div>
      {(dataAsOf || (citations && citations.length > 0)) && (
        <footer className="mt-4 border-t border-line pt-3 text-xs text-muted">
          {dataAsOf && <p>Data updated {formatDate(dataAsOf)}</p>}
          {citations && citations.length > 0 && (
            <>
              <p className="mt-1 font-medium text-ink">Sources</p>
              <ul className="mt-1 space-y-1">
                {citations.map((c) => (
                  <li key={`${c.dataset_key}-${c.url}`} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <TrustBadge level="official" />
                    <a href={c.url} target="_blank" rel="noopener noreferrer" className="text-lake underline">
                      {c.title}
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                    <span>as of {formatDate(c.as_of)}</span>
                    {c.record_ids && c.record_ids.length > 0 && (
                      <span>
                        · {c.record_ids.length} record{c.record_ids.length === 1 ? "" : "s"}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </footer>
      )}
    </section>
  );
}

/** Two-column definition list that wraps on narrow screens. */
export function Facts({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-2 min-[360px]:grid-cols-2">
      {items.map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-xs text-muted">{k}</dt>
          <dd className="font-medium break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
