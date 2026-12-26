/** Build-time rows for player and club search, most valuable players first. */
import { getPlayerIndex, getTeamIndex } from "./exports.ts";
import type { SearchRow } from "./find.ts";
import { displayName, formatBand } from "./format.ts";

export function playerRows(): SearchRow[] {
  return [...getPlayerIndex()]
    .sort((a, b) => (b.valuation?.value_eur ?? 0) - (a.valuation?.value_eur ?? 0))
    .map((player) => [
      `/player/${player.id}/`,
      displayName(player.name),
      [player.team, player.position, formatBand(player.valuation)].filter(Boolean).join(" · "),
    ]);
}

export function searchRows(): SearchRow[] {
  const clubs = getTeamIndex().map((team): SearchRow => [`/team/${team.id}/`, team.name, "Club", team.short_code ?? ""]);
  return [...clubs, ...playerRows()];
}
