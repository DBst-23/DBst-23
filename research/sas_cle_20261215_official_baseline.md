# SharpEdge SAS @ CLE — Official Postmortem Baseline

**Game:** Tuesday, 2026-12-15, Rocket Arena, Cleveland. **Final:** SAS 117, CLE 113. Four regulation quarters; no overtime.

**Independent source:** User-uploaded NBA Official Scorer's Report (19 pages), SHA-256 `06fb022ca427e2907ba01312cbeb9633c88c5f9c1db46ef591d9e87732e629ca`.

## Official final outcomes

| Player | MIN | PTS | REB | AST | 3PM/3PA |
|---|---:|---:|---:|---:|---:|
| Stephon Castle | 35:49 | 23 | 6 | **14** | 3/7 |
| Julian Champagnie | 32:06 | 6 | 4 | 2 | **1/5** |
| Victor Wembanyama | 30:59 | **39** | 12 | 1 | 2/5 |
| Devin Vassell | 36:06 | 16 | 2 | 0 | 2/5 |
| Donovan Mitchell | 36:25 | 23 | 6 | 7 | 2/7 |

## Within-game diagnostics (observed, not model inferences)

- **Castle assists by quarter:** 4, 3, 2, 5 = **14**. All **five turnovers** were recorded in Q3. NBA final-box memo says Castle tied his career high in assists.
- **Champagnie 3PA by quarter:** 2, 0, 2, 1 = **5**, with only **one make**, in Q1. Need postgame catch-and-shoot versus pull-up attribution before evaluating 3PA opportunity quality.
- **Wembanyama points by quarter:** 2, 7, 11, 19 = **39**; second half **30**. Need drives, touches, shot chart, FT generation, and matchup context before interpreting increased second-half scoring.
- Team comparison: SAS 90 FGA vs CLE 77; SAS 8 team turnovers vs CLE 17; SAS 18 second-chance points vs CLE 5. Team possessions and actual defensive coverage should not be invented from these box aggregates.

## Postgame source controls

1. Resolve NBA BDL game ID from SAS @ CLE and verify 117–113 final.
2. Compare five players' official box score and minutes to BALLDONTLIE. A mismatch blocks promotion.
3. Gather BDL game tracking: **passing, catchshoot, pullupshot, drives, possessions, rebounding**. Also attempt game shot defense, V2 advanced (period 0), player matchups, lineup stats and shot charts. Persist raw API pages and classify unavailable/delayed/blocked separately from actual zero.
4. Compare against untouched frozen pregame forecasts **only after** data reconciliation; do not infer closing William Hill odds, outcome probabilities or EV without the actual frozen market inputs.
5. Record postmortem in the existing backtest log and use calibration changes only after a longitudinal holdout, not based on one game's outcome.

**Collector:** `sharpedge_sascle_postmortem_bdl.py`; **workflow:** `.github/workflows/sharpedge_sascle_postmortem_bdl.yml`.

**Status:** Ground-truth complete; advanced data pending collector artifact. Research/quarantined, no betting execution.
