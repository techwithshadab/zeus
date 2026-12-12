import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

/** WCAG 2.1 contrast for the palette in globals.css (axe can't compute contrast in jsdom). */
const css = readFileSync(new URL("../../src/app/globals.css", import.meta.url), "utf8");
const token = (name: string): string => {
  const m = css.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6});`));
  if (!m) throw new Error(`missing token ${name}`);
  return m[1];
};

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}

const WHITE = "#ffffff";

// [foreground, background] pairs used for normal-size text.
const PAIRS: [string, string, string][] = [
  ["ink on bg", token("ink"), token("bg")],
  ["ink on paper", token("ink"), token("paper")],
  ["soft on bg", token("soft"), token("bg")],
  ["soft on paper", token("soft"), token("paper")],
  ["soft on white", token("soft"), WHITE],
  ["soft on sky2", token("soft"), token("sky2")],
  ["accent link on white", token("accent"), WHITE],
  ["accent on paper", token("accent"), token("paper")],
  ["accent on sky2 (bolt label)", token("accent"), token("sky2")],
  ["ink on sky2 (bolt text)", token("ink"), token("sky2")],
  ["white on ink (dark pills)", WHITE, token("ink")],
  ["white on accent (your messages)", WHITE, token("accent")],
  ["ink on gold (demo strip)", token("ink"), token("gold")],
  ["gold on night (dark band)", token("gold"), token("night")],
  ["gold on night2", token("gold"), token("night2")],
  ["night-soft on night2", token("night-soft"), token("night2")],
  ["bg on night", token("bg"), token("night")],
  ["goldtx on white", token("goldtx"), WHITE],
  ["low level on paper", token("low"), token("paper")],
  ["moderate level on paper", token("mod"), token("paper")],
  ["high level on paper", token("high"), token("paper")],
  ["ok on white", token("ok"), WHITE],
  ["mod on warn bg (degraded banner)", token("mod"), token("warn-bg")],
  ["white on high (emergency, mic on)", WHITE, token("high")],
  ["white on soft (disabled button)", WHITE, token("soft")],
  ["soft on seg", token("soft"), token("seg")],
  ["ink on seg (AI-generated chip, active nav)", token("ink"), token("seg")],
  ["goldtx on white (averages label)", token("goldtx"), WHITE],
];

describe("palette contrast (WCAG AA, 4.5:1)", () => {
  it.each(PAIRS)("%s", (_name, fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });
});
