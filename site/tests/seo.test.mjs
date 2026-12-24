import assert from "node:assert/strict";
import test from "node:test";
import { canonicalPath, documentTitle, playerIsThin, playerPageTitle } from "../src/lib/seo.ts";

test("document titles end with the site name", () => {
  assert.equal(
    documentTitle("Sasha Vezenkov market value, stats and transfers"),
    "Sasha Vezenkov market value, stats and transfers | Basket Index",
  );
});

test("a shared player name keeps the title unique", () => {
  assert.equal(playerPageTitle("Sasha Vezenkov", "Olympiacos Piraeus", false), "Sasha Vezenkov market value, stats and transfers");
  assert.equal(
    playerPageTitle("Chris Johnson", "Cedevita Zagreb", true),
    "Chris Johnson · Cedevita Zagreb market value, stats and transfers",
  );
});

test("canonical paths use a trailing slash", () => {
  assert.equal(canonicalPath("/"), "/");
  assert.equal(canonicalPath("/player/003469"), "/player/003469/");
  assert.equal(canonicalPath("/404.html"), "/404/");
});

test("a player page is thin only when value, seasons, moves, and rumours are all missing", () => {
  assert.equal(playerIsThin({ valuation: null, seasons: [], movements: [], claims: [] }), true);
  assert.equal(
    playerIsThin({
      valuation: null,
      seasons: [{ season_id: "E2024" }],
      movements: [],
      claims: [],
    }),
    false,
  );
});
