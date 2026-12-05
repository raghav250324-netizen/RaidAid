// Readability rules the UI must keep: text colours reach 4.5:1 contrast on every surface, and nothing is smaller
// than 12px. The colours come from src/styles/tokens.css; the sizes are found by reading every component source.
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const SRC = path.resolve(import.meta.dirname, "src");
const tokens = readFileSync(path.join(SRC, "styles", "tokens.css"), "utf8");
const sources = (readdirSync(SRC, { recursive: true }) as string[])
  .filter((f) => f.endsWith(".tsx"))
  .map((f) => [f, readFileSync(path.join(SRC, f), "utf8")] as const);

const token = (name: string) => {
  const m = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`).exec(tokens);
  if (!m) throw new Error(`token --${name} not found`);
  return m[1];
};

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const TEXT_COLOURS = [
  "text",
  "text-muted",
  "action",
  "success",
  "warning",
  "danger",
  "agent-scout",
  "agent-strategist",
  "agent-optimizer",
  "agent-critic",
];
const SURFACES = ["bg", "surface", "raised"];

describe("readability", () => {
  it.each(TEXT_COLOURS)("--%s text has at least 4.5:1 contrast on every surface", (name) => {
    for (const surface of SURFACES)
      expect(contrast(token(name), token(surface))).toBeGreaterThanOrEqual(4.5);
  });

  it("the dark ink on the action colour has at least 4.5:1 contrast", () => {
    expect(contrast(token("action-ink"), token("action"))).toBeGreaterThanOrEqual(4.5);
  });

  it("no component sets text smaller than 12px", () => {
    expect(sources.length).toBeGreaterThan(20);
    const small = sources.flatMap(([file, text]) =>
      [...text.matchAll(/text-\[(\d+(?:\.\d+)?)px\]/g)]
        .filter((m) => Number(m[1]) < 12)
        .map((m) => `${file}: ${m[0]}`),
    );
    expect(small).toEqual([]);
    expect(tokens).toMatch(/--text-xs:\s*12px/);
  });
});
