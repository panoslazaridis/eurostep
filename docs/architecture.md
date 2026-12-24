# Architecture

Basket Index is a static Astro site. Pipelines write SQLite, then `python -m pipelines.export` writes `data/exports/*.json`. The site build reads only those JSON files.

This table lists the shared modules that already exist. New shared modules are added here before they are created.

| Name | Purpose | Location |
| --- | --- | --- |
| Export readers | Read `data/exports` JSON and the freshness files | `site/src/lib/exports.ts` |
| Formatters | Names and the current money strings, including FFP and chart amounts | `site/src/lib/format.ts` |
| View helpers | 90-day change, age, club short names, game links, claim outlets | `site/src/lib/view.ts` |
| Design tokens | Navy, gold, text, glass, radii, and layout values | `site/src/styles/tokens.css` |
| Global styles | Page shell, cards, chips, and tabular figures | `site/src/styles/global.css` |
| Base layout | Header, footer, and mobile tab bar | `site/src/layouts/Base.astro` |
| Player row | One valued player link | `site/src/components/PlayerCard.astro` |
| Movement row | One detected move | `site/src/components/MovementRow.astro` |
| Club crest | Logo or initials | `site/src/components/TeamLogo.astro` |
| Career table | Season stats on a player page | `site/src/components/StatTable.astro` |
| Standings groups | Shared standings tables for league and season pages | `site/src/components/StandingsGroups.astro` |
| Fixture card | Shared result and preview rows | `site/src/components/FixtureCard.astro` |
| Value chart | Valuation history | `site/src/components/ValueTrend.astro` |
| Provenance chip | official / derived / model | `site/src/components/ProvenanceChip.astro` |
| Freshness bar | Footer as-of dates | `site/src/components/FreshnessBar.astro` |
| Landing search | Player and club search with suggestions | `site/src/components/LandingSearch.astro` |
| Value board | Ranked value rows | `site/src/components/ValueBoard.astro` |
| Move board | One move with clubs, value, and status | `site/src/components/MoveBoard.astro` |
| Club value bar | One club total with a comparison bar | `site/src/components/ClubValueBar.astro` |
| Game strip | Landing fixtures and results | `site/src/components/GameStrip.astro` |
| Landing data | Shared home rows for values, moves, clubs, and games | `site/src/lib/landing.ts` |
| Player directory | Every valued player, with age, league, and value change | `site/src/lib/directory.ts` |
| Name search | Accent folding and small-typo matching | `site/src/lib/find.ts` |
| SEO helpers | Canonical URLs, titles, and the thin-page rule | `site/src/lib/seo.ts` |
| Structured data | JSON-LD for people, clubs, games, and breadcrumbs | `site/src/components/JsonLd.astro` |
| Share and sitemap build | Build-time share images and the sitemap | `site/scripts/phase5-build.mjs` |
| SQLite helpers | Connect, migrate, upsert, scratch copy, promote after QA | `pipelines/lib/db.py` |
| RSS items | Shared headline, link, and date parse for claims and contracts | `pipelines/lib/rss.py` |
| Club names | Resolve a club label to one club id from the alias list; log names that do not resolve | `pipelines/lib/clubs.py` |
| Current club | One current-club rule for player pages, rosters, and value lists | `pipelines/lib/current_club.py` |
| Movement merge | Drop same-club rows and merge one move inside a 2-day window | `pipelines/lib/movements.py` |
| Nationalities | Store citizenships returned by a matched Wikidata item | `pipelines/lib/nationalities.py` |
| Nationality pull | Match Wikidata by name and birth date, then store P27 labels | `pipelines/nationalities_pull.py` |
| People bios | One people-feed upsert, with each caller's name fallback | `pipelines/lib/people.py` |
| QA gates | Refuse to promote a scratch DB that fails a check | `pipelines/lib/qa_gates.py` |
| Health table | Parse and update `HEALTH.md` | `pipelines/lib/health.py` |
| HTTP helper | Shared request headers and GET | `pipelines/lib/httputil.py` |
| EuroLeague client | Fetch EL/EC feeds | `pipelines/lib/euroleague_client.py` |
| Name identity | Normalize player names for matching | `pipelines/lib/identity.py` |
| Name resolve | Map a headline name onto a player id | `pipelines/lib/resolve.py` |
| Claim parse | Classify a rumour headline | `pipelines/lib/claim_parse.py` |
| Contract parse | Read a contract end year from a headline | `pipelines/lib/contract_parse.py` |
| Injury parse | Read status rows from an injury article | `pipelines/lib/injury_parse.py` |
| Export helpers | Shared JSON shaping for players, games, claims, and freshness | `pipelines/export/helpers.py` |
| Export writers | One writer per artifact family: players, teams, competitions, values, games, market | `pipelines/export/` |
| Roster diff | Snapshot rosters and record movements | `pipelines/roster_diff.py` |

Phase 2 may split or replace rows in this table. A replaced module is deleted in the same phase.
