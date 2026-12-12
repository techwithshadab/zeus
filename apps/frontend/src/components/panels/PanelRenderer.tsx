"use client";

import type { PanelEventData } from "@/lib/api/types";
import { AreaCrimeFactsPanel } from "./AreaCrimeFactsPanel";
import { AreaProfilePanel } from "./AreaProfilePanel";
import { BuildingDossierPanel } from "./BuildingDossierPanel";
import { ChecklistPanel } from "./ChecklistPanel";
import { EscalationPanel } from "./EscalationPanel";

/** Render one `panel` event with the matching Capability panel. */
export function PanelRenderer({ panel, citationNumber }: { panel: PanelEventData; citationNumber?: (id: string) => number | undefined }) {
  switch (panel.type) {
    case "building_dossier":
      return <BuildingDossierPanel data={panel.data} />;
    case "area_profile":
      return <AreaProfilePanel data={panel.data} />;
    case "area_crime_facts":
      return <AreaCrimeFactsPanel data={panel.data} />;
    case "checklist":
      return <ChecklistPanel data={panel.data} citationNumber={citationNumber} />;
    case "escalation":
      return <EscalationPanel data={panel.data} />;
    default:
      return null;
  }
}
