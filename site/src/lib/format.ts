/** Display strings. Output matches the pre-refactor formatters exactly. */
import type { Valuation } from "./exports.ts";

/** "€1.2M–1.6M" — bands only, never a false-precision point value. */
export function formatBand(v: Valuation | null): string | null {
  if (!v) return null;
  const fmt = (n: number) =>
    n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(/\.0$/, "")}M` : `${Math.round(n / 1000)}k`;
  return `€${fmt(v.low)}–${fmt(v.high)}`;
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
