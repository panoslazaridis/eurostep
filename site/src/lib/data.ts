/** Build-time readers for data/exports/*.json — the site's only data source. */
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const EXPORTS = join(import.meta.dirname, "..", "..", "..", "data", "exports");

export interface Valuation {
  date: string;
  value_eur: number;
  low: number;
  high: number;
  model_version: string;
}

export interface SeasonStats {
  season_id: string;
  competition: "E" | "U" | "N";
  label: string;
  start_year: number;
  team_id: string | null;
  team: string | null;
  source: "euroleague" | "nba";
  games: number | null;
  games_started: number | null;
  minutes: number | null;
  totals: Record<string, number>;
  per_game: Record<string, number>;
  per36: Record<string, number>;
  fg2_pct?: number;
  fg3_pct?: number;
  ft_pct?: number;
}

export interface Movement {
  player_id: string;
  player: string | null;
  date: string;
  season_id: string | null;
  type: "transfer" | "arrival" | "departure";
  status: "confirmed_roster" | "reported" | "rumour";
  from_team_id: string | null;
  from: string | null;
  to_team_id: string | null;
  to: string | null;
  low_confidence: boolean;
  fee_eur: number | null;
  salary_eur: number | null;
  contract_years: number | null;
  source_url: string | null;
}

export interface Availability {
  as_of: string;
  status: "out" | "questionable" | "available";
  provenance: string;
  source_url: string;
  source_outlet: string | null;
  round: number | null;
  season_id?: string | null;
}

export interface ContractInfo {
  contract_end_year: number;
  announced_on: string | null;
  provenance: string;
  source_url: string;
  source_outlet: string | null;
  confidence: number;
}

export interface Claim {
  claim_type: string;
  summary: string;
  status: string;
  source_outlet: string;
  source_url: string;
  published_at: string | null;
  confidence: number;
  trending?: boolean;
  player_id?: string;
  player?: string | null;
}

export interface Player {
  id: string;
  name: string;
  birth_date: string | null;
  country: string | null;
  position: string | null;
  height_cm: number | null;
  team_id: string | null;
  team: string | null;
  seasons: SeasonStats[];
  movements: Movement[];
  valuation: Valuation | null;
  valuation_history: Valuation[];
  availability?: Availability | null;
  contract?: ContractInfo | null;
  claims?: Claim[];
}

export interface PlayerIndexEntry {
  id: string;
  name: string;
  team_id: string | null;
  team: string | null;
  position: string | null;
  country: string | null;
  valuation: Valuation | null;
}

export interface Team {
  id: string;
  name: string;
  short_code: string | null;
  season_ids: string[];
  roster: Array<{
    id: string;
    name: string;
    position: string | null;
    country: string | null;
    birth_date: string | null;
    valuation: Valuation | null;
  }>;
  roster_source: string;
  movements: Movement[];
}

export interface Season {
  season_id: string;
  competition: string;
  start_year: number;
  label: string;
}

export interface CompetitionSeason {
  season_id: string;
  competition: string;
  label: string;
  standings_round: number | null;
  standings: Array<{
    position: number;
    group: string;
    team_id: string;
    team: string;
    games: number;
    wins: number;
    losses: number;
    points_for: number;
    points_against: number;
  }>;
  leaders: Record<
    string,
    Array<{ player_id: string; player: string; team_id: string; team: string; value: number; games: number }>
  >;
  games?: Game[];
}

export interface TeamValue {
  id: string;
  name: string;
  short_code: string | null;
  competitions: string[];
  roster_size: number;
  valued_players: number;
  roster_value_eur: number;
  roster_value_low: number;
  roster_value_high: number;
}

export interface Game {
  season_id: string;
  gamecode: number;
  round: number | null;
  utc_date: string | null;
  home_team_id: string | null;
  home: string | null;
  away_team_id: string | null;
  away: string | null;
  home_score: number | null;
  away_score: number | null;
  played: boolean;
}

function read<T>(...parts: string[]): T {
  return JSON.parse(readFileSync(join(EXPORTS, ...parts), "utf-8")) as T;
}

export const getPlayerIndex = () => read<PlayerIndexEntry[]>("index", "players.json");
export const getTeamIndex = () =>
  read<Array<{ id: string; name: string; short_code: string | null }>>("index", "teams.json");
export const getPlayer = (id: string) => read<Player>("players", `${id}.json`);
export const getTeam = (id: string) => read<Team>("teams", `${id}.json`);
export const getSeasons = () => read<Season[]>("seasons.json");
export const getCompetitionSeason = (comp: string, seasonId: string) =>
  read<CompetitionSeason>("competitions", comp, `${seasonId}.json`);
export const getMovements = () => read<Movement[]>("movements.json");
export const getRecentGames = () => read<Game[]>("games_recent.json");
export const getTeamsByValue = () => {
  try {
    return read<TeamValue[]>("teams_value.json");
  } catch {
    return [] as TeamValue[];
  }
};
export type MarketEntry = PlayerIndexEntry & { change_90d_pct: number | null };

export const getMarket = () =>
  read<{
    values: MarketEntry[];
    risers: MarketEntry[];
    fallers: MarketEntry[];
    trending?: Claim[];
  }>("market.json");

export const getAvailability = () => {
  try {
    return read<
      Array<{
        player_id: string;
        player: string | null;
        team_id: string | null;
        team: string | null;
        status: string;
        as_of: string;
        round: number | null;
        provenance: string;
        source_url: string;
        source_outlet: string | null;
      }>
    >("availability.json");
  } catch {
    return [];
  }
};

export const getFfp = () => {
  try {
    return read<{
      as_of: string;
      provenance: string;
      summary: string;
      figures: Array<{
        label: string;
        value_eur: number;
        season: string;
        source_url: string;
        note?: string;
      }>;
      notes: string[];
    }>("ffp.json");
  } catch {
    return null;
  }
};

export const listCompetitionSeasonIds = (comp: string): string[] =>
  readdirSync(join(EXPORTS, "competitions", comp))
    .filter((f) => f.endsWith(".json"))
    .map((f) => f.replace(".json", ""))
    .sort()
    .reverse();

/** "€1.2M–1.6M" — bands only, never a false-precision point value. */
export function formatBand(v: Valuation | null): string | null {
  if (!v) return null;
  const fmt = (n: number) =>
    n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(/\.0$/, "")}M` : `${Math.round(n / 1000)}k`;
  return `€${fmt(v.low)}–${fmt(v.high)}`;
}

/** % change of the latest value vs the closest valuation at least 90 days
 * older (same rule as the export's risers/fallers). Null until enough
 * history exists. */
export function trend90(history: Valuation[]): number | null {
  if (history.length < 2) return null;
  const latest = history[history.length - 1]!;
  const cutoff = new Date(new Date(latest.date).getTime() - 90 * 24 * 60 * 60 * 1000)
    .toISOString()
    .slice(0, 10);
  const past = [...history].reverse().find((v) => v.date <= cutoff);
  if (!past || past.value_eur <= 0) return null;
  return Math.round(((latest.value_eur - past.value_eur) / past.value_eur) * 1000) / 10;
}

export function age(birthDate: string | null): number | null {
  if (!birthDate) return null;
  const born = new Date(birthDate);
  const now = new Date();
  let years = now.getFullYear() - born.getFullYear();
  const beforeBirthday =
    now.getMonth() < born.getMonth() ||
    (now.getMonth() === born.getMonth() && now.getDate() < born.getDate());
  return beforeBirthday ? years - 1 : years;
}

/** "SMITH, JOHN" (feed format) -> "John Smith".
    Vowel-less short tokens stay uppercase (TJ, CJ, PJ...). */
export function displayName(feedName: string): string {
  const title = (s: string) =>
    s
      .split(/\s+/)
      .map((word) => {
        const bare = word.replace(/\./g, "");
        if (/^(II|III|IV|VII?I?)$/i.test(bare)) return word.toUpperCase();
        if (word.length <= 3 && !/[AEIOUY]/i.test(bare)) return word.toUpperCase();
        return word.toLowerCase().replace(/(^|[\s\-'])\p{L}/gu, (c) => c.toUpperCase());
      })
      .join(" ");
  const [last, first] = feedName.split(", ");
  return first ? `${title(first)} ${title(last)}` : title(feedName);
}

export const COMPETITION_NAMES: Record<string, string> = {
  E: "EuroLeague",
  U: "EuroCup",
  N: "NBA",
};
