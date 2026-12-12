import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

/** WCAG 2.1 contrast for the palette in globals.css (axe can't compute contrast in jsdom). */
const css = readFileSync(new URL("../../src/app/globals.css", import.meta.url), "utf8");
const token = (name: string): string => {
  const m = css.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`));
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
  ["ink on limestone", token("ink"), token("limestone")],
  ["muted on limestone", token("muted"), token("limestone")],
  ["muted on white", token("muted"), WHITE],
  ["lake link on white", token("lake"), WHITE],
  ["lake on lake-light", token("lake"), token("lake-light")],
  ["muted on lake-light", token("muted"), token("lake-light")],
  ["white on brick (buttons)", WHITE, token("brick")],
  ["white on brick-dark", WHITE, token("brick-dark")],
  ["brick-dark heading on limestone", token("brick-dark"), token("limestone")],
  ["warn ink on warn bg", token("warn-ink"), token("warn-bg")],
  ["white on alert (emergency)", WHITE, token("alert")],
  ["alert text on white", token("alert"), WHITE],
  ["alert text on limestone", token("alert"), token("limestone")],
  ["ok text on white", token("ok"), WHITE],
  ["white on ok", WHITE, token("ok")],
  ["white on lake (your messages)", WHITE, token("lake")],
  ["white on muted (disabled button)", WHITE, token("muted")],
];

describe("palette contrast (WCAG AA, 4.5:1)", () => {
  it.each(PAIRS)("%s", (_name, fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });
});
