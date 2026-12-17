/** Build-time readers for data/exports/*.json — the site's only data source. */
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const ROOT = join(import.meta.dirname, "..", "..", "..");
const EXPORTS = join(ROOT, "data", "exports");
const HEALTH_MD = join(ROOT, "HEALTH.md");
const FRESHNESS_JSON = join(EXPORTS, "meta", "freshness.json");

export interface ValuationInputsSummary {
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

export interface Freshness {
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

export interface Season {
  season_id: string;
  competition: string;
  start_year: number;
  label: string;
}

export interface PlayoffRound {
  phase: string;
  games: Game[];
}

export interface Playoffs {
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

export interface TeamValue {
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

export interface BoxscoreLine {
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

export interface GameDetail extends Game {
  boxscore?: {
    home: BoxscoreSide;
    away: BoxscoreSide;
  };
}

function read<T>(...parts: string[]): T {
  return JSON.parse(readFileSync(join(EXPORTS, ...parts), "utf-8")) as T;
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

/** Rank among peers with known values. Returns null when the sample is too
 * thin to state honestly (need ≥4 peers including self). */
export function valuePercentile(
  valueEur: number,
  peerValues: number[],
): number | null {
  if (peerValues.length < 4) return null;
  const sorted = [...peerValues].sort((a, b) => a - b);
  const below = sorted.filter((v) => v < valueEur).length;
  const equal = sorted.filter((v) => v === valueEur).length;
  // Mid-rank for ties so equal teammates don't all claim "100th".
  const rank = below + (equal - 1) / 2;
  return Math.round((rank / (sorted.length - 1)) * 100);
}

/** Short "based on …" line from exported model factors/inputs when present. */
export function valuationBasis(v: Valuation | null): string | null {
  if (!v) return null;
  const factors = v.factors ?? {};
  const inputs = (v.inputs ?? {}) as Record<string, unknown>;
  const parts: string[] = [];
  const seasons = factors.seasons_used ?? inputs.seasons_used;
  if (Array.isArray(seasons) && seasons.length > 0) {
    parts.push(`seasons ${seasons.join(", ")}`);
  } else if (Array.isArray(inputs.seasons) && inputs.seasons.length > 0) {
    const ids = (inputs.seasons as Array<{ season_id?: string }>)
      .map((s) => s.season_id)
      .filter(Boolean);
    if (ids.length) parts.push(`seasons ${ids.join(", ")}`);
  }
  if (typeof factors.blended_production === "number" || inputs.position != null) {
    parts.push("production");
  }
  if (typeof factors.age_factor === "number" || inputs.age != null) {
    parts.push("age");
  }
  if (typeof factors.nba_adapter === "number" && Number(factors.nba_adapter) !== 1) {
    parts.push("NBA pedigree");
  }
  if (typeof factors.availability === "number" && Number(factors.availability) !== 1) {
    parts.push("availability");
  }
  if (typeof factors.scarcity === "number" && Number(factors.scarcity) !== 1) {
    parts.push("positional scarcity");
  }
  if (parts.length === 0) return null;
  return `based on ${parts.join(", ")}`;
}

/** Prefer export short_code when present; otherwise full name. */
export function shortTeamName(
  teamId: string | null | undefined,
  fallback: string | null | undefined,
  nameById?: Map<string, TeamIndexEntry>,
): string {
  const map = nameById ?? getTeamNameIndex();
  if (teamId && map.has(teamId)) {
    const t = map.get(teamId)!;
    const short = t.short_code?.trim();
    if (short) return short;
    return t.name;
  }
  return fallback?.trim() || teamId || "—";
}

/** Fresh read each call — exports can change under a long-lived `astro dev`. */
export function getTeamNameIndex(): Map<string, TeamIndexEntry> {
  return new Map(getTeamIndex().map((t) => [t.id, t]));
}

/** Path for a competition game. gamecode is unique within a season_id. */
export function gameHref(g: Pick<Game, "season_id" | "gamecode">): string {
  return `/game/${g.season_id}/${g.gamecode}/`;
}

/** Look up one game from competition season exports. */
export function getGame(seasonId: string, gamecode: number | string): Game | null {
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

/** Prefer newest EuroLeague season, then EuroCup, for a team's current context. */
export function pickCurrentTeamSeason(seasonIds: string[]): string | null {
  const ranked = seasonIds
    .filter((s) => /^[EU]\d{4}$/.test(s))
    .sort((a, b) => {
      const ya = Number(a.slice(1));
      const yb = Number(b.slice(1));
      if (yb !== ya) return yb - ya;
      return a.charAt(0) === "E" ? -1 : 1;
    });
  return ranked[0] ?? null;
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

/** Absolute YYYY-MM-DD that is `days` before `asOf` (UTC calendar). */
export function daysBefore(asOf: string, days: number): string {
  const d = new Date(`${asOf.slice(0, 10)}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

/** Outlets attributed on a claim — multi-source when `sources` is present. */
export function claimOutlets(claim: Claim): ClaimSource[] {
  if (claim.sources && claim.sources.length > 0) {
    return claim.sources.filter((s) => s.source_outlet);
  }
  if (claim.source_outlet) {
    return [{ source_outlet: claim.source_outlet, source_url: claim.source_url }];
  }
  return [];
}
