/** Shown on every page when the app is serving fixtures instead of the API. */
export function MockModeNotice() {
  return (
    <aside aria-label="Demo mode" className="w-full border-b border-warn-ink/30 bg-warn-bg px-4 py-1.5 text-center text-xs text-warn-ink">
      <strong>Demo mode:</strong> answers and records are sample data with made-up addresses, not real City records.
    </aside>
  );
}
