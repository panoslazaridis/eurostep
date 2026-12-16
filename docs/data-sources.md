# Basket Index data sources: contracts, fees, budgets, rumours, injuries, fantasy, NBA

Dec 7, 2026 · @Panos

## 1. Executive summary

1. There is no official salary data for EuroLeague or EuroCup. Every salary figure we could ever show is `reported`, and realistically covers the top 20 to 40 EuroLeague players per season, not rosters.
2. Contract **length** is the exception: clubs routinely announce end years ("until 2028") in official releases. Contract end year can be `official` for a majority of EuroLeague players if we parse club and EuroLeague announcements.
3. Transfer fees barely exist. What exists are buyouts, reported occasionally (low single-digit % of moves). Ship as `reported` with human review, expect nulls.
4. Per-club budgets: skip as a player-adjacent fact. Only a handful of clubs publish official figures. League-level FFP thresholds are official and worth showing.
5. Injuries: EuroLeague publishes an **official injury report every round**, sourced from clubs. This is the best new layer we can ship in 30 days.
6. Fantasy prices: the official EuroLeague Fantasy Challenge has per-player credit prices, but no public API. Ship only after written permission from EuroLeague; otherwise skip.
7. Rumours: shippable in 30 days as an RSS-driven, attributed, gated feed from 2 to 3 outlets. Reddit (commercial use needs a contract) and X (pay-per-read) are phase 2.
8. NBA/G League: stats.nba.com is unusable from cloud IPs and Basketball-Reference forbids building a competing database from scraped data. Use Wikidata for identity and a paid API (BallDontLie or Sportradar) for stats.
9. Shippable in 30 days: official injuries, official contract end years (partial), gated rumour feed, NBA identity grounding, FFP context.
10. Not shippable, ever or without money: complete salaries, transfer fee coverage, per-club budgets, fantasy prices without permission, licensed NBA/G League depth without a paid feed.

## 2. Source matrix

Coverage percentages are estimates unless stated. "EL" = EuroLeague, "EC" = EuroCup.

### Layer 1: Contracts, salaries, length

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost / licence | ToS / scraping risk | Schema mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Club official sites + euroleaguebasketball.net news (signing / extension releases) | Player, club, contract end year or length, sometimes option years ("2+1"). Almost never salary. | EL: est. 60 to 80% of signings state length. EC: lower, est. 40 to 60%. | HTML news pages, \~38 club sites + league site; many clubs post in local language | Same day as signing | High (it is the contract party) | Free | Low if we store facts + URL, not article text. Check robots.txt per club. | `contract_years`, `contract_end_season`, `source_url`, provenance `official` | **Use now** (LLM extraction from release text, human review on first 2 weeks) |
| Eurohoops "Rosters and transfers index" (per season, per club) https://www.eurohoops.net/en/trademarks/1986338/euroleague-rosters-and-transfers-index-2026-2027/ | Arrivals, departures, extensions, expiring contracts per EL club; states tables are built from official statements | All EL clubs, current season | HTML, one long article updated through the window | Several updates per week in summer | Medium-high for moves; it is a secondary compilation | Free to read | Medium: single page, but republishing their tables would be copying. Use only as a cross-check / discovery list. | Discovery queue for `contract_years`; never the cited source | **Use with human review** (as a checklist, cite the club release instead) |
| Eurohoops annual "Top 10 EuroLeague salaries" (EN/GR/ES/TR editions) https://www.eurohoops.net/en/trademarks/2008414/the-top-10-euroleague-salaries-of-2026-27-the-32m-line-is-official/ | Top 10 net salaries in USD, club, sometimes contract end year | 10 players a season, EL only | HTML, once a year (September) | Annual | Medium: insider-sourced, unverified, consistent methodology (net, USD) | Free | Low at 1 page/year | `salary_net_usd` (do not label as EUR), provenance `reported` | **Use with human review** |
| BasketNews (salary/payroll analyses, individual deal reports) https://basketnews.com | Individual reported salaries, club player-payroll rankings | Est. 20 to 50 EL players/season with a figure; EC rare | HTML articles, EN + LT | Ad hoc | Medium; strong in Lithuania/Baltics and with agents | Free (some paywalled pieces) | Low if facts + URL only | `salary`, `salary_basis` (net/gross/unknown), provenance `reported` | **Use with human review** |
| Sportando (IT/EN) https://sportando.basketball | Deal reports incl. years, occasional figures, Italian/Spanish market strength | Broad European coverage, thin on figures | HTML / RSS (confirm) | Daily | Medium; aggregates a lot from local press, so check for duplication | Free | Low | Same as above | **Use with human review** |
| Eurobasket.com player database | Profiles, career history, some contract notes | Very wide (claims 940k profiles) | Paywalled HTML | Daily | Medium-high for career history | Subscription | High: subscriber content, no licence for redistribution | n/a | **Skip** (unless licensed in writing) |
| salarysport.com and similar salary aggregators | Top-N lists | \~12 players | HTML | Annual | Unknown provenance; re-publishes others' reporting | n/a | n/a | n/a | **Skip** (cite originals) |

Note on normalisation: EL salaries are reported as **net** (clubs pay the tax), in USD by Eurohoops, in EUR by Spanish/Greek press, and often unspecified. Store `amount`, `currency`, `basis` (net/gross/unknown) as reported. Do not convert to a single `salary_eur` without a visible "converted" flag, and never convert net to gross.

### Layer 2: Transfer fees (buyouts)

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Eurohoops / BasketNews / Sportando / local press deal reports | Buyout paid between clubs (e.g. Barcelona receiving ~~€900K in the Moses Wright move to Milan, July 2026), asking prices (Olympiacos asking $3M for Walkup), NBA-out clause amounts (~~$850K typical) | Est. under 5% of moves carry any figure; most are "undisclosed buyout" | HTML / RSS | Summer-heavy | Medium; asking prices are not fees | Free | Low (facts + URL) | `fee_eur` only when paid and reported; `fee_type` = buyout / nba\_out\_clause / asking; provenance `reported` | **Use with human review**, show "undisclosed" by default |
| Club official releases | Almost never state the amount; sometimes confirm a buyout occurred | Low | HTML | Same day | High | Free | Low | `fee_disclosed=false`, provenance `official` | **Use now** for the boolean only |

Rule: never display an asking price as a fee. NBA-out clauses are a contract property (`nba_out_clause_amount`), not a transfer.

### Layer 3: Club budgets / salary-cap figures

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EuroLeague Financial Stability and Fair Play Regulations announcements (via euroleaguebasketball.net, reported by Eurohoops) | League-wide Average Licensed Clubs Defined Revenues (€19.49M for 2025-26), Low/Base/High remuneration levels, sanctions (e.g. ASVEL owing \~€1.2M for under-spending) | League-wide, not per club (sanctions per club when announced) | HTML press releases | Annual + ad hoc | High | Free | Low | League context page; provenance `official` | **Use now** (context, not per-club) |
| Club official budget announcements (e.g. Zalgiris €21.7M, of which €14.4M player and staff salaries; Dubai €16M) | Total budget, sometimes salary share | Est. 4 to 8 of 20 EL clubs per season; EC very patchy | HTML | Annual | High | Free | Low | `club_budget_eur`, provenance `official` | **Monitor** |
| Statutory accounts (Real Madrid and Barcelona annual reports; Serbian APR filings for Zvezda/Partizan; listed-company filings) | Basketball section revenue/costs/losses | A few clubs, 6 to 12 months lagged | PDF | Annual | High but accounting-scope varies | Free | Low | Same | **Monitor** |
| BasketNews player-payroll estimates per club | Estimated payroll ranking | All EL clubs | HTML | Once or twice per season | Medium-low (estimates) | Free | Low | provenance `reported` | **Skip** for v1 |

Verdict for the layer: **skip per-club budgets in v1.** Fewer than half the clubs have an official number, and mixing official, accounting and estimated figures in one column is exactly the fabricated completeness we want to avoid.

### Layer 4: Transfer rumours / trending

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Eurohoops (EN, GR, ES, TR, IT editions) | Headline, URL, timestamp, author, player/club names in text | All EL, most EC | WordPress site; RSS feed likely (confirm per edition) | Many per day | Medium; mixes own reporting with relays of local press | Free | Low with RSS + headline + link; EU press publishers' right means no full text or long snippets | Claim object: `status=rumour/reported`, `source_url`, `source_outlet`, `published_at` | **Use now** (behind gates) |
| BasketNews (EN, LT) | Same; strongest original transfer reporting in the market | All EL, decent EC | HTML; RSS to confirm | Many per day | Medium-high for its own scoops | Free | Low (same rules) | Same | **Use now** (behind gates) |
| Sportando | Same; high volume, Italian/Spanish focus | Wide incl. domestic leagues | RSS (confirm) | Many per day | Medium; heavy relaying, dedupe against originals | Free | Low | Same | **Use with human review** |
| Primary local outlets: Greece (Gazzetta, SDNA, Sport24), Spain (Gigantes, Marca, AS), Italy (La Gazzetta dello Sport), Serbia (Mozzart Sport, Sportal), Turkey (Fanatik, Ajansspor), Israel (Sport5, ONE), Lithuania (BasketNews LT), France (L'Equipe, BeBasket) | Original scoops for their market | Club-specific | HTML / RSS, non-English | Daily | Varies by outlet and journalist; home-club bias is real | Free | Low with headline + link | Same + `language` | **Monitor** (add per language once translation + entity resolution is proven) |
| X (journalist accounts) | Post text, author, time, URL | Fast-moving; most scoops break here | Official API, pay-per-use (\~$0.005 per post read) | Real time | Varies by account; must score per author | Est. under $100/month for \~30 accounts | Medium: X developer terms govern storage and display; embed rather than copy | `source_type=social`, `author_handle` | **Monitor** (phase 2) |
| Reddit (r/Euroleague) | Posts, comments, links | Fan aggregation, mostly links to the outlets above | Official Data API (OAuth) | Real time | Low as a source, useful as an attention signal | Free only non-commercial; commercial use needs a negotiated agreement | High for a monetised product without an agreement | Attention signal only, never a source | **Skip** (until commercial status is clear) |

### Layer 5: Long-term injuries / expected return

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EuroLeague official injury report (per round, euroleaguebasketball.net news, "as reported by the clubs") | Player, club, game, status (out / questionable / game-time decision / available), short reason, sometimes timeline ("sidelined 7 to 9 months"), plus notes when a club has not filed | All EL clubs every round, but clubs do not always file | Semi-structured HTML article per round | Updated before each game day | High for status; timelines are club-stated estimates | Free | Low-medium: league content; store extracted facts + URL. Ask EuroLeague whether a structured feed exists. | `injury_status`, `injury_body_part` (only if stated), `expected_return_text`, `expected_return_date` (only if a date is stated), `reported_at`, provenance `official` | **Use now** |
| Club official sites / X accounts | Medical reports, surgery announcements with timelines | All clubs, irregular | HTML / X | Same day | High | Free | Low | Same, provenance `official` | **Use with human review** (fallback for long-term cases) |
| EuroCup equivalent report | Unknown | Unverified | n/a | n/a | n/a | n/a | n/a | n/a | **Open question** |
| Media injury reports (Eurohoops relays of the official report, local press) | Same plus speculation | Wide | HTML | Daily | Medium | Free | Low | provenance `reported` | **Skip** for status; official report is better |

Rule: never derive an injury from a rumour, a missed game or a box-score absence. "Did not play" is a stat; "injured" is a claim that needs a source.

### Layer 6: EuroLeague Fantasy values

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EuroLeague Fantasy Challenge (official game) | Player price in credits (e.g. Vezenkov 17.0), round-to-round price change, fantasy points (PIR-based), head-coach prices | All registered EL players; EL only | No public API; the game's web client uses internal JSON endpoints | Updated after every round | High (it is the game's own number) | Free to play; data licence unknown | Medium-high: undocumented, can change any season, and EuroLeague terms elsewhere prohibit data extraction from their platforms (e.g. EuroLeague TV terms) | `fantasy_price_credits`, `fantasy_price_delta`, `fantasy_round`, provenance `official` | **Use with written permission only**; otherwise skip |
| Fantasy tips articles (RotoWire, Eurohoops, euroleaguebasketball.net) | A few prices per article | 5 to 15 players per round | HTML | Weekly | High for quoted prices | Free | Low but useless at scale | n/a | **Skip** |
| Dunkest | Own fantasy game with credit values and price variation rules | Need to confirm whether it still runs a EuroLeague game | App / web | Per round | n/a | n/a | Unofficial, separate game | n/a | **Skip** (an unofficial game's prices add nothing) |

Goodhart's law note: fantasy price is driven by recent PIR relative to starting price. Do not feed it into the value model. At most, use it as an external sanity check on the production term.

### Layer 7: NBA + G League player/career database

| Source | Fields | Coverage | Access | Freshness | Reliability | Cost | ToS risk | Mapping | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Wikidata (SPARQL / dumps) | Name variants, birth date, nationality, height, draft, teams, external IDs (NBA.com, Basketball-Reference, EuroLeague and others where present) | Strong for NBA veterans and notable EL players; weak for fringe G League players | Public SPARQL endpoint + weekly dumps | Community-edited, days | Medium; user-edited, so treat as identity glue, not stats | CC0 | Very low | `player_xref`, `dob`, `nba_draft`, provenance `reported` | **Use now** (identity resolution) |
| BALLDONTLIE API | NBA players, games, box scores, season averages, injuries (paid tiers); also sells separate EuroLeague and ACB subscriptions | NBA full; G League not evident; EL as add-on | Paid REST API, key auth | Daily / near live | Medium-high (commercial reseller) | Tiered per league; free tier limited | Low (licensed API terms) | `nba_career_stats`, `nba_injury`, provenance `derived` | **Use now** for NBA; evaluate its EL feed as a fallback to our unofficial EL endpoints |
| Sportradar NBA + G League APIs | Rosters, profiles, daily transfers, free agents, injuries, linked IDs across NBA/G League/NCAA | NBA + G League complete | Licensed REST API | Minutes | High | Enterprise pricing (sales conversation) | Low (licensed) | Same + `gleague_*` | **Use if budget allows**; best G League option |
| nba\_api (stats.nba.com, stats.gleague.nba.com) | Everything | Full | Undocumented endpoints | Live | High data, unstable endpoints | Free | High: cloud and datacenter IPs are blocked, Akamai bot protection | n/a | **Skip** for the pipeline |
| Basketball-Reference / Sports Reference | Career stats, contracts | Full | HTML, \~20 req/min limit | Daily | High | Paid data licence on request | High: terms bar using their data to build a competing database | n/a | **Skip** (or license) |
| NBA.com official transactions page | Signings, waivers, two-way, G League assignments | NBA | HTML | Daily | High | Free | Medium (NBA.com terms) | `status`, provenance `official` | **Monitor** |

## 3. Recommended stack (max 2 per layer)

| Layer | Primary | Fallback |
| --- | --- | --- |
| Contracts / length | Club + EuroLeague official signing releases (end year, `official`) | Eurohoops / BasketNews salary reports (`reported`, human review) |
| Transfer fees | Reported buyouts from BasketNews / Eurohoops (`reported`, human review) | Club release boolean "buyout paid, undisclosed" (`official`) |
| Club budgets | Skip per club. Show EuroLeague FFP thresholds (`official`) | None |
| Rumours | RSS: Eurohoops (multi-language) + BasketNews, gated | X journalist list (phase 2) |
| Injuries | EuroLeague official injury report (`official`) | Club official medical updates (`official`, review) |
| Fantasy | EuroLeague Fantasy Challenge, only with written permission | None (show nothing) |
| NBA / G League | Wikidata for identity + BALLDONTLIE for NBA stats/injuries | Sportradar if G League depth is required |

## 4. Do-not-use list

- **Transfermarkt**: it does not cover basketball. Anything that says "Transfermarkt-style values" for basketball is someone else's opinion. Our model stays.
- **Eurobasket.com scraping**: paywalled subscriber content, no redistribution licence.
- **Basketball-Reference scraping**: terms explicitly bar building a competing data store from their data; also rate limited.
- **nba\_api / stats.nba.com from cloud**: blocked by IP and TLS fingerprinting; any workaround (residential proxies) is evasion, not access.
- **Reddit Data API in a monetised product without an agreement**: commercial use requires a negotiated contract.
- **Marketplace "EuroLeague APIs" (Zylalabs, Apify actors and similar)**: resellers of the same unofficial endpoints with an extra failure point and unclear rights.
- **Salary aggregator sites (salarysport and similar)**: re-publish others' reporting; cite the original or nothing.
- **Betting-site and SEO content** about salaries or transfers: no original reporting, often stale.
- **Asking prices as fees, fantasy prices as market values, box-score absences as injuries**: each converts one kind of fact into another and breaks provenance.

## 5. Minimal viable rumour design

Principle: we display **claims made by named sources**, never our own belief about a move. Each claim resolves against the official roster diff we already run.

**Claim object.** `player_id`, `from_club`, `to_club` (or "NBA team(s)" with names if stated), `claim_type` (interest / talks / agreement / medical / official), `source_outlet`, `author`, `language`, `source_url`, `published_at`, `ingested_at`, `syndicated_from` (if the article cites another outlet). No article body stored; a one-line summary we write ourselves.

**Confidence score (0 to 100).**

- Source tier: club official 100 (becomes `confirmed_roster`), tier-1 original reporter 40, tier-2 outlet 25, relay/aggregator 10, social/forum 0 to 10.
- Independent corroboration: +15 per additional **independent** original source, capped. Relays of the same scoop count once (dedupe on `syndicated_from` and near-duplicate headlines).
- Specificity: +10 if contract length or amount is stated; +10 for claim\_type agreement.
- Decay: half-life 7 days in season, 14 days in the summer window; drops off the trending list below 20.
- Source track record: after one season, replace fixed tiers with each outlet's measured hit rate (claims later confirmed by roster diff). Watch Goodhart here: score on agreement-level claims, not on volume.

**Trending.** Rank by sum of decayed, deduplicated, independent mentions over 72 hours. Show at most 10 items.

**QA gates (in the spirit of `movement_explosion`).**

1. **Two-source gate**: nothing enters Trending on a single source. Single-source claims appear only on the player page as "Reported by X".
2. **Syndication spike gate**: if mentions for a player rise more than 5× baseline in 24 hours but come from one origin cluster, hold for review.
3. **Entity gate**: the player must resolve to an EL/EC roster ID or an NBA/G League ID with name + DOB match. Unresolved names are dropped, not guessed.
4. **Contradiction gate**: if the official roster diff shows an extension or the target club fills the slot, auto-mark the claim "did not happen" and keep it visible in history (this is what makes the feed honest).
5. **No-health gate**: rumour ingestion can never write injury fields.
6. **Language gate**: non-English claims need a human check until translation + extraction precision is measured above an agreed threshold.

**UI rules.** "Linked with", never "will join". Outlet name and link on every item. No percentages shown to users in v1 (show a 3-level label: single report / multiple reports / agreement reported). No odds, no countdowns.

How this most likely fails: tier-1 outlets relay each other within minutes, so naive counting turns one scoop into "five sources". The dedupe step is the product, not a detail.

## 6. Open questions to answer before building

1. **EuroLeague relationship.** We already depend on unofficial EuroLeague endpoints. Will EuroLeague license (or at least approve) use of its stats feed, injury report and Fantasy Challenge prices? One conversation could unlock three layers or kill one.
2. **Is Basket Index commercial?** Ads, subscriptions or affiliate links change the answer for Reddit, X, Sports Reference and fantasy data.
3. **Health data.** Injury information about identifiable people is special-category data under UK/EU GDPR. We need a lawful basis and a retention rule (e.g. delete injury detail at season end, keep only "missed N games") before storing it.
4. **Press publishers' right.** EU copyright rules give publishers rights over online use of their articles beyond very short extracts. Confirm with counsel that headline + link + our own one-line summary is acceptable in the markets we serve.
5. **Does EuroCup publish an official injury report?** Not verified.
6. **Salary basis.** Do we show net USD as reported, or not show salaries at all in v1? Mixing net/gross/currencies is the biggest accuracy risk in Layer 1.
7. **Paid NBA data budget.** BALLDONTLIE tier vs Sportradar quote vs NBA-only via Wikidata identity and no stats.
8. **Human review capacity.** Who reviews contract extractions, buyouts and non-English rumours, and within what SLA? If nobody, those layers ship empty, which is acceptable.
9. **Domestic leagues.** Are ACB, LBA, Greek, Turkish, ABA, Israeli leagues in scope for contracts? Each adds a language and a new set of club sites.

## Sources

- EuroLeague official injury report, example round: https://www.euroleaguebasketball.net/euroleague/news/injury-report-round-15-el2526
- Eurohoops, Top 10 EuroLeague salaries 2026-27: https://www.eurohoops.net/en/trademarks/2008414/the-top-10-euroleague-salaries-of-2026-27-the-32m-line-is-official/
- Eurohoops, EuroLeague rosters and transfers index 2026-27: https://www.eurohoops.net/en/trademarks/1986338/euroleague-rosters-and-transfers-index-2026-2027/
- Eurohoops, EuroLeague FFP remuneration levels: https://www.eurohoops.net/en/euroleague/1793379/average-a-license-club-revenues-announced-at-e195m-as-euroleague-proceeds-with-financial-fair
- Eurohoops, Zalgiris official budget: https://www.eurohoops.net/en/euroleague/1875744/zalgiris-announces-season-budget-euroleague
- Eurohoops, ASVEL FFP sanction: https://www.eurohoops.net/en/euroleague/1995458/asvel-owes-e1-2m-after-spending-below-the-lower-level-permitted-by-euroleague-ffp/
- Eurohoops, NBA-out clause buyout figure: https://www.eurohoops.net/en/bet/2013397/betting-on-euroleague-teams-that-might-lose-their-stars-to-the-nba-mid-contract/
- EuroLeague Fantasy Challenge 2025-26 announcement: https://www.eurohoops.net/en/euroleague/1863394/euroleague-fantasy-upgrades/
- Sports Reference data use policy: https://www.sports-reference.com/data\_use.html
- X API pricing: https://docs.x.com/x-api/getting-started/pricing
- Reddit Data API terms: https://www.redditinc.com/policies/data-api-terms
- BALLDONTLIE: https://balldontlie.io
- Sportradar G League API: https://developer.sportradar.com/basketball/reference/g-league-overview
- nba\_api: https://github.com/swar/nba\_api
