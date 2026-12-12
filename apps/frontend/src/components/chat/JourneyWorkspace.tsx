"use client";

import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { createConversation, getDatasetHealth, streamMessage } from "@/lib/api/client";
import type { DataHealthEntry, Journey, LocationCandidate } from "@/lib/api/types";
import { chatReducer, initialChatState, type AssistantTurn } from "@/lib/chat-state";
import { unhealthy } from "@/lib/format";
import { JOURNEY_META } from "@/lib/journeys";
import { AddressCombobox, shortAddress } from "../AddressCombobox";
import { DegradedBanner } from "../DegradedBanner";
import { EmergencyBanner } from "../EmergencyBanner";
import { JourneyRunTimeline } from "../JourneyRunTimeline";
import { PanelRenderer } from "../panels/PanelRenderer";
import { AssistantMessage } from "./AssistantMessage";

interface Props {
  journey: Journey;
  initialQuestion?: string;
  initialAddress?: { address_id: string; label: string } | null;
}

let counter = 0;
const nextId = (p: string) => `${p}-${Date.now().toString(36)}-${++counter}`;

/** Journey workspace: chat on the left; Journey Run timeline and Capability panels on the right. */
export function JourneyWorkspace({ journey, initialQuestion, initialAddress }: Props) {
  const meta = JOURNEY_META[journey];
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [draft, setDraft] = useState("");
  const [addressText, setAddressText] = useState(initialAddress?.label ?? "");
  const [address, setAddress] = useState<{ address_id: string; label: string } | null>(initialAddress ?? null);
  const [datasetHealth, setDatasetHealth] = useState<DataHealthEntry[]>([]);
  const conversationId = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const autoSent = useRef(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const streaming = state.turns.some((t) => t.role === "assistant" && t.streaming);

  useEffect(() => {
    const ctrl = new AbortController();
    getDatasetHealth(ctrl.signal)
      .then((rows) => setDatasetHealth(unhealthy(rows)))
      .catch(() => {});
    return () => ctrl.abort();
  }, []);

  useEffect(() => () => abortRef.current?.abort(), []);

  const send = useCallback(
    async (text: string) => {
      const q = text.trim();
      if (!q || streaming) return;
      const assistantId = nextId("a");
      dispatch({ type: "send", residentId: nextId("r"), assistantId, text: q });
      setDraft("");
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      try {
        if (!conversationId.current) {
          conversationId.current = (await createConversation(journey)).conversation_id;
        }
        for await (const event of streamMessage(
          conversationId.current,
          { text: q, ...(address ? { address_id: address.address_id } : {}) },
          ctrl.signal,
        )) {
          dispatch({ type: "event", turnId: assistantId, event });
        }
      } catch (e) {
        const aborted = (e as Error).name === "AbortError";
        dispatch({
          type: "stop",
          turnId: assistantId,
          reason: aborted
            ? { code: "cancelled", message: "Stopped." }
            : { code: "network", message: "Zeus is unavailable right now. Please try again in a moment." },
        });
      } finally {
        if (abortRef.current === ctrl) abortRef.current = null;
      }
    },
    [address, journey, streaming],
  );

  useEffect(() => {
    if (initialQuestion && !autoSent.current) {
      autoSent.current = true;
      void send(initialQuestion);
    }
  }, [initialQuestion, send]);

  const latestCitations = [...state.turns].reverse().find((t): t is AssistantTurn => t.role === "assistant" && t.citations.length > 0)?.citations ?? [];
  const citationNumber = (id: string) => {
    const i = latestCitations.findIndex((c) => c.id === id);
    return i === -1 ? undefined : i + 1;
  };
  const degraded = unhealthy([...datasetHealth, ...state.health]);

  return (
    <>
      {state.emergency && <EmergencyBanner emergency={state.emergency} />}
      <main id="main" className="mx-auto max-w-6xl px-4 py-6">
        <h1 className="text-2xl font-semibold tracking-tight text-brick-dark sm:text-3xl">{meta.title}</h1>
        <p className="mt-1 text-muted">{meta.blurb}</p>

        {degraded.length > 0 && (
          <div className="mt-4">
            <DegradedBanner entries={degraded} />
          </div>
        )}

        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <section aria-labelledby="chat-heading" className="min-w-0">
            <h2 id="chat-heading" className="sr-only">
              Conversation
            </h2>

            <div className="rounded-lg border border-line bg-white p-4">
              <AddressCombobox
                label="Property (optional)"
                placeholder="Add an address, e.g. 4821 N Example Ave"
                value={addressText}
                onChange={(v) => {
                  setAddressText(v);
                  if (!v.trim()) setAddress(null);
                }}
                selected={null}
                onSelect={(c: LocationCandidate | null) => {
                  if (c) setAddress({ address_id: c.address_id, label: shortAddress(c) });
                }}
              />
              {address && (
                <p className="text-sm">
                  Asking about <strong>{address.label}</strong>{" "}
                  <button
                    type="button"
                    className="text-lake underline"
                    onClick={() => {
                      setAddress(null);
                      setAddressText("");
                    }}
                  >
                    Remove<span className="sr-only"> property</span>
                  </button>
                </p>
              )}
            </div>

            <ol className="mt-4 space-y-4" aria-label="Messages">
              {state.turns.length === 0 && (
                <li className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">
                  Ask anything about housing in Chicago. For example: “{meta.starter}”
                </li>
              )}
              {state.turns.map((t) =>
                t.role === "resident" ? (
                  <li key={t.id} className="ml-auto max-w-[85%] rounded-lg bg-lake px-4 py-2 text-white">
                    <span className="sr-only">You said: </span>
                    {t.text}
                  </li>
                ) : (
                  <li key={t.id}>
                    <AssistantMessage turn={t} />
                  </li>
                ),
              )}
            </ol>

            <form
              className="mt-4"
              aria-label="Send a message"
              onSubmit={(e) => {
                e.preventDefault();
                void send(draft);
              }}
            >
              <label htmlFor="chat-input" className="mb-1 block text-sm font-medium">
                Your question
              </label>
              <textarea
                id="chat-input"
                ref={inputRef}
                rows={2}
                value={draft}
                maxLength={4000}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void send(draft);
                  }
                }}
                placeholder={meta.starter}
                className="w-full rounded-md border border-muted bg-white px-3 py-2 text-base placeholder:text-muted"
                aria-describedby="chat-hint"
              />
              <p id="chat-hint" className="text-xs text-muted">
                Enter to send, Shift+Enter for a new line. Don&apos;t share private details like your SSN or immigration status.
              </p>
              <div className="mt-2 flex gap-2">
                <button
                  type="submit"
                  disabled={streaming || !draft.trim()}
                  className="rounded-md bg-brick px-5 py-2 font-medium text-white hover:bg-brick-dark disabled:cursor-not-allowed disabled:bg-muted"
                >
                  Send
                </button>
                {streaming && (
                  <button
                    type="button"
                    onClick={() => abortRef.current?.abort()}
                    className="rounded-md border border-muted bg-white px-4 py-2 text-ink"
                  >
                    Stop
                  </button>
                )}
              </div>
            </form>
          </section>

          <aside aria-label="Your Journey and details" className="min-w-0 space-y-4">
            <JourneyRunTimeline journey={meta} panelTypes={state.panels.map((p) => p.type)} />
            <section aria-labelledby="panels-heading" className="space-y-4">
              <h2 id="panels-heading" className="text-base font-semibold">
                Details
              </h2>
              {state.panels.length === 0 ? (
                <p className="text-sm text-muted">Records, checklists and Handoff Packets for your question will show up here.</p>
              ) : (
                state.panels.map((p) => <PanelRenderer key={p.type} panel={p} citationNumber={citationNumber} />)
              )}
            </section>
          </aside>
        </div>
      </main>
    </>
  );
}
