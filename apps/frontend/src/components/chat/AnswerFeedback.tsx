"use client";

import { useId, useState } from "react";
import { reportWrongAnswer, sendFeedback } from "@/lib/api/client";

/** Thumbs up/down and "Report a wrong answer" for one answer (architecture §15.9). */
export function AnswerFeedback({ messageId }: { messageId: string }) {
  const [rating, setRating] = useState<"up" | "down" | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [reportState, setReportState] = useState<"idle" | "sending" | "sent" | "failed">("idle");
  const [note, setNote] = useState("");
  const formId = useId();

  async function rate(r: "up" | "down") {
    const prev = rating;
    setRating(r);
    try {
      await sendFeedback(messageId, { rating: r });
      setNote(r === "up" ? "Thanks for the feedback." : "Thanks. That helps us improve.");
    } catch {
      setRating(prev);
      setNote("Couldn't send feedback. Please try again.");
    }
  }

  async function submitReport(e: React.FormEvent) {
    e.preventDefault();
    if (!reason.trim()) return;
    setReportState("sending");
    try {
      await reportWrongAnswer(messageId, reason.trim());
      setReportState("sent");
    } catch {
      setReportState("failed");
    }
  }

  const btn = "inline-flex h-9 min-w-9 items-center justify-center rounded-md border px-2 text-sm";

  return (
    <div className="mt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted">Was this helpful?</span>
        <button
          type="button"
          aria-pressed={rating === "up"}
          aria-label="Helpful"
          onClick={() => rate("up")}
          className={`${btn} ${rating === "up" ? "border-ok bg-ok text-white" : "border-line bg-white text-ink hover:border-muted"}`}
        >
          <Thumb />
        </button>
        <button
          type="button"
          aria-pressed={rating === "down"}
          aria-label="Not helpful"
          onClick={() => rate("down")}
          className={`${btn} ${rating === "down" ? "border-brick bg-brick text-white" : "border-line bg-white text-ink hover:border-muted"}`}
        >
          <Thumb down />
        </button>
        <button
          type="button"
          aria-expanded={reportOpen}
          aria-controls={formId}
          onClick={() => setReportOpen((o) => !o)}
          className="text-sm text-lake underline"
        >
          Report a wrong answer
        </button>
      </div>
      <p className="mt-1 text-xs text-muted" aria-live="polite">
        {note}
      </p>
      <div id={formId} hidden={!reportOpen}>
        {reportState === "sent" ? (
          <p className="mt-2 text-sm text-ok" role="status">
            Thanks. A person will review this answer, and if it was wrong we&apos;ll send a correction.
          </p>
        ) : (
          <form onSubmit={submitReport} className="mt-2 space-y-2">
            <label htmlFor={`${formId}-reason`} className="block text-sm font-medium">
              What looks wrong?
            </label>
            <textarea
              id={`${formId}-reason`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              maxLength={2000}
              required
              className="w-full rounded-md border border-muted bg-white p-2 text-sm"
            />
            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={reportState === "sending"}
                className="rounded-md bg-lake px-3 py-1.5 text-sm font-medium text-white disabled:opacity-70"
              >
                {reportState === "sending" ? "Sending…" : "Send report"}
              </button>
              {reportState === "failed" && (
                <span className="text-sm text-alert" role="alert">
                  Couldn&apos;t send. Please try again.
                </span>
              )}
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

function Thumb({ down = false }: { down?: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={down ? { transform: "rotate(180deg)" } : undefined}>
      <path d="M7 10v11H3V10h4zm0 0 4-8a3 3 0 0 1 3 3v4h5.5a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 18.1 21H7" />
    </svg>
  );
}
