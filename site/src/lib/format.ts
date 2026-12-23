/** Display strings for names, money, seasons, and dates. */
import type { Valuation } from "./exports.ts";

function moneyParts(n: number, unit: "M" | "k"): string {
  if (unit === "M") return `${(n / 1_000_000).toFixed(1)}M`;
  return `${Math.round(n / 1000)}k`;
}

/** Bands use one unit and one precision at both ends. */
export function formatBand(v: Valuation | null): string | null {
  if (!v) return null;
  const unit = v.low >= 1_000_000 || v.high >= 1_000_000 ? "M" : "k";
  return `€${moneyParts(v.low, unit)}–${moneyParts(v.high, unit)}`;
}

/** FFP page amounts. Kept separate from formatBand: two decimals, trailing zeros stripped. */
export function formatFfpAmount(n: number): string {
  return n >= 1_000_000
    ? `€${(n / 1_000_000).toFixed(2).replace(/\.?0+$/, "")}M`
    : `€${Math.round(n / 1000)}k`;
}

/** Chart tooltip range. Keeps one decimal on millions. */
export function formatChartBand(low: number, high: number): string {
  const fmt = (n: number) =>
    n >= 1e6 ? `€${(n / 1e6).toFixed(1)}M` : `€${Math.round(n / 1e3)}k`;
  return `${fmt(low)}–${fmt(high)}`;
}

/** Chart axis tick. Always one decimal, millions only. */
export function formatChartAxis(value: number): string {
  return `€${(value / 1e6).toFixed(1)}M`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "22 Dec", with the year only when it is not the current year. */
export function formatDay(iso: string | null | undefined, currentYear = new Date().getUTCFullYear()): string {
  if (!iso) return "";
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  if (!year || !month || !day) return iso;
  const label = `${day} ${MONTHS[month - 1]}`;
  return year === currentYear ? label : `${label} ${year}`;
}

/** "E2026" -> "2026-27". */
export function formatSeason(seasonId: string | null | undefined): string {
  if (!seasonId) return "";
  const year = Number(seasonId.slice(1));
  if (!Number.isFinite(year)) return seasonId;
  return `${year}-${String(year + 1).slice(-2)}`;
}

/** "SMITH, JOHN" (feed format) -> "John Smith".
    Vowel-less short tokens stay uppercase (TJ, CJ, PJ...). */
export function displayName(feedName: string): string {
  const title = (s: string) =>
    s
      .replace(/\s*-\s*/g, "-")
      .split(/\s+/)
      .map((word) => {
        const bare = word.replace(/\./g, "");
        if (/^(II|III|IV|VII?I?)$/i.test(bare)) return word.toUpperCase();
        if (word.length <= 3 && !/[AEIOUY]/i.test(bare)) return word.toUpperCase();
        return word.toLowerCase().replace(/(^|[\s\-'])\p{L}/gu, (c) => c.toUpperCase());
      })
      .join(" ");
  const comma = feedName.indexOf(",");
  if (comma >= 0) {
    const last = feedName.slice(0, comma).trim();
    const first = feedName.slice(comma + 1).trim();
    if (first) return `${title(first)} ${title(last)}`;
  }
  return title(feedName);
}
