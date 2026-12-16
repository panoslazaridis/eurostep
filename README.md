# Basket Index

A Transfermarkt-style reference site for European basketball (EuroLeague +
EuroCup): player profiles, career stats including NBA history, an automated
movement tracker, and algorithmic market values. Built for near-zero
maintenance — GitHub Actions pulls data on a schedule, commits it to this
repo, and the static site rebuilds automatically.

Product name: **Basket Index** (repo folder may still say eurostep).

Not affiliated with Euroleague Basketball or the NBA.

## Health

See [HEALTH.md](HEALTH.md) for the last data change per pipeline. Run
status and failure emails come from the Actions tab.

## How it works

```
GitHub Actions (cron)
  ├── euroleague-daily   06:00 UTC  results, stats, standings, rosters, movements
  ├── nba-weekly         Mon 07:00  NBA career enrichment (allowed to fail)
  └── valuation-weekly   Mon 08:00  market value model
        ▼
  data/ (SQLite + JSON exports, committed by the actions bot)
        ▼  push triggers deploy
  site/ (Astro static build) → Cloudflare Pages
```

- The repo is the database: every data change is a commit, `git revert` is
  data rollback.
- Fail-soft: pipelines write to a scratch DB, run QA gates, and only then
  promote + commit. A failed run changes nothing and the site keeps serving
  the last good data.
- Provenance: every data point is labelled `official` (feeds), `derived`
  (roster diffs), or `model` (valuations).

## Local development

```bash
uv sync                                        # Python 3.12 env
uv run pytest                                  # pipeline tests
uv run python -m pipelines.euroleague_pull     # pull current season
uv run python -m pipelines.export              # DB -> data/exports/*.json
cd site && npm install && npm run dev          # site on localhost
```

Backfill (one-time, run locally — never in Actions):

```bash
uv run python -m pipelines.euroleague_pull --seasons 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025
```

## Runbook

- **Pipeline failed (email from Actions):** read the log. Feed format
  changes surface as QA-gate failures or KeyErrors in
  `pipelines/lib/euroleague_client.py` — that file is the single access
  point for every feed.
- **Euroleague feeds return 403 from runners:** set the `EL_PROXY_URL`
  repo secret (untested runner IP access is a known open item, see
  docs/spike-notes.md).
- **NBA job failing:** it is allowed to fail indefinitely; optionally set
  `NBA_PROXY_URL`.
- **Wrong NBA match on a player:** add a line to
  `data/overrides/nba_matches.json` and re-run nba-weekly.
- **Bad data got committed:** `git revert` the data commit; the site
  rebuilds from the previous state.
- **First deploy:** create a GitHub repo, push, connect Cloudflare Pages
  (build: `cd site && npm ci && npm run build`, output `site/dist`), then
  run the `euroleague-daily` workflow once via workflow_dispatch and
  confirm runner IPs can reach the feeds.
- **Analytics:** enable Web Analytics on the Pages project, copy the beacon
  token, and set it as the `PUBLIC_CF_BEACON_TOKEN` build environment
  variable — the site includes the (cookieless) beacon only when that
  variable is present.
