import { describe, expect, it } from "vitest";
import { chatReducer, initialChatState, splitCitations, type AssistantTurn, type ChatState } from "@/lib/chat-state";
import { buildScenario } from "@/mocks/scenarios";
import { DEGRADED_ADDRESS_ID } from "@/mocks/fixtures";

function run(text: string, addressId?: string): ChatState {
  let s = chatReducer(initialChatState, { type: "send", residentId: "r1", assistantId: "a1", text });
  for (const event of buildScenario(text, { addressId, journey: "renter" })) {
    s = chatReducer(s, { type: "event", turnId: "a1", event });
  }
  return s;
}
const assistant = (s: ChatState) => s.turns.find((t) => t.role === "assistant") as AssistantTurn;

describe("chatReducer", () => {
  it("accumulates tokens, citations, panels and finishes on done", () => {
    const s = run("Tell me about it", "addr-4821-n-example");
    const a = assistant(s);
    expect(a.streaming).toBe(false);
    expect(a.text).toContain("open building violation");
    expect(a.citations.map((c) => c.id)).toEqual(["c1", "c2", "c3"]);
    expect(a.done?.outcome).toBe("resolved");
    expect(s.panels.map((p) => p.type)).toEqual(["building_dossier", "area_profile", "live_conditions", "checklist"]);
    // The bolt of clarity lives on the answer, not in the side panels.
    expect(a.nextStep?.title).toBeTruthy();
    expect(a.stagesSeen).toEqual(["safety", "routing", "tools", "writing", "verifying"]);
  });

  it("raises the emergency banner state", () => {
    const s = run("I smell gas in the hallway");
    expect(s.emergency?.route.phone).toBe("911");
    expect(assistant(s).done?.outcome).toBe("emergency");
  });

  it("collects data health so the degraded banner can show", () => {
    const s = run("Tell me about it", DEGRADED_ADDRESS_ID);
    expect(s.health.find((h) => h.dataset_key === "chi_building_violations")?.status).toBe("degraded");
  });

  it("records a stream error and stops streaming", () => {
    const a = assistant(run("simulate error please"));
    expect(a.streaming).toBe(false);
    expect(a.error?.code).toBe("tool_timeout");
  });

  it("replaces a panel of the same type instead of duplicating it", () => {
    let s = run("no heat in my unit", "addr-4821-n-example");
    s = chatReducer(s, { type: "send", residentId: "r2", assistantId: "a2", text: "again" });
    for (const event of buildScenario("no heat again", { addressId: "addr-4821-n-example" })) {
      s = chatReducer(s, { type: "event", turnId: "a2", event });
    }
    expect(s.panels.filter((p) => p.type === "escalation")).toHaveLength(1);
  });

  it("stop marks a streaming turn as finished with the reason", () => {
    let s = chatReducer(initialChatState, { type: "send", residentId: "r", assistantId: "a", text: "x" });
    s = chatReducer(s, { type: "stop", turnId: "a", reason: { code: "cancelled", message: "Stopped." } });
    expect(assistant(s)).toMatchObject({ streaming: false, error: { code: "cancelled" } });
  });
});

describe("splitCitations", () => {
  it("splits footnote markers out of text", () => {
    expect(splitCitations("A [^c1] and B[^c2].")).toEqual([
      { kind: "text", text: "A " },
      { kind: "cite", id: "c1" },
      { kind: "text", text: " and B" },
      { kind: "cite", id: "c2" },
      { kind: "text", text: "." },
    ]);
  });
  it("leaves plain brackets alone", () => {
    expect(splitCitations("see [1]")).toEqual([{ kind: "text", text: "see [1]" }]);
  });
});
