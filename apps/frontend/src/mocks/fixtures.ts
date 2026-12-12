/**
 * Realistic but FAKE fixtures for mock mode (NEXT_PUBLIC_MOCK_API=true).
 * Street names are invented ("Example Ave", "Sample St", "Fixture Blvd"); no real people.
 * Community Area and Ward numbers are real public geography.
 * Timestamps are computed relative to "now" so freshness banners behave realistically.
 */

import type {
  AreaCrimeFactsResult,
  AreaProfileResult,
  BuildingDossierResult,
  Checklist,
  DataCitation,
  DataHealthEntry,
  DatasetHealthRow,
  HandoffPacket,
  Journey,
  LocationCandidate,
} from "@/lib/api/types";

const DAY = 86_400_000;
export const daysAgo = (n: number, now = Date.now()) => new Date(now - n * DAY).toISOString();
export const dateDaysAgo = (n: number, now = Date.now()) => daysAgo(n, now).slice(0, 10);

const CHI = "data.cityofchicago.org";
const COOK = "datacatalog.cookcountyil.gov";

/** Dataset reported as degraded in lookups for the degraded-data fixture address. */
export const DEGRADED_DATASET = "chi_building_violations";
export const DEGRADED_DAYS = 9;

export function datasetHealth(now = Date.now()): DatasetHealthRow[] {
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
  return rows.map(([key, id, portal, hours, sla]) => ({
    dataset_key: key,
    dataset_id: id,
    portal,
    last_ingested_at: new Date(now - hours * 3_600_000).toISOString(),
    source_rows_updated_at: new Date(now - (hours + 4) * 3_600_000).toISOString(),
    row_count: 100_000 + id.charCodeAt(0) * 997,
    freshness_sla_hours: sla,
    // The global feed is healthy; the degraded case is scoped to the 2210 S Fixture Blvd lookups.
    status: "fresh",
  }));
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

export function buildingDossier(buildingId: string, pin14: string | null, now = Date.now()): BuildingDossierResult | null {
  const cand = CANDIDATES.find((c) => c.building_id === buildingId);
  if (!cand) return null;
  const degraded = cand.address_id === DEGRADED_ADDRESS_ID;
  const street = cand.normalized_address.split(",")[0];
  const variant = Number(buildingId.slice(-2)) % 3;

  const open_violations = [
    { violation_code: "CN190019", description: "Arrange for inspection of smoke detectors", status: "OPEN", violation_date: dateDaysAgo(41, now), source_record_id: `${buildingId}-v1` },
    { violation_code: "CN070014", description: "Repair or replace defective porch stairs", status: "OPEN", violation_date: dateDaysAgo(133, now), source_record_id: `${buildingId}-v2` },
    { violation_code: "CN138016", description: "Provide adequate heat (68°F day / 66°F night)", status: "OPEN", violation_date: dateDaysAgo(301, now), source_record_id: `${buildingId}-v3` },
  ].slice(0, variant + 1);

  const result: BuildingDossierResult = {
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
      label: "311 requests at this address, 12 months ending 30 days ago (types with fewer than 3 requests are hidden)",
      value: { "No Heat Complaint": 4, "Rodent Baiting/Rat Complaint": 3, "Building Violation": 5 },
    },
    taxpayer_of_record: {
      label: "Taxpayer of record (who receives the tax bill — not necessarily the owner)",
      value: "EXAMPLE HOLDINGS LLC",
    },
    source_freshness: {
      chi_building_violations: degraded ? daysAgo(DEGRADED_DAYS, now) : daysAgo(1, now),
      chi_building_permits: daysAgo(1, now),
      chi_311: daysAgo(1, now),
      cc_parcel_universe: daysAgo(5, now),
    },
    data_as_of: daysAgo(1, now),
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
          taxpayer_of_record: { label: "Taxpayer of record (not necessarily the owner)", value: "EXAMPLE HOLDINGS LLC" },
          assessor_year: new Date(now).getFullYear() - 1,
          data_as_of: daysAgo(5, now),
        }
      : null,
    citations: [
      cite("chi_building_violations", "22u3-xenr", "Building Violations", "id", open_violations.map((v) => v.source_record_id), now),
      cite("chi_building_permits", "ydr8-5enu", "Building Permits", "id", [`${buildingId}-p1`], now),
      cite("chi_311", "v6vf-nfxy", "311 Service Requests", "sr_number", null, now),
      cite("cc_parcel_addresses", "3723-97qp", "Assessor – Parcel Addresses", "pin", pin14 ? [pin14] : null, now),
    ],
    data_health: health(["chi_building_violations", "chi_building_permits", "chi_311", "cc_parcel_addresses"], now, degraded),
  };
  if (degraded) result.degraded = true;
  return result;
}

// ---------------------------------------------------------------------------
// Area profiles and crime facts
// ---------------------------------------------------------------------------

const REPORTING_CAVEAT =
  "311 volume reflects how often people report problems, not only how many problems there are. Some areas report more than others.";

export function areaProfile(ca: number, now = Date.now()): AreaProfileResult | null {
  const cand = CANDIDATES.find((c) => c.community_area.number === ca);
  if (!cand) return null;
  const k = (ca % 7) + 1;
  return {
    community_area_number: ca,
    community_area_name: cand.community_area.name,
    buildings_count: 8_000 + k * 1_150,
    violations_open_per_100_buildings: 3.1 + k * 0.6,
    permits_new_construction_12m: 12 + k * 9,
    sr311_12m_top_types: [
      { sr_type: "Street Light Out", count: 410 + k * 40 },
      { sr_type: "Pothole in Street", count: 380 + k * 22 },
      { sr_type: "Rodent Baiting/Rat Complaint", count: 300 + k * 31 },
      { sr_type: "Graffiti Removal", count: 210 + k * 12 },
      { sr_type: "Tree Trim", count: 160 + k * 9 },
    ],
    sr311_water_in_basement_12m: 20 + k * 6,
    affordable_developments: 3 + k,
    affordable_units: 120 + k * 45,
    reporting_caveat: REPORTING_CAVEAT,
    source_freshness: { chi_311: daysAgo(1, now), chi_building_violations: daysAgo(ca === DEGRADED_CA ? DEGRADED_DAYS : 1, now), chi_affordable_rental: daysAgo(4, now) },
    data_as_of: daysAgo(1, now),
    citywide_summary: [
      { metric: "violations_open_per_100_buildings", value: 4.2, unit: "per 100 buildings", data_as_of: daysAgo(1, now) },
      { metric: "sr311_water_in_basement_12m_per_area_median", value: 38, unit: "requests", data_as_of: daysAgo(1, now) },
    ],
    citations: [
      cite("chi_311", "v6vf-nfxy", "311 Service Requests", "community_area", null, now),
      cite("chi_building_violations", "22u3-xenr", "Building Violations", "id", null, now),
      cite("chi_affordable_rental", "s6ha-ppgi", "Affordable Rental Housing Developments", "community_area", null, now),
    ],
    data_health: health(["chi_311", "chi_building_violations", "chi_affordable_rental"], now, ca === DEGRADED_CA),
  };
}

export const CRIME_CAVEAT =
  "These are incidents reported to the Chicago Police Department, grouped into broad categories. Reported crime is not the same as risk to you, many incidents go unreported, and counts change as cases are reclassified. We don't rank or compare areas.";

export function areaCrimeFacts(ca: number, now = Date.now()): AreaCrimeFactsResult | null {
  const cand = CANDIDATES.find((c) => c.community_area.number === ca);
  if (!cand) return null;
  const thisYear = new Date(now).getFullYear();
  const rows = [];
  for (let y = thisYear - 5; y <= thisYear; y++) {
    const base = 300 + (ca % 5) * 40 + (y % 3) * 15;
    rows.push(
      { community_area_number: ca, year: y, category: "violent" as const, incidents: Math.round(base * 0.25) },
      { community_area_number: ca, year: y, category: "property" as const, incidents: base },
      { community_area_number: ca, year: y, category: "other" as const, incidents: Math.round(base * 0.6) },
    );
  }
  return {
    community_area_number: ca,
    community_area_name: cand.community_area.name,
    rows,
    caveat: CRIME_CAVEAT,
    source_url: "https://data.cityofchicago.org/d/ijzp-q8t2",
    citations: [cite("chi_crimes", "ijzp-q8t2", "Crimes – 2001 to Present", "community_area", null, now)],
    data_health: health(["chi_crimes"], now),
  };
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
