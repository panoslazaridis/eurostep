# Basket Index UX proposal

Phase 4a. The live pages are unchanged. Two landing previews are built and unlinked. Choose one before the other pages are redesigned.

## Navigation and page map

Proposed primary destinations: **Players, Clubs, Transfers, Games**, plus search.

| Destination | Opens | Replaces | Existing URLs |
| --- | --- | --- | --- |
| Players | Full valued-player directory | The 25-row values list | `/market/values/` stays and can redirect later |
| Clubs | Club list and club pages | Teams | `/teams/`, `/team/[id]/` |
| Transfers | Moves and rumours as two tabs | Market | `/market/`, `/market/movements/`, `/market/rumours/` |
| Games | This season's standings, results, fixtures | League, with past seasons in a selector | `/league/`, `/historical/`, `/competition/[comp]/[season]/`, `/game/[season]/[gamecode]/` |
| Search | Player and club search | Search | `/search/` |

Unchanged supporting pages: `/`, `/player/[id]/`, `/methodology/`, `/ffp/`.

Desktop shows one search box, not a Search link beside it. Mobile keeps a search control and the four destinations. Preview routes `/preview/landing-a/` and `/preview/landing-b/` are noindex and are not in the nav.

## Wireframes

These are the proposed pages after a landing is chosen. They are not built in this step.

### Home, direction A — 390px

```
[wordmark]                    [search]
WHAT EVERY EURO LEAGUE AND
EUROCUP PLAYER IS WORTH
Values are estimates. Methodology
[ Search a player or club          ]
MOST VALUABLE
1  Vezenkov     Olympiacos   €4.0M–5.7M
2  Nunn         Panathinaikos ...
3  ...
MOVES THAT MATTER
Player  Club → Club          value  Detected
CLUBS BY VALUE
1 Panathinaikos  ████████  €..
GAMES  results update daily →
[Players] [Clubs] [Transfers] [Games]
```

### Home, direction A — 1280px

```
[wordmark]  Players  Clubs  Transfers  Games     [search box]
WHAT EVERY EURO LEAGUE AND EUROCUP PLAYER IS WORTH
Values are estimates. Methodology
[ Search a player or club                              ]

MOST VALUABLE          RISING              FALLING
five rows              hidden when empty   hidden when empty

MOVES THAT MATTER                         CLUBS BY VALUE
five rows, logos, value, status           five bars

GAMES   today tip-offs, then latest results →
footer: data dates, methodology, not affiliated
```

### Home, direction B — 390px

```
[wordmark]                    [search]
WHERE EACH CLUB STANDS
Panathinaikos          €21.1M–28.6M
1 Panathinaikos  ████████
2 Real Madrid    ███████
3 Olympiacos     ███████
...
[ Search a player or club ]
PANATHINAIKOS ROSTER
five valued players
LATEST MOVES
five dated moves
Latest result: ... Results update daily.
```

### Home, direction B — 1280px

```
WHERE EACH CLUB STANDS
leader and total value
eight club bars across the page
[search]

ROSTER OF THE LEADING CLUB     LATEST MOVES
five player rows               five move rows

one latest result, daily update note
```

### Player — 390px

```
Name
Club · position · age · height
€4.0M–5.7M
change and comparison date, if a valid point exists
One sentence on what drives the value
Value history, or the figures if fewer than 3 points
Season stats
Moves
Rumours
Similar players
```

### Player — 1280px

```
Name and facts                         value range and change
driving sentence
history chart                          similar players
stats
moves                                  rumours
```

### Club — 390px

```
Club name
Total value and rank
Roster, sortable by value: age, position, availability
Moves in and out
Games, home or away marked
```

### Club — 1280px

```
Club name          total value    rank
Roster table
Moves in     Moves out
Games
```

### Market / Transfers — 390px

```
[Moves] [Rumours]
Filters open in a sheet
Moves grouped by date, paged
```

### Market / Transfers — 1280px

```
[Moves] [Rumours]     filters in a row
Date heading
move rows
pager
```

## Two landing directions

**Direction A** follows the brief. It opens by saying what the site is, then search, then the market board, then moves that matter, clubs by value, and a slim games strip. Rising and falling stay hidden while the export has no valid same-model comparison. The current export has none, so the preview shows most valuable only.

**Direction B** is the alternative. It opens on the club question: the leading club's total and a ranked club ladder. Search comes after that ladder. The next block is the leading club's roster beside the latest moves, and games are one latest result rather than a strip. A fan who thinks in clubs sees the comparison first. A fan who wants one player's value has to search or open the roster.

Both previews use the current export. Neither is linked from the site.

## Components

Reused:

- Base layout, with a noindex flag for the previews
- Wordmark, FreshnessBar, TeamLogo, InitialsTile
- `displayName`, `formatBand`, `formatDay`
- Existing export readers

New, used only by the previews:

- `LandingSearch` — player and club suggestions, with a normal search form if script does not run
- `ValueBoard` — ranked value rows
- `MoveBoard` — player, both clubs, value, one status
- `ClubValueBar` — club total and comparison bar
- `GameStrip` — fixtures and results
- `site/src/lib/landing.ts` — shared preview data

Not redesigned in this step: PlayerCard, MovementRow, player page, club page, market pages, games pages, and the live home page.
