"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import type { HomeMode, Journey } from "@/lib/api/types";
import { CloseButton, Drawer } from "../Drawer";
import { EmergencyBanner } from "../EmergencyBanner";
import { ChatComposer } from "./ChatComposer";
import { ChatThread, SuggestedQuestions } from "./ChatThread";
import { useZeusChat } from "./useZeusChat";

export interface OpenChatDetail {
  question?: string;
  mode?: HomeMode;
  areaName?: string;
}

const EVENT = "zeus:open-chat";

/** Open the "Let's chat" panel from anywhere (suggested questions, neighborhood reports). */
export function openChat(detail: OpenChatDetail = {}) {
  window.dispatchEvent(new CustomEvent<OpenChatDetail>(EVENT, { detail }));
}

export const SUGGESTED = [
  "Is radon a problem in Portage Park?",
  "What should I ask the landlord before I sign?",
  "Do I need sewer backup coverage?",
];

const journeyFor =(m: HomeMode): Journey => (m === "buy" ? "buyer" : "renter");

function ChatPanel({ mode, setMode, areaName, pending, clearPending, onClose }: {
  mode: HomeMode;
  setMode: (m: HomeMode) => void;
  areaName: string | null;
  pending: string | null;
  clearPending: () => void;
  onClose: () => void;
}) {
  const journey = journeyFor(mode);
  const { state, streaming, send, stop, latestAnswer } = useZeusChat(journey);

  useEffect(() => {
    if (pending) {
      clearPending();
      void send(pending);
    }
  }, [pending, clearPending, send]);

  return (
    <div className="flex min-h-full flex-col">
      {state.emergency && <EmergencyBanner emergency={state.emergency} inline />}
      <div className="sticky top-0 z-10 border-b border-hair bg-paper/95 px-5 pt-5 pb-4 backdrop-blur">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-sm text-soft">{areaName ? `Looking in ${areaName}` : "Ask Zeus"}</p>
            <h2 id="chat-dialog-title" className="h2">
              Let&apos;s chat
            </h2>
          </div>
          <CloseButton onClick={onClose} label="Close chat" />
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="seg" role="group" aria-label="Renting or buying">
            <button type="button" aria-pressed={mode === "rent"} onClick={() => setMode("rent")}>
              Renting
            </button>
            <button type="button" aria-pressed={mode === "buy"} onClick={() => setMode("buy")}>
              Buying
            </button>
          </div>
          <Link href={`/journeys/${journey}`} className="text-sm font-semibold text-accent underline">
            Open the full workspace
          </Link>
        </div>
      </div>
      <div className="flex-1 px-5 py-5">
        <ChatThread
          turns={state.turns}
          emptyHint={<SuggestedQuestions intro="Ask out loud or type. Every answer starts with your next step." questions={SUGGESTED} onPick={(q) => void send(q)} />}
        />
      </div>
      <div className="sticky bottom-0 bg-[linear-gradient(to_bottom,transparent,var(--color-paper)_20px)] px-5 pt-5 pb-4">
        <ChatComposer
          inputId="lets-chat-input"
          onSend={(t) => void send(t)}
          onStop={stop}
          streaming={streaming}
          placeholder="Ask about renting or buying in Chicago"
          latestAnswer={latestAnswer}
        />
      </div>
    </div>
  );
}

/** Floating "Let's chat" button (bottom-right) and its chat drawer. Hidden inside the Journey workspace. */
export function LetsChat() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<HomeMode>("rent");
  const [areaName, setAreaName] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);

  useEffect(() => {
    function onOpen(e: Event) {
      const d = (e as CustomEvent<OpenChatDetail>).detail ?? {};
      if (d.mode) setMode(d.mode);
      if (d.areaName) setAreaName(d.areaName);
      if (d.question) setPending(d.question);
      setOpen(true);
    }
    window.addEventListener(EVENT, onOpen);
    return () => window.removeEventListener(EVENT, onOpen);
  }, []);

  if (pathname?.startsWith("/journeys/")) return null;

  // On the home page the hero's question box is the one primary action, so the floating
  // button is left out there (the drawer still opens from a neighborhood report).
  const showButton = pathname !== "/";

  return (
    <>
      {showButton && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          className="fixed right-4 bottom-4 z-30 inline-flex min-h-12 items-center gap-2 rounded-full bg-ink px-5 font-semibold text-white shadow-[var(--shadow-float)] hover:bg-night2 sm:right-6 sm:bottom-6"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 5h16v11H9l-5 4z" />
          </svg>
          Let&apos;s chat
        </button>
      )}
      <Drawer open={open} onClose={() => setOpen(false)} labelledBy="chat-dialog-title" widthClass="w-[min(560px,100vw)]" testId="chat-drawer">
        <ChatPanel
          mode={mode}
          setMode={setMode}
          areaName={areaName}
          pending={pending}
          clearPending={() => setPending(null)}
          onClose={() => setOpen(false)}
        />
      </Drawer>
    </>
  );
}
