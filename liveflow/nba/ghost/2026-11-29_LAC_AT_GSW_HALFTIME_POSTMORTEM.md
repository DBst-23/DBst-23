# NBA LIVE-FLOW research postmortem — LAC at GSW, 2026-11-29

**Status:** GHOST / research only. Not admitted to strict chronological holdout. No wager or executable price verified.

## Provenance and chronology

- Game: LA Clippers at Golden State Warriors, Chase Center; NBA game ID 0022600310.
- Halftime input supplied in chat: LAC 59, GSW 50 (Q1 31–22; Q2 28–28). User pasted first-half box and play-by-play. Q2 ended 6:29 p.m. Pacific per pasted play-by-play; Q3 began 6:46 p.m. Pacific. These are game clock/report times, not verified ingestion timestamps.
- Market screenshots supplied after the first halftime extrapolation: full-game total 220.5 (-115 both sides); LAC full-game team total 112.5 (-115 both); GSW team total 107.5 (over -105, under -125); LAC -5.5 / GSW +5.5 (-115 both); moneyline LAC -210, GSW +165. Book and screenshot capture time not verified. These are **full-game** markets, not H2 lines.
- Initial chat baseline, before market screenshots: repeated each team's first-half points, yielding 118–100 LAC and total 218. This was arithmetic, not an NBA simulation.
- Subsequent chat research simulation, after market screenshots and before the final score was supplied: 100,000 seeded Monte Carlo draws (seed 292926), based on first-half FGA/3PA/3PM/2PM/FTA/FTM and explicit generic shooting priors. **Market-blind status: no** (screenshot lines were known); **independent immutable pre-result freeze: no**. Do not present this as a B.003 production run.
- Outcome: LAC 103, GSW 105, regulation final; quarters LAC 31/28/25/19, GSW 22/28/30/25. Verified against NBA game summary: https://www.nba.com/game/lac-vs-gsw-0022600310 . Supplied box score provides detail; gamebook PDF ingestion remains outside this repository's strict source gate.

## Forecast versus outcome

| Measure | Initial arithmetic baseline | Research simulation mean | Simulation median | Result | Simulation mean error (forecast - actual) |
|---|---:|---:|---:|---:|---:|
| LAC full game | 118 | 116.71 | 116 | 103 | +13.71 |
| GSW full game | 100 | 103.10 | 103 | 105 | -1.90 |
| Full game total | 218 | 219.81 | 219 | 208 | +11.81 |
| H2 LAC | 59 | 57.71 | unavailable | 44 | +13.71 |
| H2 GSW | 50 | 53.10 | unavailable | 55 | -1.90 |
| H2 total | 109 | 110.81 | 110 | 99 | +11.81 |
| LAC final margin | +18 | +13.61 | +14 | -2 | +15.61 |

The single-game absolute errors equal the magnitudes shown; a cohort MAE or mean/median *error* is not available from one game.

## Halftime sportsbook versus model versus finish

All listed prices are from the user-provided halftime screenshots. Their capture timestamp and book are unverified; odds may have changed or been suspended before execution. Market numbers are **full-game** lines; H2 amounts below are arithmetic remaining points at halftime, not separately quoted second-half wagers.

| Full-game metric | Halftime sportsbook line | Implied H2 from 59–50 | Research simulation mean | Actual full game | Market line minus actual | Model mean minus market |
|---|---:|---:|---:|---:|---:|---:|
| Total points | 220.5 | 111.5 more combined | 219.81 | 208 | +12.5 | -0.69 |
| LAC team points | 112.5 | 53.5 more | 116.71 | 103 | +9.5 | +4.21 |
| GSW team points | 107.5 | 57.5 more | 103.10 | 105 | +2.5 | -4.40 |
| LAC final margin | +5.5 (LAC -5.5) | LAC H2 -3.5 / GSW H2 +3.5 | +13.61 | -2 | +7.5 | +8.11 |

The actual H2 was **LAC 44, GSW 55, total 99, LAC margin -11**. Both the book's full-game total line and the research mean overshot the final total. The model's biggest miss was LAC: it projected 4.21 more points than the team-total line and 13.71 more than LAC scored. The Warriors side of the model missed by only 1.90 points.

Prices at the screenshot: game total O/U 220.5 -115/-115; LAC team O/U 112.5 -115/-115; GSW team O/U 107.5 -105/-125; LAC -5.5 / GSW +5.5 -115/-115; ML LAC -210 / GSW +165. The two displayed team totals sum to 220.0, while the game total is 220.5; that half-point difference is normal market line spacing, not a reconciliation error. Do not infer H2 quoted prices from these full-game quotes.

## Snapshot line grading — hypothetical only, no recorded wagers

| Screenshot market | Result | Winning side | Research simulation probability for listed over/cover | Single-event Brier component |
|---|---:|---|---:|---:|
| Full total 220.5 | 208 | Under | Over 47.3% | 0.224 |
| LAC team total 112.5 | 103 | Under | Over 62.9% | 0.396 |
| GSW team total 107.5 | 105 | Under | Over 34.0% | 0.115 |
| LAC -5.5 | lost by 2 | GSW +5.5 | LAC cover 70.2% | 0.492 |
| LAC -210 / GSW +165 | GSW won | GSW moneyline | No win probability computed | — |

Brier values are squared single-outcome errors for the listed over/cover probabilities, **not calibration measurements**. No-vig edge, CLV and hypothetical ROI are withheld: quote timing/executability and eligible frozen forecast are unverified. No real bet has been reported.

## Diagnostic

- LAC second-half scoring dropped to 44: first-half three-point shooting 10/23 became 2/9 after halftime; FGA fell 46 to 41. Model projected 57.71 H2 LAC, 13.71 too high.
- GSW second-half scoring reached 55: three-point shooting 7/25 became 9/21; model projected 53.10 H2 GSW, 1.90 low.
- GSW outscored LAC 55–44 after halftime and won 105–103 on Gui Santos's final basket. LAC's nine-point halftime lead was not durable.
- Failure mode: shot-mix/volume and rotation changes were not adequately represented by a first-half shooting model; generic priors and simulated spread variance were not validated. The apparent LAC team-total over / LAC spread probabilities were false positives on this game. A single outcome does not quantify persistent model bias.

## Follow-up gate

Keep this as a research example. For strict admission, capture licensed Q2-end/Q3-start evidence, model configuration and immutable forecast before reading market/outcome, a timestamped executable sportsbook quote, source-rights evidence, and consistent regulation/OT labels. Compare baseline and candidate across a chronological cohort before interpreting edge or ROI.
