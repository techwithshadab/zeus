import { describe, expect, it } from "vitest";
import { handleMock, resolveMock } from "@/mocks/handler";
import { pickScenario } from "@/mocks/scenarios";

const req = (method: string, path: string, body?: unknown) => {
  const url = new URL(`http://x/${path}`);
  return handleMock({ method, path: url.pathname.slice(1).split("/"), searchParams: url.searchParams, body, streamDelayMs: 0 });
};

describe("resolveMock", () => {
  it("resolves a unique address", () => {
    const r = resolveMock("4821 N Example");
    expect(r.status).toBe("resolved");
    expect(r.candidates).toHaveLength(1);
  });
  it("returns an ambiguous result with several candidates", () => {
    const r = resolveMock("1500 W Sample");
    expect(r.status).toBe("ambiguous");
    expect(r.candidates.length).toBeGreaterThan(1);
  });
  it("reports not_found and outside_chicago", () => {
    expect(resolveMock("9999 W Nowhere").status).toBe("not_found");
    expect(resolveMock("100 Main St Evanston").status).toBe("outside_chicago");
  });
});

describe("pickScenario", () => {
  it("routes by keywords", () => {
    expect(pickScenario("I smell gas")).toBe("emergency");
    expect(pickScenario("Is this area safe?")).toBe("crime");
    expect(pickScenario("My landlord won't fix the heat")).toBe("escalation");
    expect(pickScenario("tell me", "addr")).toBe("property");
    expect(pickScenario("hello")).toBe("general");
    expect(pickScenario("Is radon a problem in Portage Park?")).toBe("conditions");
  });
});

describe("handleMock", () => {
  it("serves every read endpoint", async () => {
    expect((await req("GET", "v1/locations/resolve?q=2210 S Fixture")).status).toBe(200);
    const dossier = await (await req("GET", "v1/buildings/1412300045/dossier?pin14=14123000450000")).json();
    expect(dossier.parcel.pin14).toBe("14123000450000");
    expect(dossier.building.taxpayer_of_record.label).toBe("Taxpayer of record");
    expect(dossier.building.sr311_12m_by_type.counts).toBeTypeOf("object");
    expect(dossier.citations.length).toBeGreaterThan(0);
    expect((await req("GET", "v1/areas/4/profile")).status).toBe(200);
    expect((await req("GET", "v1/areas/99/profile")).status).toBe(404);
    const health = await (await req("GET", "v1/datasets/health")).json();
    expect(health.datasets.length).toBeGreaterThan(5);
    const degradedDossier = await (await req("GET", "v1/buildings/1731100308/dossier")).json();
    expect(degradedDossier.degraded).toBe(true);
  });

  it("creates a conversation, sets zeus_rid and streams SSE", async () => {
    const created = await req("POST", "v1/conversations", { journey: "renter" });
    expect(created.headers.get("set-cookie")).toMatch(/^zeus_rid=.*HttpOnly/);
    const { conversation_id } = await created.json();
    const res = await req("POST", `v1/conversations/${conversation_id}/messages`, { text: "no heat", address_id: "addr-4821-n-example" });
    expect(res.headers.get("content-type")).toContain("text/event-stream");
    const text = await res.text();
    expect(text).toContain("event: panel");
    expect(text).toContain('"type":"escalation"');
    expect(text.trim().split("\n\n").at(-1)).toMatch(/^event: done/);
  });

  it("accepts feedback and reports, validates rating", async () => {
    expect((await req("POST", "v1/messages/m1/feedback", { rating: "up" })).status).toBe(200);
    expect((await req("POST", "v1/messages/m1/feedback", { rating: "meh" })).status).toBe(422);
    expect((await req("POST", "v1/messages/m1/report", { reason: "wrong year" })).status).toBe(200);
  });
});

describe("neighborhood endpoints", () => {
  it("serves a home report for every community area, starting with a next step", async () => {
    for (const n of [1, 22, 59, 77]) {
      const r = await (await req("GET", `v1/areas/${n}/report?mode=buy`)).json();
      expect(r.next_step.title).toBeTruthy();
      expect(r.area_profile.profile.community_area_number).toBe(n);
      expect(r.live_conditions).toMatchObject({ degraded: true, live: true });
    }
    expect((await req("GET", "v1/areas/78/report")).status).toBe(404);
  });

  it("includes a moderate radon condition with a % metric (Lincoln Square)", async () => {
    const r = await (await req("GET", "v1/areas/4/report?mode=rent")).json();
    const radon = r.live_conditions.conditions.find((c: { topic: string }) => c.topic === "radon");
    expect(radon.level).toBe("moderate");
    expect(radon.metric).toMatchObject({ unit: "%" });
    expect(radon.metric.name).toMatch(/4 pCi\/L/);
    expect(radon.sources.length).toBeGreaterThan(0);
    expect(radon.retrieved_at).toBeTruthy();
  });

  it("serves insurance averages for all 77 areas", async () => {
    const r = await (await req("GET", "v1/insurance/averages")).json();
    expect(r.averages).toHaveLength(77);
    expect(r.note).toMatch(/not quotes/i);
  });
});
