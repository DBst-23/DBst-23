# SharpEdge — rolling project handoff

**Checkpoint:** 2026-12-17 09:00 UTC session reconciliation (game-day availability pending) | **Handoff format:** v1.0  
**Canonical location:** `main:SHARPEDGE_HANDOFF.md`  
**Status:** Research and validation; no new production or wagering authorization.

## 1. Resume here

**Current focus:** NBA defensive vulnerability × offensive compatibility, with matchup-first player-opportunity research. The matchup determines the player, not the reverse.

**Exact next action:** Obtain and verify the newest official Dallas and Philadelphia game-day injury/starting-lineup reports for December 17, then freeze a timestamped availability scenario for Flagg points, Edgecombe assists and conditional Risacher workload. Reuse DAL@PHI artifact 17093073155 and offline readback 50006019139; no repeat provider historical pulls. Only after availability verification, capture paired exact sportsbook lines/prices with timestamps; no wagers or model calibration assumed. If tip has passed, label research live/retrospective rather than backdating.

**Opening prompt for a fresh ChatGPT workspace:**

> Charlotte, read SHARPEDGE_HANDOFF.md on main in DBst-23/DBst-23 through GitHub. Reconcile it against the latest commits, open PRs and relevant workflow runs. Resume the exact next action, one step at a time. Reuse verified frozen artifacts; do not rebuild completed modules, rerun paid requests, or invent missing inputs. Update the handoff when we reach the next checkpoint.

GitHub is the durable project record; ChatGPT is the analytical and operational workspace. This file is a compact index, not a substitute for source evidence.

## 2. Model and module state

Main checkpoint before this documentation commit: [d913726](https://github.com/DBst-23/DBst-23/commit/d913726ad82426fe24fcd2045b1ba9ee14967e9e).

| Component | Version / state | Evidence |
| --- | --- | --- |
| Opportunity-based Monte Carlo | V2.0, retrospective research candidate; not production | [PR #87](https://github.com/DBst-23/DBst-23/pull/87) |
| Defensive vulnerability profiling | V1.0, merged | [#88](https://github.com/DBst-23/DBst-23/pull/88) |
| Offensive/defensive normalization | V1.0, merged | [#89](https://github.com/DBst-23/DBst-23/pull/89) |
| Play-type opportunity diagnostic | V1.0, merged with identity repair | [#90](https://github.com/DBst-23/DBst-23/pull/90), [#91](https://github.com/DBst-23/DBst-23/pull/91) |
| Player opportunity attribution | V1.0, merged | [#92](https://github.com/DBst-23/DBst-23/pull/92) |
| Rotation-conditioned opportunity Monte Carlo | V2.1, merged, offline research; SAS–CLE execution after tip | [#93](https://github.com/DBst-23/DBst-23/pull/93) |
| SAS–CLE postmortem, tracking recovery and retrospective audit | Merged | [#94](https://github.com/DBst-23/DBst-23/pull/94), [#95](https://github.com/DBst-23/DBst-23/pull/95), [#97](https://github.com/DBst-23/DBst-23/pull/97) |
| SAS–TOR pre-tip source freeze and opportunity MC | V1 research, merged | [#96](https://github.com/DBst-23/DBst-23/pull/96), [#98](https://github.com/DBst-23/DBst-23/pull/98), [#102](https://github.com/DBst-23/DBst-23/pull/102) |
| Automatic matchup discovery | V1.0 + batching repair, merged | [#99](https://github.com/DBst-23/DBst-23/pull/99), [#100](https://github.com/DBst-23/DBst-23/pull/100) |
| Automatic injury / active-roster gate | V1.1 integrated, merged; provisional eligibility only | [#101](https://github.com/DBst-23/DBst-23/pull/101) |
| DAL–PHI targeted matchup capture | Open, research only | [#103](https://github.com/DBst-23/DBst-23/pull/103) |
| NBA LIVE-FLOW halftime | B.003, separate private odds repository; guarded pilot infrastructure, chronological holdout pending | Consult private repository with authorized access |

Merged does not mean calibrated, production-approved, or profitable. Do not infer a new global model version from a module version.

## 3. Active research — DAL @ PHI, December 17

Scheduled tip recorded in PR #103: 2026-12-18 00:00 UTC (December 17, 4 PM Pacific). Verify current schedule and status before acting.

- [PR #103](https://github.com/DBst-23/DBst-23/pull/103), branch `sharpedge/dal-phi-targeted-research-20261217`, inspected head `3372bfa551f7cf4287b88505df0f999f951e5be9`.
- [Targeted collection run 50005239852](https://github.com/DBst-23/DBst-23/actions/runs/50005239852): success; 25 profiles, 14 new API requests, 12 recovered pages according to recorded audit.
- [Artifact 17093073155](https://github.com/DBst-23/DBst-23/actions/runs/50005239852/artifacts/17093073155), checked non-expired; retention ends 2027-03-17 07:56:41 UTC. Archive SHA-256: `3c341694c9fd9fa6c5913eaf92e377034ddeb204fd8d7994d8388f71c6aead95`. Artifact upload timestamp 2026-12-17 07:59:49 UTC; distinguish capture timestamps inside source records from upload timestamps.
- [Offline readback 50006019139](https://github.com/DBst-23/DBst-23/actions/runs/50006019139): success, zero new provider requests.
- [Recorded matchup audit and descriptive outputs](https://github.com/DBst-23/DBst-23/pull/103#issuecomment-7799401613): Flagg points/rim opportunities, Edgecombe assists, Risacher workload conditional on official Washington availability. Existing 25k historical bootstraps are descriptive, not calibrated matchup probabilities. Do not treat positional screenshots as verified coverage data.
- No verified two-sided market prices or qualified edge established at this checkpoint.
- Review blocker: [Codex P1 finding](https://github.com/DBst-23/DBst-23/pull/103#discussion_r4958907730) remains unresolved (outdated thread). Latest inspected `verify_rows` skips non-target opponent players after validating requested game ID. Verify target-team/game completeness, chronology, duplicate detection and tests before resolving or merging; do not equate successful run with full review clearance.


### December 17 workspace reconfirmation

- Confirmed `main` head `6ef2b83e777cb1a1846046934cfbf996cd8d8f07` at reconciliation, including this canonical handoff; PR #103 remains open at `3372bfa551f7cf4287b88505df0f999f951e5be9`.
- Latest DAL@PHI targeted run 50005239852 and offline readback 50006019139 completed successfully. Artifact 17093073155 remains unexpired, as independently checked this session. No new API calls were initiated in this workspace recovery.
- Official NBA 2026-12-17 00:00 ET injury report corroborates DAL@PHI at 7 PM ET and lists PHI Brown/Wade/Philon questionable, Hukporti out; DAL NOT YET SUBMITTED. This is a timestamped snapshot, **not** final game-day availability or a confirmed starting lineup. Source: https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-17_12_00AM.pdf
- Reviewed user-supplied Prep Madness season/L10/L5 zone and positional evidence. Preserve as screenshot-derived hypotheses; do not assume rank direction or lineup confirmation. The frozen matchup audit favors research on Flagg points/rim attempts, Edgecombe assists, then Risacher minutes/points conditional on Washington's confirmed status.
- PR #103 Codex P1 target/opponent verification finding remains unresolved despite successful offline workflow. Verify full per-game team/row completeness and duplicate/chronology safeguards before merging. No verified William Hill prices, qualified edge, or production release at this checkpoint.

## 4. Completed evidence and pending research

| Research | Source pointer | Disposition |
| --- | --- | --- |
| Automatic slate hunt | [Run 49937578602](https://github.com/DBst-23/DBst-23/actions/runs/49937578602), artifact 17062474514 | 13 matchups; availability gate integrated; provisional candidates only |
| SAS–CLE rotation attribution | Run 49692791895, artifact 16950788769 | Frozen historical inputs; retrospective candidate |
| SAS–CLE tracking recovery | Run 49734629402, artifact 17049118514 | Postgame recovery; see #97 |
| SAS–TOR pre-tip historical inputs | Run 49908366914, artifact 17050443642 | Frozen pregame source |
| SAS–TOR Castle scenario | Run 49910738723, artifact 17050028331 | Frozen research scenario; see #102 for availability context |
| Dec 16 scheme hypothesis baselines and external finals | [Research log](research/screenshot_scheme_matchups_20261216.md) | BDL same-game box reconciliation and coverage verification pending |

Artifact IDs above other than the active DAL–PHI artifact are historical references from PRs/logs; check retention and access before use. Raw provider data must remain within applicable licensing and access controls.

## 5. Priority queue

- [ ] P0: Resume DAL–PHI from frozen evidence; refresh official availability and verify exact event identity and chronology.
- [ ] P0: When source-supported and appropriate, capture timestamped exact market lines and both prices; distinguish quotes from illustrative thresholds. Do not claim edge from uncalibrated frequencies.
- [ ] P0: Proceed to the next owner-selected Prep Madness matchup and prioritize lawful, bounded data preservation while provider access remains available. Confirm subscription expiry/quota; never assume a remaining balance.
- [ ] P1: Complete PR #103 review and tests, including target-team completeness; merge only after review.
- [ ] P1: Reconcile six December 16 game boxes and any available tracking against frozen baselines; keep actuals separate.
- [ ] P1: Validate defensive coverage and player-opportunity attribution; do not infer scheme from aggregate shot zones alone.
- [ ] P2: Build and test matchup-conditioned distributions against a frozen baseline; chronological holdout, calibration and error metrics.
- [ ] P3: Resume B.003 halftime holdout with verified halftime timestamps, matched prices, frozen model output, regulation/OT policy and private cross-run credit guard. No paid calls without owner approval and budget validation.

Other open PRs at checkpoint: #64, #61, #55, #54, #53, #34, #32, #7. These are deferred unless relevant to the active task; check current state before touching them. Legacy SharpEdge Data Pull run 49967262601 failed; cause not investigated in this handoff. Do not rerun blindly.

## 6. Operating protocol

1. Matchup-first discovery in both directions; owner-selected targeted research takes priority over redundant full-slate pulls. Daily automatic discovery is configured for 16:00 UTC plus manual dispatch; inspect scheduled execution and quota rather than assuming it ran.
2. Use season, L10 and L5, minutes, usage, shot zones, verified tracking, play types, roster and availability. Treat missing as unavailable, never zero. Historical roster membership is not current eligibility.
3. Preserve immutable source IDs, timestamps, hashes, model versions and forecast times. Separate descriptive, prospective, retrospective and postgame layers. Reject leakage, partial cohorts and unverified identities.
4. For simulations, report mean, median, SD, quantiles, integer PMF, over/under/push probabilities and assumptions. Use measured opportunity volume and conversion where supported; flag proxies and unvalidated scenario multipliers.
5. Compute no-vig comparisons and EV only when validated forecasts and appropriate timestamped prices exist. Never promote a research candidate on single-game results. Evaluate MAE, bias, Brier, calibration, coverage, CLV and hypothetical ROI where supported.
6. Postmortem: compare frozen forecasts with official actuals, preserve rolling L5/L10 and playoff-series context, flag minutes/rotation, pace, shot profile and rebound environment. Document keep/modify/revert recommendations without automatic retraining on one result.
7. Use direct, sequential collaboration and clickable source links. Read compact summaries first; retrieve large artifacts only when necessary. Do not reissue paid pulls to reconstruct a chat.

## 7. Durable record and maintenance

- [Backtest_Logbook](Backtest_Logbook/), [postmortems](postmortems/), [nba_postmortems](nba_postmortems/), [rolling_form](rolling_form/), [patches](patches/), [research](research/), [documentation index](DOCUMENTATION_INDEX.md), [architecture](ARCHITECTURE.md).
- At the start of a work session, read this file and check current branch heads, open PRs, relevant workflow conclusions and artifact retention. Live repository evidence supersedes stale checkpoint statements.
- At the end of each major session, update this same root file: checkpoint time, exact next action, model/module states, active branches and SHAs, completed work, source run/artifact IDs, expiration, blockers and deferred items. Keep the document compact; link detailed evidence instead of duplicating it.
- Read the latest file and blob SHA before updating; reconcile concurrent changes. Preserve prior checkpoints in Git history rather than adding competing handoff files. Verify the committed file after each update.
- This public repository handoff must not contain credentials, private conversation links, private odds payloads, personal account data or restricted raw provider records. Use authorized private storage for those records and record only permissible references.
- This is a human/assistant-maintained rolling checkpoint, not an autonomous updater. No workflow changes, model deployments, paid API requests or unrelated PR merges are authorized by creating it.

