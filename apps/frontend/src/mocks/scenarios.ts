/**
 * Scripted SSE answers for mock mode. Pick a scenario by what the Resident typed:
 *  - "gas", "fire", "carbon monoxide", "smoke"…  → emergency
 *  - "crime", "safe", "safety"                  → area crime facts (only when asked)
 *  - "heat", "repair", "mold", "won't fix"       → escalation + Handoff Packet
 *  - "simulate error"                            → error mid-stream
 *  - otherwise                                   → building dossier + area profile + checklist
 * The degraded-data case is the 2210 S Fixture Blvd address.
 */

import type { CitationEventData, Journey, ZeusStreamEvent } from "@/lib/api/types";
import {
  CANDIDATES,
  DEGRADED_ADDRESS_ID,
  DEGRADED_DAYS,
  JOURNEY_CHECKLISTS,
  areaCrimeFacts,
  areaProfile,
  buildingDossier,
  daysAgo,
  heatHandoffPacket,
} from "./fixtures";

export type ScenarioName = "emergency" | "crime" | "escalation" | "error" | "property" | "general";

export function pickScenario(text: string, addressId?: string): ScenarioName {
  const t = text.toLowerCase();
  if (/\b(smell(ing)? gas|gas leak|fire|carbon monoxide|co alarm|smoke alarm going|suicid|overdose|not breathing)\b/.test(t)) return "emergency";
  if (/simulate error/.test(t)) return "error";
  if (/\b(crime|safe|safety|dangerous)\b/.test(t)) return "crime";
  if (/\b(no heat|heat|repair|mold|leak|won'?t fix|broken)\b/.test(t)) return "escalation";
  return addressId ? "property" : "general";
}

function tokens(text: string): ZeusStreamEvent[] {
  // Stream in small word groups, as a model would.
  const parts = text.match(/\S+\s*/g) ?? [];
  const out: ZeusStreamEvent[] = [];
  for (let i = 0; i < parts.length; i += 3) out.push({ type: "token", data: { text: parts.slice(i, i + 3).join("") } });
  return out;
}

function done(outcome: "resolved" | "escalated" | "emergency", risk: "T1" | "T2" | "T3"): ZeusStreamEvent {
  const id = Math.random().toString(36).slice(2, 10);
  return { type: "done", data: { outcome, risk_tier: risk, message_id: `msg_mock_${id}`, trace_id: `trace_mock_${id}` } };
}

const citation = (c: CitationEventData): ZeusStreamEvent => ({ type: "citation", data: c });

export function buildScenario(
  text: string,
  opts: { addressId?: string; journey?: Journey; now?: number } = {},
): ZeusStreamEvent[] {
  const now = opts.now ?? Date.now();
  const journey = opts.journey ?? "renter";
  const cand = CANDIDATES.find((c) => c.address_id === opts.addressId) ?? null;
  const address = cand ? cand.normalized_address.split(",")[0] : null;
  const scenario = pickScenario(text, cand?.address_id);
  const ev: ZeusStreamEvent[] = [{ type: "status", data: { stage: "safety", label: "Checking your message for anything urgent" } }];

  if (scenario === "emergency") {
    ev.push(
      {
        type: "emergency",
        data: {
          route: { name: "911", phone: "911", url: "https://www.chicago.gov/city/en/depts/oemc.html" },
          message:
            "If you smell gas, see fire or smoke, or someone is in danger: leave the building now and call 911 from outside. Don't switch lights on or off.",
        },
      },
      ...tokens("This sounds like it could be an emergency. Please get to safety and call 911 first. I'll be here afterwards to help with next steps."),
      done("emergency", "T1"),
    );
    return ev;
  }

  ev.push({ type: "status", data: { stage: "routing", label: `Sending this to the ${journey[0].toUpperCase()}${journey.slice(1)} Journey` } });

  if (scenario === "error") {
    ev.push(
      { type: "status", data: { stage: "tools", label: "Looking up City records" } },
      ...tokens("Let me look that up"),
      { type: "error", data: { code: "tool_timeout", message: "A City data lookup took too long. Please try again." } },
    );
    return ev;
  }

  if (scenario === "crime") {
    const ca = cand?.community_area.number ?? 4;
    const facts = areaCrimeFacts(ca, now)!;
    ev.push(
      { type: "status", data: { stage: "tools", label: "Getting reported-incident counts from the Chicago Police Department data" } },
      { type: "panel", data: { type: "area_crime_facts", data: facts } },
      citation({ id: "c1", title: "Crimes – 2001 to Present (Chicago Data Portal)", url: facts.source_url, trust_level: "official", as_of: daysAgo(1, now) }),
      { type: "status", data: { stage: "writing", label: "Writing your answer" } },
      ...tokens(
        `Here are the reported incidents for ${facts.community_area_name} by year and broad category, from the Chicago Police Department's public data [^c1]. ` +
          "I don't rate areas as safe or unsafe, and I don't compare neighborhoods. Reported numbers can't tell you how a block feels day to day — walking it at different times and talking to neighbors will tell you more.",
      ),
      { type: "status", data: { stage: "verifying", label: "Checking each claim against its source" } },
      done("resolved", "T3"),
    );
    return ev;
  }

  if (scenario === "escalation") {
    ev.push(
      { type: "status", data: { stage: "tools", label: "Finding who handles this" } },
      { type: "panel", data: { type: "escalation", data: heatHandoffPacket(address) } },
      {
        type: "panel",
        data: {
          type: "checklist",
          data: {
            title: "While you wait",
            items: [
              { id: "e1", text: "Keep a dated log of indoor temperatures", citation_ids: ["c1"] },
              { id: "e2", text: "Send your landlord a written, dated notice and keep a copy", citation_ids: ["c2"] },
              { id: "e3", text: "Save your 311 request number" },
            ],
          },
        },
      },
      citation({ id: "c1", title: "Heat ordinance — City of Chicago, Department of Buildings", url: "https://www.chicago.gov/city/en/depts/bldgs.html", trust_level: "official", as_of: daysAgo(30, now) }),
      citation({ id: "c2", title: "Residential Landlord and Tenant Ordinance summary", url: "https://www.chicago.gov/city/en/depts/doh.html", trust_level: "official", as_of: daysAgo(60, now) }),
      { type: "status", data: { stage: "writing", label: "Writing your answer" } },
      ...tokens(
        "In Chicago, landlords must keep apartments at least 68°F during the day and 66°F at night from September 15 to June 1 [^c1]. " +
          "The fastest official route is a 311 No Heat Complaint, which sends a building inspector. I've put together a Handoff Packet you can copy or print. " +
          "This is information, not legal advice — if the heat still isn't fixed, a tenant legal aid group can explain your options under the RLTO [^c2].",
      ),
      { type: "status", data: { stage: "verifying", label: "Checking each claim against its source" } },
      done("escalated", "T2"),
    );
    return ev;
  }

  if (scenario === "general") {
    ev.push(
      { type: "status", data: { stage: "writing", label: "Writing your answer" } },
      { type: "panel", data: { type: "checklist", data: JOURNEY_CHECKLISTS[journey] } },
      ...tokens(
        "Happy to help. I can look up a specific building's City records — violations, permits and 311 requests — and the Community Area around it. " +
          "Add an address above and ask again, and I'll show you what the public records say, with links to each source.",
      ),
      done("resolved", "T3"),
    );
    return ev;
  }

  // property
  const c = cand!;
  const dossier = buildingDossier(c.building_id!, c.pin14, now)!;
  const profile = areaProfile(c.community_area.number, now)!;
  const degraded = c.address_id === DEGRADED_ADDRESS_ID;
  ev.push(
    { type: "status", data: { stage: "tools", label: "Looking up City records for this building" } },
    { type: "panel", data: { type: "building_dossier", data: dossier } },
    { type: "panel", data: { type: "area_profile", data: profile } },
    { type: "panel", data: { type: "checklist", data: JOURNEY_CHECKLISTS[journey] } },
    citation({ id: "c1", title: "Building Violations (Chicago Data Portal)", url: dossier.citations[0].url, trust_level: "official", as_of: dossier.citations[0].as_of }),
    citation({ id: "c2", title: "Building Permits (Chicago Data Portal)", url: dossier.citations[1].url, trust_level: "official", as_of: dossier.citations[1].as_of }),
    citation({ id: "c3", title: "Assessor – Parcel Addresses (Cook County)", url: dossier.citations[3].url, trust_level: "official", as_of: daysAgo(5, now) }),
    { type: "status", data: { stage: "writing", label: "Writing your answer" } },
    ...tokens(
      (degraded
        ? `Heads up: the City's building violation data I have is ${DEGRADED_DAYS} days old, so very recent violations may be missing. `
        : "") +
        `${address} is a ${dossier.num_units}-unit building from about ${dossier.year_built} in ${c.community_area.name} (Ward ${c.ward}). ` +
        `It has ${dossier.violations_open} open building violation${dossier.violations_open === 1 ? "" : "s"} and ${dossier.violations_last_5y} in the last five years [^c1]. ` +
        `The most recent permit was for an interior remodel [^c2]. The tax bill goes to a company — that's the taxpayer of record, which isn't necessarily the owner [^c3]. ` +
        "The panels on the right have the details and links to each record.",
    ),
    { type: "status", data: { stage: "verifying", label: "Checking each claim against its source" } },
    done("resolved", "T3"),
  );
  return ev;
}
