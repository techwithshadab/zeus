"use client";

import { useId } from "react";
import { splitCitations, type AssistantTurn } from "@/lib/chat-state";
import { formatDate } from "@/lib/format";
import { TrustBadge } from "../TrustBadge";
import { BoltCard } from "../panels/BoltCard";
import { AnswerFeedback } from "./AnswerFeedback";
import { StatusStages } from "./StatusStages";

const OUTCOME_TEXT = {
  resolved: null,
  escalated: "This needs a person or office to act. See the Handoff Packet.",
  emergency: "Emergency: please contact the emergency service shown at the top.",
} as const;

/** One streamed answer: text with numbered footnotes, sources, labels and feedback. */
export function AssistantMessage({ turn }: { turn: AssistantTurn }) {
  const base = useId();
  const numberOf = (id: string) => {
    const i = turn.citations.findIndex((c) => c.id === id);
    return i === -1 ? undefined : i + 1;
  };
  // Hide a half-received marker such as "[^c" while streaming.
  const visible = turn.streaming ? turn.text.replace(/\[\^?[\w-]*$/, "") : turn.text;
  const parts = splitCitations(visible);

  return (
    <article className="rounded-[20px] border border-line bg-white p-4" aria-label="Zeus's answer">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="rounded bg-ink px-1.5 py-0.5 text-xs font-medium text-white">AI-generated</span>
        {turn.done?.risk_tier === "T2" && (
          <span className="text-xs text-soft">Rights or money topic: checked against official sources</span>
        )}
      </div>

      {turn.nextStep && (
        <div className="mb-3">
          <BoltCard step={turn.nextStep} label="Your next step" compact />
        </div>
      )}

      {turn.streaming && <StatusStages status={turn.status} seen={turn.stagesSeen} />}

      <div aria-live="polite" aria-busy={turn.streaming} className="leading-relaxed whitespace-pre-wrap text-ink">
        {parts.map((p, i) => {
          if (p.kind === "text") return <span key={i}>{p.text}</span>;
          const n = numberOf(p.id);
          if (n)
            return (
              <sup key={i}>
                <a href={`#${base}-cite-${n}`} className="px-0.5 text-accent underline" aria-label={`Source ${n}`}>
                  [{n}]
                </a>
              </sup>
            );
          // The citation event may arrive after the text that references it.
          return turn.streaming ? (
            <sup key={i} className="px-0.5 text-soft">
              <span aria-hidden="true">[·]</span>
              <span className="sr-only">(source loading)</span>
            </sup>
          ) : null;
        })}
        {turn.streaming && !turn.text && !turn.emergency && <span className="text-soft">Thinking…</span>}
      </div>

      {turn.error && (
        <p role="alert" className="mt-2 rounded border border-high/40 bg-paper px-3 py-2 text-sm text-high">
          {turn.error.message}
        </p>
      )}

      {turn.done && OUTCOME_TEXT[turn.done.outcome] && (
        <p className="mt-2 text-sm font-medium text-ink">{OUTCOME_TEXT[turn.done.outcome]}</p>
      )}

      {turn.citations.length > 0 && (
        <section aria-label="Sources for this answer" className="mt-4 border-t border-line pt-3">
          <h3 className="text-xs font-semibold tracking-wide text-soft uppercase">Sources</h3>
          <ol className="mt-1 space-y-1.5 text-sm">
            {turn.citations.map((c, i) => (
              <li key={c.id} id={`${base}-cite-${i + 1}`} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="tabular-nums text-soft">[{i + 1}]</span>
                <a href={c.url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
                  {c.title}
                  <span className="sr-only"> (opens in a new tab)</span>
                </a>
                <TrustBadge level={c.trust_level} />
                <span className="text-xs text-soft">Data updated {formatDate(c.as_of)}</span>
              </li>
            ))}
          </ol>
        </section>
      )}

      {turn.done && <AnswerFeedback messageId={turn.done.message_id} />}
    </article>
  );
}
