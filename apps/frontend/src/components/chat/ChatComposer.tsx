"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { AssistantTurn } from "@/lib/chat-state";
import { speakable, useSpeechRecognition, useSpeechSynthesis } from "@/lib/voice";

interface Props {
  onSend: (text: string) => void;
  onStop: () => void;
  streaming: boolean;
  placeholder: string;
  latestAnswer: AssistantTurn | null;
  inputId?: string;
  /** Optional row above the message box (e.g. the property chip in the Journey workspace). */
  addressSlot?: React.ReactNode;
}

const ICON = { viewBox: "0 0 24 24", width: 20, height: 20, fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };

function MicIcon() {
  return (
    <svg {...ICON}>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg {...ICON}>
      <path d="M11 5 6 9H3v6h3l5 4z" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg {...ICON}>
      <path d="M12 19V5M5 12l7-7 7 7" />
    </svg>
  );
}

function StopIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor" />
    </svg>
  );
}

/**
 * Message composer: an auto-growing box with icon buttons. Voice controls appear only when the
 * browser supports them: a mic toggle (open only while on, with a visible "Listening" indicator)
 * and "Read answers aloud" using speech synthesis.
 */
export function ChatComposer({ onSend, onStop, streaming, placeholder, latestAnswer, inputId, addressSlot }: Props) {
  const autoId = useId();
  const id = inputId ?? `${autoId}-input`;
  const [draft, setDraft] = useState("");
  const [readAloud, setReadAloud] = useState(false);
  const spokenRef = useRef<string | null>(null);
  const baseRef = useRef("");
  const boxRef = useRef<HTMLTextAreaElement>(null);

  const onTranscript = useCallback((text: string, isFinal: boolean) => {
    const joined = `${baseRef.current}${baseRef.current && text ? " " : ""}${text}`;
    setDraft(joined);
    if (isFinal) baseRef.current = joined;
  }, []);
  const mic = useSpeechRecognition(onTranscript);
  const tts = useSpeechSynthesis();

  // Read each finished answer once, when "Read answers aloud" is on.
  useEffect(() => {
    if (!readAloud || !latestAnswer?.done || spokenRef.current === latestAnswer.id) return;
    spokenRef.current = latestAnswer.id;
    const text = speakable(`${latestAnswer.nextStep ? `Your next step: ${latestAnswer.nextStep.title}. ` : ""}${latestAnswer.text}`);
    if (text) tts.speak(text);
  }, [readAloud, latestAnswer, tts]);

  // Grow the box with its content, up to about six lines.
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, [draft]);

  function submit() {
    const q = draft.trim();
    if (!q || streaming) return;
    if (mic.listening) mic.stop();
    onSend(q);
    setDraft("");
    baseRef.current = "";
  }

  return (
    <form
      aria-label="Send a message"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <div className="rounded-[16px] border border-line bg-white shadow-[var(--shadow-card)] has-[textarea:focus]:border-accent has-[textarea:focus]:shadow-[0_0_0_1px_var(--color-accent)]">
        {addressSlot && <div className="px-3 pt-3">{addressSlot}</div>}
        <label htmlFor={id} className="sr-only">
          Your question
        </label>
        <textarea
          id={id}
          ref={boxRef}
          rows={1}
          value={draft}
          maxLength={4000}
          onChange={(e) => {
            setDraft(e.target.value);
            baseRef.current = e.target.value;
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={placeholder}
          className="block w-full resize-none bg-transparent px-4 pt-3 pb-1 text-base leading-relaxed text-ink placeholder:text-soft focus:outline-none"
          aria-describedby={`${id}-hint`}
        />
        <div className="flex items-center gap-1 px-2 pb-2">
          {mic.supported && (
            <button
              type="button"
              onClick={mic.toggle}
              aria-pressed={mic.listening}
              aria-label="Speak (voice input)"
              className={`icon-btn ${mic.listening ? "mic-on !bg-high !text-white" : ""}`}
            >
              <MicIcon />
              <span className="tip" aria-hidden="true">
                {mic.listening ? "Stop voice input" : "Speak"}
              </span>
            </button>
          )}
          {tts.supported && (
            <button
              type="button"
              aria-pressed={readAloud}
              aria-label="Read answers aloud"
              onClick={() => {
                if (readAloud) tts.cancel();
                else if (latestAnswer?.done) spokenRef.current = latestAnswer.id; // don't re-read the last answer
                setReadAloud((r) => !r);
              }}
              className="icon-btn"
            >
              <SpeakerIcon />
              <span className="tip" aria-hidden="true">
                {readAloud ? "Reading answers aloud" : "Read answers aloud"}
              </span>
            </button>
          )}
          {tts.speaking && (
            <button type="button" onClick={tts.cancel} className="btn-sm rounded-[10px] px-2 text-sm font-semibold text-accent underline">
              Stop reading
            </button>
          )}
          {mic.listening && (
            <p className="ml-1 inline-flex items-center gap-2 text-sm font-semibold text-high" data-testid="mic-indicator">
              <span className="inline-block h-2 w-2 rounded-full bg-high" aria-hidden="true" />
              Microphone on: listening…
            </p>
          )}
          <span className="ml-auto" />
          {streaming ? (
            <button type="button" onClick={onStop} className="btn btn-secondary btn-sm gap-2">
              <StopIcon />
              Stop
            </button>
          ) : (
            <button type="submit" disabled={!draft.trim()} aria-label="Send" className="icon-btn icon-btn-send">
              <SendIcon />
              <span className="tip" aria-hidden="true">
                Send
              </span>
            </button>
          )}
        </div>
      </div>
      <p className="sr-only" role="status" aria-live="polite">
        {mic.listening ? "Microphone on. Listening." : ""}
        {tts.speaking ? "Reading the answer aloud." : ""}
      </p>
      {mic.error && (
        <p className="mt-2 text-sm text-high" role="alert">
          {mic.error}
        </p>
      )}
      <p id={`${id}-hint`} className="mt-2 px-1 text-xs text-soft">
        Enter to send, Shift+Enter for a new line. Don&apos;t share private details like your SSN or immigration status.
      </p>
    </form>
  );
}
