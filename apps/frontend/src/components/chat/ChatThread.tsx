"use client";

import type { Turn } from "@/lib/chat-state";
import { AssistantMessage } from "./AssistantMessage";

export function ChatThread({ turns, emptyHint }: { turns: Turn[]; emptyHint: React.ReactNode }) {
  return (
    <ol className="space-y-4" aria-label="Messages">
      {turns.length === 0 && (
        <li className="rounded-[20px] border border-dashed border-line p-4 text-sm text-soft">{emptyHint}</li>
      )}
      {turns.map((t) =>
        t.role === "resident" ? (
          <li key={t.id} className="ml-auto w-fit max-w-[85%] rounded-[18px] bg-accent px-4 py-2 text-white">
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
  );
}
