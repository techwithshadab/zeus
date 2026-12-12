/**
 * Server-Sent Events parsing for POST /v1/conversations/{id}/messages (contracts §4).
 *
 * EventSource only supports GET, so we read the fetch() body ourselves.
 * The low-level parser follows the WHATWG "event stream interpretation" rules:
 *  - lines end in CRLF, LF or CR (and may be split across chunks);
 *  - `event:` sets the type, `data:` lines are joined with "\n", `id:` / `retry:` are kept;
 *  - lines starting with ":" are comments (keep-alives);
 *  - a blank line dispatches the event; events without data are dropped.
 * One deliberate leniency: a final event that was not followed by a blank line is still
 * dispatched when the stream ends (some proxies drop the trailing newline).
 */

import type {
  PanelEventData,
  PanelType,
  ZeusEventType,
  ZeusStreamEvent,
} from "./types";

export interface RawSseEvent {
  event: string;
  data: string;
  id?: string;
  retry?: number;
}

export class SseParser {
  private buffer = "";
  private eventType = "";
  private dataLines: string[] = [];
  private lastId: string | undefined;
  private retry: number | undefined;
  private pendingCR = false;

  constructor(private readonly onEvent: (e: RawSseEvent) => void) {}

  /** Feed a decoded text chunk. */
  push(chunk: string): void {
    let text = chunk;
    // A CR at the end of the previous chunk may be the first half of a CRLF.
    if (this.pendingCR) {
      this.pendingCR = false;
      if (text.startsWith("\n")) text = text.slice(1);
    }
    this.buffer += text;

    let start = 0;
    for (let i = 0; i < this.buffer.length; i++) {
      const ch = this.buffer[i];
      if (ch === "\n" || ch === "\r") {
        this.processLine(this.buffer.slice(start, i));
        if (ch === "\r") {
          if (i + 1 < this.buffer.length) {
            if (this.buffer[i + 1] === "\n") i++;
          } else {
            this.pendingCR = true;
          }
        }
        start = i + 1;
      }
    }
    this.buffer = this.buffer.slice(start);
  }

  /** Call when the stream ends. Dispatches a trailing un-terminated event, if any. */
  end(): void {
    if (this.buffer.length > 0) {
      this.processLine(this.buffer);
      this.buffer = "";
    }
    this.dispatch();
  }

  private processLine(line: string): void {
    if (line === "") {
      this.dispatch();
      return;
    }
    if (line.startsWith(":")) return; // comment / keep-alive

    const colon = line.indexOf(":");
    let field: string;
    let value: string;
    if (colon === -1) {
      field = line;
      value = "";
    } else {
      field = line.slice(0, colon);
      value = line.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
    }

    switch (field) {
      case "event":
        this.eventType = value;
        break;
      case "data":
        this.dataLines.push(value);
        break;
      case "id":
        if (!value.includes("\0")) this.lastId = value;
        break;
      case "retry":
        if (/^\d+$/.test(value)) this.retry = Number(value);
        break;
      default:
        break; // unknown fields are ignored per spec
    }
  }

  private dispatch(): void {
    if (this.dataLines.length === 0) {
      this.eventType = "";
      return;
    }
    const evt: RawSseEvent = {
      event: this.eventType || "message",
      data: this.dataLines.join("\n"),
    };
    if (this.lastId !== undefined) evt.id = this.lastId;
    if (this.retry !== undefined) evt.retry = this.retry;
    this.eventType = "";
    this.dataLines = [];
    this.onEvent(evt);
  }
}

// ---------------------------------------------------------------------------
// Typed decoding of Zeus events
// ---------------------------------------------------------------------------

const PANEL_TYPES: readonly PanelType[] = [
  "building_dossier",
  "area_profile",
  "area_crime_facts",
  "live_conditions",
  "checklist",
  "escalation",
  "next_step",
  "insurance_providers",
];

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}
const isStr = (v: unknown): v is string => typeof v === "string";

/**
 * Turn a raw SSE event into a typed Zeus event.
 * Returns null for unknown event types or payloads that don't match the contract
 * (a forward-compatible client ignores what it doesn't understand).
 */
export function decodeZeusEvent(raw: RawSseEvent): ZeusStreamEvent | null {
  let data: unknown;
  try {
    data = JSON.parse(raw.data);
  } catch {
    return null;
  }
  if (!isObj(data)) return null;
  const type = raw.event as ZeusEventType;

  switch (type) {
    case "status":
      return isStr(data.stage) && isStr(data.label)
        ? { type, data: data as unknown as Extract<ZeusStreamEvent, { type: "status" }>["data"] }
        : null;
    case "emergency":
      return isObj(data.route) && isStr(data.route.phone) && isStr(data.message)
        ? { type, data: data as unknown as Extract<ZeusStreamEvent, { type: "emergency" }>["data"] }
        : null;
    case "token":
      return isStr(data.text) ? { type, data: { text: data.text } } : null;
    case "panel":
      return isStr(data.type) &&
        (PANEL_TYPES as readonly string[]).includes(data.type) &&
        isObj(data.data)
        ? { type, data: data as unknown as PanelEventData }
        : null;
    case "citation":
      return isStr(data.id) && isStr(data.title) && isStr(data.url)
        ? { type, data: data as unknown as Extract<ZeusStreamEvent, { type: "citation" }>["data"] }
        : null;
    case "done":
      return isStr(data.outcome) && isStr(data.message_id)
        ? { type, data: data as unknown as Extract<ZeusStreamEvent, { type: "done" }>["data"] }
        : null;
    case "error":
      return {
        type,
        data: {
          code: isStr(data.code) ? data.code : "unknown",
          message: isStr(data.message) ? data.message : "Something went wrong.",
        },
      };
    default:
      return null;
  }
}

/** Serialise an event (used by the mock server and tests). */
export function encodeSseEvent(event: ZeusStreamEvent): string {
  return `event: ${event.type}\ndata: ${JSON.stringify(event.data)}\n\n`;
}

/**
 * Read a byte stream and yield typed Zeus events as they arrive.
 * If the stream ends without `done` or `error`, a synthetic `error` event is yielded
 * so the UI never hangs in a "streaming" state.
 */
export async function* readZeusEvents(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<ZeusStreamEvent> {
  const queue: ZeusStreamEvent[] = [];
  const parser = new SseParser((raw) => {
    const evt = decodeZeusEvent(raw);
    if (evt) queue.push(evt);
  });
  const decoder = new TextDecoder();
  const reader = body.getReader();
  let terminal = false;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        parser.push(decoder.decode());
        parser.end();
      } else {
        parser.push(decoder.decode(value, { stream: true }));
      }
      while (queue.length) {
        const evt = queue.shift()!;
        if (evt.type === "done" || evt.type === "error") terminal = true;
        yield evt;
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }

  if (!terminal) {
    yield {
      type: "error",
      data: { code: "stream_interrupted", message: "The answer was cut off. Please try again." },
    };
  }
}
