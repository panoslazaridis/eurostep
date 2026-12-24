# Phase 4 report

Branch: `cursor/phase4a-landing-a059`, from the Phase 4a commit `2a7499df`.
The footer branch and the stash were left alone.

The user chose landing direction B, club totals first, with two changes: a players-by-value board sits below the club board, and the moves section is named Key Moves. The losing preview and the leftover winning preview were deleted. The home page is the chosen landing.

Phase 5 was not started.

## What changed

- Home opens on club totals, then players by value, search, Key Moves, and a games strip. Results update daily. There is no score dash.
- Navigation is Players, Clubs, Transfers, and Games. Desktop has a search box and no Search link. Mobile uses one SVG icon set.
- Existing URLs still work: `/market/values/`, `/market/`, `/market/rumours/`, `/market/movements/`, `/teams/`, `/league/`, `/historical/`, `/player/`, `/team/`, `/game/`, `/search/`.
- Players lists every valued player, with league, club, position, and age filters and sorts by value, change, and age. The filters are written to the URL. Without JavaScript the full list is still on the page.
- A player page shows name, club, position, age, and height, then the value range, a readable rank, one sentence from the stored model factors, value history, stats, moves, rumours, and similar players.
- The value chart uses straight lines and a point on every date. Fewer than three points shows the figures and no chart.
- A club page shows total value and rank, a roster sorted by value with age, position, and availability, moves in and out, and games marked home or away.
- Transfers keeps the existing filters, groups moves by date, and pages them. On a narrow screen the filters open from a button.
- Games shows standings, results, and fixtures first. Availability is below that, grouped by club. Past seasons are in a selector. `/historical/` still opens the archive.
- A game page no longer repeats the score in the middle of the header. The player column stays fixed when the box score scrolls sideways.
- Search folds accents and allows one typo, shows club, position, and value, lists popular players before typing, and keeps the query in the URL.
- Club crests sit on a light plate so dark lettering stays readable. The mobile nav, footer, and keyboard focus were checked against the Phase 4 finish rules.

## Checks

`bash scripts/check.sh` passed.

Home, player, club, transfers, games, the players list, and search were opened at 360, 390, 768, and 1280 px. None of those pages scrolled sideways. Tab focus draws a visible outline.

Screenshots:

- `media/home-360.png`, `home-390.png`, `home-768.png`, `home-1280.png`
- `media/player-360.png`, `player-390.png`, `player-768.png`, `player-1280.png`
- `media/club-360.png`, `club-390.png`, `club-768.png`, `club-1280.png`
- `media/transfers-360.png`, `transfers-390.png`, `transfers-768.png`, `transfers-1280.png`
- `media/games-360.png`, `games-390.png`, `games-768.png`, `games-1280.png`

## Limits

Rising and falling stay hidden while the export has no valid same-model comparison. The current export has none.

Directory and transfer filters update the URL in the browser. A static page cannot filter itself from the query string without that script. The unfiltered list remains available without JavaScript.

No numbers were invented. Values, ranks, ages, and scores come from the current exports.
