/**
 * Shared calculations after the Phase 3 fixes.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { displayName, formatBand, formatDay, formatSeason } from "../src/lib/format.ts";
import { findRows } from "../src/lib/find.ts";
import { drivingSentence, trend90, valueRankSentence } from "../src/lib/view.ts";

test("displayName reorders a normal feed name", () => {
  assert.equal(displayName("PARRA, JOEL"), "Joel Parra");
});

test("displayName joins a spaced hyphen", () => {
  assert.equal(displayName("ROBINSON - EARL, JEREMIAH"), "Jeremiah Robinson-Earl");
});

test("displayName splits a name with a space before the comma", () => {
  assert.equal(displayName("BAKER II , ROBERT"), "Robert Baker II");
});

test("formatBand keeps one unit and one decimal at both ends", () => {
  const band = (low, high) =>
    formatBand({
      date: "2026-12-21",
      value_eur: low,
      low,
      high,
      model_version: "1.1",
    });
  assert.equal(band(4_000_000, 5_700_000), "€4.0M–5.7M");
  assert.equal(band(885_000, 1_300_000), "€0.9M–1.3M");
});

test("trend90 hides a cross-version comparison and returns the real date", () => {
  const history = [
    { date: "2026-07-29", value_eur: 100, low: 80, high: 120, model_version: "1.0" },
    { date: "2026-12-07", value_eur: 110, low: 90, high: 130, model_version: "1.1" },
    { date: "2026-12-21", value_eur: 121, low: 100, high: 140, model_version: "1.1" },
  ];
  assert.equal(trend90(history), null);
  const sameVersion = [
    { date: "2026-09-01", value_eur: 100, low: 80, high: 120, model_version: "1.1" },
    { date: "2026-12-21", value_eur: 120, low: 100, high: 140, model_version: "1.1" },
  ];
  assert.deepEqual(trend90(sameVersion), { pct: 20, comparedTo: "2026-09-01" });
});

test("trend90 returns null when history is shorter than two points", () => {
  assert.equal(
    trend90([{ date: "2026-12-21", value_eur: 100, low: 80, high: 120, model_version: "1.1" }]),
    null,
  );
});

test("search folds accents both ways, allows one typo, and matches club codes", () => {
  const rows = [
    ["/team/ZAL/", "Zalgiris Kaunas", "Club", "ZAL"],
    ["/player/1/", "Jonas Valančiūnas", "Zalgiris Kaunas · Center"],
    ["/player/2/", "Sasha Vezenkov", "Olympiacos Piraeus · Forward"],
  ];
  const names = (query) => findRows(rows, query).map((row) => row[1]);
  assert.deepEqual(names("Valanciunas"), ["Jonas Valančiūnas"]);
  assert.deepEqual(names("Žalgiris"), ["Zalgiris Kaunas", "Jonas Valančiūnas"]);
  assert.deepEqual(names("Vezenkof"), ["Sasha Vezenkov"]);
  assert.deepEqual(names("vezenkov, sasha"), ["Sasha Vezenkov"]);
  assert.deepEqual(names("zal"), ["Zalgiris Kaunas", "Jonas Valančiūnas"]);
  assert.deepEqual(names("madrid"), []);
  assert.deepEqual(names(" "), []);
});

test("search lists an exact match before a typo match", () => {
  const rows = [
    ["/player/1/", "Tom Davies", "Club A"],
    ["/player/2/", "Ed Davis", "Club B"],
  ];
  assert.deepEqual(findRows(rows, "davis").map((row) => row[1]), ["Ed Davis", "Tom Davies"]);
});

test("value rank sentence uses the club rank and does not invent a percentile", () => {
  assert.equal(
    valueRankSentence({
      valueEur: 500,
      clubName: "Olympiacos",
      clubValues: [500, 400, 300, 200],
      position: "Forward",
      leagueName: "EuroLeague",
      leaguePositionValues: [500, 400, 300, 200],
    }),
    "Most valuable at Olympiacos",
  );
  assert.equal(
    drivingSentence({
      date: "2026-12-21",
      value_eur: 100,
      low: 80,
      high: 120,
      model_version: "1.1",
      factors: { age_factor: 1, blended_production: 2 },
    }),
    "This estimate is based on production, age.",
  );
});

test("season and date labels", () => {
  assert.equal(formatSeason("E2026"), "2026-27");
  assert.equal(formatDay("2026-12-22", 2026), "22 Dec");
  assert.equal(formatDay("2025-12-22", 2026), "22 Dec 2025");
});

test("movement badge says Detected and player page hides an empty NBA section", async () => {
  const { readFile } = await import("node:fs/promises");
  const movement = await readFile(new URL("../src/components/MovementRow.astro", import.meta.url), "utf8");
  const player = await readFile(new URL("../src/pages/player/[id].astro", import.meta.url), "utf8");
  assert.match(movement, /detected: "Detected"/);
  assert.doesNotMatch(movement, /Confirmed/);
  assert.match(player, /nbaSeasons\.length > 0/);
  assert.doesNotMatch(player, /No NBA seasons linked yet/);
  assert.match(player, /Listed country/);
  assert.doesNotMatch(player, /Nationality: \$\{player\.country\}/);
});
