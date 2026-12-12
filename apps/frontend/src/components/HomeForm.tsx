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

/** Home: address/question box with resolve-as-you-type, then pick a Journey. */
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
      className="mt-8"
      aria-label="Ask Zeus"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <AddressCombobox
        label="An address or a question"
        placeholder="e.g. 4821 N Example Ave, or “Who do I call about no heat?”"
        value={text}
        onChange={setText}
        selected={selected}
        onSelect={setSelected}
        onSubmit={submit}
      />
      {selected && (
        <p className="mt-1 text-sm text-ink">
          <span className="font-medium">Property:</span> {shortAddress(selected)} · {selected.community_area.name} · Ward{" "}
          {selected.ward}
        </p>
      )}

      <fieldset className="mt-8" aria-describedby={error ? "journey-error" : undefined}>
        <legend className="text-xl font-semibold">What brings you here?</legend>
        <p className="mt-1 text-sm text-muted">Pick a Journey. You can switch later.</p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {JOURNEYS.map((id) => {
            const j = JOURNEY_META[id];
            const checked = journey === id;
            return (
              <label
                key={id}
                htmlFor={`journey-${id}`}
                className={`flex cursor-pointer gap-3 rounded-lg border bg-white p-4 has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-lake ${
                  checked ? "border-brick ring-2 ring-brick" : "border-line hover:border-muted"
                }`}
              >
                <input
                  id={`journey-${id}`}
                  type="radio"
                  name="journey"
                  value={id}
                  checked={checked}
                  onChange={() => {
                    setJourney(id);
                    setError("");
                  }}
                  className="mt-1 h-4 w-4 accent-brick"
                />
                <span>
                  <span className="block font-medium text-ink">{j.title}</span>
                  <span className="mt-1 block text-sm text-muted">{j.blurb}</span>
                </span>
              </label>
            );
          })}
        </div>
        {error && (
          <p id="journey-error" role="alert" className="mt-2 text-sm font-medium text-alert">
            {error}
          </p>
        )}
      </fieldset>

      <button type="submit" className="mt-6 w-full rounded-md bg-brick px-6 py-3 font-medium text-white hover:bg-brick-dark sm:w-auto">
        Start
      </button>
    </form>
  );
}
