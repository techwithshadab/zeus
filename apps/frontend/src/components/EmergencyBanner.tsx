"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { EmergencyEventData } from "@/lib/api/types";

/**
 * Rendered above everything else as soon as an `emergency` event arrives.
 * Text comes from pre-written, human-reviewed strings on the server (T1); never edited here.
 */
export function EmergencyBanner({ emergency }: { emergency: EmergencyEventData }) {
  const ref = useRef<HTMLDivElement>(null);
  // Only ever rendered client-side after a stream event, so reading the DOM here is safe.
  const [root] = useState<HTMLElement | null>(() =>
    typeof document === "undefined" ? null : document.getElementById("emergency-root"),
  );
  useEffect(() => {
    ref.current?.focus();
  }, [emergency, root]);
  const tel = emergency.route.phone.replace(/[^\d+]/g, "");
  const banner = (
    <section aria-label="Emergency">
    <div
      ref={ref}
      role="alert"
      tabIndex={-1}
      className="w-full bg-alert px-4 py-4 text-white shadow-lg focus:outline-none focus-visible:outline-white"
    >
      <div className="mx-auto flex max-w-6xl flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-base font-semibold sm:text-lg">{emergency.message}</p>
        <div className="flex shrink-0 flex-wrap items-center gap-3">
          <a href={`tel:${tel}`} className="rounded-md bg-white px-5 py-3 text-lg font-bold text-alert hover:underline">
            Call {emergency.route.phone}
          </a>
          {emergency.route.url && (
            <a href={emergency.route.url} target="_blank" rel="noopener noreferrer" className="text-sm text-white underline">
              {emergency.route.name}: more info<span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
        </div>
      </div>
    </div>
    </section>
  );
  // Portal to the very top of <body> (above the Unofficial banner and header) when available.
  return root ? createPortal(banner, root) : banner;
}
