import { cleanup } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, vi } from "vitest";
import { handleMock } from "@/mocks/handler";

// Next.js client hooks/components that need an app router; replaced with plain equivalents.
const pushed: string[] = [];
(globalThis as unknown as { __pushed: string[] }).__pushed = pushed;
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: (href: string) => (globalThis as unknown as { __pushed: string[] }).__pushed.push(href), replace: vi.fn(), prefetch: vi.fn(), back: vi.fn() }),
  usePathname: () => (globalThis as unknown as { __pathname?: string }).__pathname ?? "/",
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) =>
    createElement("a", { href, ...rest }, children),
}));

/** Route browser fetches to /api/zeus/* through the same mock handler the proxy uses. */
async function mockFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
  if (!url.pathname.startsWith("/api/zeus/")) throw new Error(`unexpected fetch ${url.href}`);
  const path = url.pathname.replace("/api/zeus/", "").split("/");
  const body = typeof init.body === "string" ? JSON.parse(init.body) : null;
  return handleMock({ method: init.method ?? "GET", path, searchParams: url.searchParams, body, streamDelayMs: 0 });
}

beforeEach(() => {
  pushed.length = 0;
  (globalThis as unknown as { __pathname?: string }).__pathname = "/";
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
  vi.stubGlobal("fetch", vi.fn(mockFetch));
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: vi.fn(async () => {}) },
  });
  window.print = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
  // axe probes <canvas> for icon fonts; jsdom has no canvas implementation.
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as HTMLCanvasElement["getContext"];
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});
