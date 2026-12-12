import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DELETE, GET, POST } from "@/app/api/zeus/[...path]/route";

const ctx = (path: string) => ({ params: Promise.resolve({ path: path.split("/") }) });

function nextReq(url: string, init: { method?: string; body?: string; headers?: Record<string, string> } = {}) {
  return new NextRequest(new URL(url, "http://localhost:3000"), init);
}

describe("/api/zeus proxy", () => {
  const env = { ...process.env };
  afterEach(() => {
    process.env = { ...env };
    vi.unstubAllGlobals();
  });

  describe("mock mode", () => {
    beforeEach(() => {
      process.env.NEXT_PUBLIC_MOCK_API = "true";
    });

    it("serves fixtures without calling fetch", async () => {
      const fetchSpy = vi.fn();
      vi.stubGlobal("fetch", fetchSpy);
      const res = await GET(nextReq("/api/zeus/v1/locations/resolve?q=4821%20N%20Example"), ctx("v1/locations/resolve"));
      expect(res.status).toBe(200);
      expect((await res.json()).status).toBe("resolved");
      expect(fetchSpy).not.toHaveBeenCalled();
    });

    it("rejects routes outside the contract and path traversal", async () => {
      expect((await GET(nextReq("/api/zeus/v1/admin"), ctx("v1/admin"))).status).toBe(404);
      expect((await GET(nextReq("/api/zeus/x"), ctx("v1/../admin"))).status).toBe(400);
      expect((await GET(nextReq("/api/zeus/v1/conversations"), ctx("v1/conversations"))).status).toBe(404); // wrong method
      expect((await GET(nextReq("/api/zeus/v1/me"), ctx("v1/me"))).status).toBe(404); // only DELETE is allowed on /me
      expect((await DELETE(nextReq("/api/zeus/v1/conversations/c1", { method: "DELETE" }), ctx("v1/conversations/c1"))).status).toBe(404);
    });

    it("allows DELETE v1/me (delete my data) and clears the cookie", async () => {
      const res = await DELETE(nextReq("/api/zeus/v1/me", { method: "DELETE" }), ctx("v1/me"));
      expect(res.status).toBe(204);
      expect(res.headers.get("set-cookie")).toMatch(/zeus_rid=;.*Max-Age=0/);
    });
  });

  describe("proxy mode", () => {
    beforeEach(() => {
      process.env.NEXT_PUBLIC_MOCK_API = "false";
      process.env.API_INTERNAL_URL = "http://api.internal:8000/";
    });

    it("forwards only zeus_rid, streams the body and strips cookie Domain", async () => {
      const upstreamHeaders = new Headers({ "content-type": "text/event-stream" });
      upstreamHeaders.append("set-cookie", "zeus_rid=abc; Domain=api.internal; Path=/; HttpOnly; SameSite=Lax");
      const fetchSpy = vi.fn(async () => new Response('event: done\ndata: {}\n\n', { status: 200, headers: upstreamHeaders }));
      vi.stubGlobal("fetch", fetchSpy);

      const res = await POST(
        nextReq("/api/zeus/v1/conversations/c1/messages", {
          method: "POST",
          body: JSON.stringify({ text: "hi" }),
          headers: { cookie: "zeus_rid=rid123; other=secret", accept: "text/event-stream" },
        }),
        ctx("v1/conversations/c1/messages"),
      );

      const [url, init] = fetchSpy.mock.calls[0] as unknown as [string, RequestInit];
      expect(url).toBe("http://api.internal:8000/v1/conversations/c1/messages");
      const sent = new Headers(init.headers);
      expect(sent.get("cookie")).toBe("zeus_rid=rid123");
      expect(init.body).toBe('{"text":"hi"}');
      expect(res.headers.get("content-type")).toBe("text/event-stream");
      expect(res.headers.get("cache-control")).toContain("no-transform");
      expect(res.headers.get("set-cookie")).not.toMatch(/domain=/i);
      expect(res.headers.get("set-cookie")).toContain("zeus_rid=abc");
      expect(await res.text()).toContain("event: done");
    });

    it("forwards DELETE v1/me with the resident cookie and passes the 204 through", async () => {
      const fetchSpy = vi.fn(async () => new Response(null, { status: 204, headers: { "set-cookie": "zeus_rid=; Domain=api.internal; Max-Age=0; Path=/" } }));
      vi.stubGlobal("fetch", fetchSpy);
      const res = await DELETE(nextReq("/api/zeus/v1/me", { method: "DELETE", headers: { cookie: "zeus_rid=rid123" } }), ctx("v1/me"));
      const [url, init] = fetchSpy.mock.calls[0] as unknown as [string, RequestInit];
      expect(url).toBe("http://api.internal:8000/v1/me");
      expect(init.method).toBe("DELETE");
      expect(new Headers(init.headers).get("cookie")).toBe("zeus_rid=rid123");
      expect(res.status).toBe(204);
      expect(res.headers.get("set-cookie")).not.toMatch(/domain=/i);
    });

    it("returns a friendly 502 when the API is down", async () => {
      vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("ECONNREFUSED"))));
      const res = await GET(nextReq("/api/zeus/v1/datasets/health"), ctx("v1/datasets/health"));
      expect(res.status).toBe(502);
      expect((await res.json()).error.code).toBe("api_unavailable");
    });
  });
});
