/**
 * Realistic but FAKE fixtures for mock mode (NEXT_PUBLIC_MOCK_API=true).
 * Street names are invented ("Example Ave", "Sample St", "Fixture Blvd"); no real people.
 * Community Area and Ward numbers are real public geography.
 * Timestamps are computed relative to "now" so freshness banners behave realistically.
 */

import type {
  AreaCrimeFactsResult,
  AreaProfileResult,
  AreaReportResult,
  BuildingDossierResult,
  Checklist,
  Condition,
  DataCitation,
  DataHealthEntry,
  DatasetHealthResult,
  HandoffPacket,
  HomeMode,
  InsuranceAverage,
  InsuranceAveragesResult,
  Journey,
  LiveConditionsResult,
  LocationCandidate,
  NextStep,
  TaxpayerOfRecord,
} from "@/lib/api/types";
import { COMMUNITY_AREAS, communityArea } from "@/lib/community-areas";
import { money } from "@/lib/format";

const DAY = 86_400_000;
export const daysAgo = (n: number, now = Date.now()) => new Date(now - n * DAY).toISOString();
export const dateDaysAgo = (n: number, now = Date.now()) => daysAgo(n, now).slice(0, 10);

const CHI = "data.cityofchicago.org";
const COOK = "datacatalog.cookcountyil.gov";

/** Dataset reported as degraded in lookups for the degraded-data fixture address. */
export const DEGRADED_DATASET = "chi_building_violations";
export const DEGRADED_DAYS = 9;

export function datasetHealth(now = Date.now()): DatasetHealthResult {
  const rows: [string, string, string, number, number][] = [
    // key, id, portal, hours since ingest, SLA hours
    ["chi_building_violations", "22u3-xenr", CHI, 12, 48],
    ["chi_building_permits", "ydr8-5enu", CHI, 20, 48],
    ["chi_311", "v6vf-nfxy", CHI, 6, 24],
    ["chi_crimes", "ijzp-q8t2", CHI, 30, 72],
    ["chi_scofflaw", "crg5-4zyp", CHI, 70, 24 * 14],
    ["chi_vacant_violations", "kc9i-wq85", CHI, 26, 72],
    ["chi_house_share_prohibited", "7bzs-jsyj", CHI, 50, 24 * 14],
    ["chi_affordable_rental", "s6ha-ppgi", CHI, 90, 24 * 30],
    ["cc_parcel_universe", "nj4t-kc8j", COOK, 120, 24 * 30],
    ["cc_parcel_addresses", "3723-97qp", COOK, 120, 24 * 30],
    ["cc_address_points", "78yw-iddh", COOK, 200, 24 * 30],
  ];
  const datasets = rows.map(([key, id, portal, hours, sla]) => ({
    dataset_key: key,
    dataset_id: id,
    portal,
    last_ingested_at: new Date(now - hours * 3_600_000).toISOString(),
    source_rows_updated_at: new Date(now - (hours + 4) * 3_600_000).toISOString(),
    row_count: 100_000 + id.charCodeAt(0) * 997,
    freshness_sla_hours: sla,
    // The global feed is healthy; the degraded case is scoped to the 2210 S Fixture Blvd lookups.
    status: "fresh" as const,
  }));
  return { datasets, citations: [], data_health: [], degraded: false };
}

function cite(key: string, id: string, title: string, idField: string, recordIds: string[] | null, now: number): DataCitation {
  const portal = key.startsWith("cc_") ? COOK : CHI;
  const url = recordIds?.length
    ? `https://${portal}/resource/${id}.json?${idField}=${encodeURIComponent(recordIds[0])}`
    : `https://${portal}/d/${id}`;
  return { dataset_key: key, dataset_id: id, title, url, record_ids: recordIds, as_of: daysAgo(1, now) };
}

function health(keys: string[], now: number, degraded = false): DataHealthEntry[] {
  return keys.map((k) => ({
    dataset_key: k,
    status: degraded && k === DEGRADED_DATASET ? "degraded" : "fresh",
    last_ingested_at: degraded && k === DEGRADED_DATASET ? daysAgo(DEGRADED_DAYS, now) : daysAgo(1, now),
  }));
}

// ---------------------------------------------------------------------------
// Locations
// ---------------------------------------------------------------------------

export const CANDIDATES: LocationCandidate[] = [
  {
    address_id: "addr-4821-n-example",
    normalized_address: "4821 N EXAMPLE AVE, CHICAGO IL 60625",
    building_id: "1412300045",
    pin14: "14123000450000",
    ward: 47,
    community_area: { number: 4, name: "Lincoln Square" },
    lat: 41.9686,
    lon: -87.6889,
    confidence: 0.98,
  },
  {
    address_id: "addr-1500-w-sample-st",
    normalized_address: "1500 W SAMPLE ST, CHICAGO IL 60622",
    building_id: "1706200110",
    pin14: "17062001100000",
    ward: 1,
    community_area: { number: 24, name: "West Town" },
    lat: 41.9031,
    lon: -87.6645,
    confidence: 0.71,
  },
  {
    address_id: "addr-1500-w-sample-ct",
    normalized_address: "1500 W SAMPLE CT, CHICAGO IL 60608",
    building_id: "1720400222",
    pin14: "17204002220000",
    ward: 25,
    community_area: { number: 31, name: "Lower West Side" },
    lat: 41.8571,
    lon: -87.6649,
    confidence: 0.69,
  },
  {
    address_id: "addr-2210-s-fixture",
    normalized_address: "2210 S FIXTURE BLVD, CHICAGO IL 60609",
    building_id: "1731100308",
    pin14: "17311003080000",
    ward: 12,
    community_area: { number: 59, name: "McKinley Park" },
    lat: 41.8517,
    lon: -87.6699,
    confidence: 0.95,
  },
];

export const DEGRADED_ADDRESS_ID = "addr-2210-s-fixture";
const DEGRADED_CA = 59;

// ---------------------------------------------------------------------------
// Building dossiers
// ---------------------------------------------------------------------------

const TAXPAYER_EXPLANATION =
  "The person or company that receives the property tax bill, from the Cook County Assessor. It is not necessarily the owner; land trusts and LLCs can hide the owner.";

export function buildingDossier(buildingId: string, pin14: string | null, now = Date.now()): BuildingDossierResult | null {
  const cand = CANDIDATES.find((c) => c.building_id === buildingId);
  if (!cand) return null;
  const degraded = cand.address_id === DEGRADED_ADDRESS_ID;
  const street = cand.normalized_address.split(",")[0];
  const variant = Number(buildingId.slice(-2)) % 3;
  const taxpayer: TaxpayerOfRecord = {
    label: "Taxpayer of record",
    value: "EXAMPLE HOLDINGS LLC",
    explanation: TAXPAYER_EXPLANATION,
    source_dataset_key: "cc_parcel_addresses",
  };

  const open_violations = [
    { violation_code: "CN190019", description: "Arrange for inspection of smoke detectors", status: "OPEN", violation_date: dateDaysAgo(41, now), source_record_id: `${buildingId}-v1` },
    { violation_code: "CN070014", description: "Repair or replace defective porch stairs", status: "OPEN", violation_date: dateDaysAgo(133, now), source_record_id: `${buildingId}-v2` },
    { violation_code: "CN138016", description: "Provide adequate heat (68°F day / 66°F night)", status: "OPEN", violation_date: dateDaysAgo(301, now), source_record_id: `${buildingId}-v3` },
  ].slice(0, variant + 1);

  const result: BuildingDossierResult = {
    building: {
      building_id: buildingId,
      pin10: buildingId,
      primary_address: street,
      addresses: [street, street.replace(/^(\d+)/, (n) => String(Number(n) + 2))],
      lat: cand.lat,
      lon: cand.lon,
      ward: cand.ward,
      community_area_number: cand.community_area.number,
      community_area_name: cand.community_area.name,
      year_built: 1924 + variant * 17,
      building_class: variant === 2 ? "3-18 (Mixed use, 6 units or fewer)" : "2-11 (Apartment, 2–6 units)",
      num_units: 3 + variant,
      parcel_count: 1,
      violations_total: 14 + variant * 5,
      violations_open: open_violations.length,
      violations_last_5y: 6 + variant,
      last_violation_date: open_violations[0].violation_date,
      open_violations,
      permits_last_10y: 4,
      last_permit_date: dateDaysAgo(220, now),
      recent_permits: [
        { permit_number: `100${buildingId.slice(-6)}`, permit_type: "PERMIT - RENOVATION/ALTERATION", work_description: "Interior remodel of rear unit kitchen and bath; no structural work.", issue_date: dateDaysAgo(220, now), source_record_id: `${buildingId}-p1` },
        { permit_number: `099${buildingId.slice(-6)}`, permit_type: "PERMIT - EASY PERMIT PROCESS", work_description: "Replace roof covering, same material.", issue_date: dateDaysAgo(1300, now), source_record_id: `${buildingId}-p2` },
      ],
      is_scofflaw: false,
      scofflaw_list_date: null,
      vacant_violations: 0,
      house_share_prohibited: false,
      sr311_12m_by_type: {
        label: "311 requests at this address, 12 months ending 30 days ago",
        counts: { "No Heat Complaint": 4, "Rodent Baiting/Rat Complaint": 3, "Building Violation": 5 },
        note: "Request types with fewer than 3 requests are hidden to protect the people who report.",
      },
      taxpayer_of_record: taxpayer,
      source_freshness: {
        chi_building_violations: degraded ? daysAgo(DEGRADED_DAYS, now) : daysAgo(1, now),
        chi_building_permits: daysAgo(1, now),
        chi_311: daysAgo(1, now),
        cc_parcel_universe: daysAgo(5, now),
      },
      data_as_of: daysAgo(1, now),
    },
    parcel: pin14
      ? {
          pin14,
          building_id: buildingId,
          property_class: "2-11",
          township_name: cand.community_area.number < 10 ? "Jefferson" : "West Chicago",
          year_built: 1924 + variant * 17,
          bldg_sf: 3600 + variant * 400,
          land_sf: 3125,
          beds: 6 + variant,
          apts: 3 + variant,
          taxpayer_of_record: taxpayer,
          assessor_year: new Date(now).getFullYear() - 1,
          data_as_of: daysAgo(5, now),
        }
      : null,
    message: degraded ? `Building violation data is ${DEGRADED_DAYS} days old; recent violations may be missing.` : null,
    citations: [
      cite("chi_building_violations", "22u3-xenr", "Building Violations", "id", open_violations.map((v) => v.source_record_id), now),
      cite("chi_building_permits", "ydr8-5enu", "Building Permits", "id", [`${buildingId}-p1`], now),
      cite("chi_311", "v6vf-nfxy", "311 Service Requests", "sr_number", null, now),
      cite("cc_parcel_addresses", "3723-97qp", "Assessor – Parcel Addresses", "pin", pin14 ? [pin14] : null, now),
    ],
    data_health: health(["chi_building_violations", "chi_building_permits", "chi_311", "cc_parcel_addresses"], now, degraded),
    degraded,
  };
  return result;
}

// ---------------------------------------------------------------------------
// Areas: every one of the 77 Community Areas gets deterministic FAKE numbers.
// ---------------------------------------------------------------------------

/** Small deterministic pseudo-random helper so each area's fake numbers are stable. */
function seeded(ca: number, salt: number, min: number, max: number): number {
  const x = Math.sin(ca * 12.9898 + salt * 78.233) * 43758.5453;
  return min + Math.floor((x - Math.floor(x)) * (max - min + 1));
}

const REPORTING_CAVEAT =
  "311 volume reflects how often people report problems, not only how many problems there are. Some areas report more than others.";

export function areaProfile(ca: number, now = Date.now()): AreaProfileResult | null {
  const area = communityArea(ca);
  if (!area) return null;
  const degraded = ca === DEGRADED_CA;
  return {
    profile: {
      community_area_number: ca,
      community_area_name: area.name,
      buildings_count: seeded(ca, 1, 3_000, 16_000),
      violations_open_per_100_buildings: seeded(ca, 2, 20, 90) / 10,
      permits_new_construction_12m: seeded(ca, 3, 4, 120),
      sr311_12m_top_types: [
        { sr_type: "Street Light Out", count: seeded(ca, 4, 200, 700) },
        { sr_type: "Pothole in Street", count: seeded(ca, 5, 150, 600) },
        { sr_type: "Rodent Baiting/Rat Complaint", count: seeded(ca, 6, 100, 500) },
        { sr_type: "Graffiti Removal", count: seeded(ca, 7, 50, 400) },
        { sr_type: "Tree Trim", count: seeded(ca, 8, 50, 300) },
      ],
      sr311_water_in_basement_12m: seeded(ca, 9, 8, 90),
      affordable_developments: seeded(ca, 10, 0, 14),
      affordable_units: seeded(ca, 11, 0, 900),
      reporting_caveat: REPORTING_CAVEAT,
      source_freshness: {
        chi_311: daysAgo(1, now),
        chi_building_violations: daysAgo(degraded ? DEGRADED_DAYS : 1, now),
        chi_affordable_rental: daysAgo(4, now),
      },
      data_as_of: daysAgo(1, now),
    },
    citywide_context: [
      { metric: "violations_open_per_100_buildings", value: 4.2, unit: "per 100 buildings", context_for: "violations_open_per_100_buildings", data_as_of: daysAgo(1, now) },
      { metric: "sr311_water_in_basement_12m_per_area_median", value: 38, unit: "requests", context_for: "sr311_water_in_basement_12m", data_as_of: daysAgo(1, now) },
    ],
    citations: [
      cite("chi_311", "v6vf-nfxy", "311 Service Requests", "community_area", null, now),
      cite("chi_building_violations", "22u3-xenr", "Building Violations", "id", null, now),
      cite("chi_affordable_rental", "s6ha-ppgi", "Affordable Rental Housing Developments", "community_area", null, now),
    ],
    data_health: health(["chi_311", "chi_building_violations", "chi_affordable_rental"], now, degraded),
    degraded,
  };
}

export const CRIME_CAVEAT =
  "These are incidents reported to the Chicago Police Department, grouped into broad categories. Reported crime is not the same as risk to you, many incidents go unreported, and counts change as cases are reclassified. We don't rank or compare areas.";

export function areaCrimeFacts(ca: number, now = Date.now()): AreaCrimeFactsResult | null {
  if (!communityArea(ca)) return null;
  const thisYear = new Date(now).getFullYear();
  const rows: AreaCrimeFactsResult["rows"] = [];
  for (let y = thisYear - 5; y <= thisYear; y++) {
    const base = seeded(ca, y, 200, 700);
    const ytd = y === thisYear;
    rows.push(
      { year: y, category: "violent", incidents: Math.round(base * 0.25), is_year_to_date: ytd },
      { year: y, category: "property", incidents: base, is_year_to_date: ytd },
      { year: y, category: "other", incidents: Math.round(base * 0.6), is_year_to_date: ytd },
    );
  }
  return {
    community_area_number: ca,
    rows,
    caveat: CRIME_CAVEAT,
    cpd_data_url: "https://data.cityofchicago.org/d/ijzp-q8t2",
    citations: [cite("chi_crimes", "ijzp-q8t2", "Crimes – 2001 to Present", "community_area", null, now)],
    data_health: health(["chi_crimes"], now),
    degraded: false,
  };
}

// ---------------------------------------------------------------------------
// Live conditions (FAKE values; real ones come from live agency/web sources)
// ---------------------------------------------------------------------------

const RADON_ZONE_HIGH = 35;

/** A few fixed values so the featured areas show a mix of levels (e.g. Lincoln Square = moderate). */
const RADON_OVERRIDES: Record<number, number> = { 4: 29, 15: 31, 21: 34, 22: 31, 41: 22, 59: 38 };

export function radonPct(ca: number): number {
  return RADON_OVERRIDES[ca] ?? seeded(ca, 20, 18, 42);
}

export function liveConditions(ca: number, now = Date.now()): LiveConditionsResult | null {
  const area = communityArea(ca);
  if (!area) return null;
  const retrieved = new Date(now - 40 * 60_000).toISOString();
  const pct = radonPct(ca);
  const basement = seeded(ca, 9, 8, 90);
  const aqi = seeded(ca, 21, 28, 88);
  const ins = insuranceFor(ca);
  const conditions: Condition[] = [
    {
      topic: "radon",
      headline: pct >= RADON_ZONE_HIGH ? "Radon tests often come back high here" : "Radon is common across Illinois, including here",
      summary: `${pct}% of home radon tests in this area were at or above the EPA action level of 4 pCi/L. A high area doesn't mean your home is high; a test kit costs about $15–$30.`,
      level: pct >= RADON_ZONE_HIGH ? "high" : pct >= 25 ? "moderate" : "low",
      metric: { name: "Home tests at or above 4 pCi/L", value: pct, unit: "%" },
      sources: [
        { title: "Illinois Emergency Management Agency – radon test results", url: "https://iemaohs.illinois.gov/nrs/radon.html", trust_level: "official", published_at: daysAgo(120, now) },
        { title: "EPA – A Citizen's Guide to Radon", url: "https://www.epa.gov/radon", trust_level: "official", published_at: null },
      ],
      retrieved_at: retrieved,
    },
    {
      topic: "air_quality",
      headline: aqi > 75 ? "Air quality is moderate today" : "Air quality is good today",
      summary: `Today's Air Quality Index near ${area.name} is about ${aqi}. People who are sensitive to air pollution may want to limit long outdoor activity when it is above 100.`,
      level: aqi > 100 ? "high" : aqi > 50 ? "moderate" : "low",
      metric: { name: "Air Quality Index", value: aqi, unit: "AQI" },
      sources: [{ title: "AirNow – Chicago area forecast", url: "https://www.airnow.gov", trust_level: "official", published_at: daysAgo(0.1, now) }],
      retrieved_at: retrieved,
    },
    {
      topic: "flooding",
      headline: "Basement flooding is reported here after heavy rain",
      summary: `${basement} water-in-basement 311 requests in the past year. Ask about sewer backup history, and add sewer backup coverage to your insurance.`,
      level: basement > 50 ? "high" : basement > 25 ? "moderate" : "low",
      metric: { name: "Water-in-basement 311 requests, 12 months", value: basement, unit: "requests" },
      sources: [{ title: "311 Service Requests (Chicago Data Portal)", url: "https://data.cityofchicago.org/d/v6vf-nfxy", trust_level: "official", published_at: daysAgo(1, now) }],
      retrieved_at: retrieved,
    },
    {
      topic: "weather_alerts",
      headline: "No active weather alerts",
      summary: "The National Weather Service has no watches or warnings for Cook County right now.",
      level: "low",
      metric: null,
      sources: [{ title: "National Weather Service – Chicago", url: "https://www.weather.gov/lot/", trust_level: "official", published_at: daysAgo(0.05, now) }],
      retrieved_at: retrieved,
    },
    {
      topic: "insurance_costs",
      headline: "What insurance usually runs here",
      summary: `Homeowners insurance averages about ${money(ins.homeowners_annual_usd)} a year and renters insurance about ${money(ins.renters_monthly_usd)} a month. Averages, not quotes.`,
      level: "unknown",
      metric: { name: "Average homeowners premium", value: ins.homeowners_annual_usd ?? 0, unit: "USD/year" },
      sources: [{ title: "Published insurance rate averages (sample)", url: "https://idoi.illinois.gov", trust_level: "vetted", published_at: daysAgo(200, now) }],
      retrieved_at: retrieved,
    },
  ];
  return {
    location: { community_area_number: ca, community_area_name: area.name, zip: null },
    conditions,
    citations: [cite("chi_311", "v6vf-nfxy", "311 Service Requests", "community_area", null, now)],
    data_health: health(["chi_311"], now),
    degraded: true,
    live: true,
  };
}

// ---------------------------------------------------------------------------
// Insurance averages and the Neighborhood home report
// ---------------------------------------------------------------------------

export function insuranceFor(ca: number): InsuranceAverage {
  const area = communityArea(ca)!;
  return {
    community_area_number: ca,
    community_area_name: area.name,
    homeowners_annual_usd: seeded(ca, 30, 1_350, 2_150),
    renters_monthly_usd: seeded(ca, 31, 14, 26),
  };
}

export function insuranceAverages(now = Date.now()): InsuranceAveragesResult {
  return {
    averages: COMMUNITY_AREAS.map((a) => insuranceFor(a.number)),
    // Sample figures (demo mode): the real API returns the NAIC statewide averages here.
    official: {
      homeowners_annual_usd: 1_420,
      renters_annual_usd: 168,
      renters_monthly_usd: 14,
      condo_annual_usd: 460,
      data_year: 2022,
      source: { url: "https://content.naic.org/", title: "NAIC Dwelling, Homeowners and Renters Insurance Report (sample)", trust_level: "official" },
    },
    estimates: [
      { line: "homeowners", annual_usd: 1_900, monthly_usd: 158, source: { url: "https://www.example.com/chicago-home-insurance", title: "Sample comparison site", trust_level: "web" } },
      { line: "renters", annual_usd: 216, monthly_usd: 18, source: { url: "https://www.example.org/chicago-renters-insurance", title: "Sample comparison site", trust_level: "web" } },
    ],
    note: "Averages, not quotes. Your price depends on the home, coverage and deductible.",
    as_of: daysAgo(200, now),
    citations: [],
    data_health: [],
    degraded: false,
  };
}

export function nextStepFor(ca: number, mode: HomeMode): NextStep {
  const area = communityArea(ca)!;
  const pct = radonPct(ca);
  if (mode === "buy") {
    return pct >= RADON_ZONE_HIGH
      ? {
          title: "Add a radon test and a sewer scope to your inspection",
          detail: `In ${area.name}, ${pct}% of home radon tests were high. Both tests are cheap compared with fixing a surprise after closing.`,
          action: { label: "See the buying walk-through", url: "/checklist" },
        }
      : {
          title: "Add a sewer scope to your inspection",
          detail: `The line from the house to the street is the owner's to fix, and basement water is reported in ${area.name} after heavy rain.`,
          action: { label: "See the buying walk-through", url: "/checklist" },
        };
  }
  return {
    title: "Before you sign, ask the landlord in writing about open building violations",
    detail: "Get a written receipt for any deposit and take dated photos of every room on move-in day.",
    action: { label: "See the renting walk-through", url: "/checklist" },
  };
}

export function areaReport(ca: number, mode: HomeMode, now = Date.now()): AreaReportResult | null {
  const profile = areaProfile(ca, now);
  const live = liveConditions(ca, now);
  if (!profile || !live) return null;
  return { next_step: nextStepFor(ca, mode), area_profile: profile, live_conditions: live };
}

// ---------------------------------------------------------------------------
// Checklists and Handoff Packets
// ---------------------------------------------------------------------------

export const JOURNEY_CHECKLISTS: Record<Journey, Checklist> = {
  buyer: {
    title: "Before you make an offer",
    items: [
      { id: "b1", text: "Read the building's violation history", detail: "Open violations can become your responsibility after closing.", done: true, citation_ids: ["c1"] },
      { id: "b2", text: "Check permits for recent work", detail: "Work without a permit can affect insurance and resale.", citation_ids: ["c2"] },
      { id: "b3", text: "Book a licensed home inspection" },
      { id: "b4", text: "Ask the seller for the last two years of utility bills" },
      { id: "b5", text: "Look up property tax history and exemptions with the Cook County Assessor" },
    ],
  },
  renter: {
    title: "Before you sign a lease",
    items: [
      { id: "r1", text: "Check open violations, especially heat, smoke detectors and porches", done: true, citation_ids: ["c1"] },
      { id: "r2", text: "Ask for the RLTO summary — your landlord must attach it to the lease" },
      { id: "r3", text: "Photograph the unit on move-in day, with dates" },
      { id: "r4", text: "Get the security deposit receipt and the bank where it's held" },
    ],
  },
  landlord: {
    title: "Staying compliant",
    items: [
      { id: "l1", text: "Clear open violations and keep proof of repairs", citation_ids: ["c1"] },
      { id: "l2", text: "Attach the current RLTO summary to every lease" },
      { id: "l3", text: "Test smoke and carbon monoxide detectors before each new tenancy" },
      { id: "l4", text: "Pull permits for anything beyond like-for-like repairs", citation_ids: ["c2"] },
    ],
  },
  homeowner: {
    title: "Money you may be leaving on the table",
    items: [
      { id: "h1", text: "Check that your homeowner exemption is on your tax bill" },
      { id: "h2", text: "Note your township's assessment appeal window" },
      { id: "h3", text: "Look into water bill assistance if you qualify" },
      { id: "h4", text: "Keep permit records for any work you've done", citation_ids: ["c2"] },
    ],
  },
};

export function heatHandoffPacket(address: string | null): HandoffPacket {
  return {
    title: "Handoff Packet: no heat",
    party: {
      name: "311 — No Heat Complaint (Department of Buildings)",
      kind: "311 request type",
      phone: "311",
      url: "https://311.chicago.gov",
      hours: "24 hours a day",
    },
    jurisdiction: "City of Chicago",
    request_type: "No Heat Complaint",
    location: address ?? "Add the building's address",
    description:
      "The apartment has not had adequate heat. Chicago requires at least 68°F from 8:30 a.m. to 10:30 p.m. and 66°F at night, from September 15 to June 1.",
    already_tried: ["Told the landlord in writing (keep a copy)", "Recorded indoor temperatures with dates and times"],
    attachments: ["Photos of thermostat readings", "Copy of written notice to landlord"],
    what_happens_next:
      "311 gives you a request number. A building inspector is usually sent within a few days; the City can cite the owner but won't fix the heat itself. If it isn't fixed, a tenant legal aid group can explain your options under the RLTO.",
  };
}
