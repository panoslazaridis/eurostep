/**
 * After the Astro build: share images for players and clubs, then a sitemap
 * of canonical indexable pages.
 */
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import sharp from "sharp";
import { getPlayer, getPlayerIndex, getTeamIndex, getTeamsByValue } from "../src/lib/exports.ts";
import { displayName, formatBand, formatDay } from "../src/lib/format.ts";
import { SITE_URL } from "../src/lib/seo.ts";
import { trend90 } from "../src/lib/view.ts";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const DIST = join(SITE, "dist");
const FONT_FILES = [
  "inter-latin-600-normal.woff",
  "inter-latin-ext-600-normal.woff",
  "inter-greek-600-normal.woff",
  "inter-cyrillic-600-normal.woff",
];

function fontCss() {
  return FONT_FILES.map((file, index) => {
    const data = readFileSync(join(SITE, "node_modules/@fontsource/inter/files", file)).toString("base64");
    return `@font-face { font-family: "Share${index}"; src: url("data:font/woff;base64,${data}"); }`;
  }).join("\n");
}

const FONTS = fontCss();
const FONT_STACK = "Share0, Share1, Share2, Share3";

function escapeXml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function wrap(text, maxChars) {
  const words = text.split(/\s+/).filter(Boolean);
  const lines = [];
  let current = "";
  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (next.length <= maxChars) {
      current = next;
      continue;
    }
    if (current) lines.push(current);
    current = word;
  }
  if (current) lines.push(current);
  return lines.slice(0, 3);
}

function changeLabel(history) {
  const change = trend90(history ?? []);
  if (!change) return { text: "No 90-day change stored", fill: "#A9B0C3" };
  const arrow = change.pct > 0 ? "▲" : change.pct < 0 ? "▼" : "";
  const sign = change.pct > 0 ? "+" : "";
  const fill = change.pct > 0 ? "#22D37C" : change.pct < 0 ? "#FF4D5E" : "#A9B0C3";
  return {
    text: `${arrow} ${sign}${change.pct}% vs ${formatDay(change.comparedTo)}`.trim(),
    fill,
  };
}

function cardSvg({ name, club, value, change }) {
  const nameLines = wrap(name, 22);
  const nameSize = nameLines.length > 2 ? 52 : 64;
  const nameStart = 210;
  const nameBlock = nameLines
    .map((line, index) => {
      const y = nameStart + index * (nameSize + 8);
      return `<text x="72" y="${y}" font-family="${FONT_STACK}" font-size="${nameSize}" font-weight="600" fill="#F4F6FC">${escapeXml(line)}</text>`;
    })
    .join("\n");
  const clubY = nameStart + nameLines.length * (nameSize + 8) + 28;
  return `<?xml version="1.0" encoding="UTF-8"?>
<svg width="1200" height="630" xmlns="http://www.w3.org/2000/svg">
  <defs><style>${FONTS}</style></defs>
  <rect width="1200" height="630" fill="#0D1224"/>
  <rect x="0" y="0" width="12" height="630" fill="#F2B33D"/>
  <text x="72" y="92" font-family="${FONT_STACK}" font-size="28" font-weight="600" fill="#F2B33D">BASKET INDEX</text>
  ${nameBlock}
  <text x="72" y="${clubY}" font-family="${FONT_STACK}" font-size="34" fill="#C7CEE3">${escapeXml(club)}</text>
  <text x="72" y="500" font-family="${FONT_STACK}" font-size="56" font-weight="600" fill="#F2B33D">${escapeXml(value)}</text>
  <text x="72" y="560" font-family="${FONT_STACK}" font-size="30" fill="${change.fill}">${escapeXml(change.text)}</text>
</svg>`;
}

async function writePng(path, svg) {
  mkdirSync(dirname(path), { recursive: true });
  await sharp(Buffer.from(svg)).png().toFile(path);
}

async function mapPool(items, limit, fn) {
  let next = 0;
  async function worker() {
    while (next < items.length) {
      const index = next;
      next += 1;
      await fn(items[index], index);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, () => worker()));
}

function leagueLabel(competitions) {
  const euroleague = competitions?.includes("E");
  const eurocup = competitions?.includes("U");
  if (euroleague && eurocup) return "EuroLeague and EuroCup";
  if (euroleague) return "EuroLeague";
  if (eurocup) return "EuroCup";
  return "No league stored";
}

async function writeShareImages() {
  const started = Date.now();
  const players = getPlayerIndex();
  const teams = getTeamIndex();
  const ranked = new Map(getTeamsByValue().map((team) => [team.id, team]));

  await mapPool(players, 4, async (row) => {
    const player = getPlayer(row.id);
    const svg = cardSvg({
      name: displayName(player.name),
      club: player.team || "No club stored",
      value: formatBand(player.valuation) ?? "No estimate is stored",
      change: changeLabel(player.valuation_history),
    });
    await writePng(join(DIST, "share", "players", `${player.id}.png`), svg);
  });

  await mapPool(teams, 4, async (team) => {
    const rankedTeam = ranked.get(team.id);
    const valued = (rankedTeam?.valued_players ?? 0) > 0;
    const band = valued
      ? formatBand({
          date: "",
          value_eur: rankedTeam.roster_value_eur,
          low: rankedTeam.roster_value_low,
          high: rankedTeam.roster_value_high,
          model_version: "",
        })
      : null;
    const svg = cardSvg({
      name: team.name,
      club: leagueLabel(rankedTeam?.competitions),
      value: band ?? "No estimate is stored",
      change: { text: "No 90-day change stored", fill: "#A9B0C3" },
    });
    await writePng(join(DIST, "share", "clubs", `${team.id}.png`), svg);
  });

  const ms = Date.now() - started;
  console.log(`share images: ${players.length} players, ${teams.length} clubs, ${ms} ms`);
  return ms;
}

function htmlFiles(dir, found = []) {
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry);
    const stat = statSync(path);
    if (stat.isDirectory()) {
      if (entry === "pagefind" || entry === "_astro" || entry === "share") continue;
      htmlFiles(path, found);
    } else if (entry.endsWith(".html")) {
      found.push(path);
    }
  }
  return found;
}

function attr(html, pattern) {
  const match = html.match(pattern);
  return match ? match[1] : null;
}

function writeSitemap() {
  const pages = htmlFiles(DIST);
  const urls = [];
  const titles = new Map();
  const descriptions = new Map();
  let thinPlayers = 0;
  let noindex = 0;

  for (const file of pages) {
    const html = readFileSync(file, "utf8");
    const canonical = attr(html, /<link rel="canonical" href="([^"]+)"/);
    const robots = attr(html, /<meta name="robots" content="([^"]+)"/);
    const title = attr(html, /<title>([^<]*)<\/title>/);
    const description = attr(html, /<meta name="description" content="([^"]*)"/);
    const indexable = !robots || !robots.includes("noindex");
    if (!indexable) {
      noindex += 1;
      if (file.includes(`${join("player")}`) || relative(DIST, file).startsWith("player/")) thinPlayers += 1;
      continue;
    }
    if (!canonical) throw new Error(`Missing canonical: ${relative(DIST, file)}`);
    if (!canonical.startsWith(`${SITE_URL}/`) && canonical !== `${SITE_URL}/`) {
      throw new Error(`Canonical is not on ${SITE_URL}: ${canonical}`);
    }
    if (!title) throw new Error(`Missing title: ${relative(DIST, file)}`);
    if (titles.has(title)) throw new Error(`Duplicate title "${title}" on ${canonical} and ${titles.get(title)}`);
    titles.set(title, canonical);
    if (description) {
      if (descriptions.has(description)) {
        throw new Error(`Duplicate description on ${canonical} and ${descriptions.get(description)}`);
      }
      descriptions.set(description, canonical);
    }
    urls.push(canonical);
  }

  urls.sort();
  if (urls.length === 0) throw new Error("Sitemap would be empty");
  const body = urls.map((url) => `  <url><loc>${escapeXml(url)}</loc></url>`).join("\n");
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`;
  writeFileSync(join(DIST, "sitemap.xml"), xml);

  const robots = readFileSync(join(DIST, "robots.txt"), "utf8");
  if (!robots.includes(`Sitemap: ${SITE_URL}/sitemap.xml`)) {
    throw new Error("robots.txt does not reference the sitemap");
  }

  console.log(`sitemap: ${urls.length} indexable URLs`);
  console.log(`noindex pages: ${noindex}, of which player pages: ${thinPlayers}`);
  return { urls: urls.length, noindex, thinPlayers };
}

const imageMs = await writeShareImages();
const sitemap = writeSitemap();
writeFileSync(
  join(DIST, "phase5-build.json"),
  `${JSON.stringify({ imageMs, ...sitemap }, null, 2)}\n`,
);
