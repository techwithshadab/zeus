"use client";

import { useEffect, useRef, useState } from "react";
import { deleteMyData } from "@/lib/api/client";
import { STORAGE_KEY } from "./guides/WalkThrough";

type Phase = "idle" | "confirm" | "deleting" | "done" | "failed";

/**
 * "Delete my data" (contracts §7): a confirmation step, then DELETE /v1/me.
 * Also clears this browser's saved walk-through ticks.
 */
export function DeleteMyData() {
  const [phase, setPhase] = useState<Phase>("idle");
  const confirmRef = useRef<HTMLDivElement>(null);
  const doneRef = useRef<HTMLParagraphElement>(null);
  const startRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (phase === "confirm") confirmRef.current?.focus();
    if (phase === "done") doneRef.current?.focus();
  }, [phase]);

  async function confirm() {
    setPhase("deleting");
    try {
      await deleteMyData();
      try {
        localStorage.removeItem(STORAGE_KEY);
      } catch {
        /* storage may be unavailable */
      }
      setPhase("done");
    } catch {
      setPhase("failed");
    }
  }

  if (phase === "done") {
    return (
      <p ref={doneRef} tabIndex={-1} role="status" className="rounded-[12px] bg-sky2 px-4 py-3 text-ink focus:outline-none">
        Your data has been deleted. Your conversations, feedback and reports are gone from Zeus, and this browser&apos;s saved
        checklist was cleared. You can keep using Zeus as a new visitor.
      </p>
    );
  }

  if (phase === "idle") {
    return (
      <button ref={startRef} type="button" className="btn btn-secondary" onClick={() => setPhase("confirm")}>
        Delete my data
      </button>
    );
  }

  return (
    <div
      ref={confirmRef}
      tabIndex={-1}
      role="group"
      aria-labelledby="delete-confirm-title"
      className="card-quiet p-5 focus:outline-none"
    >
      <p id="delete-confirm-title" className="font-semibold text-ink">
        Delete all your Zeus data?
      </p>
      <p className="mt-1 text-[15.5px] text-soft">
        This permanently deletes your conversations, answers, feedback and wrong-answer reports. It can&apos;t be undone.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className="btn btn-danger" disabled={phase === "deleting"} onClick={confirm}>
          {phase === "deleting" ? "Deleting…" : "Yes, delete my data"}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          disabled={phase === "deleting"}
          onClick={() => {
            setPhase("idle");
            setTimeout(() => startRef.current?.focus(), 0);
          }}
        >
          Cancel
        </button>
      </div>
      {phase === "failed" && (
        <p role="alert" className="mt-3 text-sm font-semibold text-high">
          Couldn&apos;t delete your data right now. Please try again in a moment.
        </p>
      )}
    </div>
  );
}
