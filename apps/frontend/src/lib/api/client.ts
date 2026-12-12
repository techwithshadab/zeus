/**
 * Browser-side API client. Every call goes to the same-origin proxy at /api/zeus/…,
 * which forwards to API_INTERNAL_URL (or serves fixtures in mock mode). The browser
 * never needs the backend URL, and the `zeus_rid` cookie stays first-party.
 */

import { readZeusEvents } from "./sse";
import type {
  AreaProfileResult,
  AreaReportResult,
  HomeMode,
  InsuranceAveragesResult,
  InsuranceProvidersResult,
  BuildingDossierResult,
  CreateConversationResponse,
  DatasetHealthResult,
  FeedbackRequest,
  Journey,
  ResolveLocationResult,
  SendMessageRequest,
  ZeusStreamEvent,
} from "./types";

export const API_BASE = "/api/zeus";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "same-origin",
    ...init,
    headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}), ...init.headers },
  });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok || (body && typeof body === "object" && "error" in body)) {
    const err = (body as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiError(res.status, err?.code ?? `http_${res.status}`, err?.message ?? "Request failed.");
  }
  return body as T;
}

export function resolveLocation(q: string, signal?: AbortSignal) {
  return request<ResolveLocationResult>(`/v1/locations/resolve?q=${encodeURIComponent(q)}`, { signal });
}

export function getBuildingDossier(buildingId: string, pin14?: string | null, signal?: AbortSignal) {
  const qs = pin14 ? `?pin14=${encodeURIComponent(pin14)}` : "";
  return request<BuildingDossierResult>(`/v1/buildings/${encodeURIComponent(buildingId)}/dossier${qs}`, { signal });
}

export function getAreaProfile(communityAreaNumber: number, signal?: AbortSignal) {
  return request<AreaProfileResult>(`/v1/areas/${communityAreaNumber}/profile`, { signal });
}

export function getDatasetHealth(signal?: AbortSignal) {
  return request<DatasetHealthResult>(`/v1/datasets/health`, { signal });
}

/** Neighborhood home report (frontend-proposed endpoint, see contracts §4). */
export function getAreaReport(communityAreaNumber: number, mode: HomeMode, signal?: AbortSignal) {
  return request<AreaReportResult>(`/v1/areas/${communityAreaNumber}/report?mode=${mode}`, { signal });
}

export function getInsuranceAverages(signal?: AbortSignal) {
  return request<InsuranceAveragesResult>(`/v1/insurance/averages`, { signal });
}

/** Insurers ordered by Illinois market share (not a recommendation). */
export function getInsuranceProviders(line: "homeowners" | "renters" = "homeowners", signal?: AbortSignal) {
  return request<InsuranceProvidersResult>(`/v1/insurance/providers?line=${line}`, { signal });
}

export function createConversation(journey?: Journey) {
  return request<CreateConversationResponse>(`/v1/conversations`, {
    method: "POST",
    body: JSON.stringify(journey ? { journey } : {}),
  });
}

export function sendFeedback(messageId: string, body: FeedbackRequest) {
  return request<unknown>(`/v1/messages/${encodeURIComponent(messageId)}/feedback`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function reportWrongAnswer(messageId: string, reason: string) {
  return request<unknown>(`/v1/messages/${encodeURIComponent(messageId)}/report`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

/** Permanently delete this Resident's conversations, feedback and reports (contracts §7). Returns 204. */
export function deleteMyData() {
  return request<null>(`/v1/me`, { method: "DELETE" });
}

/**
 * Send a message and stream the answer. Yields every typed event
 * (status, emergency, token, panel, citation, done, error).
 */
export async function* streamMessage(
  conversationId: string,
  body: SendMessageRequest,
  signal?: AbortSignal,
): AsyncGenerator<ZeusStreamEvent> {
  const res = await fetch(`${API_BASE}/v1/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  const contentType = res.headers.get("content-type") ?? "";
  if (!res.ok || !res.body || !contentType.includes("text/event-stream")) {
    const err = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string } } | null;
    yield {
      type: "error",
      data: {
        code: err?.error?.code ?? `http_${res.status}`,
        message: err?.error?.message ?? "Zeus is unavailable right now. Please try again in a moment.",
      },
    };
    return;
  }
  yield* readZeusEvents(res.body);
}
