"use client";

import { useEffect, useRef, useState } from "react";
import { getDatasetHealth } from "@/lib/api/client";
import type { DataHealthEntry, Journey, LocationCandidate } from "@/lib/api/types";
import type { AssistantTurn } from "@/lib/chat-state";
import { unhealthy } from "@/lib/format";
import { JOURNEY_META } from "@/lib/journeys";
import { AddressCombobox, shortAddress } from "../AddressCombobox";
import { DegradedBanner } from "../DegradedBanner";
import { EmergencyBanner } from "../EmergencyBanner";
import { JourneyRunTimeline } from "../JourneyRunTimeline";
import { PanelRenderer } from "../panels/PanelRenderer";
import { ChatComposer } from "./ChatComposer";
import { ChatThread, SuggestedQuestions } from "./ChatThread";
import { useZeusChat } from "./useZeusChat";

interface Props {
  journey: Journey;
  initialQuestion?: string;
  initialAddress?: { address_id: string; label: string } | null;
}

type Address = { address_id: string; label: string };

/** Property (optional), shown inside the composer: a chip when set, otherwise a small "Add an address" control. */
function AddressField({ address, setAddress }: { address: Address | null; setAddress: (a: Address | null) => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");

  if (address) {
    return (
      <p className="inline-flex max-w-full items-center gap-1 rounded-full bg-sky2 py-1 pr-1 pl-3 text-sm text-ink">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" className="shrink-0 text-accent">
          <path d="M8 15s5-4.6 5-8.5A5 5 0 0 0 3 6.5C3 10.4 8 15 8 15z" fill="none" stroke="currentColor" strokeWidth="1.6" />
          <circle cx="8" cy="6.5" r="1.8" fill="currentColor" />
        </svg>
        <span className="truncate">
          <span className="sr-only">Asking about </span>
          <strong className="font-semibold">{address.label}</strong>
        </span>
        <button
          type="button"
          className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-soft hover:bg-white hover:text-ink"
          aria-label="Remove property"
          onClick={() => {
            setAddress(null);
            setText("");
          }}
        >
          <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
            <path d="M4 4l8 8M12 4 4 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </p>
    );
  }

  if (!editing) {
    return (
      <button
        type="button"
        onClick={() => setEditing(true)}
        className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-dashed border-line px-3 text-sm font-medium text-soft hover:border-soft hover:text-ink"
      >
        <span aria-hidden="true">+</span> Add an address (optional)
      </button>
    );
  }

  return (
    <AddressCombobox
      label="Property (optional)"
      labelClassName="mb-1 block text-sm font-semibold text-ink"
      placeholder="e.g. 4821 N Example Ave"
      value={text}
      onChange={setText}
      selected={null}
      autoFocus
      listAbove
      onSubmit={() => {}} // Enter here must not send the chat message
      onSelect={(c: LocationCandidate | null) => {
        if (c) {
          setAddress({ address_id: c.address_id, label: shortAddress(c) });
          setEditing(false);
        }
      }}
      endSlot={
        <button type="button" className="btn btn-secondary btn-sm min-h-12" onClick={() => setEditing(false)}>
          Cancel
        </button>
      }
    />
  );
}

/** Journey workspace: chat first (messages + a composer pinned to the bottom); progress and panels on the right. */
export function JourneyWorkspace({ journey, initialQuestion, initialAddress }: Props) {
  const meta = JOURNEY_META[journey];
  const [address, setAddress] = useState<Address | null>(initialAddress ?? null);
  const [datasetHealth, setDatasetHealth] = useState<DataHealthEntry[]>([]);
  const { state, streaming, send, stop, latestAnswer } = useZeusChat(journey, address?.address_id);
  const autoSent = useRef(false);

  useEffect(() => {
    const ctrl = new AbortController();
    getDatasetHealth(ctrl.signal)
      .then((res) => setDatasetHealth(unhealthy(res.datasets ?? [])))
      .catch(() => {});
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!initialQuestion || autoSent.current) return;
    // Deferred so React's dev-mode double mount (which aborts in-flight streams) can't cancel it.
    const t = setTimeout(() => {
      autoSent.current = true;
      void send(initialQuestion);
    }, 0);
    return () => clearTimeout(t);
  }, [initialQuestion, send]);

  const latestCitations =
    [...state.turns].reverse().find((t): t is AssistantTurn => t.role === "assistant" && t.citations.length > 0)?.citations ?? [];
  const citationNumber = (id: string) => {
    const i = latestCitations.findIndex((c) => c.id === id);
    return i === -1 ? undefined : i + 1;
  };
  const degraded = unhealthy([...datasetHealth, ...state.health]);

  return (
    <>
      {state.emergency && <EmergencyBanner emergency={state.emergency} />}
      <main id="main" className="mx-auto max-w-[1200px] px-4 pt-6 sm:px-6 sm:pt-10">
        <div className="max-w-[720px]">
          <h1 className="h2">{meta.title}</h1>
          <p className="mt-1 text-[15.5px] text-soft">{meta.blurb}</p>
        </div>

        {degraded.length > 0 && (
          <div className="mt-4 max-w-[720px]">
            <DegradedBanner entries={degraded} />
          </div>
        )}

        <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-10">
          <section aria-labelledby="chat-heading" className="flex min-w-0 flex-col">
            <h2 id="chat-heading" className="sr-only">
              Conversation
            </h2>
            <div className="min-h-[40vh] flex-1 pb-6">
              <ChatThread
                turns={state.turns}
                emptyHint={
                  <SuggestedQuestions
                    intro={<>Ask anything about housing in Chicago. Add an address below to look up its records.</>}
                    questions={meta.suggestions}
                    onPick={(q) => void send(q)}
                  />
                }
              />
            </div>
            <div className="sticky bottom-0 z-10 -mx-4 bg-[linear-gradient(to_bottom,transparent,var(--color-bg)_24px)] px-4 pt-6 pb-4 sm:mx-0 sm:px-0">
              <ChatComposer
                inputId="chat-input"
                onSend={(t) => void send(t)}
                onStop={stop}
                streaming={streaming}
                placeholder={meta.starter}
                latestAnswer={latestAnswer}
                addressSlot={<AddressField address={address} setAddress={setAddress} />}
              />
            </div>
          </section>

          <aside aria-label="Your Journey and details" className="min-w-0 space-y-4 lg:pt-1">
            <JourneyRunTimeline journey={meta} panelTypes={state.panels.map((p) => p.type)} />
            {state.panels.length > 0 && (
              <section aria-labelledby="panels-heading" className="space-y-4">
                <h2 id="panels-heading" className="text-[15px] font-semibold text-ink">
                  Details
                </h2>
                {state.panels.map((p) => (
                  <PanelRenderer key={p.type} panel={p} citationNumber={citationNumber} />
                ))}
              </section>
            )}
          </aside>
        </div>
      </main>
    </>
  );
}
