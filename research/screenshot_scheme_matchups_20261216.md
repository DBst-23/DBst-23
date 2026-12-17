# SharpEdge — December 16, 2026: screenshot scheme-hypothesis comparison

**Source:** Authenticated BALLDONTLIE historical boxes and opponent aggregates, GitHub Actions [run 49937578602](https://github.com/DBst-23/DBst-23/actions/runs/49937578602), artifact **17062474514**. Data extraction completed **2026-12-17 00:12:40 UTC**. Historical inputs exclude Dec 16 target games.

**Scope:** 10 unique players, 5 opponents, 4 screenshot scheme classes. Kyrie Irving appears in two classes. These are **recent historical baselines**, not December 16 postgame outcomes.

| Player (team vs opponent) | Screenshot hypothesis | N | PTS mean/median | REB mean/median | AST mean/median | Opp PTS allowed | Opp midrange FGA |
|---|---|---:|---:|---:|---:|---:|---:|
| Trae Young (WAS vs BOS) | Pull-up vs drop | 5 | 17.2 / 16 | 2.6 / 2 | 8.8 / 10 | 102.8 | 8.3 |
| Shai Gilgeous-Alexander (OKC vs SAC) | Pull-up vs drop | 5 | 28.8 / 31 | 5.6 / 6 | 6.6 / 6 | 118.6 | 8.7 |
| Kyrie Irving (DAL vs BKN) | Isolation vs switch; guard vs bigs | 4 | 16.0 / 15.5 | 3.75 / 4 | 6 / 6 | 116.4 | 6.2 |
| James Harden (CLE vs ORL) | Isolation vs switch | 5 | 18.2 / 19 | 4.6 / 5 | 7.2 / 9 | 108.8 | 9.4 |
| Victor Wembanyama (SAS vs TOR) | Big vs small-ball | 5 | 38.0 / 39 | 12.2 / 14 | 2.6 / 1 | 111.9 | 8.3 |
| Caleb Martin (DAL vs BKN) | Guard vs bigs | 2 | 5.5 / 5.5 | 2.5 / 2.5 | 3.5 / 3.5 | 116.4 | 6.2 |
| Tyler Herro (MIL vs HOU) | Guard vs bigs | 5 | 17.8 / 19 | 3.4 / 4 | 5.2 / 5 | 109.7 | 10.5 |
| Ryan Rollins (MIL vs HOU) | Guard vs bigs | 5 | 11.6 / 12 | 2.2 / 2 | 3.8 / 4 | 109.7 | 10.5 |
| Brayden Burries (MIL vs HOU) | Guard vs bigs | 5 | 13.0 / 13 | 5.4 / 6 | 3.2 / 4 | 109.7 | 10.5 |
| AJ Green (MIL vs HOU) | Guard vs bigs | 0 | unavailable | unavailable | unavailable | 109.7 | 10.5 |

## Interpretation
- The screenshot's "drop", "switch", "small-ball" and "double-big" descriptions are **untested classification hypotheses**, not validated possession-level coverages.
- Midrange FGA and opponent PTS allowed are **team-level season aggregates**; they do not demonstrate any player's actual efficiency against drop, switch or other coverages.
- The screenshot's numeric "+2.91" etc. cannot be treated as a quantified point edge or betting probability without the source's documented definitions.
- The extracted cohort comprises the opponent teams' most recent 5 **team games**, so individual samples vary with DNPs (e.g., Caleb Martin n=2, Kyrie n=4, AJ Green n=0).
- The source cohort does not include the Dec 16 outcomes. Do not label historical baseline figures as Dec 16 observed performance.

## Next source-verification gate
Collect and reconcile each Dec 16 game box, IDs **21718277 (WAS@BOS), 21718288 (SAC@OKC), 21718282 (DAL@BKN), 21718281 (CLE@ORL), 21718283 (SAS@TOR), 21718289 (MIL@HOU)**. Add verified tracking/defender matchup and lineups. Freeze baseline; record raw pages and timestamps. No probability, simulation or EV claims without calibrated predictions and priced sportsbook snapshots.

**Disposition:** DESCRIPTIVE_BASELINE_COMPLETE / SCHEME_UNVERIFIED / NO_QUALIFIED_BETTING_EDGE.
