/**
 * Pure state machine for a Journey workspace conversation, driven by SSE events.
 * Kept separate from React so it can be unit-tested.
 */

import type {
  CitationEventData,
  DataHealthEntry,
  DoneEventData,
  EmergencyEventData,
  ErrorEventData,
  NextStep,
  PanelEventData,
  StatusEventData,
  StatusStage,
  ZeusStreamEvent,
} from "./api/types";

export interface ResidentTurn {
  id: string;
  role: "resident";
  text: string;
}

export interface AssistantTurn {
  id: string;
  role: "assistant";
  text: string;
  streaming: boolean;
  status: StatusEventData | null;
  stagesSeen: StatusStage[];
  citations: CitationEventData[];
  panelTypes: PanelEventData["type"][];
  /** The "bolt of clarity" shown at the top of this answer. */
  nextStep: NextStep | null;
  done: DoneEventData | null;
  error: ErrorEventData | null;
  emergency: EmergencyEventData | null;
}

export type Turn = ResidentTurn | AssistantTurn;

export interface ChatState {
  turns: Turn[];
  emergency: EmergencyEventData | null;
  /** Latest panel of each type, in first-seen order (next_step lives on its answer instead). */
  panels: PanelEventData[];
  /** Data health reported by panels in this conversation (all statuses). */
  health: DataHealthEntry[];
}

export type ChatAction =
  | { type: "send"; residentId: string; assistantId: string; text: string }
  | { type: "event"; turnId: string; event: ZeusStreamEvent }
  | { type: "stop"; turnId: string; reason?: ErrorEventData };

export const initialChatState: ChatState = { turns: [], emergency: null, panels: [], health: [] };

function newAssistant(id: string): AssistantTurn {
  return {
    id,
    role: "assistant",
    text: "",
    streaming: true,
    status: null,
    stagesSeen: [],
    citations: [],
    panelTypes: [],
    nextStep: null,
    done: null,
    error: null,
    emergency: null,
  };
}

function healthOf(panel: PanelEventData): DataHealthEntry[] {
  // live_conditions is always `degraded: true` by design (live sources); its own panel says so.
  if (panel.type === "live_conditions" || panel.type === "insurance_providers") return [];
  const d = panel.data as { data_health?: DataHealthEntry[] };
  return Array.isArray(d.data_health) ? d.data_health : [];
}

const SEVERITY = { fresh: 0, stale: 1, degraded: 2 } as const;

/** Per dataset, keep the worst status seen in this conversation (conservative: never hide a warning). */
function mergeHealth(prev: DataHealthEntry[], next: DataHealthEntry[]): DataHealthEntry[] {
  if (!next.length) return prev;
  const map = new Map(prev.map((h) => [h.dataset_key, h]));
  for (const h of next) {
    const old = map.get(h.dataset_key);
    if (!old || (SEVERITY[h.status] ?? 0) >= (SEVERITY[old.status] ?? 0)) map.set(h.dataset_key, h);
  }
  return [...map.values()];
}

export function applyEvent(turn: AssistantTurn, event: ZeusStreamEvent): AssistantTurn {
  switch (event.type) {
    case "status":
      return {
        ...turn,
        status: event.data,
        stagesSeen: turn.stagesSeen.includes(event.data.stage) ? turn.stagesSeen : [...turn.stagesSeen, event.data.stage],
      };
    case "emergency":
      return { ...turn, emergency: event.data };
    case "token":
      return { ...turn, text: turn.text + event.data.text };
    case "panel": {
      const t = event.data.type === "next_step" ? { ...turn, nextStep: event.data.data } : turn;
      return t.panelTypes.includes(event.data.type) ? t : { ...t, panelTypes: [...t.panelTypes, event.data.type] };
    }
    case "citation":
      return turn.citations.some((c) => c.id === event.data.id)
        ? { ...turn, citations: turn.citations.map((c) => (c.id === event.data.id ? event.data : c)) }
        : { ...turn, citations: [...turn.citations, event.data] };
    case "done":
      return { ...turn, done: event.data, streaming: false, status: null };
    case "error":
      return { ...turn, error: event.data, streaming: false, status: null };
  }
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "send":
      return {
        ...state,
        turns: [...state.turns, { id: action.residentId, role: "resident", text: action.text }, newAssistant(action.assistantId)],
      };
    case "event": {
      const { event } = action;
      const turns = state.turns.map((t) => (t.id === action.turnId && t.role === "assistant" ? applyEvent(t, event) : t));
      let { panels, health, emergency } = state;
      if (event.type === "panel" && event.data.type !== "next_step") {
        const idx = panels.findIndex((p) => p.type === event.data.type);
        panels = idx === -1 ? [...panels, event.data] : panels.map((p, i) => (i === idx ? event.data : p));
        health = mergeHealth(health, healthOf(event.data));
      }
      if (event.type === "emergency") emergency = event.data;
      return { ...state, turns, panels, health, emergency };
    }
    case "stop":
      return {
        ...state,
        turns: state.turns.map((t) =>
          t.id === action.turnId && t.role === "assistant" && t.streaming
            ? { ...t, streaming: false, status: null, error: action.reason ?? t.error }
            : t,
        ),
      };
  }
}

/** Split answer text into plain text and footnote markers `[^id]`. */
export type AnswerPart = { kind: "text"; text: string } | { kind: "cite"; id: string };

export function splitCitations(text: string): AnswerPart[] {
  const parts: AnswerPart[] = [];
  const re = /\[\^([\w-]+)\]/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push({ kind: "text", text: text.slice(last, m.index) });
    parts.push({ kind: "cite", id: m[1] });
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push({ kind: "text", text: text.slice(last) });
  return parts;
}
