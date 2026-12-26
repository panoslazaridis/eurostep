/** Accent-insensitive name matching, with one-letter typos on longer tokens. */

/** Link, name, note, and an optional extra word to match on, such as a club code. */
export type SearchRow = [href: string, label: string, meta: string, extra?: string];

function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

function withinOneEdit(a: string, b: string): boolean {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  let j = 0;
  let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      i += 1;
      j += 1;
      continue;
    }
    edits += 1;
    if (edits > 1) return false;
    if (a.length > b.length) i += 1;
    else if (b.length > a.length) j += 1;
    else {
      i += 1;
      j += 1;
    }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

/** 2 when every query word is in the text, 1 when some need a one-letter typo, 0 otherwise. */
function matchLevel(haystack: string, query: string): 0 | 1 | 2 {
  const hay = fold(haystack);
  const tokens = fold(query).split(/[\s,]+/).filter(Boolean);
  if (tokens.length === 0) return 0;
  if (tokens.every((token) => hay.includes(token))) return 2;
  const words = hay.split(/[^a-z0-9]+/).filter(Boolean);
  const close = tokens.every(
    (token) =>
      hay.includes(token) ||
      (token.length >= 4 && words.some((word) => word.length >= 4 && withinOneEdit(word, token))),
  );
  return close ? 1 : 0;
}

/** Matching rows in their given order, with exact matches before typo matches. */
export function findRows(rows: SearchRow[], query: string): SearchRow[] {
  const levels = rows.map((row) => matchLevel(`${row[1]} ${row[2]} ${row[3] ?? ""}`, query));
  return [2, 1].flatMap((level) => rows.filter((_, index) => levels[index] === level));
}
