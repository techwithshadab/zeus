"use client";

import { useState } from "react";
import type { HandoffPacket } from "@/lib/api/types";
import { Facts, PanelShell } from "./PanelShell";

export function packetToText(p: HandoffPacket): string {
  const lines = [
    p.title ?? "Handoff Packet",
    "",
    `Who: ${p.party.name}${p.party.kind ? ` (${p.party.kind})` : ""}`,
    p.party.phone ? `Phone: ${p.party.phone}` : "",
    p.party.url ? `Web: ${p.party.url}` : "",
    p.party.hours ? `Hours: ${p.party.hours}` : "",
    p.jurisdiction ? `Jurisdiction: ${p.jurisdiction}` : "",
    p.request_type ? `Request type: ${p.request_type}` : "",
    p.location ? `Location: ${p.location}` : "",
    "",
    `What's going on: ${p.description}`,
    p.already_tried?.length ? `\nAlready tried:\n${p.already_tried.map((t) => `- ${t}`).join("\n")}` : "",
    p.attachments?.length ? `\nBring or attach:\n${p.attachments.map((t) => `- ${t}`).join("\n")}` : "",
    "",
    `What happens next: ${p.what_happens_next}`,
    "",
    "Prepared with Zeus (unofficial, not affiliated with the City of Chicago). AI-generated; check with the office above.",
  ];
  return lines.filter((l, i, a) => !(l === "" && a[i - 1] === "")).join("\n").replace(/\n{3,}/g, "\n\n");
}

/** Escalation with a Handoff Packet the Resident can copy or print. */
export function EscalationPanel({ data }: { data: HandoffPacket }) {
  const [copied, setCopied] = useState<"" | "ok" | "fail">("");
  const tel = data.party.phone?.replace(/[^\d+]/g, "");

  async function copy() {
    try {
      await navigator.clipboard.writeText(packetToText(data));
      setCopied("ok");
    } catch {
      setCopied("fail");
    }
  }

  function print() {
    const root = document.documentElement;
    root.classList.add("printing-packet");
    const cleanup = () => {
      root.classList.remove("printing-packet");
      window.removeEventListener("afterprint", cleanup);
    };
    window.addEventListener("afterprint", cleanup);
    window.print();
  }

  return (
    <PanelShell
      title={data.title ?? "Handoff Packet"}
      subtitle="Who can act on this, and everything they'll need"
      sectionProps={{ "data-print-packet": "" }}
      actions={
        <div className="flex gap-2" data-print-hide="">
          <button type="button" onClick={copy} className="rounded-md border border-lake px-3 py-1.5 text-sm font-medium text-lake hover:bg-lake-light">
            Copy
          </button>
          <button type="button" onClick={print} className="rounded-md border border-lake px-3 py-1.5 text-sm font-medium text-lake hover:bg-lake-light">
            Print
          </button>
        </div>
      }
    >
      <p className="sr-only" aria-live="polite">
        {copied === "ok" ? "Handoff Packet copied." : copied === "fail" ? "Couldn't copy. Select the text instead." : ""}
      </p>
      {copied && (
        <p aria-hidden="true" className="mb-2 text-xs text-muted" data-print-hide="">
          {copied === "ok" ? "Copied." : "Couldn't copy. Select the text instead."}
        </p>
      )}
      <div className="rounded-md bg-lake-light p-3">
        <p className="font-semibold">{data.party.name}</p>
        {data.party.kind && <p className="text-xs text-muted">{data.party.kind}</p>}
        <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {data.party.phone && (
            <a className="text-lake underline" href={`tel:${tel}`}>
              Call {data.party.phone}
            </a>
          )}
          {data.party.url && (
            <a className="text-lake underline" href={data.party.url} target="_blank" rel="noopener noreferrer">
              Website<span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
          {data.party.hours && <span className="text-muted">{data.party.hours}</span>}
        </p>
      </div>
      <div className="mt-3">
        <Facts
          items={[
            ...(data.jurisdiction ? [["Jurisdiction", data.jurisdiction] as [string, string]] : []),
            ...(data.request_type ? [["Request type", data.request_type] as [string, string]] : []),
            ...(data.location ? [["Location", data.location] as [string, string]] : []),
          ]}
        />
      </div>
      <h4 className="mt-4 font-semibold">What&apos;s going on</h4>
      <p>{data.description}</p>
      {data.already_tried && data.already_tried.length > 0 && (
        <>
          <h4 className="mt-4 font-semibold">Already tried</h4>
          <ul className="list-disc pl-5">
            {data.already_tried.map((t) => <li key={t}>{t}</li>)}
          </ul>
        </>
      )}
      {data.attachments && data.attachments.length > 0 && (
        <>
          <h4 className="mt-4 font-semibold">Bring or attach</h4>
          <ul className="list-disc pl-5">
            {data.attachments.map((t) => <li key={t}>{t}</li>)}
          </ul>
        </>
      )}
      <h4 className="mt-4 font-semibold">What happens next</h4>
      <p>{data.what_happens_next}</p>
    </PanelShell>
  );
}
