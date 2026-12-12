import type { TrustLevel } from "@/lib/api/types";
import { TRUST_LABELS } from "@/lib/format";

const STYLES: Record<TrustLevel, string> = {
  official: "border-accent text-accent bg-sky2",
  vetted: "border-ok text-ok bg-paper",
  news: "border-soft text-soft bg-paper",
  web: "border-mod text-mod bg-warn-bg",
};

/** Source Trust Level label (architecture §17). */
export function TrustBadge({ level }: { level: TrustLevel }) {
  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 text-xs font-medium ${STYLES[level] ?? STYLES.web}`}>
      {TRUST_LABELS[level] ?? TRUST_LABELS.web}
    </span>
  );
}
