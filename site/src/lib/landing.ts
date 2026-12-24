/** Shared landing-preview data. Both preview routes read this. */
import {
  getMarket,
  getMovements,
  getPlayerIndex,
  getRecentGames,
  getTeamsByValue,
  type Game,
  type Movement,
} from "./exports.ts";

export type LandingPlayer = {
  id: string;
  name: string;
  team: string | null;
  team_id: string | null;
  position: string | null;
  valuation: { low: number; high: number; value_eur: number; date: string; model_version: string } | null;
  change_90d_pct: number | null;
  change_90d_date: string | null;
};

export function marketBoard(): { valuable: LandingPlayer[]; risers: LandingPlayer[]; fallers: LandingPlayer[] } {
  const market = getMarket();
  const row = (player: (typeof market.values)[number]): LandingPlayer => ({
    id: player.id,
    name: player.name,
    team: player.team,
    team_id: player.team_id,
    position: player.position,
    valuation: player.valuation,
    change_90d_pct: player.change_90d_pct,
    change_90d_date: player.change_90d_date ?? null,
  });
  return {
    valuable: market.values.slice(0, 8).map(row),
    risers: market.risers.slice(0, 5).map(row),
    fallers: market.fallers.slice(0, 5).map(row),
  };
}

export function movesThatMatter(limit = 5): Array<Movement & { value_eur: number | null; band: { low: number; high: number; value_eur: number; date: string; model_version: string } | null }> {
  const values = new Map(getPlayerIndex().map((player) => [player.id, player.valuation]));
  const seen = new Set<string>();
  const ranked = [...getMovements()].sort((a, b) => {
    const dest = Number(Boolean(b.to_team_id)) - Number(Boolean(a.to_team_id));
    if (dest) return dest;
    const value = (values.get(b.player_id)?.value_eur ?? 0) - (values.get(a.player_id)?.value_eur ?? 0);
    if (value) return value;
    return b.date.localeCompare(a.date);
  });
  const picked = [];
  for (const move of ranked) {
    if (seen.has(move.player_id)) continue;
    seen.add(move.player_id);
    const valuation = values.get(move.player_id) ?? null;
    picked.push({ ...move, value_eur: valuation?.value_eur ?? null, band: valuation });
    if (picked.length === limit) break;
  }
  return picked;
}

export function latestMoves(limit = 5) {
  const values = new Map(getPlayerIndex().map((player) => [player.id, player.valuation]));
  return getMovements().slice(0, limit).map((move) => ({
    ...move,
    band: values.get(move.player_id) ?? null,
  }));
}

export function clubsByValue(limit = 5) {
  return getTeamsByValue().slice(0, limit);
}

export function landingGames(): { today: Game[]; results: Game[] } {
  const games = getRecentGames();
  const today = new Date().toISOString().slice(0, 10);
  return {
    today: games.filter((game) => !game.played && (game.utc_date ?? "").slice(0, 10) === today),
    results: games.filter((game) => game.played).slice(0, 6),
  };
}
