import type { InsuranceProvidersResult } from "@/lib/api/types";
import { PanelShell } from "./PanelShell";

const PRODUCTS: [keyof InsuranceProvidersResult["providers"][number]["products"], string][] = [
  ["ho3", "Homeowners (HO-3)"],
  ["ho6_condo", "Condo (HO-6)"],
  ["renters", "Renters"],
  ["sewer_backup_endorsement", "Sewer backup add-on"],
];

/**
 * Neutral insurer directory (ADR-0005): ordered by official market share, which is
 * always shown as the ordering rule. Products appear only where the insurer's own site
 * states them; "not stated" never means "not offered". No prices, no recommendations.
 */
export function InsuranceProvidersPanel({ data, dark = false }: { data: InsuranceProvidersResult; dark?: boolean }) {
  const muted = dark ? "text-night-soft" : "text-soft";
  const body = (
    <>
      <p className={`text-sm ${muted}`}>{data.ordering_rule}</p>
      <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label="Insurers by market share">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Largest homeowners insurers in Illinois by market share. Not a recommendation.</caption>
          <thead>
            <tr className={`border-b ${dark ? "border-[#2A3441]" : "border-line"} ${muted}`}>
              <th scope="col" className="py-1.5 pr-2 font-semibold">#</th>
              <th scope="col" className="py-1.5 pr-2 font-semibold">Insurer</th>
              <th scope="col" className="py-1.5 pr-2 text-right font-semibold">Market share</th>
              <th scope="col" className="py-1.5 font-semibold">Stated on their site</th>
            </tr>
          </thead>
          <tbody>
            {data.providers.map((p) => {
              const stated = PRODUCTS.filter(([k]) => p.products[k] === true).map(([, label]) => label);
              return (
                <tr key={p.insurer_name} className={`border-b ${dark ? "border-[#2A3441]" : "border-line"} last:border-0 align-top`}>
                  <td className={`py-1.5 pr-2 tabular-nums ${muted}`}>{p.rank_by_market_share}</td>
                  <th scope="row" className="py-1.5 pr-2 font-medium">
                    {p.official_site_url ? (
                      <a href={p.official_site_url} target="_blank" rel="noopener noreferrer" className={dark ? "text-gold underline" : "text-accent underline"}>
                        {p.insurer_name}
                        <span className="sr-only"> (official site, opens in a new tab)</span>
                      </a>
                    ) : (
                      p.insurer_name
                    )}
                  </th>
                  <td className="py-1.5 pr-2 text-right tabular-nums">
                    {p.market_share_pct != null ? `${p.market_share_pct.toFixed(1)}%` : "—"}
                  </td>
                  <td className={`py-1.5 ${stated.length ? "" : muted}`}>{stated.length ? stated.join(" · ") : "Not stated"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className={`mt-2 text-xs ${muted}`}>
        Market share from the{" "}
        <a href={data.providers[0]?.market_share_source_url} target="_blank" rel="noopener noreferrer" className="underline">
          NAIC market share report
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
        . Prices depend on your home and coverage, so get personal quotes. &quot;Not stated&quot; means we didn&apos;t find it on the
        insurer&apos;s site, not that they don&apos;t offer it.
      </p>
    </>
  );
  return dark ? <div>{body}</div> : <PanelShell title="Insurers in Illinois">{body}</PanelShell>;
}
