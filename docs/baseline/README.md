# Phase 1 baseline

Built from `origin/main` at `590136bc` on 23 Dec 2026, before any Phase 1 test or tooling commit.

- `urls.txt` — every built URL (`index.html` routes, plus `/404.html`). 8870 URLs.
- `html/` — build output for the representative set:
  - home
  - EuroLeague club `/team/OLY/` (Olympiacos)
  - EuroCup club `/team/BOS/` (Bosna)
  - five players: Vezenkov `003469`, Perry `015181`, Papanikolaou `001255`, Maledon `007027`, Robinson-Earl `014910`
  - finished game `/game/E2026/1/`
  - upcoming game `/game/E2026/187/`
  - every market tab: `/market/`, `/market/movements/`, `/market/rumours/`, `/market/values/`

Later phases should compare the URL list and these pages against a fresh build. Differences that Phase 3 or Phase 4 intentionally cause must be listed.
