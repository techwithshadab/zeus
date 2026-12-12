"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import type { HomeMode, Journey } from "@/lib/api/types";
import { CloseButton, Drawer } from "../Drawer";
import { EmergencyBanner } from "../EmergencyBanner";
import { ChatComposer } from "./ChatComposer";
import { ChatThread } from "./ChatThread";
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

const journeyFor = (m: HomeMode): Journey => (m === "buy" ? "buyer" : "renter");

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
      <div className="sticky top-0 z-10 border-b border-line bg-paper px-5 pt-5 pb-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-soft">{areaName ? `Looking in ${areaName}` : "Ask Zeus"}</p>
            <h2 id="chat-dialog-title" className="disp text-4xl">
              Let&apos;s chat
            </h2>
          </div>
          <CloseButton onClick={onClose} label="Close chat" />
        </div>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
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
      <div className="flex-1 px-5 py-4">
        <ChatThread
          turns={state.turns}
          emptyHint={<>Ask out loud or type. Try “Is radon a problem in Portage Park?” or “What should I ask the landlord before I sign?”</>}
        />
      </div>
      <div className="sticky bottom-0 border-t border-line bg-paper px-5 py-4">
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

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-haspopup="dialog"
        className="fixed right-4 bottom-4 z-30 inline-flex min-h-14 items-center gap-2 rounded-full bg-ink px-6 font-semibold text-white shadow-xl sm:right-6 sm:bottom-6"
      >
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
        Let&apos;s chat
      </button>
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
