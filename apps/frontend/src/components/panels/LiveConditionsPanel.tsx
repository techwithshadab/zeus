import type { Condition, ConditionLevel, LiveConditionsResult } from "@/lib/api/types";
import { LEVEL_LABELS, TOPIC_LABELS, formatDate, formatNumber } from "@/lib/format";
import { TrustBadge } from "../TrustBadge";
import { PanelShell } from "./PanelShell";

const TIME_FMT = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "America/Chicago",
});

function formatTime(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : TIME_FMT.format(d);
}

/** Level chip with an icon so colour is never the only signal. */
export function LevelChip({ level }: { level: ConditionLevel }) {
  const icon =
    level === "low" ? (
      <path d="M5 8.2l2 2 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    ) : level === "moderate" ? (
      <path d="M8 1.8 15 14H1z M8 6v3.6M8 11.6v.1" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
    ) : level === "high" ? (
      <path d="M5.3 1.5h5.4l3.8 3.8v5.4l-3.8 3.8H5.3l-3.8-3.8V5.3z M8 4.8v4M8 11.2v.1" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
    ) : (
      <path d="M6 6a2 2 0 1 1 2.5 1.9c-.4.2-.5.5-.5.9v.7M8 11.6v.1" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    );
  return (
    <span className={`level-${level} inline-flex items-center gap-1.5 rounded-full border-[1.5px] border-current px-2.5 py-0.5 text-sm font-bold`}>
      <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
        {level === "low" && <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.6" />}
        {level === "unknown" && <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.6" />}
        {icon}
      </svg>
      {LEVEL_LABELS[level] ?? LEVEL_LABELS.unknown}
      <span className="sr-only"> level</span>
    </span>
  );
}

function ConditionCard({ c }: { c: Condition }) {
  return (
    <li className="rounded-[16px] border border-line bg-paper p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-bold tracking-[0.1em] text-soft uppercase">{TOPIC_LABELS[c.topic] ?? c.topic}</h4>
        <LevelChip level={c.level} />
      </div>
      <p className="mt-2 font-semibold text-ink">{c.headline}</p>
      {c.metric && (
        <p className="mt-1">
          <span className="disp text-4xl tabular-nums">
            {formatNumber(c.metric.value, 1)}
            {c.metric.unit === "%" ? "%" : ""}
          </span>{" "}
          <span className="text-sm text-soft">
            {c.metric.unit !== "%" && `${c.metric.unit} · `}
            {c.metric.name}
          </span>
        </p>
      )}
      <p className="mt-2 text-sm text-soft">{c.summary}</p>
      <div className="mt-3 border-t border-line pt-2 text-xs text-soft">
        <p>Checked {formatTime(c.retrieved_at)}</p>
        <ul className="mt-1 space-y-1">
          {c.sources.map((s) => (
            <li key={s.url + s.title} className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <TrustBadge level={s.trust_level} />
              <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-accent underline">
                {s.title}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
              {s.published_at && <span>published {formatDate(s.published_at)}</span>}
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}

/**
 * Live conditions (radon, air quality, flooding, weather…) for one Community Area.
 * Live sources are always marked degraded/live; retrieval time and sources are always shown.
 */
export function LiveConditionsPanel({ data, headingLevel }: { data: LiveConditionsResult; headingLevel?: 3 | 4 }) {
  return (
    <PanelShell
      title={`Live conditions: ${data.location.community_area_name ?? (data.location.zip ? `ZIP ${data.location.zip}` : "Chicago")}`}
      subtitle="From live agency and web sources, checked just now. Not a guarantee for any one home."
      citations={data.citations}
      headingLevel={headingLevel}
    >
      <ul className="grid gap-3">
        {data.conditions.map((c) => (
          <ConditionCard key={c.topic} c={c} />
        ))}
      </ul>
    </PanelShell>
  );
}
