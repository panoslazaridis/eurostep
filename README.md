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
GitHub Actions (cron, UTC)
  ├── euroleague-daily   06:00 and 21:30  results, stats, standings, rosters, movements
  ├── news-daily         07:30            injuries, contract end years, rumours
  ├── nba-weekly         Mon 07:00        NBA career enrichment (allowed to fail)
  ├── valuation-weekly   Mon 08:00        market value model
  └── wikidata-weekly    Tue 09:00        NBA identity links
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
- Provenance: feed rows are labelled `official`. Movements detected from
  roster changes are labelled `Detected`. A move or rumour taken from a
  news article is labelled `Reported`, and a club or league announcement is
  labelled `Official`. Values are labelled `model`. Injury status and FFP
  figures are labelled reported.
- The site build writes `sitemap.xml` and a share image for every player
  and club. Search reads `/search-index.json` when a visitor first uses it.

`pipelines.nationalities_pull` and `pipelines.birth_country_pull` are not
on a schedule. A new player does not get those fields until one of them is
run by hand.

## Local development

```bash
uv sync                                        # Python 3.12 env
uv run pytest                                  # pipeline tests
uv run python -m pipelines.euroleague_pull     # pull current season
uv run python -m pipelines.export              # DB -> data/exports/*.json
cd site && npm install && npm run dev          # site on localhost
bash scripts/check.sh                          # lint, tests, typecheck, build
```

The `check` workflow runs `scripts/check.sh` on every pull request and on
pushes to `main`.

Backfill (one-time, run locally — never in Actions):

```bash
uv run python -m pipelines.euroleague_pull --seasons 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025
```

The current season is pulled by the daily job. The backfill command stops
at 2025 because that was the last completed season when the command was
written.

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
