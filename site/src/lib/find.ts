/** Accent-insensitive name matching, with one-letter typos on longer tokens. */

export function fold(text: string): string {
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

/** True when every query token matches the folded haystack, allowing one typo. */
export function matchesQuery(haystack: string, query: string): boolean {
  const hay = fold(haystack);
  const tokens = fold(query).split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return false;
  const words = hay.split(/[^a-z0-9]+/).filter(Boolean);
  return tokens.every((token) => {
    if (hay.includes(token)) return true;
    if (token.length < 4) return false;
    return words.some((word) => word.length >= 4 && withinOneEdit(word, token));
  });
}
