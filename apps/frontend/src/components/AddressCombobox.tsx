"use client";

import { useEffect, useId, useRef, useState } from "react";
import { resolveLocation } from "@/lib/api/client";
import type { LocationCandidate, ResolveStatus } from "@/lib/api/types";

/** Looks like the start of a street address ("4821 N Ex…"), not a free-text question. */
export function looksLikeAddress(q: string): boolean {
  const t = q.trim();
  return /^\d{1,5}\s+\p{L}/u.test(t) && t.length >= 6 && t.split(/\s+/).length <= 7;
}

export function shortAddress(c: LocationCandidate): string {
  const street = c.normalized_address.split(",")[0];
  return street.toLowerCase().replace(/\b\w/g, (m) => m.toUpperCase()).replace(/\b(N|S|E|W)\b/gi, (m) => m.toUpperCase());
}

interface Props {
  id?: string;
  label: string;
  placeholder?: string;
  value: string;
  onChange: (v: string) => void;
  selected: LocationCandidate | null;
  onSelect: (c: LocationCandidate | null) => void;
  /** Called on Enter when the list is closed. */
  onSubmit?: () => void;
  hideLabel?: boolean;
  /** Rendered beside the input (e.g. a submit button). */
  endSlot?: React.ReactNode;
  /** Open the candidate list above the input (for a composer pinned to the bottom). */
  listAbove?: boolean;
  autoFocus?: boolean;
  labelClassName?: string;
}

const STATUS_TEXT: Record<Exclude<ResolveStatus, "resolved">, string> = {
  ambiguous: "Several places match. Pick the right one.",
  not_found: "We couldn't find that address in Chicago. Check the number and street, or just ask your question.",
  outside_chicago: "That address looks like it's outside Chicago. Zeus only covers the City of Chicago for now.",
};

/**
 * Address box with resolve-as-you-type and an ARIA 1.2 combobox/listbox candidate picker.
 * Free-text questions are allowed too: lookups only start once the text looks like an address.
 */
export function AddressCombobox({
  id, label, placeholder, value, onChange, selected, onSelect, onSubmit, hideLabel, endSlot, listAbove, autoFocus, labelClassName,
}: Props) {
  const autoId = useId();
  const inputId = id ?? `${autoId}-input`;
  const listId = `${autoId}-list`;
  const hintId = `${autoId}-hint`;
  const [candidates, setCandidates] = useState<LocationCandidate[]>([]);
  const [status, setStatus] = useState<ResolveStatus | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [loading, setLoading] = useState(false);
  const skipNext = useRef(false);

  useEffect(() => {
    if (skipNext.current) {
      skipNext.current = false;
      return;
    }
    if (!looksLikeAddress(value)) {
      setCandidates([]);
      setStatus(null);
      setOpen(false);
      return;
    }
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await resolveLocation(value, ctrl.signal);
        setStatus(res.status);
        setCandidates(res.candidates);
        setOpen(res.candidates.length > 0);
        setActive(-1);
      } catch (e) {
        if ((e as Error).name !== "AbortError") {
          setStatus(null);
          setCandidates([]);
        }
      } finally {
        if (!ctrl.signal.aborted) setLoading(false);
      }
    }, 300);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [value]);

  function choose(c: LocationCandidate) {
    skipNext.current = true;
    onSelect(c);
    onChange(shortAddress(c));
    setOpen(false);
    setActive(-1);
    setStatus("resolved");
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (open && candidates.length) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setActive((a) => (a + 1) % candidates.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setActive((a) => (a <= 0 ? candidates.length - 1 : a - 1));
        return;
      }
      if (e.key === "Enter" && active >= 0) {
        e.preventDefault();
        choose(candidates[active]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        return;
      }
    } else if (e.key === "ArrowDown" && candidates.length) {
      e.preventDefault();
      setOpen(true);
      return;
    }
    if (e.key === "Enter" && onSubmit) {
      e.preventDefault();
      onSubmit();
    }
  }

  const message =
    loading ? "Looking up addresses…"
    : status && status !== "resolved" ? STATUS_TEXT[status]
    : open && candidates.length ? `${candidates.length} match${candidates.length === 1 ? "" : "es"}. Use the arrow keys to choose.`
    : "";

  return (
    <div className="relative">
      <label htmlFor={inputId} className={hideLabel ? "sr-only" : (labelClassName ?? "mb-2 block text-[15px] font-semibold text-ink")}>
        {label}
      </label>
      <div className="relative flex flex-col gap-2 sm:flex-row">
      <input
        id={inputId}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        aria-describedby={hintId}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          if (selected) onSelect(null);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        autoFocus={autoFocus}
        className="field min-w-0 flex-1"
      />
      {endSlot}
      <ul
        id={listId}
        role="listbox"
        aria-label="Matching addresses"
        hidden={!open}
        className={`absolute left-0 z-30 max-h-72 w-full overflow-auto rounded-[12px] border border-hair bg-white py-1 shadow-[var(--shadow-float)] ${
          listAbove ? "bottom-full mb-2" : "top-full mt-2"
        }`}
      >
        {candidates.map((c, i) => (
          <li
            key={c.address_id}
            id={`${listId}-${i}`}
            role="option"
            aria-selected={i === active}
            onMouseDown={(e) => {
              e.preventDefault();
              choose(c);
            }}
            className={`cursor-pointer px-4 py-2 text-[15px] ${i === active ? "bg-sky2" : "hover:bg-bg"}`}
          >
            <span className="font-medium text-ink">{shortAddress(c)}</span>
            <span className="block text-soft">
              {c.community_area.name} · Ward {c.ward}
            </span>
          </li>
        ))}
      </ul>
      </div>
      <p id={hintId} className={`text-sm text-soft ${message ? "mt-2" : ""}`} aria-live="polite">
        {message}
      </p>
    </div>
  );
}
