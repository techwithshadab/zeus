import type { Journey, PanelType } from "./api/types";

export interface JourneyStep {
  id: string;
  label: string;
  /** The step counts as started when one of these panels arrives. */
  panels: PanelType[];
}

export interface JourneyMeta {
  id: Journey;
  title: string;
  name: string;
  /** Short label for the home page's journey chips. */
  chip: string;
  blurb: string;
  starter: string;
  /** Suggested first questions for an empty conversation (the first one is `starter`). */
  suggestions: string[];
  steps: JourneyStep[];
}

export const JOURNEY_META: Record<Journey, JourneyMeta> = {
  buyer: {
    id: "buyer",
    title: "I'm buying a home",
    name: "Buyer",
    chip: "Buying",
    blurb: "The building's history, the area around it, inspections, paperwork and true cost.",
    starter: "What should I know about this building before I make an offer?",
    suggestions: [
      "What should I know about this building before I make an offer?",
      "What should I add to a home inspection in Chicago?",
      "Is radon a problem in Portage Park?",
    ],
    steps: [
      { id: "property", label: "Check the Property's records", panels: ["building_dossier"] },
      { id: "area", label: "Understand the Community Area", panels: ["area_profile", "area_crime_facts"] },
      { id: "plan", label: "Make your checklist", panels: ["checklist"] },
      { id: "help", label: "Know who to call", panels: ["escalation"] },
    ],
  },
  renter: {
    id: "renter",
    title: "I'm renting",
    name: "Renter",
    chip: "Renting",
    blurb: "Check a building, know your rights, get repairs done, find affordable options.",
    starter: "Does this building have open violations I should ask about?",
    suggestions: [
      "Does this building have open violations I should ask about?",
      "What should I ask the landlord before I sign?",
      "My landlord won't fix the heat. What can I do?",
    ],
    steps: [
      { id: "property", label: "Check the building", panels: ["building_dossier"] },
      { id: "area", label: "Look at the area", panels: ["area_profile", "area_crime_facts"] },
      { id: "plan", label: "Before you sign", panels: ["checklist"] },
      { id: "help", label: "Get a repair done", panels: ["escalation"] },
    ],
  },
  landlord: {
    id: "landlord",
    title: "I'm a landlord",
    name: "Landlord",
    chip: "Landlord",
    blurb: "Stay compliant, keep an eye on your Property, follow lawful processes.",
    starter: "Are there open violations on my building?",
    suggestions: [
      "Are there open violations on my building?",
      "What do I owe a new tenant under the RLTO?",
      "What should I check before winter?",
    ],
    steps: [
      { id: "property", label: "Review your building's records", panels: ["building_dossier"] },
      { id: "plan", label: "Compliance checklist", panels: ["checklist"] },
      { id: "help", label: "Who handles what", panels: ["escalation"] },
    ],
  },
  homeowner: {
    id: "homeowner",
    title: "I own a home",
    name: "Homeowner",
    chip: "Homeowner",
    blurb: "Property tax exemptions and appeals, bills, water help and permits.",
    starter: "What records does the City have on my home?",
    suggestions: [
      "What records does the City have on my home?",
      "Do I need sewer backup coverage?",
      "How do I get my water tested for lead?",
    ],
    steps: [
      { id: "property", label: "Your home's records", panels: ["building_dossier"] },
      { id: "area", label: "Your Community Area", panels: ["area_profile"] },
      { id: "plan", label: "Money and deadlines checklist", panels: ["checklist"] },
      { id: "help", label: "Who to contact", panels: ["escalation"] },
    ],
  },
};
