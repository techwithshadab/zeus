/**
 * In-process mock of every contracts §4 endpoint. Used by the /api/zeus proxy route
 * when mock mode is on, so the browser code path is identical in mock and real mode
 * (including SSE parsing).
 */

import { encodeSseEvent } from "@/lib/api/sse";
import { isJourney, type Journey, type ResolveLocationResult, type ZeusStreamEvent } from "@/lib/api/types";
import { CANDIDATES, areaProfile, areaReport, buildingDossier, datasetHealth, insuranceAverages } from "./fixtures";
import { buildScenario } from "./scenarios";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

const notFound = (message = "Not found.") => json({ error: { code: "not_found", message } }, 404);

export function resolveMock(q: string): ResolveLocationResult {
  const now = Date.now();
  const query = q.trim().toLowerCase().replace(/[.,]/g, " ").replace(/\s+/g, " ");
  const base = { citations: [], data_health: [{ dataset_key: "cc_address_points", status: "fresh" as const, last_ingested_at: new Date(now - 86_400_000).toISOString() }] };
  if (!query) return { ...base, status: "not_found", candidates: [] };
  if (/\b(evanston|oak park|skokie|cicero|gary)\b/.test(query)) return { ...base, status: "outside_chicago", candidates: [] };

  const qTokens = query.split(" ");
  const matches = CANDIDATES.filter((c) => {
    const words = c.normalized_address.toLowerCase().replace(/,/g, "").split(" ");
    return qTokens.every((t) => words.some((w) => w.startsWith(t)));
  });
  if (matches.length === 0) return { ...base, status: "not_found", candidates: [] };
  return { ...base, status: matches.length === 1 ? "resolved" : "ambiguous", candidates: matches.slice(0, 5) };
}

function sseResponse(events: ZeusStreamEvent[], delayMs: number, signal?: AbortSignal): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(encoder.encode(": mock stream\n\n"));
      for (const evt of events) {
        if (signal?.aborted) break;
        if (delayMs > 0) {
          const wait = evt.type === "status" || evt.type === "panel" ? delayMs * 6 : delayMs;
          await new Promise((r) => setTimeout(r, wait));
        }
        controller.enqueue(encoder.encode(encodeSseEvent(evt)));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-cache, no-transform" },
  });
}

export interface MockRequest {
  method: string;
  path: string[]; // e.g. ["v1", "locations", "resolve"]
  searchParams: URLSearchParams;
  body: unknown;
  signal?: AbortSignal;
  /** Milliseconds between streamed events; 0 in tests. */
  streamDelayMs?: number;
}

export function handleMock(req: MockRequest): Response {
  const [version, ...p] = req.path;
  if (version !== "v1") return notFound();
  // Collection/action names stay literal; the segment after a collection is an id.
  const ID_AFTER = new Set(["buildings", "areas", "conversations", "messages"]);
  const route = `${req.method} /${p.map((s, i) => (i > 0 && ID_AFTER.has(p[i - 1]) ? ":id" : s)).join("/")}`;
  const body = (req.body ?? {}) as Record<string, unknown>;

  switch (route) {
    case "GET /locations/resolve":
      return json(resolveMock(req.searchParams.get("q") ?? ""));
    case "GET /buildings/:id/dossier": {
      const d = buildingDossier(p[1], req.searchParams.get("pin14"));
      return d ? json(d) : notFound("We couldn't find that building.");
    }
    case "GET /areas/:id/profile": {
      const a = areaProfile(Number(p[1]));
      return a ? json(a) : notFound("We couldn't find that Community Area.");
    }
    case "GET /areas/:id/report": {
      const mode = req.searchParams.get("mode") === "buy" ? "buy" : "rent";
      const r = areaReport(Number(p[1]), mode);
      return r ? json(r) : notFound("We couldn't find that Community Area.");
    }
    case "GET /insurance/averages":
      return json(insuranceAverages());
    case "GET /insurance/providers":
      return json({
        line: "homeowners",
        ordering_rule: "By Illinois market share (sample data); not a recommendation",
        providers: [1, 2, 3].map((n) => ({
          rank_by_market_share: n,
          insurer_name: ["Example Mutual", "Sample Casualty Group", "Fixture Insurance Co."][n - 1],
          naic_group_code: null,
          market_share_pct: [30, 15, 8][n - 1],
          market_share_year: 2025,
          market_share_source_url: "https://content.naic.org/",
          writes_new_policies_il: "unknown",
          products: { ho3: n === 1, ho6_condo: null, renters: n !== 3, sewer_backup_endorsement: n === 2 },
          complaint_index: null,
          complaint_index_year: null,
          complaint_source_url: null,
          average_premium_usd: null,
          average_premium_source_url: null,
          official_site_url: null,
        })),
        citations: [],
        data_health: [],
        degraded: true,
        live: true,
      });
    case "GET /datasets/health":
      return json(datasetHealth());
    case "POST /conversations": {
      const journey = typeof body.journey === "string" && isJourney(body.journey) ? body.journey : "general";
      const id = `conv_mock_${journey}_${Math.random().toString(36).slice(2, 10)}`;
      return json({ conversation_id: id }, 201, {
        "Set-Cookie": `zeus_rid=mock-resident; Path=/; HttpOnly; SameSite=Lax; Max-Age=${30 * 86400}`,
      });
    }
    case "POST /conversations/:id/messages": {
      const text = typeof body.text === "string" ? body.text : "";
      if (!text.trim()) return json({ error: { code: "invalid_request", message: "Please type a question." } }, 422);
      const journeyPart = p[1].split("_")[2];
      const journey = isJourney(journeyPart ?? "") ? (journeyPart as Journey) : undefined;
      const addressId = typeof body.address_id === "string" ? body.address_id : undefined;
      return sseResponse(buildScenario(text, { addressId, journey }), req.streamDelayMs ?? 35, req.signal);
    }
    case "POST /messages/:id/feedback":
      return body.rating === "up" || body.rating === "down"
        ? json({ ok: true })
        : json({ error: { code: "invalid_request", message: "rating must be up or down" } }, 422);
    case "DELETE /me":
      // contracts §7: idempotent; clears the Resident cookie.
      return new Response(null, { status: 204, headers: { "Set-Cookie": "zeus_rid=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" } });
    case "POST /messages/:id/report":
      return json({ ok: true, message: "Thanks. A person will review this answer." });
    default:
      return notFound();
  }
}
