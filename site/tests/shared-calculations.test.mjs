/**
 * Current shared calculations in src/lib/format.ts and src/lib/view.ts.
 * Known-bug cases record today's output. Do not change these expectations
 * during a refactor. Phase 3 may update them when the behaviour is fixed.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { displayName, formatBand } from "../src/lib/format.ts";
import { trend90 } from "../src/lib/view.ts";

test("displayName reorders a normal feed name", () => {
  assert.equal(displayName("PARRA, JOEL"), "Joel Parra");
});

test("KNOWN BUG: displayName keeps a spaced hyphen", () => {
  assert.equal(displayName("ROBINSON - EARL, JEREMIAH"), "Jeremiah Robinson - Earl");
});

test("KNOWN BUG: displayName leaves a trailing space when the feed name has a space before the comma", () => {
  // "BAKER II , ROBERT" still splits on ", ", but the surname keeps a trailing space.
  assert.equal(displayName("BAKER II , ROBERT"), "Robert Baker II ");
});

test("KNOWN BUG: formatBand drops .0 and can mix units in one range", () => {
  const band = (low, high) =>
    formatBand({
      date: "2026-12-21",
      value_eur: low,
      low,
      high,
      model_version: "1.1",
    });
  assert.equal(band(4_000_000, 5_700_000), "€4M–5.7M");
  assert.equal(band(885_000, 1_300_000), "€885k–1.3M");
});

test("KNOWN BUG: trend90 compares across model versions and ignores the 90-day label", () => {
  const history = [
    { date: "2026-07-29", value_eur: 100, low: 80, high: 120, model_version: "1.0" },
    { date: "2026-12-07", value_eur: 110, low: 90, high: 130, model_version: "1.1" },
    { date: "2026-12-21", value_eur: 121, low: 100, high: 140, model_version: "1.1" },
  ];
  // Closest point at least 90 days before 2026-12-21 is 2026-07-29, model 1.0.
  // Market export would return null because the model versions differ.
  assert.equal(trend90(history), 21);
});

test("trend90 returns null when history is shorter than two points", () => {
  assert.equal(
    trend90([{ date: "2026-12-21", value_eur: 100, low: 80, high: 120, model_version: "1.1" }]),
    null,
  );
});
