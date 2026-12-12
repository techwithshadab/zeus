"use client";

import { useId, useState } from "react";
import type { Checklist } from "@/lib/api/types";
import { PanelShell } from "./PanelShell";

/** Checklist with local tick-off state. `citationNumber` maps a citation id to its footnote number. */
export function ChecklistPanel({ data, citationNumber }: { data: Checklist; citationNumber?: (id: string) => number | undefined }) {
  const base = useId();
  const [done, setDone] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(data.items.map((i) => [i.id, Boolean(i.done)])),
  );
  const count = Object.values(done).filter(Boolean).length;

  return (
    <PanelShell title={data.title} subtitle={`${count} of ${data.items.length} done`}>
      <ul className="space-y-2">
        {data.items.map((item) => {
          const id = `${base}-${item.id}`;
          const nums = (item.citation_ids ?? []).map((c) => citationNumber?.(c)).filter((n): n is number => n !== undefined);
          return (
            <li key={item.id} className="flex gap-3">
              <input
                id={id}
                type="checkbox"
                checked={done[item.id] ?? false}
                onChange={(e) => setDone((d) => ({ ...d, [item.id]: e.target.checked }))}
                className="mt-1 h-4 w-4 shrink-0 accent-brick"
              />
              <label htmlFor={id} className="min-w-0">
                <span className={done[item.id] ? "text-muted line-through" : ""}>{item.text}</span>
                {nums.length > 0 && (
                  <span className="text-xs text-muted"> (source {nums.map((n) => `[${n}]`).join(" ")})</span>
                )}
                {item.detail && <span className="block text-xs text-muted">{item.detail}</span>}
              </label>
            </li>
          );
        })}
      </ul>
    </PanelShell>
  );
}
