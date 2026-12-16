# S0 spike notes — verified API ground truth (2026-07)

Everything below was verified live against the real feeds. Recorded response
samples live in `pipelines/tests/fixtures/`.

## euroleague-api (PyPI 0.1.1, pinned)

All classes take `competition="E"|"U"`; seasons are start-year ints (2025 = 2025-26).
All methods return pandas DataFrames unless noted.

| Need | Verified call |
|---|---|
| Player season stats | `PlayerStats(competition).get_player_stats_single_season(endpoint="traditional", season, statistic_mode="Accumulated"\|"PerGame")` |
| Standings | `Standings(competition).get_standings(season, round_number, endpoint="basicstandings")` |
| Schedule + results | `Schedule(competition).get_schedule(season)` — 20 cols incl. `gamecode, date, homecode, awaycode, played` |
| Per-game player box scores | `BoxScoreData(competition).get_players_boxscore_stats(season, gamecode)` |
| Gamecodes per season | any class: `.get_gamecodes_season(season)` |

Player stat rows key on `player.code` (canonical Basket Index player id) and
`player.team.code`. Season stats do NOT include birth date / position /
country — those come from the people feed below.

## Raw roster feed (not wrapped by the package)

```
GET https://api-live.euroleague.net/v2/competitions/{E|U}/seasons/{E2025}/clubs
GET https://api-live.euroleague.net/v2/competitions/{E|U}/seasons/{E2025}/clubs/{code}/people
```

- No auth. v3 does not exist for these resources (400 UnsupportedApiVersion).
- `/people` returns all club personnel; **filter `type == "J"`** (typeName "Player").
- Player records include: `person.code`, `person.name`, `person.country`,
  `person.height`, `person.birthDate`, plus stint fields `active`,
  `startDate`, `endDate`, `dorsal`, `positionName`, and **`lastTeam`**
  (free-text origin club — gives movement origins even from outside EL/EC).
- Next-season rosters go live during the off-season (E2026/U2026 already
  populated in July 2026) → daily snapshots must target the *upcoming* season
  during summer.

## Club counts (QA-gate calibration)

E2024: 18, E2025: 20, E2026: 20 · U2024: 20, U2025: 20, **U2026: 32**.
The spec's "20 EC" gate is wrong for 2026-27 → gates use per-competition
ranges: E 16–24, U 16–36.

## Open item (deploy-time)

GitHub Actions runner IP access to `api-live.euroleague.net` is untested
(needs a repo on GitHub). Mitigation already built in:
`euroleague_client.py` honours `EL_PROXY_URL`; if runners get 403, set that
secret and pass it through in the workflows — no code change.
