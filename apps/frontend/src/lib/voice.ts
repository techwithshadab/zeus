"use client";

/**
 * Web Speech API as a progressive enhancement:
 *  - SpeechRecognition for voice input (Chrome/Edge/Safari expose it as webkitSpeechRecognition);
 *  - speechSynthesis for reading answers aloud.
 * Each hook reports `supported: false` when the browser lacks the API, so the UI can hide it.
 * The microphone is only open while `listening` is true (toggled on by the Resident).
 */

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

interface RecognitionResultLike {
  isFinal: boolean;
  0: { transcript: string };
}
interface RecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<RecognitionResultLike>;
}
export interface RecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: RecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
}
type RecognitionCtor = new () => RecognitionLike;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const noopSubscribe = () => () => {};

/** True only on the client when the API exists (false during SSR, so markup hydrates safely). */
function useClientFlag(check: () => boolean) {
  return useSyncExternalStore(noopSubscribe, check, () => false);
}

const ERROR_TEXT: Record<string, string> = {
  "not-allowed": "Microphone access was blocked. You can allow it in your browser settings, or type instead.",
  "service-not-allowed": "Voice input isn't available here. Please type instead.",
  "no-speech": "We didn't hear anything. Try again, or type instead.",
  "audio-capture": "No microphone was found.",
  network: "Voice input needs a network connection.",
};

export function useSpeechRecognition(onTranscript: (text: string, isFinal: boolean) => void, lang = "en-US") {
  const supported = useClientFlag(() => recognitionCtor() !== null);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const recRef = useRef<RecognitionLike | null>(null);
  const cbRef = useRef(onTranscript);
  useEffect(() => {
    cbRef.current = onTranscript;
  }, [onTranscript]);

  const stop = useCallback(() => {
    recRef.current?.stop();
    setListening(false);
  }, []);

  const start = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor) return;
    setError("");
    const rec = new Ctor();
    rec.lang = lang;
    rec.continuous = false;
    rec.interimResults = true;
    rec.onresult = (e) => {
      let text = "";
      let final = false;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        text += e.results[i][0].transcript;
        if (e.results[i].isFinal) final = true;
      }
      cbRef.current(text, final);
    };
    rec.onerror = (e) => {
      setError(ERROR_TEXT[e.error] ?? "Voice input stopped. Please try again or type instead.");
      setListening(false);
    };
    rec.onend = () => {
      setListening(false);
      recRef.current = null;
    };
    recRef.current = rec;
    try {
      rec.start();
      setListening(true);
    } catch {
      setError("Voice input couldn't start. Please type instead.");
      setListening(false);
    }
  }, [lang]);

  const toggle = useCallback(() => (listening ? stop() : start()), [listening, start, stop]);

  // Never leave the microphone open after the component goes away.
  useEffect(() => () => recRef.current?.abort(), []);

  return { supported, listening, error, start, stop, toggle };
}

export function useSpeechSynthesis() {
  const supported = useClientFlag(() => typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window);
  const [speaking, setSpeaking] = useState(false);

  const cancel = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, []);

  const speak = useCallback((text: string, lang = "en-US") => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang;
    u.onend = () => setSpeaking(false);
    u.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(u);
  }, []);

  useEffect(() => () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
  }, []);

  return { supported, speaking, speak, cancel };
}

/** Text suitable for reading aloud: footnote markers removed. */
export function speakable(text: string): string {
  return text.replace(/\[\^[\w-]+\]/g, "").replace(/\s{2,}/g, " ").trim();
}
