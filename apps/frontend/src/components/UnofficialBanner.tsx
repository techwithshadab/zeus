/** Persistent "not the City" banner (architecture §15.10). Rendered on every page. */
export function UnofficialBanner() {
  return (
    <div
      role="note"
      aria-label="Disclaimer"
      className="w-full bg-stone-900 px-4 py-2 text-center text-sm text-stone-100"
    >
      <strong>Unofficial.</strong> Stoop is an independent project and is not affiliated with the
      City of Chicago. Answers are AI-generated — check the linked sources. In an emergency, call{" "}
      <a className="underline" href="tel:911">911</a>.
    </div>
  );
}
