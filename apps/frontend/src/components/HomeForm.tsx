"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AddressCombobox, shortAddress } from "./AddressCombobox";
import { JOURNEYS, type Journey, type LocationCandidate } from "@/lib/api/types";
import { JOURNEY_META } from "@/lib/journeys";

export function workspaceHref(journey: Journey, text: string, selected: LocationCandidate | null): string {
  const params = new URLSearchParams();
  if (selected) {
    params.set("address_id", selected.address_id);
    params.set("address", shortAddress(selected));
  }
  const q = text.trim();
  if (q && !(selected && q === shortAddress(selected))) params.set("q", q);
  else if (selected) params.set("q", `Tell me about ${shortAddress(selected)}`);
  const qs = params.toString();
  return `/journeys/${journey}${qs ? `?${qs}` : ""}`;
}

/**
 * The home page's one primary action: ask about an address, ZIP, neighborhood or anything
 * else (addresses resolve as you type), pick who you are, and go to the chat workspace.
 */
export function HomeForm() {
  const router = useRouter();
  const [text, setText] = useState("");
  const [selected, setSelected] = useState<LocationCandidate | null>(null);
  const [journey, setJourney] = useState<Journey | null>(null);
  const [error, setError] = useState("");

  function submit() {
    if (!journey) {
      setError("Choose what brings you here, so Zeus can guide you.");
      document.getElementById(`journey-${JOURNEYS[0]}`)?.focus();
      return;
    }
    setError("");
    router.push(workspaceHref(journey, text, selected));
  }

  return (
    <form
      aria-label="Ask Zeus"
      className="card p-4 sm:p-6"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <AddressCombobox
        label="Ask about an address, ZIP or neighborhood"
        placeholder="e.g. 4821 N Example Ave, or “Who do I call about no heat?”"
        value={text}
        onChange={setText}
        selected={selected}
        onSelect={setSelected}
        onSubmit={submit}
        endSlot={
          <button type="submit" className="btn btn-primary min-h-12 shrink-0 px-6">
            Ask Zeus
          </button>
        }
      />
      {selected && (
        <p className="mt-2 text-sm text-ink">
          <span className="font-semibold">Property:</span> {shortAddress(selected)} · {selected.community_area.name} · Ward{" "}
          {selected.ward}
        </p>
      )}

      <fieldset className="mt-4" aria-describedby={error ? "journey-error" : undefined}>
        <legend className="mb-2 text-[15px] font-semibold text-ink">What brings you here?</legend>
        <div className="flex flex-wrap gap-2">
          {JOURNEYS.map((id) => (
            <label key={id} htmlFor={`journey-${id}`} className="chip">
              <input
                id={`journey-${id}`}
                type="radio"
                name="journey"
                value={id}
                checked={journey === id}
                onChange={() => {
                  setJourney(id);
                  setError("");
                }}
                className="sr-only"
              />
              {JOURNEY_META[id].chip}
            </label>
          ))}
        </div>
        {error && (
          <p id="journey-error" role="alert" className="mt-2 text-sm font-semibold text-high">
            {error}
          </p>
        )}
      </fieldset>
    </form>
  );
}
