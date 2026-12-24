/** Canonical site URL and the rule for pages with almost no content. */
export const SITE_URL = "https://basketindex.eu";

export function absoluteUrl(pathname: string): string {
  const path = pathname.startsWith("/") ? pathname : `/${pathname}`;
  return new URL(path, SITE_URL).toString();
}

export function documentTitle(title: string): string {
  return title.includes("Basket Index") ? title : `${title} | Basket Index`;
}

/** Player titles follow the brief. A shared display name adds the club so the title stays unique. */
export function playerPageTitle(name: string, team: string | null, sharedName: boolean): string {
  const label = sharedName ? `${name}${team ? ` · ${team}` : ""}` : name;
  return `${label} market value, stats and transfers`;
}

export function canonicalPath(pathname: string): string {
  if (!pathname || pathname === "/") return "/";
  let path = pathname.split("?")[0] ?? "/";
  if (path.endsWith("/index.html")) path = path.slice(0, -"index.html".length);
  else if (path.endsWith(".html")) path = `${path.slice(0, -5)}/`;
  if (path !== "/" && !path.endsWith("/")) path += "/";
  return path || "/";
}

/** A player page is thin when it has no value, no season stats, no moves, and no linked rumours. */
export function playerIsThin(player: {
  valuation: unknown;
  seasons: unknown[];
  movements: unknown[];
  claims?: unknown[];
}): boolean {
  return !player.valuation && player.seasons.length === 0 && player.movements.length === 0 && (player.claims?.length ?? 0) === 0;
}
