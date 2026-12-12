/**
 * TypeScript mirror of docs/contracts.md §2–§4 (incl. the 2026-12-12 resolutions).
 * Rule: a `panel` event's `data` IS the zeus-data result object exactly as the read
 * endpoint returns it. Every result may instead be `{error: {code, message}}`.
 * If the contract changes, change this file in the same commit.
 */

// ---------------------------------------------------------------------------
// Shared envelope (§3)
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
  /** True when any required dataset is not `fresh`. */
  degraded?: boolean;
  /** True on live (non-warehouse) results. */
  live?: boolean;
}

export interface ToolError {
  error: { code: string; message: string };
}

export type OrError<T> = T | ToolError;

export function isToolError(v: unknown): v is ToolError {
  return typeof v === "object" && v !== null && "error" in v && typeof (v as ToolError).error === "object";
}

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
// get_building_dossier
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

export interface TaxpayerOfRecord {
  label: string; // "Taxpayer of record"
  value: string | null;
  explanation: string;
  source_dataset_key: string;
}

export interface Sr311ByType {
  label: string;
  counts: Record<string, number>;
  note: string;
}

export interface Building {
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
  sr311_12m_by_type: Sr311ByType;
  taxpayer_of_record: TaxpayerOfRecord;
  source_freshness: Partial<Record<DatasetKey | string, IsoDateTime>>;
  data_as_of: IsoDateTime;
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
  taxpayer_of_record: TaxpayerOfRecord;
  assessor_year: number;
  data_as_of: IsoDateTime;
}

export interface BuildingDossierResult extends ToolEnvelope {
  building: Building;
  parcel: ParcelSummary | null;
  message: string | null;
}

// ---------------------------------------------------------------------------
// get_area_profile
// ---------------------------------------------------------------------------

export interface AreaProfile {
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

export interface CitywideContext {
  metric: string;
  value: number;
  unit: string;
  context_for: string;
  data_as_of: IsoDateTime;
}

export interface AreaProfileResult extends ToolEnvelope {
  profile: AreaProfile;
  citywide_context: CitywideContext[];
}

// ---------------------------------------------------------------------------
// get_area_crime_facts (shown only when asked — D3)
// ---------------------------------------------------------------------------

export type CrimeCategory = "violent" | "property" | "other";

export interface AreaCrimeFactRow {
  year: number;
  category: CrimeCategory;
  incidents: number;
  is_year_to_date: boolean;
}

export interface AreaCrimeFactsResult extends ToolEnvelope {
  community_area_number: number;
  rows: AreaCrimeFactRow[];
  /** Fixed caveat text — must always be visible. */
  caveat: string;
  cpd_data_url: string;
}

// ---------------------------------------------------------------------------
// list_dataset_health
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

export interface DatasetHealthResult extends ToolEnvelope {
  datasets: DatasetHealthRow[];
}

// ---------------------------------------------------------------------------
// live_conditions (live web/agency sources; always degraded + live)
// ---------------------------------------------------------------------------

export type ConditionTopic =
  | "radon"
  | "air_quality"
  | "weather_alerts"
  | "flooding"
  | "extreme_temperature"
  | "utility_outages"
  | "insurance_costs";

export type ConditionLevel = "low" | "moderate" | "high" | "unknown";
export type TrustLevel = "official" | "vetted" | "news" | "web";

export interface ConditionSource {
  title: string;
  url: string;
  trust_level: TrustLevel;
  published_at: IsoDateTime | null;
}

export interface Condition {
  topic: ConditionTopic;
  headline: string;
  summary: string;
  level: ConditionLevel;
  metric: { name: string; value: number; unit: string } | null;
  sources: ConditionSource[];
  retrieved_at: IsoDateTime;
}

export interface LiveConditionsResult extends ToolEnvelope {
  location: { community_area_number: number; community_area_name: string; zip: string | null };
  conditions: Condition[];
  degraded: true;
  live: true;
}

// ---------------------------------------------------------------------------
// next_step ("bolt of clarity"), checklist and Handoff Packet
// ---------------------------------------------------------------------------

export interface NextStep {
  title: string;
  detail: string;
  action: { label: string; url: string | null } | null;
}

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
  kind?: string;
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
// Frontend-proposed read endpoints (see contracts.md §4, "proposed")
// ---------------------------------------------------------------------------

export type HomeMode = "rent" | "buy";

/** GET /v1/areas/{n}/report?mode=rent|buy — the Neighborhood home report. */
export interface AreaReportResult {
  next_step: NextStep;
  area_profile: OrError<AreaProfileResult>;
  live_conditions: OrError<LiveConditionsResult>;
}

export interface InsuranceAverage {
  community_area_number: number;
  community_area_name: string;
  homeowners_annual_usd: number | null;
  renters_monthly_usd: number | null;
  /** What the figure is, e.g. "Illinois average (NAIC, 2022 data)". */
  basis?: string;
}

export interface InsuranceSource {
  url: string;
  title: string;
  trust_level: TrustLevel;
}

export interface InsuranceEstimate {
  line: "homeowners" | "renters" | "condo";
  annual_usd: number;
  monthly_usd: number;
  source: InsuranceSource;
}

/** GET /v1/insurance/averages */
export interface InsuranceAveragesResult extends ToolEnvelope {
  averages: InsuranceAverage[];
  /** Official statewide figures (NAIC); no official source publishes neighborhood averages. */
  official?: {
    homeowners_annual_usd: number | null;
    renters_annual_usd: number | null;
    renters_monthly_usd: number | null;
    condo_annual_usd: number | null;
    data_year: number | null;
    source: InsuranceSource | null;
  };
  /** Chicago-wide figures published by comparison sites: estimates, lower trust. */
  estimates?: InsuranceEstimate[];
  note: string;
  as_of: IsoDateTime | null;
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
  | { type: "building_dossier"; data: OrError<BuildingDossierResult> }
  | { type: "area_profile"; data: OrError<AreaProfileResult> }
  | { type: "area_crime_facts"; data: OrError<AreaCrimeFactsResult> }
  | { type: "live_conditions"; data: OrError<LiveConditionsResult> }
  | { type: "checklist"; data: Checklist }
  | { type: "escalation"; data: HandoffPacket }
  | { type: "next_step"; data: NextStep }
  | { type: "insurance_providers"; data: OrError<InsuranceProvidersResult> };
export type PanelType = PanelEventData["type"];

/** GET /v1/insurance/providers: neutral directory ordered by Illinois market share (§6). */
export interface InsuranceProvider {
  rank_by_market_share: number;
  insurer_name: string;
  naic_group_code: string | null;
  market_share_pct: number | null;
  market_share_year: number | null;
  market_share_source_url: string;
  writes_new_policies_il: "yes" | "no" | "unknown";
  products: { ho3: boolean | null; ho6_condo: boolean | null; renters: boolean | null; sewer_backup_endorsement: boolean | null };
  complaint_index: number | null;
  complaint_index_year: number | null;
  complaint_source_url: string | null;
  average_premium_usd: number | null;
  average_premium_source_url: string | null;
  official_site_url: string | null;
  sources?: { title: string; url: string; trust_level: TrustLevel; field?: string | null; quote?: string | null }[];
}
export interface InsuranceProvidersResult extends ToolEnvelope {
  line: "homeowners" | "renters";
  ordering_rule: string;
  providers: InsuranceProvider[];
}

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
