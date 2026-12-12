import type { BuildingDossierResult } from "@/lib/api/types";
import { formatDate, formatNumber, unlabel } from "@/lib/format";
import { Facts, PanelShell } from "./PanelShell";

const yesNo = (b: boolean) => (b ? "Yes" : "No");

export function BuildingDossierPanel({ data }: { data: BuildingDossierResult }) {
  const sr311 = unlabel(data.sr311_12m_by_type, "311 requests at this address, 12 months ending 30 days ago");
  const sr311Entries = Object.entries(sr311.value ?? {}).sort((a, b) => b[1] - a[1]);
  const taxpayer = unlabel(data.taxpayer_of_record, "Taxpayer of record (not necessarily the owner)");
  const parcel = data.parcel ?? null;

  return (
    <PanelShell
      title="Property Dossier"
      subtitle={`${data.primary_address} · ${data.community_area_name} · Ward ${data.ward}`}
      dataAsOf={data.data_as_of}
      citations={data.citations}
      dataHealth={data.data_health}
      degraded={data.degraded}
    >
      <Facts
        items={[
          ["Year built", data.year_built ?? "Not recorded"],
          ["Units", data.num_units ?? "Not recorded"],
          ["Building class", data.building_class ?? "Not recorded"],
          ["Tax parcels", data.parcel_count],
        ]}
      />

      <h4 className="mt-5 font-semibold">Building violations</h4>
      <Facts
        items={[
          ["Open now", formatNumber(data.violations_open)],
          ["Last 5 years", formatNumber(data.violations_last_5y)],
          ["All time", formatNumber(data.violations_total)],
          ["Most recent", formatDate(data.last_violation_date)],
        ]}
      />
      {data.open_violations.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-lake underline">
            Show {data.open_violations.length} open violation{data.open_violations.length === 1 ? "" : "s"}
          </summary>
          <ul className="mt-2 space-y-2">
            {data.open_violations.map((v) => (
              <li key={v.source_record_id} className="rounded border border-line p-2">
                <p className="font-medium">{v.description}</p>
                <p className="text-xs text-muted">
                  {v.violation_code} · {v.status} · issued {formatDate(v.violation_date)}
                </p>
              </li>
            ))}
          </ul>
        </details>
      )}

      <h4 className="mt-5 font-semibold">Permits</h4>
      <Facts
        items={[
          ["Last 10 years", formatNumber(data.permits_last_10y)],
          ["Most recent", formatDate(data.last_permit_date)],
        ]}
      />
      {data.recent_permits.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-lake underline">Show recent permits</summary>
          <ul className="mt-2 space-y-2">
            {data.recent_permits.map((p) => (
              <li key={p.source_record_id} className="rounded border border-line p-2">
                <p className="font-medium">{p.work_description}</p>
                <p className="text-xs text-muted">
                  {p.permit_type} · #{p.permit_number} · issued {formatDate(p.issue_date)}
                </p>
              </li>
            ))}
          </ul>
        </details>
      )}

      <h4 className="mt-5 font-semibold">City lists</h4>
      <Facts
        items={[
          ["On the Building Code Scofflaw List", data.is_scofflaw ? `Yes, since ${formatDate(data.scofflaw_list_date)}` : "No"],
          ["Vacant building violations", formatNumber(data.vacant_violations)],
          ["House-sharing prohibited", yesNo(data.house_share_prohibited)],
        ]}
      />

      <h4 className="mt-5 font-semibold">311 requests</h4>
      <p className="text-xs text-muted">{sr311.label}</p>
      {sr311.note && <p className="text-xs text-muted">{sr311.note}</p>}
      {sr311Entries.length ? (
        <ul className="mt-1 divide-y divide-line">
          {sr311Entries.map(([type, count]) => (
            <li key={type} className="flex justify-between gap-2 py-1">
              <span>{type}</span>
              <span className="font-medium tabular-nums">{count}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1">None to show.</p>
      )}

      <h4 className="mt-5 font-semibold">Tax bill</h4>
      <Facts items={[[taxpayer.label, taxpayer.value ?? "Not recorded"]]} />
      {parcel && (
        <div className="mt-3">
          <Facts
            items={[
              ["PIN", parcel.pin14],
              ["Property class", parcel.property_class],
              ["Township", parcel.township_name],
              ["Building sq ft", formatNumber(parcel.bldg_sf)],
              ["Land sq ft", formatNumber(parcel.land_sf)],
              ["Assessor year", parcel.assessor_year],
            ]}
          />
        </div>
      )}
    </PanelShell>
  );
}
