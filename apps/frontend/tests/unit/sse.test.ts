import { describe, expect, it } from "vitest";
import { SseParser, decodeZeusEvent, encodeSseEvent, readZeusEvents, type RawSseEvent } from "@/lib/api/sse";
import type { ZeusStreamEvent } from "@/lib/api/types";
import { buildScenario } from "@/mocks/scenarios";

function parseAll(chunks: string[], end = true): RawSseEvent[] {
  const out: RawSseEvent[] = [];
  const p = new SseParser((e) => out.push(e));
  for (const c of chunks) p.push(c);
  if (end) p.end();
  return out;
}

function streamOf(chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(c) {
      for (const ch of chunks) c.enqueue(typeof ch === "string" ? enc.encode(ch) : ch);
      c.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>): Promise<ZeusStreamEvent[]> {
  const out: ZeusStreamEvent[] = [];
  for await (const e of readZeusEvents(stream)) out.push(e);
  return out;
}

describe("SseParser", () => {
  it("parses a basic event", () => {
    expect(parseAll(['event: token\ndata: {"text":"hi"}\n\n'])).toEqual([{ event: "token", data: '{"text":"hi"}' }]);
  });

  it("defaults the event type to 'message'", () => {
    expect(parseAll(["data: x\n\n"])[0].event).toBe("message");
  });

  it("handles events split across arbitrary chunk boundaries", () => {
    const full = 'event: status\ndata: {"stage":"safety","label":"Checking"}\n\nevent: token\ndata: {"text":"a"}\n\n';
    for (let size = 1; size < 12; size++) {
      const chunks: string[] = [];
      for (let i = 0; i < full.length; i += size) chunks.push(full.slice(i, i + size));
      const evts = parseAll(chunks);
      expect(evts.map((e) => e.event)).toEqual(["status", "token"]);
    }
  });

  it("accepts CRLF, CR and LF line endings, including CRLF split across chunks", () => {
    expect(parseAll(["event: a\r\ndata: 1\r\n\r\n"]).map((e) => e.data)).toEqual(["1"]);
    expect(parseAll(["event: a\rdata: 2\r\r"]).map((e) => e.data)).toEqual(["2"]);
    expect(parseAll(["event: a\r", "\ndata: 3\r", "\n\r", "\n"]).map((e) => e.data)).toEqual(["3"]);
  });

  it("joins multi-line data with newlines and strips one leading space only", () => {
    expect(parseAll(["data: line1\ndata:  line2\ndata:line3\n\n"])[0].data).toBe("line1\n line2\nline3");
  });

  it("ignores comments, unknown fields and events without data", () => {
    expect(parseAll([": keep-alive\n\nfoo: bar\nevent: lonely\n\nevent: ok\ndata: 1\n\n"])).toEqual([{ event: "ok", data: "1" }]);
  });

  it("keeps id and retry fields", () => {
    expect(parseAll(["id: 7\nretry: 1500\ndata: x\n\n"])[0]).toMatchObject({ id: "7", retry: 1500 });
  });

  it("does not leak the event type into the next event", () => {
    const evts = parseAll(["event: token\ndata: 1\n\ndata: 2\n\n"]);
    expect(evts[1].event).toBe("message");
  });

  it("dispatches a trailing event without a blank line only on end()", () => {
    expect(parseAll(["event: done\ndata: {}"], false)).toEqual([]);
    expect(parseAll(["event: done\ndata: {}"], true)).toEqual([{ event: "done", data: "{}" }]);
  });
});

describe("decodeZeusEvent", () => {
  const raw = (event: string, data: unknown): RawSseEvent => ({ event, data: JSON.stringify(data) });

  it("decodes every contract event type", () => {
    const cases: [string, unknown][] = [
      ["status", { stage: "tools", label: "Looking up records" }],
      ["emergency", { route: { name: "911", phone: "911", url: "https://example.org" }, message: "Call 911" }],
      ["token", { text: "Hello" }],
      ["panel", { type: "checklist", data: { title: "T", items: [] } }],
      ["panel", { type: "next_step", data: { title: "Test for radon", detail: "", action: null } }],
      ["panel", { type: "live_conditions", data: { location: { community_area_number: 4, community_area_name: "Lincoln Square", zip: null }, conditions: [], citations: [], data_health: [], degraded: true, live: true } }],
      ["panel", { type: "area_profile", data: { error: { code: "timeout", message: "Took too long" } } }],
      ["citation", { id: "c1", title: "Src", url: "https://example.org", trust_level: "official", as_of: "2026-12-01" }],
      ["done", { outcome: "resolved", risk_tier: "T3", message_id: "m1", trace_id: "t1" }],
      ["error", { code: "x", message: "y" }],
    ];
    for (const [type, data] of cases) {
      const e = decodeZeusEvent(raw(type, data));
      expect(e, type).not.toBeNull();
      expect(e!.type).toBe(type);
      expect(e!.data).toEqual(data);
    }
  });

  it("rejects unknown event types, unknown panel types, bad JSON and wrong shapes", () => {
    expect(decodeZeusEvent(raw("heartbeat", {}))).toBeNull();
    expect(decodeZeusEvent(raw("panel", { type: "map", data: {} }))).toBeNull();
    expect(decodeZeusEvent({ event: "token", data: "{not json" })).toBeNull();
    expect(decodeZeusEvent(raw("token", { text: 3 }))).toBeNull();
    expect(decodeZeusEvent(raw("done", { outcome: "resolved" }))).toBeNull();
  });

  it("fills defaults for a malformed error event rather than dropping it", () => {
    expect(decodeZeusEvent(raw("error", {}))).toEqual({
      type: "error",
      data: { code: "unknown", message: "Something went wrong." },
    });
  });
});

describe("readZeusEvents", () => {
  it("round-trips a full mock scenario through encode → bytes → typed events", async () => {
    const events = buildScenario("Tell me about it", { addressId: "addr-4821-n-example", journey: "buyer" });
    const out = await collect(streamOf([": hello\n\n", ...events.map(encodeSseEvent)]));
    expect(out).toEqual(events);
    expect(new Set(out.map((e) => e.type))).toEqual(new Set(["status", "token", "panel", "citation", "done"]));
  });

  it("decodes multi-byte UTF-8 split across chunks", async () => {
    const bytes = new TextEncoder().encode('event: token\ndata: {"text":"68°F — ok"}\n\nevent: done\ndata: {"outcome":"resolved","risk_tier":"T3","message_id":"m","trace_id":"t"}\n\n');
    const chunks = Array.from(bytes, (b) => new Uint8Array([b]));
    const out = await collect(streamOf(chunks));
    expect(out[0]).toEqual({ type: "token", data: { text: "68°F — ok" } });
  });

  it("yields a synthetic error when the stream ends without done/error", async () => {
    const out = await collect(streamOf(['event: token\ndata: {"text":"partial"}\n\n']));
    expect(out.at(-1)).toMatchObject({ type: "error", data: { code: "stream_interrupted" } });
  });

  it("does not add a synthetic error after a server error event", async () => {
    const out = await collect(streamOf([encodeSseEvent({ type: "error", data: { code: "x", message: "y" } })]));
    expect(out).toHaveLength(1);
  });
});
