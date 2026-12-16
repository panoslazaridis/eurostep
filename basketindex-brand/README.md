# Basket Index brand assets

All logo text is converted to outlines, so nothing depends on a font being installed. The wordmark is set in Bebas Neue (SIL Open Font License).

## Files

| File | Use |
|---|---|
| `logo-wordmark.svg` | Main logo (ball mark + BASKETINDEX) for dark backgrounds. Use in the nav. |
| `logo-wordmark-light.svg` | Same, for light backgrounds (darker gold for contrast). |
| `logo-text.svg` | Text-only wordmark (BASKET white, INDEX gold), if the nav needs to stay text-only. |
| `logo-mark.svg` | Ball + trendline mark alone, for dark backgrounds. |
| `logo-mark-light.svg` | Mark alone, for light backgrounds. |
| `logo-wordmark@2x.png` | PNG fallback of the wordmark (240 px high), for email or places that reject SVG. |
| `favicon.svg`, `favicon.ico`, `favicon-16x16.png`, `favicon-32x32.png` | Browser tab icons. Simplified mark (filled ball) so it stays readable at 16 px. |
| `apple-touch-icon.png` | iOS home screen (180 px). |
| `icon-192.png`, `icon-512.png`, `icon-512-maskable.png` | Android / PWA icons, referenced by `site.webmanifest`. |
| `og-image.png` | Link preview image for social and messaging apps (1200 x 630). |
| `site.webmanifest` | PWA manifest. |

## Colours

- Navy background: `#0D1224`
- Gold: `#F2B33D` (dark backgrounds)
- Dark gold: `#A8700A` (light backgrounds)
- Muted text: `#A9B0C3`

## Where the files go

Copy every file except this README into the folder your framework serves from the site root:

- Vite / Create React App: `public/`
- Next.js: `public/` (or `app/` for `favicon.ico` and `icon.svg` if you use the App Router file conventions)

## HTML head

```html
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="#0D1224">

<title>Basket Index</title>
<meta property="og:title" content="Basket Index">
<meta property="og:description" content="EuroLeague and EuroCup rosters, values and moves.">
<meta property="og:image" content="https://basketindex.eu/og-image.png">
<meta property="og:url" content="https://basketindex.eu">
<meta name="twitter:card" content="summary_large_image">
```

## Nav logo (React)

```jsx
<a href="/" aria-label="Basket Index home">
  <img src="/logo-wordmark.svg" alt="Basket Index" height="32" style={{ height: 32, width: "auto" }} />
</a>
```

## Prompt to paste into Cursor

> Rebrand the app from "Eurostep" to "Basket Index". The brand files are in `public/`. Replace the EURO/STEP text logo in the top nav with `<img src="/logo-wordmark.svg" alt="Basket Index">` at 32 px high, keeping its current position and link to home. Add the head tags from `public/README.md` (favicon, apple-touch-icon, manifest, theme-color, Open Graph) to the root HTML or layout, replacing any existing favicon tags. Search the whole codebase for "Eurostep", "EUROSTEP" and "eurostep" in user-facing strings, page titles, meta tags and the manifest, and change them to "Basket Index". Do not rename internal variables, database tables or API routes. List every file you changed.
