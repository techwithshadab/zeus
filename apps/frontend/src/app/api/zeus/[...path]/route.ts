/**
 * Same-origin proxy: /api/zeus/v1/... → ${API_INTERNAL_URL}/v1/...
 *
 * - The browser never learns the backend URL; cookies stay first-party.
 * - Only the `zeus_rid` cookie is forwarded upstream; `Set-Cookie` from the API is passed
 *   back with any Domain attribute stripped so it binds to this host.
 * - Response bodies are streamed through untouched (SSE works).
 * - In mock mode the request is answered from src/mocks instead.
 */

import { type NextRequest } from "next/server";
import { serverConfig } from "@/lib/config";
import { handleMock } from "@/mocks/handler";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

/** Allowed upstream routes (contracts §4). Anything else is a 404 without touching the API. */
const ALLOWED: { method: string; pattern: RegExp }[] = [
  { method: "GET", pattern: /^v1\/locations\/resolve$/ },
  { method: "GET", pattern: /^v1\/buildings\/[\w-]+\/dossier$/ },
  { method: "GET", pattern: /^v1\/areas\/\d+\/(profile|report|live-conditions)$/ },
  { method: "GET", pattern: /^v1\/insurance\/(averages|providers)$/ },
  { method: "GET", pattern: /^v1\/datasets\/health$/ },
  { method: "POST", pattern: /^v1\/conversations$/ },
  { method: "POST", pattern: /^v1\/conversations\/[\w-]+\/messages$/ },
  { method: "POST", pattern: /^v1\/messages\/[\w-]+\/(feedback|report)$/ },
  { method: "DELETE", pattern: /^v1\/me$/ }, // contracts §7: delete my data
];

const MAX_BODY_BYTES = 32_000;

function errorResponse(status: number, code: string, message: string) {
  return Response.json({ error: { code, message } }, { status });
}

function stripDomain(cookie: string): string {
  return cookie
    .split(";")
    .filter((part) => !/^\s*domain=/i.test(part))
    .join(";");
}

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  if (path.some((seg) => seg === "" || seg === "." || seg === ".." || seg.includes("/"))) {
    return errorResponse(400, "bad_path", "Bad request path.");
  }
  const joined = path.join("/");
  if (!ALLOWED.some((r) => r.method === req.method && r.pattern.test(joined))) {
    return errorResponse(404, "not_found", "Not found.");
  }

  let bodyText: string | undefined;
  if (req.method === "POST") {
    bodyText = await req.text();
    if (bodyText.length > MAX_BODY_BYTES) return errorResponse(413, "too_large", "That message is too long.");
  }

  const cfg = serverConfig();
  if (cfg.mockMode) {
    let body: unknown = null;
    try {
      body = bodyText ? JSON.parse(bodyText) : null;
    } catch {
      return errorResponse(400, "invalid_json", "Request body must be JSON.");
    }
    return handleMock({ method: req.method, path, searchParams: req.nextUrl.searchParams, body, signal: req.signal });
  }

  const target = `${cfg.apiInternalUrl}/${joined}${req.nextUrl.search}`;
  const headers = new Headers({ Accept: req.headers.get("accept") ?? "application/json" });
  if (bodyText !== undefined) headers.set("Content-Type", "application/json");
  const lang = req.headers.get("accept-language");
  if (lang) headers.set("Accept-Language", lang);
  const rid = req.cookies.get("zeus_rid");
  if (rid) headers.set("Cookie", `zeus_rid=${rid.value}`);
  const fwd = req.headers.get("x-forwarded-for");
  if (fwd) headers.set("X-Forwarded-For", fwd);
  // Shared secret proving the request came through this proxy (server-side only; never sent to the browser).
  const proxyToken = process.env.ZEUS_PROXY_TOKEN;
  if (proxyToken) headers.set("X-Zeus-Proxy-Token", proxyToken);

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers,
      body: bodyText,
      signal: req.signal,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return errorResponse(502, "api_unavailable", "Zeus is unavailable right now. Please try again in a moment.");
  }

  const out = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) out.set("Content-Type", contentType);
  for (const c of upstream.headers.getSetCookie()) out.append("Set-Cookie", stripDomain(c));
  if (contentType?.includes("text/event-stream")) {
    out.set("Cache-Control", "no-cache, no-transform");
    out.set("X-Accel-Buffering", "no");
  } else {
    out.set("Cache-Control", "no-store");
  }

  // 204/304 must not carry a body.
  const empty = upstream.status === 204 || upstream.status === 304;
  return new Response(empty ? null : upstream.body, { status: upstream.status, headers: out });
}

export { handle as GET, handle as POST, handle as DELETE };
