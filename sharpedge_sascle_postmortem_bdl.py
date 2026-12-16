"""SAS@CLE 2026-12-15 postgame BALLDONTLIE extraction.

Research-only; never alters frozen pregame inputs. Requires repo secret on Actions.
Advanced feeds may be delayed after the final buzzer; missing != zero.
"""
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import sharpedge_defensive_vulnerability as api

TRUTH = Path("research/sas_cle_20261215_official_truth.json")
OUT = Path("sascle-postmortem-bdl")
BASE = "https://api.balldontlie.io/nba/v1/"
SOURCE_RUN = 49692791895
SOURCE_ARTIFACT = 16950788769
FIELDS = ("pts", "reb", "ast", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta")
CATEGORIES = (
    ("passing", "stats/tracking", "v1", {"type": "passing"}),
    ("catchshoot", "stats/tracking", "v1", {"type": "catchshoot"}),
    ("pullupshot", "stats/tracking", "v1", {"type": "pullupshot"}),
    ("drives", "stats/tracking", "v1", {"type": "drives"}),
    ("possessions", "stats/tracking", "v1", {"type": "possessions"}),
    ("rebounding", "stats/tracking", "v1", {"type": "rebounding"}),
    ("shot_defense", "stats/defense", "v1", {"type": "overall"}),
    ("v2_advanced", "stats/advanced", "v2", {"period": 0}),
    ("player_matchups", "matchups", "v1", {}),
    ("lineup_stats", "lineup_stats", "v1", {}),
    ("shot_charts", "shot_charts", "v1", {}),
)

def require(ok, message):
    if not ok:
        raise ValueError(message)

def player_name(r):
    p = r.get("player")
    if not isinstance(p, dict):
        return None
    return " ".join((str(p.get("first_name", "")), str(p.get("last_name", "")))).strip()

def record_game_id(r):
    if r.get("game_id") is not None:
        return r["game_id"]
    if isinstance(r.get("game"), dict):
        return r["game"].get("id")
    return None

def game_final(g):
    state = g.get("status_state")
    return str(state).lower() == "final" if state is not None else str(g.get("status", "")).lower() == "final"

def minutes(s):
    raw = s.get("min")
    if isinstance(raw, (float, int)) and not isinstance(raw, bool):
        return float(raw)
    if isinstance(raw, str):
        parts = raw.split(":")
        if len(parts) == 2 and all(p.isdigit() for p in parts) and 0 <= int(parts[1]) < 60:
            return int(parts[0]) + int(parts[1])/60
        if raw.isdigit():
            return float(raw)
    return None

def verify_box(rows, truth, gid, team_ids):
    expected = truth["focus"]
    indexed = {}
    all_seen = set()
    for s in rows:
        require(isinstance(s, dict), "nonobject box row")
        require(record_game_id(s) == gid, "wrong game in box response")
        p = s.get("player")
        team = s.get("team")
        require(isinstance(p, dict) and isinstance(team, dict), "box identities absent")
        key = (p.get("id"), team.get("id"))
        require(key not in all_seen, "duplicate player-game box row")
        all_seen.add(key)
        label = player_name(s)
        if label in expected:
            require(team.get("abbreviation") == expected[label]["team"], "focus team mismatch: " + label)
            indexed[label] = s
    require(set(indexed) == set(expected), "focus box records missing; provider may not be ready")
    comparisons = {}
    for label, s in indexed.items():
        mismatches = {}
        for field in FIELDS:
            actual = s.get(field)
            target = expected[label][field]
            if type(actual) is not int or actual != target:
                mismatches[field] = {"provider": actual, "official": target}
        m = minutes(s)
        tm, ts = map(int, expected[label]["min"].split(":"))
        if m is None or abs(m-(tm+ts/60)) > 1.0:
            mismatches["min"] = {"provider": s.get("min"), "official": expected[label]["min"]}
        comparisons[label] = {
            "player_id": s["player"]["id"], "team_id": team_ids[expected[label]["team"]],
            "check": "pass" if not mismatches else "mismatch", "mismatches": mismatches
        }
    require(all(v["check"] == "pass" for v in comparisons.values()),
            "official box reconciliation mismatch; do not promote provider data")
    return comparisons

def selftest():
    truth = json.loads(TRUTH.read_text())
    g = truth["result"]
    require(sum(g["quarter_scores"]["SAS"]) == 117, "SAS quarter identity")
    require(sum(g["quarter_scores"]["CLE"]) == 113, "CLE quarter identity")
    require(g["periods"] == 4 and not g["overtime"], "OT identity")
    require(truth["focus"]["Stephon Castle"]["ast"] == 14, "Castle ground truth")
    require(truth["focus"]["Julian Champagnie"]["fg3a"] == 5, "Champagnie ground truth")
    require(minutes({"min":"35:49"}) > 35.8, "minute parsing")
    print("Offline truth and input invariants PASS")

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    truth = json.loads(TRUTH.read_text())
    api.ROOT = BASE
    api.CAP = 48
    api.SPACING = 13
    api.deadline = time.monotonic() + 1250
    report = {
        "event": truth["event"], "date_local": truth["date_local"],
        "official_pdf_sha256": truth["pdf_sha256"],
        "status": "postgame_collecting",
        "quarantine": True,
        "pregame_frozen": {"run_id": SOURCE_RUN, "artifact_id": SOURCE_ARTIFACT,
                           "used_as_inputs": False, "comparison_status": "not_run"},
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "feeds": {}, "limitations": [
            "Advanced feeds can be delayed hours to a day after game completion.",
            "A missing advanced row is unavailable, never a zero-valued performance.",
            "One game cannot establish calibration or prove a betting edge.",
            "Tracking/shot charts cannot certify exact defensive schemes.",
            "No closing William Hill line is retrieved or inferred."
        ]
    }
    fatal = False
    try:
        games = api.collect("games", {"start_date":"2026-12-15", "end_date":"2026-12-16"},
                            OUT, "game_discovery")
        candidates = [g for g in games if isinstance(g, dict) and
                      g.get("home_team", {}).get("abbreviation") == "CLE" and
                      g.get("visitor_team", {}).get("abbreviation") == "SAS"]
        require(len(candidates) == 1, "SAS@CLE game identity unavailable or ambiguous")
        g = candidates[0]
        require(game_final(g) and g.get("season") == 2026, "game not finalized for 2026 season")
        require(g.get("home_team_score") == 113 and g.get("visitor_team_score") == 117,
                "provider final score differs from official gamebook")
        gid = g["id"]
        require(type(gid) is int and gid > 0, "invalid game id")
        team_ids = {"CLE": g["home_team"]["id"], "SAS": g["visitor_team"]["id"]}
        require(team_ids["SAS"] != team_ids["CLE"], "duplicate team ID")
        report["game_id"] = gid
        report["game_status"] = "final_score_reconciled"
        report["teams"] = team_ids
        report["feeds"]["games"] = {"status":"reconciled", "game_id":gid}
        box = api.collect("stats", {"game_ids[]":[gid], "period":0}, OUT, "box")
        comparisons = verify_box(box, truth, gid, team_ids)
        report["box_reconciliation"] = comparisons
        report["feeds"]["box"] = {"status":"reconciled", "rows":len(box),
                                   "focus_players":len(comparisons)}
        focus_ids = {v["player_id"] for v in comparisons.values()}
        for name, path, version, args in CATEGORIES:
            entry = {"status": "pending"}
            report["feeds"][name] = entry
            api.ROOT = ("https://api.balldontlie.io/nba/v2/" if version == "v2" else BASE)
            try:
                params = dict(args, **{"game_ids[]":[gid]})
                if name in ("passing", "catchshoot", "pullupshot", "drives", "possessions", "rebounding", "shot_defense", "v2_advanced"):
                    params["player_ids[]"] = sorted(focus_ids)
                rows = api.collect(path, params, OUT, name)
                matched, unverified = [], []
                for r in rows:
                    require(isinstance(r, dict), name + ": nonobject row")
                    row_gid = record_game_id(r)
                    if row_gid is None:
                        unverified.append(r)
                        continue
                    require(row_gid == gid, name + ": game mismatch")
                    if r.get("player_id") is not None and name not in ("lineup_stats","shot_charts","player_matchups"):
                        require(r["player_id"] in focus_ids, name + ": player mismatch")
                    matched.append(r)
                entry.update(status="complete_candidate" if rows and not unverified
                             else "partial_unverified_rows" if unverified else "unavailable_or_delayed",
                             rows=len(rows), game_id_verified=len(matched),
                             unverifiable_rows=len(unverified))
                if name in ("passing", "catchshoot", "pullupshot", "drives", "possessions", "rebounding"):
                    entry["focus"] = {
                        label: next((r.get("stats", {}) for r in matched
                                     if r.get("player_id") == p["player_id"]), None)
                        for label, p in comparisons.items()
                    }
                    entry["focus_missing"] = [label for label,v in entry["focus"].items() if v is None]
                print(name, entry["status"], entry["rows"], flush=True)
            except (ValueError, KeyError, TypeError) as exc:
                entry.update(status="blocked", reason=str(exc))
                print(name, "blocked", str(exc), flush=True)
                if any(z in str(exc) for z in ("budget", "deadline", "HTTP 429", "HTTP 401", "HTTP 403")):
                    report["limitations"].append("Stopped further categories after API rate/access budget event.")
                    break
        report["status"] = ("postgame_partial_missing_sources" if any(
            e.get("status") != "complete_candidate" for k,e in report["feeds"].items()
            if k != "games" and k != "box") else "postgame_advanced_candidate")
        report["note"] = "Data acquisition only; independent model comparison remains separate."
    except (ValueError, KeyError, TypeError) as exc:
        report["status"] = "blocked_do_not_promote"
        report["fatal_error"] = str(exc)
        fatal = True
        print("POSTGAME BLOCKED:", str(exc), flush=True)
    finally:
        report["requests_including_retries"] = api.attempts
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        api.write(OUT / "summary.json", report)
        print(json.dumps({"status":report["status"],"game_id":report.get("game_id"),
                          "requests":api.attempts,"feeds":{k:v["status"] for k,v in report["feeds"].items()}},
                         indent=2), flush=True)
    if fatal:
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--selftest":
        selftest()
    else:
        main()
