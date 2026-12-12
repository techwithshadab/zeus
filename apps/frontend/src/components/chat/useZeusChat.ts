"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { createConversation, streamMessage } from "@/lib/api/client";
import type { Journey } from "@/lib/api/types";
import { chatReducer, initialChatState, type AssistantTurn } from "@/lib/chat-state";

let counter = 0;
const nextId = (p: string) => `${p}-${Date.now().toString(36)}-${++counter}`;

/** Conversation state + streaming for one Journey (shared by the workspace and "Let's chat"). */
export function useZeusChat(journey: Journey, addressId?: string | null) {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const conversationId = useRef<string | null>(null);
  const conversationJourney = useRef<Journey | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const streaming = state.turns.some((t) => t.role === "assistant" && t.streaming);

  useEffect(() => () => abortRef.current?.abort(), []);

  const send = useCallback(
    async (text: string) => {
      const q = text.trim();
      if (!q || streaming) return;
      const assistantId = nextId("a");
      dispatch({ type: "send", residentId: nextId("r"), assistantId, text: q });
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      try {
        if (!conversationId.current || conversationJourney.current !== journey) {
          conversationId.current = (await createConversation(journey)).conversation_id;
          conversationJourney.current = journey;
        }
        for await (const event of streamMessage(
          conversationId.current,
          { text: q, ...(addressId ? { address_id: addressId } : {}) },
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
    [addressId, journey, streaming],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const latestAnswer = [...state.turns].reverse().find((t): t is AssistantTurn => t.role === "assistant") ?? null;

  return { state, streaming, send, stop, latestAnswer };
}
