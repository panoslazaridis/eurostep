/** View helpers. Pages call these instead of recalculating labels. */
import {
  getTeamNameIndex,
  type Claim,
  type ClaimSource,
  type Game,
  type TeamIndexEntry,
  type Valuation,
} from "./exports.ts";
import { formatSeason } from "./format.ts";

function formatSeasonLabel(seasonId: string): string {
  return /^[EUN]\d{4}$/.test(seasonId) ? formatSeason(seasonId) : seasonId;
}

export const COMPETITION_NAMES: Record<string, string> = {
  E: "EuroLeague",
  U: "EuroCup",
  N: "NBA",
};

/** Change against the latest earlier point with the same model version,
 * dated on or before the latest date minus 90 days. Null when no such point exists. */
export function trend90(history: Valuation[]): { pct: number; comparedTo: string } | null {
  if (history.length < 2) return null;
  const latest = history[history.length - 1]!;
  const cutoff = new Date(new Date(latest.date).getTime() - 90 * 24 * 60 * 60 * 1000)
    .toISOString()
    .slice(0, 10);
  const past = [...history]
    .reverse()
    .find((v) => v.date <= cutoff && v.model_version === latest.model_version);
  if (!past || past.value_eur <= 0) return null;
  return {
    pct: Math.round(((latest.value_eur - past.value_eur) / past.value_eur) * 1000) / 10,
    comparedTo: past.date,
  };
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

export function ordinal(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  if (n % 10 === 1) return `${n}st`;
  if (n % 10 === 2) return `${n}nd`;
  if (n % 10 === 3) return `${n}rd`;
  return `${n}th`;
}

function positionBucket(position: string | null): string | null {
  if (!position) return null;
  const value = position.toLowerCase();
  if (value.includes("guard")) return "guard";
  if (value.includes("forward")) return "forward";
  if (value.includes("center") || value.includes("centre")) return "centre";
  return null;
}

/** Readable value rank. Club rank wins when the player is on a valued roster. */
export function valueRankSentence(input: {
  valueEur: number;
  clubName: string | null;
  clubValues: number[];
  position: string | null;
  leagueName: string | null;
  leaguePositionValues: number[];
}): string | null {
  if (input.clubName && input.clubValues.length >= 4) {
    const rank = 1 + input.clubValues.filter((value) => value > input.valueEur).length;
    if (rank === 1) return `Most valuable at ${input.clubName}`;
    return `${ordinal(rank)} most valuable at ${input.clubName}`;
  }
  const bucket = positionBucket(input.position);
  if (bucket && input.leagueName && input.leaguePositionValues.length >= 4) {
    const rank = 1 + input.leaguePositionValues.filter((value) => value > input.valueEur).length;
    return `${ordinal(rank)} most valuable ${bucket} in the ${input.leagueName}`;
  }
  return null;
}

/** One sentence from stored model factors. Null when the export has no such factors. */
export function drivingSentence(valuation: Valuation | null): string | null {
  const basis = valuationBasis(valuation);
  if (!basis) return null;
  return `This estimate is ${basis}.`;
}

/** Short "based on …" line from exported model factors/inputs when present. */
export function valuationBasis(v: Valuation | null): string | null {
  if (!v) return null;
  const factors = v.factors ?? {};
  const inputs = (v.inputs ?? {}) as Record<string, unknown>;
  const parts: string[] = [];
  const seasons = factors.seasons_used ?? inputs.seasons_used;
  if (Array.isArray(seasons) && seasons.length > 0) {
    parts.push(`seasons ${seasons.map((id) => formatSeasonLabel(String(id))).join(", ")}`);
  } else if (Array.isArray(inputs.seasons) && inputs.seasons.length > 0) {
    const ids = (inputs.seasons as Array<{ season_id?: string }>)
      .map((s) => s.season_id)
      .filter((id): id is string => Boolean(id));
    if (ids.length) parts.push(`seasons ${ids.map((id) => formatSeasonLabel(id)).join(", ")}`);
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

/** Path for a competition game. gamecode is unique within a season_id. */
export function gameHref(g: Pick<Game, "season_id" | "gamecode">): string {
  return `/game/${g.season_id}/${g.gamecode}/`;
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

/** Same 0.85 / 1.15 band the team page already prints for a roster total. */
export function rosterTotalBand(totalValue: number): { low: number; high: number } | null {
  if (totalValue <= 0) return null;
  return {
    low: Math.round(totalValue * 0.85),
    high: Math.round(totalValue * 1.15),
  };
}
