import type { AreaCrimeFactsResult, CrimeCategory } from "@/lib/api/types";
import { communityArea } from "@/lib/community-areas";
import { formatNumber } from "@/lib/format";
import { PanelShell } from "./PanelShell";

const CATEGORIES: { key: CrimeCategory; label: string }[] = [
  { key: "violent", label: "Violent" },
  { key: "property", label: "Property" },
  { key: "other", label: "Other" },
];

/**
 * Reported-incident counts for ONE Community Area, shown only because the Resident asked.
 * The caveat is always visible. No comparisons, rankings, citywide figures or "safe" labels.
 */
export function AreaCrimeFactsPanel({ data }: { data: AreaCrimeFactsResult }) {
  const rows = data.rows ?? [];
  const years = [...new Set(rows.map((r) => r.year))].sort((a, b) => b - a);
  const ytd = new Set(rows.filter((r) => r.is_year_to_date).map((r) => r.year));
  const cell = (y: number, c: CrimeCategory) => rows.find((r) => r.year === y && r.category === c)?.incidents;
  const name = communityArea(data.community_area_number)?.name ?? `Community Area ${data.community_area_number}`;

  return (
    <PanelShell
      title={`Reported incidents: ${name}`}
      subtitle="Shown because you asked. Chicago Police Department data."
      citations={data.citations}
      dataHealth={data.data_health}
      degraded={data.degraded}
    >
      <p className="rounded border border-line bg-bg px-3 py-2 text-sm text-ink" data-testid="crime-caveat">
        <strong>Please read: </strong>
        {data.caveat}
      </p>
      <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label={`Reported incidents table for ${name}`}>
        <table className="w-full min-w-[18rem] text-left text-sm">
          <caption className="sr-only">Reported incidents in {name} by year and category</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-1 pr-3 font-semibold">Year</th>
              {CATEGORIES.map((c) => (
                <th key={c.key} scope="col" className="py-1 pr-3 text-right font-semibold">{c.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {years.map((y) => (
              <tr key={y} className="border-b border-line last:border-0">
                <th scope="row" className="py-1 pr-3 font-medium">
                  {y}
                  {ytd.has(y) && <span className="text-xs font-normal text-soft"> (so far)</span>}
                </th>
                {CATEGORIES.map((c) => (
                  <td key={c.key} className="py-1 pr-3 text-right tabular-nums">{formatNumber(cell(y, c.key))}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3">
        <a href={data.cpd_data_url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
          See the Chicago Police Department data<span className="sr-only"> (opens in a new tab)</span>
        </a>
      </p>
    </PanelShell>
  );
}
