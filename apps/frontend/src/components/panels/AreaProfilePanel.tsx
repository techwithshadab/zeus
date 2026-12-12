import type { AreaProfileResult } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { Facts, PanelShell } from "./PanelShell";

const CITYWIDE_LABELS: Record<string, string> = {
  violations_open_per_100_buildings: "Open violations per 100 buildings, citywide",
  sr311_water_in_basement_12m_per_area_median: "Water-in-basement 311 requests, median Community Area",
};

/**
 * Area Profile: the same fields, in the same format, for every Community Area.
 * No rankings, no crime and no demographics (fair-housing neutrality, architecture §10).
 */
export function AreaProfilePanel({ data: result, headingLevel }: { data: AreaProfileResult; headingLevel?: 3 | 4 }) {
  const data = result.profile;
  return (
    <PanelShell
      title={`Area Profile: ${data.community_area_name}`}
      subtitle={`Community Area ${data.community_area_number}`}
      dataAsOf={data.data_as_of}
      citations={result.citations}
      dataHealth={result.data_health}
      degraded={result.degraded}
      headingLevel={headingLevel}
    >
      <Facts
        items={[
          ["Buildings", formatNumber(data.buildings_count)],
          ["Open violations per 100 buildings", formatNumber(data.violations_open_per_100_buildings, 1)],
          ["New-construction permits, last 12 months", formatNumber(data.permits_new_construction_12m)],
          ["Water-in-basement 311 requests, 12 months", formatNumber(data.sr311_water_in_basement_12m)],
          ["Affordable rental developments", formatNumber(data.affordable_developments)],
          ["Affordable units", formatNumber(data.affordable_units)],
        ]}
      />

      <h4 className="mt-5 font-semibold">Most common 311 requests, 12 months ending 30 days ago</h4>
      <p className="mt-1 rounded bg-bg px-2 py-1 text-xs text-ink">{data.reporting_caveat}</p>
      <ol className="mt-2 divide-y divide-line">
        {data.sr311_12m_top_types.map((t) => (
          <li key={t.sr_type} className="flex justify-between gap-2 py-1">
            <span>{t.sr_type}</span>
            <span className="font-medium tabular-nums">{formatNumber(t.count)}</span>
          </li>
        ))}
      </ol>

      {result.citywide_context && result.citywide_context.length > 0 && (
        <>
          <h4 className="mt-5 font-semibold">Citywide context</h4>
          <ul className="mt-1 space-y-1">
            {result.citywide_context.map((m) => (
              <li key={m.metric}>
                {CITYWIDE_LABELS[m.metric] ?? m.metric}: <span className="font-medium">{formatNumber(m.value, 1)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </PanelShell>
  );
}
