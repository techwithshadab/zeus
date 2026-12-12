import { render } from "@testing-library/react";
import axe from "axe-core";
import { expect } from "vitest";
import { SiteHeader } from "@/components/SiteHeader";
import { UnofficialBanner } from "@/components/UnofficialBanner";

/** Render a page inside the same chrome as app/layout.tsx (minus <html>/<body>). */
export function renderPage(page: React.ReactNode) {
  return render(
    <>
      <a href="#main" className="sr-only">Skip to content</a>
      <div id="emergency-root" />
      <UnofficialBanner />
      <SiteHeader />
      {page}
      <footer>Zeus · Unofficial, independent, free.</footer>
    </>,
  );
}

/**
 * Run axe-core (WCAG 2.0/2.1 A + AA rules) against the document.
 * `color-contrast` needs real layout, which jsdom lacks; the palette is checked
 * numerically in tests/unit/contrast.test.ts instead.
 */
export async function expectNoAxeViolations(context: Element = document.body) {
  const results = await axe.run(context, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"] },
    rules: { "color-contrast": { enabled: false } },
  });
  const summary = results.violations.map(
    (v) => `${v.id} (${v.impact}): ${v.help}\n  ${v.nodes.map((n) => n.target.join(" ")).join("\n  ")}`,
  );
  expect(summary, summary.join("\n\n")).toEqual([]);
}
