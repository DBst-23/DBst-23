"""SharpEdge availability verification gate for daily matchup research.

Two independent provider feeds:
  GET /nba/v1/players/active?player_ids[]=...
  GET /nba/v1/player_injuries?player_ids[]=...
Plus fresh game status from /nba/v1/games.

This is NOT official game-day confirmation. A missing injury row means
"not listed in this provider snapshot", NOT "guaranteed healthy".
Only clean current-roster, not-listed and pre-tip candidates may enter
a provisional RESEARCH Monte Carlo handoff. No betting authorization.
"""
import argparse
import hashlib
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import sharpedge_defensive_vulnerability as provider

ROOT = Path("automatic-matchup-discovery")
BATCH = 20
GATE_VERSION = "sharpedge.availability_gate.v1"
PRE_STATES = frozenset(("pre", "scheduled", "not_started"))
BLOCKING_STATUSES = frozenset((
    "out", "doubtful", "questionable", "probable",
    "day-to-day", "day to day", "inactive", "suspended",
    "gtd", "game time decision", "game-time decision",
    "injured", "ir", "unknown",
))
AVAILABLE_STATUSES = frozenset(("available", "active", "cleared"))

def require(condition, message):
    if not condition:
        raise ValueError(message)

def utc(value):
    d = datetime.fromisoformat(value)
    require(d.tzinfo is not None, "naive UTC timestamp")
    return d.astimezone(timezone.utc)

def eligibility(player_id, historical_team, roster, injuries, game_is_pre):
    """Testable fail-closed decision: no guesses from missing provider feeds."""
    if not game_is_pre:
        return "blocked_game_not_verified_pre_tip"
    if player_id not in roster:
        return "blocked_not_in_active_roster_response"
    current = roster[player_id]
    if current["team"] != historical_team:
        return "blocked_historical_team_differs_from_current_roster"
    reports = injuries.get(player_id, [])
    if len(reports) > 1:
        return "blocked_ambiguous_injury_reports"
    if not reports:
        return "eligible_for_provisional_research_simulation"
    status = str(reports[0].get("status") or "").strip().lower()
    if status in AVAILABLE_STATUSES:
        return "eligible_for_provisional_research_simulation"
    if status in BLOCKING_STATUSES:
        return "blocked_reported_injury_or_uncertainty"
    return "blocked_unknown_injury_status"

def parse_roster(rows, requested):
    roster = {}
    for entry in rows:
        require(isinstance(entry, dict) and type(entry.get("id")) is int,
                "invalid active roster row")
        pid = entry["id"]
        require(pid in requested and pid not in roster,
                "active roster returned foreign or duplicate player ID")
        t = entry.get("team")
        require(isinstance(t, dict) and type(t.get("id")) is int and
                isinstance(t.get("abbreviation"), str) and t["abbreviation"],
                "active roster missing current team identity")
        roster[pid] = {
            "team": t["abbreviation"],
            "team_id": t["id"],
            "name": str(entry.get("first_name") or "") + " " +
                    str(entry.get("last_name") or ""),
        }
    return roster

def parse_injuries(rows, requested, roster):
    injured = defaultdict(list)
    for entry in rows:
        require(isinstance(entry, dict) and isinstance(entry.get("player"), dict),
                "invalid injury record")
        p = entry["player"]
        pid = p.get("id")
        require(type(pid) is int and pid in requested,
                "injury returned foreign or missing player ID")
        if pid in roster and p.get("team_id") is not None:
            require(p["team_id"] == roster[pid]["team_id"],
                    "injury team identity conflicts with current active roster")
        injured[pid].append({
            "status": entry.get("status"),
            "description": entry.get("description"),
            "return_date": entry.get("return_date"),
        })
    return dict(injured)

def validate_source(snapshot, discovery, now):
    require(snapshot.get("schema") == "sharpedge.matchup_slate_snapshot.v1" and
            snapshot.get("status") == "pregame_research_candidate",
            "not a validated source snapshot")
    require(discovery.get("status") == "automatic_research_queue_no_bets",
            "discovery source status unqualified")
    require(snapshot["slate_date"] == discovery["slate_date"] and
            discovery["snapshot_utc"] == snapshot["capture_finished_utc"],
            "source and discovery dates mismatch")
    captured = utc(snapshot["capture_finished_utc"])
    require(captured <= now and
            now.astimezone(ZoneInfo("America/New_York")).date().isoformat() ==
            snapshot["slate_date"],
            "cannot apply current injuries to an older slate")
    require(0 <= (now-captured).total_seconds() <= 60*45,
            "source snapshot stale for real-time availability gating")
    require(len(snapshot["games"]) == len(discovery["matchups"]) and
            {g["game_id"] for g in snapshot["games"]} ==
            {g["game_id"] for g in discovery["matchups"]},
            "discovery game coverage differs from snapshot")
    valid = {}
    for game in discovery["matchups"]:
        for item in game["candidates"]:
            pid = item["player_id"]
            team = item["historical_team"]
            require(type(pid) is int and pid>0 and
                    isinstance(team,str) and team,
                    "candidate has no valid player identity")
            valid.setdefault(pid,set()).add(team)
    return valid

def build_report(snapshot, discovery, roster, injuries, game_states, requested,
                 fetched_utc, original_hashes, errors=None):
    error_text = list(errors or [])
    out = {"version": GATE_VERSION,
           "slate_date": snapshot["slate_date"],
           "captured_utc": fetched_utc,
           "snapshot_utc": snapshot["capture_finished_utc"],
           "source_sha256": original_hashes,
           "data_provider": "BALLDONTLIE NBA v1",
           "active_roster_endpoint": "/nba/v1/players/active",
           "injury_endpoint": "/nba/v1/player_injuries",
           "game_status_endpoint": "/nba/v1/games",
           "injury_rows_absent_mean": "NOT_LISTED_NOT_CONFIRMED_HEALTHY",
           "coverage": {"requested_unique_players": len(requested),
                        "active_roster_rows": len(roster),
                        "players_with_injury_rows": len(injuries)},
           "failures": error_text,
           "matchups": [],
           "model_handoff": [],
           "constraints": [
               "Never promote a candidate if any roster, injury, game-status source query fails.",
               "Active players are roster records, not confirmations of tonight's minutes.",
               "Absence of injury record is not an official game-day available designation.",
               "Questionable, probable, out, doubtful and unknown status are blocked.",
               "Only game status 'pre/scheduled/not_started' may permit provisional research handoff.",
               "Fresh current statuses must not be retroactively applied to older slate forecasts.",
               "No odds or actual market EV; no certified pregame prediction or bet authorization.",
           ]}
    for game in discovery["matchups"]:
        gid=game["game_id"]
        current=game_states.get(gid)
        is_pre=current in PRE_STATES and not error_text
        candidates=[]
        for c in game["candidates"]:
            pid=c["player_id"]
            decision=(eligibility(pid,c["historical_team"],roster,injuries,is_pre)
                      if not error_text else "blocked_provider_coverage_incomplete")
            record={
                "player":c["player"],"player_id":pid,
                "historical_team":c["historical_team"],
                "opponent":c["opponent"],
                "category":c["category"],
                "research_priority_not_probability":c["research_priority_not_probability"],
                "active_roster_verified":pid in roster and
                    roster[pid]["team"]==c["historical_team"] and not error_text,
                "current_team":roster[pid]["team"] if pid in roster else None,
                "injury_reported_status":injuries[pid][0]["status"] if
                    len(injuries.get(pid,[]))==1 else None,
                "injury_report_record_count":len(injuries.get(pid,[])),
                "injury_feed_checked":not bool(error_text),
                "game_provider_status":current,
                "game_pre_tip_checked":is_pre,
                "monte_carlo_gate":decision,
                "actual_lineup_confirmed":False,
                "wager_authorized":False,
            }
            candidates.append(record)
            if decision=="eligible_for_provisional_research_simulation":
                out["model_handoff"].append({
                    "game_id":gid,"player_id":pid,"player":c["player"],
                    "team":c["historical_team"],"opponent":c["opponent"],
                    "category":c["category"],"source_priority":c["research_priority_not_probability"],
                    "status":"provisional_research_only",
                    "game_day_lineup_confirmed":False,"wager_authorized":False,
                })
        out["matchups"].append({
            "game_id":gid,"away":game["away"],"home":game["home"],
            "fresh_game_status":current,"candidates":candidates,
            "eligible_count":sum(x["monte_carlo_gate"] ==
                                 "eligible_for_provisional_research_simulation"
                                 for x in candidates)})
    out["status"]=("source_unavailable_all_candidates_quarantined" if error_text
                   else "provisional_research_handoff_only")
    out["coverage"]["provisional_player_category_candidates"]=len(out["model_handoff"])
    out["coverage"]["blocked_candidates"]=sum(
        len(game["candidates"])-game["eligible_count"] for game in out["matchups"])
    return out

def run(root):
    root=Path(root)
    outpath=root/"injury_roster_gate.json"
    started=datetime.now(timezone.utc)
    raw_source=(root/"slate_snapshot.json").read_bytes()
    raw_discovery=(root/"matchup_discovery.json").read_bytes()
    source=json.loads(raw_source)
    discovery=json.loads(raw_discovery)
    hashes={"slate_snapshot.json":hashlib.sha256(raw_source).hexdigest(),
            "matchup_discovery.json":hashlib.sha256(raw_discovery).hexdigest()}
    require(discovery.get("input_sha256")==hashes["slate_snapshot.json"],
            "discovery has not been computed from this exact source")
    valid=validate_source(source,discovery,started)
    ids=sorted(valid)
    require(ids,"no eligible research players to check")
    provider.ROOT="https://api.balldontlie.io/nba/v1/"
    provider.attempts=0
    provider.last=0
    provider.CAP=24
    provider.SPACING=13
    provider.deadline=time.monotonic()+680
    roster={}
    injuries={}
    states={}
    errors=[]
    try:
        current=provider.collect("games",{
            "start_date":source["slate_date"],
            "end_date":source["slate_date"]},root,"availability_games")
        for g in current:
            gid=g.get("id")
            if gid in {x["game_id"] for x in source["games"]}:
                require(gid not in states,"duplicate game status")
                # Provider status_state='pre' is distinct from a printable game time.
                states[gid]=str(g.get("status_state") or "").lower()
        require(set(states)=={x["game_id"] for x in source["games"]},
                "current game status coverage incomplete")
        active_rows=[]
        injury_rows=[]
        for i in range(0,len(ids),BATCH):
            chunk=ids[i:i+BATCH]
            active_rows.extend(provider.collect(
                "players/active",{"player_ids[]":chunk},root,
                f"availability_roster_batch_{i//BATCH+1:02d}"))
            injury_rows.extend(provider.collect(
                "player_injuries",{"player_ids[]":chunk},root,
                f"availability_injuries_batch_{i//BATCH+1:02d}"))
        roster=parse_roster(active_rows,set(ids))
        injuries=parse_injuries(injury_rows,set(ids),roster)
    except Exception as exc:
        errors.append(str(exc))
        print("AVAILABILITY SOURCE QUARANTINED",errors[-1],flush=True)
    result=build_report(source,discovery,roster,injuries,states,set(ids),
                        datetime.now(timezone.utc).isoformat(),hashes,errors)
    result["provider_api_attempts_including_retries"]=provider.attempts
    root.mkdir(exist_ok=True)
    outpath.write_text(json.dumps(result,indent=2,allow_nan=False))
    lines=["# SharpEdge — automatic active-roster and injury gating","",
        f"Slate **{source['slate_date']}**; verification capture **{result['captured_utc']}**.",
        f"Status: **{result['status']}**.","",
        "| Matchup | Historical candidates checked | Provisional research candidates |",
        "|---|---:|---:|"]
    for g in result["matchups"]:
        lines.append(f"| {g['away']} @ {g['home']} | {len(g['candidates'])} | {g['eligible_count']} |")
    lines+=["",f"Provisional research handoffs: **{len(result['model_handoff'])}**.",
            "Not listed in injury feed ≠ verified healthy or confirmed game-day participant.",
            "Questionable/probable/out/doubtful/unknown or stale/incomplete feeds cannot be promoted.",
            "No automatic wager or validated edge. Confirm game-day lineups before actionable modeling."]
    if errors:lines+=["","**Source errors:**"]+["- "+x for x in errors]
    (root/"injury_roster_gate.md").write_text("\n".join(lines)+"\n")
    print("AVAILABILITY GATE",result["status"],"players",len(ids),
          "provisional",len(result["model_handoff"]),"blocked",
          result["coverage"]["blocked_candidates"],"api",provider.attempts,flush=True)
    return result

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("artifact_dir")
    args=ap.parse_args()
    run(Path(args.artifact_dir))
