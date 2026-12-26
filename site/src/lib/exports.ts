/** Build-time readers for data/exports/*.json — the site's only data source. */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const ROOT = join(import.meta.dirname, "..", "..", "..");
const EXPORTS = join(ROOT, "data", "exports");
const HEALTH_MD = join(ROOT, "HEALTH.md");
const FRESHNESS_JSON = join(EXPORTS, "meta", "freshness.json");

interface ValuationInputsSummary {
  age: number | null;
  position: string | null;
  nba_career_minutes: number | null;
  seasons: Array<{
    season_id: string;
    competition: string;
    pir_per36: number | null;
    minutes: number | null;
    minutes_share: number | null;
  }>;
}

export interface Valuation {
  date: string;
  value_eur: number;
  low: number;
  high: number;
  model_version: string;
  provenance?: string;
  /** Factor breakdown from the model run (when present in DB). */
  factors?: Record<string, unknown>;
  /** Compact inputs summary, or legacy loose object from older exports. */
  inputs?: ValuationInputsSummary | Record<string, unknown>;
}

interface Freshness {
  /** ISO date or null when a pipeline has never produced data. */
  pipelines: Record<string, string | null>;
  /** Prefer these for footer copy. */
  rosters: string | null;
  values: string | null;
  euroleague: string | null;
  injuries: string | null;
  /** Site build day — secondary to pipeline as-of dates. */
  build_date: string;
  source: "freshness.json" | "HEALTH.md";
  /** Present when freshness.json was written by export. */
  exported_at?: string | null;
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
  status: "detected" | "confirmed_roster" | "reported" | "official" | "rumour";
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

interface Availability {
  as_of: string;
  status: "out" | "questionable" | "available";
  provenance: string;
  source_url: string;
  source_outlet: string | null;
  round: number | null;
  season_id?: string | null;
}

interface ContractInfo {
  contract_end_year: number;
  announced_on: string | null;
  provenance: string;
  source_url: string;
  source_outlet: string | null;
  confidence: number;
}

export interface ClaimSource {
  source_outlet: string;
  source_url: string;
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
  /** Optional multi-outlet evidence when the export includes it. */
  sources?: ClaimSource[];
}

interface Player {
  id: string;
  name: string;
  birth_date: string | null;
  country: string | null;
  birth_country?: string | null;
  nationalities?: string[];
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

interface Team {
  id: string;
  name: string;
  short_code: string | null;
  logo_url?: string | null;
  season_ids: string[];
  roster: Array<{
    id: string;
    name: string;
    position: string | null;
    country: string | null;
    birth_date: string | null;
    valuation: Valuation | null;
    availability?: Availability | null;
  }>;
  roster_source: string;
  movements: Movement[];
  recent_games?: Game[];
  upcoming_games?: Game[];
}

interface PlayoffRound {
  phase: string;
  games: Game[];
}

interface Playoffs {
  status: "unavailable" | "partial" | "complete";
  note: string;
  rounds: PlayoffRound[];
  /** Always null until an explicit champion source exists — never inferred. */
  champion_team_id: string | null;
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
  playoffs?: Playoffs;
}

interface TeamValue {
  id: string;
  name: string;
  short_code: string | null;
  logo_url?: string | null;
  competitions: string[];
  roster_size: number;
  valued_players: number;
  roster_value_eur: number;
  roster_value_low: number;
  roster_value_high: number;
}

export interface Game {
  /** Stable id (same as game_id). */
  id?: string;
  game_id?: string;
  season_id: string;
  gamecode: number;
  round: number | null;
  phase?: string | null;
  utc_date: string | null;
  home_team_id: string | null;
  home: string | null;
  away_team_id: string | null;
  away: string | null;
  home_score: number | null;
  away_score: number | null;
  played: boolean;
}

interface BoxscoreLine {
  min: number | null;
  pts: number | null;
  fg2m: number | null;
  fg2a: number | null;
  fg3m: number | null;
  fg3a: number | null;
  ftm: number | null;
  fta: number | null;
  orb: number | null;
  drb: number | null;
  reb: number | null;
  ast: number | null;
  stl: number | null;
  tov: number | null;
  blk: number | null;
  blka: number | null;
  pf: number | null;
  fd: number | null;
  pir: number | null;
  pm: number | null;
}

export interface BoxscorePlayer extends BoxscoreLine {
  player_id: string | null;
  player: string | null;
  dorsal: string | number | null;
  starter: boolean;
}

export interface BoxscoreSide {
  team_id: string | null;
  team: string | null;
  players: BoxscorePlayer[];
  total: BoxscoreLine;
}

interface GameDetail extends Game {
  boxscore?: {
    home: BoxscoreSide;
    away: BoxscoreSide;
  };
}

const parsed = new Map<string, { mtimeMs: number; data: unknown }>();

/** Parsed once per file version, so a long-lived `astro dev` still sees new exports.
 * Callers share the result: copy before sorting or changing it. */
function read<T>(...parts: string[]): T {
  const path = join(EXPORTS, ...parts);
  const { mtimeMs } = statSync(path);
  const cached = parsed.get(path);
  if (cached?.mtimeMs === mtimeMs) return cached.data as T;
  const data = JSON.parse(readFileSync(path, "utf-8")) as T;
  parsed.set(path, { mtimeMs, data });
  return data;
}

export const getPlayerIndex = () => read<PlayerIndexEntry[]>("index", "players.json");
export type TeamIndexEntry = {
  id: string;
  name: string;
  short_code: string | null;
  logo_url?: string | null;
};
export const getTeamIndex = () => read<TeamIndexEntry[]>("index", "teams.json");
export const getPlayer = (id: string) => read<Player>("players", `${id}.json`);
export const getTeam = (id: string) => read<Team>("teams", `${id}.json`);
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
type MarketEntry = PlayerIndexEntry & { change_90d_pct: number | null; change_90d_date?: string | null };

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

function parseHealthMd(text: string): Record<string, string | null> {
  const pipelines: Record<string, string | null> = {};
  for (const line of text.split("\n")) {
    const m = line.match(/^\|\s*([a-z_]+)\s*\|\s*([^\|]+?)\s*\|$/i);
    if (!m) continue;
    const name = m[1]!.toLowerCase();
    if (name === "pipeline") continue;
    const raw = m[2]!.trim().toLowerCase();
    pipelines[name] = raw === "never" || raw === "—" || raw === "-" ? null : m[2]!.trim();
  }
  return pipelines;
}

/** Pipeline as-of dates for footer trust copy. Prefers freshness.json when
 * the exporter writes it; otherwise parses HEALTH.md at build time. */
export function getFreshness(): Freshness {
  const build_date = new Date().toISOString().slice(0, 10);
  if (existsSync(FRESHNESS_JSON)) {
    try {
      const raw = JSON.parse(readFileSync(FRESHNESS_JSON, "utf-8")) as {
        exported_at?: string | null;
        pipelines?: Record<string, string | null>;
        rosters?: string | null;
        values?: string | null;
        valuation?: string | null;
        euroleague?: string | null;
        injuries?: string | null;
      };
      const pipelines = raw.pipelines ?? {};
      const rosters = raw.rosters ?? pipelines.rosters ?? null;
      const values = raw.values ?? raw.valuation ?? pipelines.valuation ?? null;
      return {
        pipelines,
        rosters,
        values,
        euroleague: raw.euroleague ?? pipelines.euroleague ?? null,
        injuries: raw.injuries ?? pipelines.injuries ?? null,
        build_date,
        exported_at: raw.exported_at ?? null,
        source: "freshness.json",
      };
    } catch {
      /* fall through to HEALTH.md */
    }
  }
  const pipelines = existsSync(HEALTH_MD)
    ? parseHealthMd(readFileSync(HEALTH_MD, "utf-8"))
    : {};
  return {
    pipelines,
    rosters: pipelines.rosters ?? null,
    values: pipelines.valuation ?? null,
    euroleague: pipelines.euroleague ?? null,
    injuries: pipelines.injuries ?? null,
    build_date,
    source: "HEALTH.md",
  };
}

export function getTeamNameIndex(): Map<string, TeamIndexEntry> {
  return new Map(getTeamIndex().map((t) => [t.id, t]));
}

/** Look up one game from competition season exports. */
function getGame(seasonId: string, gamecode: number | string): Game | null {
  const comp = seasonId.charAt(0);
  if (comp !== "E" && comp !== "U" && comp !== "N") return null;
  try {
    const data = getCompetitionSeason(comp, seasonId);
    const code = Number(gamecode);
    return data.games?.find((g) => g.gamecode === code) ?? null;
  } catch {
    return null;
  }
}

/** Game + box score when exported for the current season. */
export function getGameDetail(
  seasonId: string,
  gamecode: number | string,
): GameDetail | null {
  const code = Number(gamecode);
  try {
    return read<GameDetail>("games", seasonId, `${code}.json`);
  } catch {
    const base = getGame(seasonId, code);
    return base ? { ...base } : null;
  }
}

/** All EuroLeague / EuroCup games for static paths. */
export function listGames(): Array<{ season_id: string; gamecode: number }> {
  const out: Array<{ season_id: string; gamecode: number }> = [];
  for (const comp of ["E", "U"] as const) {
    for (const seasonId of listCompetitionSeasonIds(comp)) {
      const data = getCompetitionSeason(comp, seasonId);
      for (const g of data.games ?? []) {
        out.push({ season_id: g.season_id, gamecode: g.gamecode });
      }
    }
  }
  return out;
}

export function getTeamStanding(
  teamId: string,
  seasonId: string,
): CompetitionSeason["standings"][number] | null {
  const comp = seasonId.charAt(0);
  if (comp !== "E" && comp !== "U" && comp !== "N") return null;
  try {
    const data = getCompetitionSeason(comp, seasonId);
    return data.standings.find((s) => s.team_id === teamId) ?? null;
  } catch {
    return null;
  }
}

/** Games for a team in a season, chronological. */
export function getTeamSeasonGames(teamId: string, seasonId: string): Game[] {
  const comp = seasonId.charAt(0);
  if (comp !== "E" && comp !== "U" && comp !== "N") return [];
  try {
    const data = getCompetitionSeason(comp, seasonId);
    return (data.games ?? []).filter(
      (g) => g.home_team_id === teamId || g.away_team_id === teamId,
    );
  } catch {
    return [];
  }
}

/**
 * Freshest date for market date filters. Prefers pipeline freshness meta,
 * then movement / valuation dates in the export — never Date.now() alone,
 * so cutoffs stay aligned with the data snapshot after build.
 */
export function getMarketAsOf(): string | null {
  try {
    const f = getFreshness();
    const meta = [f.rosters, f.values, f.euroleague]
      .filter((d): d is string => Boolean(d))
      .map((d) => d.slice(0, 10))
      .sort();
    if (meta.length) return meta.at(-1)!;
  } catch {
    /* freshness helpers may be unavailable */
  }
  const dates: string[] = [];
  try {
    for (const m of getMovements()) {
      if (m.date) dates.push(m.date.slice(0, 10));
    }
  } catch {
    /* movements.json may be absent */
  }
  try {
    for (const p of getMarket().values) {
      if (p.valuation?.date) dates.push(p.valuation.date.slice(0, 10));
    }
  } catch {
    /* market.json may be absent */
  }
  if (!dates.length) return null;
  return dates.sort().at(-1)!;
}

