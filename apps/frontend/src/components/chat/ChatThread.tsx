"use client";

import type { Turn } from "@/lib/chat-state";
import { AssistantMessage } from "./AssistantMessage";

export function ChatThread({ turns, emptyHint }: { turns: Turn[]; emptyHint: React.ReactNode }) {
  return (
    <ol className="space-y-6" aria-label="Messages">
      {turns.length === 0 && <li>{emptyHint}</li>}
      {turns.map((t) =>
        t.role === "resident" ? (
          <li key={t.id} className="ml-auto w-fit max-w-[85%] rounded-[16px] rounded-br-[4px] bg-accent px-4 py-2.5 text-white">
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

/** Empty conversation: a short invitation and a few questions to start with. */
export function SuggestedQuestions({ intro, questions, onPick }: { intro: React.ReactNode; questions: string[]; onPick: (q: string) => void }) {
  return (
    <div className="py-2">
      <p className="text-soft">{intro}</p>
      <ul className="mt-4 grid gap-2" aria-label="Suggested questions">
        {questions.map((q) => (
          <li key={q}>
            <button
              type="button"
              onClick={() => onPick(q)}
              className="card-quiet w-full px-4 py-3 text-left text-[15.5px] text-ink transition-colors hover:border-line"
            >
              {q}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
