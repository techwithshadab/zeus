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
import { ChatThread } from "./ChatThread";
import { useZeusChat } from "./useZeusChat";

interface Props {
  journey: Journey;
  initialQuestion?: string;
  initialAddress?: { address_id: string; label: string } | null;
}

/** Journey workspace: chat on the left; Journey Run timeline and Capability panels on the right. */
export function JourneyWorkspace({ journey, initialQuestion, initialAddress }: Props) {
  const meta = JOURNEY_META[journey];
  const [addressText, setAddressText] = useState(initialAddress?.label ?? "");
  const [address, setAddress] = useState<{ address_id: string; label: string } | null>(initialAddress ?? null);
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
    if (initialQuestion && !autoSent.current) {
      autoSent.current = true;
      void send(initialQuestion);
    }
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
      <main id="main" className="mx-auto max-w-[1320px] px-4 py-8 sm:px-5">
        <p className="text-sm font-semibold text-soft">Ask Zeus · {meta.name} Journey</p>
        <h1 className="disp mt-1 text-[clamp(36px,5vw,64px)]">{meta.title}</h1>
        <p className="mt-2 max-w-2xl text-soft">{meta.blurb}</p>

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

            <div className="rounded-[20px] border border-line bg-white p-4">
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
                    className="text-accent underline"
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

            <div className="mt-4">
              <ChatThread turns={state.turns} emptyHint={<>Ask anything about housing in Chicago. For example: “{meta.starter}”</>} />
            </div>

            <div className="mt-4">
              <ChatComposer
                inputId="chat-input"
                onSend={(t) => void send(t)}
                onStop={stop}
                streaming={streaming}
                placeholder={meta.starter}
                latestAnswer={latestAnswer}
              />
            </div>
          </section>

          <aside aria-label="Your Journey and details" className="min-w-0 space-y-4">
            <JourneyRunTimeline journey={meta} panelTypes={state.panels.map((p) => p.type)} />
            <section aria-labelledby="panels-heading" className="space-y-4">
              <h2 id="panels-heading" className="text-base font-bold">
                Details
              </h2>
              {state.panels.length === 0 ? (
                <p className="text-sm text-soft">Records, checklists and Handoff Packets for your question will show up here.</p>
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
