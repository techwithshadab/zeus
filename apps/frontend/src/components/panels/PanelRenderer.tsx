"use client";

import { isToolError, type PanelEventData, type ToolError } from "@/lib/api/types";
import { AreaCrimeFactsPanel } from "./AreaCrimeFactsPanel";
import { AreaProfilePanel } from "./AreaProfilePanel";
import { BoltCard } from "./BoltCard";
import { BuildingDossierPanel } from "./BuildingDossierPanel";
import { ChecklistPanel } from "./ChecklistPanel";
import { EscalationPanel } from "./EscalationPanel";
import { InsuranceProvidersPanel } from "./InsuranceProvidersPanel";
import { LiveConditionsPanel } from "./LiveConditionsPanel";
import { PanelShell } from "./PanelShell";

const PANEL_TITLES: Record<PanelEventData["type"], string> = {
  building_dossier: "Property Dossier",
  area_profile: "Area Profile",
  area_crime_facts: "Reported incidents",
  live_conditions: "Live conditions",
  checklist: "Checklist",
  escalation: "Handoff Packet",
  next_step: "Next step",
  insurance_providers: "Insurers in Illinois",
};

/** Any zeus-data result can be `{error}` instead; show it calmly rather than breaking the page. */
export function PanelError({ title, error }: { title: string; error: ToolError["error"] }) {
  return (
    <PanelShell title={title}>
      <p role="status">We couldn&apos;t load this right now. {error.message}</p>
    </PanelShell>
  );
}

/** Render one `panel` event with the matching Capability panel. */
export function PanelRenderer({ panel, citationNumber }: { panel: PanelEventData; citationNumber?: (id: string) => number | undefined }) {
  if (isToolError(panel.data)) return <PanelError title={PANEL_TITLES[panel.type]} error={panel.data.error} />;
  switch (panel.type) {
    case "building_dossier":
      return isToolError(panel.data) ? null : <BuildingDossierPanel data={panel.data} />;
    case "area_profile":
      return isToolError(panel.data) ? null : <AreaProfilePanel data={panel.data} />;
    case "area_crime_facts":
      return isToolError(panel.data) ? null : <AreaCrimeFactsPanel data={panel.data} />;
    case "live_conditions":
      return isToolError(panel.data) ? null : <LiveConditionsPanel data={panel.data} />;
    case "checklist":
      return <ChecklistPanel data={panel.data} citationNumber={citationNumber} />;
    case "escalation":
      return <EscalationPanel data={panel.data} />;
    case "next_step":
      return <BoltCard step={panel.data} />;
    case "insurance_providers":
      return isToolError(panel.data) ? null : <InsuranceProvidersPanel data={panel.data} />;
    default:
      return null;
  }
}
