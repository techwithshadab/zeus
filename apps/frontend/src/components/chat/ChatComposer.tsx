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
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M11 5 6 9H3v6h3l5 4z" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  );
}

/**
 * Message box with Send/Stop, plus voice controls when the browser supports them:
 * a mic toggle (open only while on, with a visible "Listening" indicator) and
 * "Read answers aloud" using speech synthesis.
 */
export function ChatComposer({ onSend, onStop, streaming, placeholder, latestAnswer, inputId }: Props) {
  const autoId = useId();
  const id = inputId ?? `${autoId}-input`;
  const [draft, setDraft] = useState("");
  const [readAloud, setReadAloud] = useState(false);
  const spokenRef = useRef<string | null>(null);
  const baseRef = useRef("");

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
      <label htmlFor={id} className="mb-1 block text-sm font-semibold">
        Your question
      </label>
      <textarea
        id={id}
        rows={2}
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
        className="w-full rounded-[14px] border border-soft bg-white px-3 py-2 text-base placeholder:text-soft"
        aria-describedby={`${id}-hint`}
      />
      <p id={`${id}-hint`} className="text-xs text-soft">
        Enter to send, Shift+Enter for a new line. Don&apos;t share private details like your SSN or immigration status.
      </p>

      {mic.listening && (
        <p className="mt-2 inline-flex items-center gap-2 rounded-full bg-high px-3 py-1 text-sm font-semibold text-white" data-testid="mic-indicator">
          <span className="mic-on inline-block h-2.5 w-2.5 rounded-full bg-white" aria-hidden="true" />
          Microphone on: listening…
        </p>
      )}
      <p className="sr-only" role="status" aria-live="polite">
        {mic.listening ? "Microphone on. Listening." : ""}
        {tts.speaking ? "Reading the answer aloud." : ""}
      </p>
      {mic.error && (
        <p className="mt-2 text-sm text-high" role="alert">
          {mic.error}
        </p>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button
          type="submit"
          disabled={streaming || !draft.trim()}
          className="pill pill-dark min-h-11 disabled:cursor-not-allowed disabled:border-soft disabled:bg-soft"
        >
          Send
        </button>
        {streaming && (
          <button type="button" onClick={onStop} className="pill min-h-11">
            Stop
          </button>
        )}
        {mic.supported && (
          <button
            type="button"
            onClick={mic.toggle}
            aria-pressed={mic.listening}
            className={`pill min-h-11 ${mic.listening ? "border-high bg-high text-white" : ""}`}
          >
            <MicIcon />
            Speak<span className="sr-only"> (voice input)</span>
          </button>
        )}
        {tts.supported && (
          <button
            type="button"
            aria-pressed={readAloud}
            onClick={() => {
              if (readAloud) tts.cancel();
              else if (latestAnswer?.done) spokenRef.current = latestAnswer.id; // don't re-read the last answer
              setReadAloud((r) => !r);
            }}
            className={`pill min-h-11 ${readAloud ? "pill-dark" : ""}`}
          >
            <SpeakerIcon />
            Read answers aloud
          </button>
        )}
        {tts.speaking && (
          <button type="button" onClick={tts.cancel} className="text-sm font-semibold text-accent underline">
            Stop reading
          </button>
        )}
      </div>
    </form>
  );
}
