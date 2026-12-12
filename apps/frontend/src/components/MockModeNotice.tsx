/** Shown on every page when the app is serving fixtures instead of the API. */
export function MockModeNotice() {
  return (
    <aside aria-label="Demo mode" className="w-full bg-gold px-3 py-1.5 text-center text-[13px] font-semibold text-ink">
      Demo mode · sample data with made-up addresses · not real figures
    </aside>
  );
}
