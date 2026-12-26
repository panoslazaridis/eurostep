/**
 * Fonts for the share images. The SVG renderer inside sharp ignores embedded
 * @font-face rules and cannot read WOFF, so the packaged brand fonts are
 * unpacked to TTF and are the only fonts it is told about. That gives the same
 * image on macOS and on a Linux build machine with no fonts installed.
 */
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { inflateSync } from "node:zlib";

const FACES = [
  "barlow-condensed/files/barlow-condensed-latin-700-normal",
  "barlow-condensed/files/barlow-condensed-latin-ext-700-normal",
  "inter/files/inter-latin-400-normal",
  "inter/files/inter-latin-ext-400-normal",
  "inter/files/inter-latin-600-normal",
  "inter/files/inter-latin-ext-600-normal",
];

export const DISPLAY_FONT = "Barlow Condensed";
export const BODY_FONT = "Inter";
export const STRONG_FONT = "Inter SemiBold";

/** WOFF 1.0 is a TTF whose tables are zlib-compressed. */
function woffToTtf(woff) {
  const count = woff.readUInt16BE(12);
  const power = 2 ** Math.floor(Math.log2(count));
  const directory = Buffer.alloc(12 + 16 * count);
  directory.writeUInt32BE(woff.readUInt32BE(4), 0);
  directory.writeUInt16BE(count, 4);
  directory.writeUInt16BE(power * 16, 6);
  directory.writeUInt16BE(Math.log2(power), 8);
  directory.writeUInt16BE((count - power) * 16, 10);
  const parts = [directory];
  let position = directory.length;
  for (let index = 0; index < count; index += 1) {
    const source = 44 + index * 20;
    const target = 12 + index * 16;
    const start = woff.readUInt32BE(source + 4);
    const packed = woff.readUInt32BE(source + 8);
    const length = woff.readUInt32BE(source + 12);
    const raw = woff.subarray(start, start + packed);
    const table = Buffer.alloc(Math.ceil(length / 4) * 4);
    (packed < length ? inflateSync(raw) : raw).copy(table);
    woff.copy(directory, target, source, source + 4);
    directory.writeUInt32BE(woff.readUInt32BE(source + 16), target + 4);
    directory.writeUInt32BE(position, target + 8);
    directory.writeUInt32BE(length, target + 12);
    parts.push(table);
    position += table.length;
  }
  return Buffer.concat(parts);
}

/** Load sharp with only the brand fonts, and fail the build if letters do not draw. */
export async function loadSharpWithFonts(siteDir) {
  const root = mkdtempSync(join(tmpdir(), "basket-index-fonts-"));
  const fonts = join(root, "fonts");
  mkdirSync(fonts);
  for (const face of FACES) {
    const woff = readFileSync(join(siteDir, "node_modules/@fontsource", `${face}.woff`));
    writeFileSync(join(fonts, `${face.split("/").pop()}.ttf`), woffToTtf(woff));
  }
  const config = join(root, "fonts.conf");
  writeFileSync(
    config,
    `<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig><dir>${fonts}</dir><cachedir>${join(root, "cache")}</cachedir></fontconfig>`,
  );
  // Both are read when the native library first loads, so sharp is imported after.
  process.env.FONTCONFIG_FILE = config;
  process.env.PANGOCAIRO_BACKEND = "fontconfig";
  const { default: sharp } = await import("sharp");

  const draw = (font, letter) =>
    sharp(Buffer.from(`<svg width="80" height="80" xmlns="http://www.w3.org/2000/svg"><text x="8" y="64" font-family="${font}" font-size="64">${letter}</text></svg>`))
      .raw()
      .toBuffer();
  const letters = ["i", "W", "č", "Š"];
  const drawn = new Set();
  for (const font of [DISPLAY_FONT, BODY_FONT, STRONG_FONT]) {
    for (const letter of letters) drawn.add((await draw(font, letter)).toString("base64"));
  }
  if (drawn.size !== 3 * letters.length) {
    throw new Error("Share image fonts did not load: different letters or fonts draw the same shape");
  }
  return sharp;
}
