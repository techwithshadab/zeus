/**
 * TypeScript mirror of docs/contracts.md §2–§4.
 * If the contract changes, change this file in the same commit.
 */

// ---------------------------------------------------------------------------
// Shared envelope (§3): every zeus-data function result carries these.
// ---------------------------------------------------------------------------

export type DatasetKey =
  | "chi_building_violations"
  | "chi_building_permits"
  | "chi_311"
  | "chi_crimes"
  | "chi_wards_2023"
  | "chi_community_areas"
  | "chi_scofflaw"
  | "chi_vacant_violations"
  | "chi_house_share_prohibited"
  | "chi_affordable_rental"
  | "cc_parcel_universe"
  | "cc_parcel_addresses"
  | "cc_address_points"
  | "cc_res_characteristics";

/** ISO-8601 timestamp (timestamptz) or date string. */
export type IsoDateTime = string;
export type IsoDate = string;

export interface DataCitation {
  dataset_key: DatasetKey | string;
  dataset_id: string;
  title: string;
  url: string;
  record_ids: string[] | null;
  as_of: IsoDateTime;
}

export type DatasetStatus = "fresh" | "stale" | "degraded";

export interface DataHealthEntry {
  dataset_key: DatasetKey | string;
  status: DatasetStatus;
  last_ingested_at: IsoDateTime;
}

export interface ToolEnvelope {
  citations: DataCitation[];
  data_health: DataHealthEntry[];
  /** Present (true) when any required dataset is not `fresh`. */
  degraded?: boolean;
  /** Present (true) on live Socrata results from `query_dataset`. */
  live?: boolean;
}

export interface ToolError {
  error: { code: string; message: string };
}

/**
 * The contract says some fields are returned "labelled" but not how.
 * We accept either the raw value or `{label, value, note?}` and normalise in the UI.
 */
export interface Labelled<T> {
  label: string;
  value: T;
  note?: string;
}
export type MaybeLabelled<T> = T | Labelled<T>;

// ---------------------------------------------------------------------------
// resolve_location
// ---------------------------------------------------------------------------

export type ResolveStatus = "resolved" | "ambiguous" | "not_found" | "outside_chicago";

export interface LocationCandidate {
  address_id: string;
  normalized_address: string;
  building_id: string | null;
  pin14: string | null;
  ward: number;
  community_area: { number: number; name: string };
  lat: number;
  lon: number;
  confidence: number;
}

export interface ResolveLocationResult extends ToolEnvelope {
  status: ResolveStatus;
  candidates: LocationCandidate[];
}

// ---------------------------------------------------------------------------
// get_building_dossier  (serving.building_dossier + serving.parcel_summary)
// ---------------------------------------------------------------------------

export interface OpenViolation {
  violation_code: string;
  description: string;
  status: string;
  violation_date: IsoDate;
  source_record_id: string;
}

export interface RecentPermit {
  permit_number: string;
  permit_type: string;
  work_description: string;
  issue_date: IsoDate;
  source_record_id: string;
}

export interface ParcelSummary {
  pin14: string;
  building_id: string;
  property_class: string;
  township_name: string;
  year_built: number | null;
  bldg_sf: number | null;
  land_sf: number | null;
  beds: number | null;
  apts: number | null;
  taxpayer_of_record: MaybeLabelled<string | null>;
  assessor_year: number;
  data_as_of: IsoDateTime;
}

export interface BuildingDossierRow {
  building_id: string;
  pin10: string;
  primary_address: string;
  addresses: string[];
  lat: number;
  lon: number;
  ward: number;
  community_area_number: number;
  community_area_name: string;
  year_built: number | null;
  building_class: string | null;
  num_units: number | null;
  parcel_count: number;
  violations_total: number;
  violations_open: number;
  violations_last_5y: number;
  last_violation_date: IsoDate | null;
  open_violations: OpenViolation[];
  permits_last_10y: number;
  last_permit_date: IsoDate | null;
  recent_permits: RecentPermit[];
  is_scofflaw: boolean;
  scofflaw_list_date: IsoDate | null;
  vacant_violations: number;
  house_share_prohibited: boolean;
  /** {sr_type: count}; counts < 3 are omitted upstream (anti-retaliation). */
  sr311_12m_by_type: MaybeLabelled<Record<string, number>>;
  /** Assessor mail_address_name — "taxpayer of record", never "owner". */
  taxpayer_of_record: MaybeLabelled<string | null>;
  source_freshness: Partial<Record<DatasetKey | string, IsoDateTime>>;
  data_as_of: IsoDateTime;
}

export interface BuildingDossierResult extends ToolEnvelope, BuildingDossierRow {
  /** Present when the request included `pin14`. */
  parcel?: ParcelSummary | null;
}

// ---------------------------------------------------------------------------
// get_area_profile
// ---------------------------------------------------------------------------

export interface CitywideMetric {
  metric: string;
  value: number;
  unit: string;
  data_as_of: IsoDateTime;
}

export interface AreaProfileRow {
  community_area_number: number;
  community_area_name: string;
  buildings_count: number;
  violations_open_per_100_buildings: number;
  permits_new_construction_12m: number;
  sr311_12m_top_types: { sr_type: string; count: number }[];
  sr311_water_in_basement_12m: number;
  affordable_developments: number;
  affordable_units: number;
  reporting_caveat: string;
  source_freshness: Partial<Record<DatasetKey | string, IsoDateTime>>;
  data_as_of: IsoDateTime;
}

export interface AreaProfileResult extends ToolEnvelope, AreaProfileRow {
  /** Matching serving.citywide_summary metrics, for context only (no ranking). */
  citywide_summary?: CitywideMetric[];
}

// ---------------------------------------------------------------------------
// get_area_crime_facts (shown only when asked — D3)
// ---------------------------------------------------------------------------

export type CrimeCategory = "violent" | "property" | "other";

export interface AreaCrimeFactRow {
  community_area_number: number;
  year: number;
  category: CrimeCategory;
  incidents: number;
}

export interface AreaCrimeFactsResult extends ToolEnvelope {
  community_area_number: number;
  community_area_name?: string;
  rows: AreaCrimeFactRow[];
  /** Fixed caveat text — must always be visible. */
  caveat: string;
  /** CPD data link. */
  source_url: string;
}

// ---------------------------------------------------------------------------
// list_dataset_health (serving.dataset_health)
// ---------------------------------------------------------------------------

export interface DatasetHealthRow {
  dataset_key: DatasetKey | string;
  dataset_id: string;
  portal: string;
  last_ingested_at: IsoDateTime;
  source_rows_updated_at: IsoDateTime | null;
  row_count: number;
  freshness_sla_hours: number;
  status: DatasetStatus;
}

export type DatasetHealthResult = DatasetHealthRow[] | { datasets: DatasetHealthRow[] };

// ---------------------------------------------------------------------------
// Checklist and Handoff Packet panels (agent-produced; shape not fixed by §3)
// ---------------------------------------------------------------------------

export interface ChecklistItem {
  id: string;
  text: string;
  detail?: string;
  done?: boolean;
  /** Ids of `citation` events supporting this item. */
  citation_ids?: string[];
}

export interface Checklist {
  title: string;
  items: ChecklistItem[];
}

export interface EscalationParty {
  name: string;
  kind?: string; // e.g. "City department", "311 request type", "Legal aid"
  phone?: string;
  url?: string;
  hours?: string;
}

/** Escalation with its Handoff Packet (CONTEXT.md). */
export interface HandoffPacket {
  title?: string;
  party: EscalationParty;
  jurisdiction?: "City of Chicago" | "Cook County" | "State of Illinois" | "Federal" | string;
  request_type?: string;
  location?: string;
  description: string;
  already_tried?: string[];
  attachments?: string[];
  /** Honest expectation of what happens next. */
  what_happens_next: string;
}

// ---------------------------------------------------------------------------
// §4 Conversation endpoints
// ---------------------------------------------------------------------------

export const JOURNEYS = ["buyer", "renter", "landlord", "homeowner"] as const;
export type Journey = (typeof JOURNEYS)[number];

export function isJourney(v: string): v is Journey {
  return (JOURNEYS as readonly string[]).includes(v);
}

export interface CreateConversationRequest {
  journey?: Journey;
}
export interface CreateConversationResponse {
  conversation_id: string;
}

export interface SendMessageRequest {
  text: string;
  address_id?: string;
}

export type StatusStage = "safety" | "routing" | "tools" | "writing" | "verifying";
export type TrustLevel = "official" | "vetted" | "news" | "web";
export type Outcome = "resolved" | "escalated" | "emergency";
export type RiskTier = "T1" | "T2" | "T3";

export interface StatusEventData {
  stage: StatusStage;
  label: string;
}
export interface EmergencyEventData {
  route: { name: string; phone: string; url: string };
  message: string;
}
export interface TokenEventData {
  text: string;
}

export type PanelEventData =
  | { type: "building_dossier"; data: BuildingDossierResult }
  | { type: "area_profile"; data: AreaProfileResult }
  | { type: "area_crime_facts"; data: AreaCrimeFactsResult }
  | { type: "checklist"; data: Checklist }
  | { type: "escalation"; data: HandoffPacket };
export type PanelType = PanelEventData["type"];

export interface CitationEventData {
  id: string;
  title: string;
  url: string;
  trust_level: TrustLevel;
  as_of: IsoDateTime;
}
export interface DoneEventData {
  outcome: Outcome;
  risk_tier: RiskTier;
  message_id: string;
  trace_id: string;
}
export interface ErrorEventData {
  code: string;
  message: string;
}

export type ZeusStreamEvent =
  | { type: "status"; data: StatusEventData }
  | { type: "emergency"; data: EmergencyEventData }
  | { type: "token"; data: TokenEventData }
  | { type: "panel"; data: PanelEventData }
  | { type: "citation"; data: CitationEventData }
  | { type: "done"; data: DoneEventData }
  | { type: "error"; data: ErrorEventData };

export type ZeusEventType = ZeusStreamEvent["type"];

export interface FeedbackRequest {
  rating: "up" | "down";
  comment?: string;
}
export interface ReportRequest {
  reason: string;
}
