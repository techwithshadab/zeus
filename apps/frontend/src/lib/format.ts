import type { ConditionLevel, ConditionTopic, DataHealthEntry, DatasetHealthRow, TrustLevel } from "./api/types";

/** Resident-facing names for the verified datasets (contracts §0). */
export const DATASET_TITLES: Record<string, string> = {
  chi_building_violations: "Building Violations",
  chi_building_permits: "Building Permits",
  chi_311: "311 Service Requests",
  chi_crimes: "Crimes – 2001 to Present",
  chi_wards_2023: "Ward boundaries",
  chi_community_areas: "Community Area boundaries",
  chi_scofflaw: "Building Code Scofflaw List",
  chi_vacant_violations: "Vacant and Abandoned Buildings – Violations",
  chi_house_share_prohibited: "House Share Prohibited Buildings List",
  chi_affordable_rental: "Affordable Rental Housing Developments",
  cc_parcel_universe: "Cook County Assessor – Parcel Universe",
  cc_parcel_addresses: "Cook County Assessor – Parcel Addresses",
  cc_address_points: "Cook County Address Points",
  cc_res_characteristics: "Cook County Assessor – Residential Characteristics",
};

export function datasetTitle(key: string): string {
  return DATASET_TITLES[key] ?? key;
}

export const TRUST_LABELS: Record<TrustLevel, string> = {
  official: "Official source",
  vetted: "Vetted nonprofit",
  news: "News",
  web: "Web (unverified)",
};

const DATE_FMT = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "numeric",
  timeZone: "America/Chicago",
});

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso);
  return Number.isNaN(d.getTime()) ? iso : DATE_FMT.format(d);
}

export function daysSince(iso: string, now: Date = new Date()): number {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return 0;
  return Math.max(0, Math.floor((now.getTime() - t) / 86_400_000));
}

export function formatNumber(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return n.toLocaleString("en-US", { maximumFractionDigits: digits });
}

export const LEVEL_LABELS: Record<ConditionLevel, string> = {
  low: "Lower",
  moderate: "Moderate",
  high: "Higher",
  unknown: "Unknown",
};

export const TOPIC_LABELS: Record<ConditionTopic, string> = {
  radon: "Radon",
  air_quality: "Air quality",
  weather_alerts: "Weather alerts",
  flooding: "Flooding",
  extreme_temperature: "Extreme temperature",
  utility_outages: "Utility outages",
  insurance_costs: "Insurance costs",
};

export function money(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return "$" + Math.round(n).toLocaleString("en-US");
}

/** Datasets that are not fresh, newest-first de-duplicated by key. */
export function unhealthy(entries: (DataHealthEntry | DatasetHealthRow)[]): DataHealthEntry[] {
  const byKey = new Map<string, DataHealthEntry>();
  for (const e of entries) {
    if (e.status === "fresh") continue;
    byKey.set(e.dataset_key, { dataset_key: e.dataset_key, status: e.status, last_ingested_at: e.last_ingested_at });
  }
  return [...byKey.values()];
}
