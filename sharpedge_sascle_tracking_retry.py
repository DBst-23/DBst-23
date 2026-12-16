"""Bounded delayed BALLDONTLIE feed retry for SAS@CLE; no pregame mutations.

Read prior already-qualified box and game identity; query only missing categories.
Runs automatically within a finite postgame retry window (UTC dates).
"""
import hashlib,json,os,sys,time
from datetime import datetime,timezone
from pathlib import Path
import sharpedge_defensive_vulnerability as api

GAME=21718275
ORIGINAL_SHA="5e822a5a618ef8c6dac5eca457cb38db22b8e745540a0dd717e6a1c8f36cdd80"
OUT=Path("sascle-tracking-retry")
FOCUS={"Stephon Castle","Julian Champagnie","Victor Wembanyama","Devin Vassell","Donovan Mitchell"}
CATEGORIES=(
 ("passing","stats/tracking","v1",{"type":"passing"}),
 ("catchshoot","stats/tracking","v1",{"type":"catchshoot"}),
 ("pullupshot","stats/tracking","v1",{"type":"pullupshot"}),
 ("drives","stats/tracking","v1",{"type":"drives"}),
 ("possessions","stats/tracking","v1",{"type":"possessions"}),
 ("rebounding","stats/tracking","v1",{"type":"rebounding"}),
 ("shot_defense","stats/defense","v1",{"type":"overall"}),
 ("player_matchups","matchups","v1",{}),
)
def require(c,m):
    if not c: raise ValueError(m)
def game_id(r):
    if r.get("game_id") is not None:return r["game_id"]
    if isinstance(r.get("game"),dict):return r["game"].get("id")
    return None
def run(past):
    data=Path(past).read_bytes()
    require(hashlib.sha256(data).hexdigest()==ORIGINAL_SHA,"original postgame SHA mismatch")
    original=json.loads(data)
    require(original["game_id"]==GAME and original["status"]=="postgame_partial_missing_sources"
       and original["game_status"]=="final_score_reconciled"
       and all(x["check"]=="pass" for x in original["box_reconciliation"].values()),
       "original game identity and official box must pass")
    require(set(original["box_reconciliation"])==FOCUS,"five focus players required")
    now=datetime.now(timezone.utc)
    report={"status":"research_quarantined","original_postgame_run":49732525927,
      "original_artifact":16968352987,"original_summary_sha256":ORIGINAL_SHA,
      "game_id":GAME,"captured_utc":now.isoformat(),"requests":0,"feeds":{},
      "restrictions":["No pregame data mutation","No value imputation","No predictive calibration from one game"],
      "stopping_rule":"No scheduled retries after 2026-12-20T23:59:59Z"}
    OUT.mkdir(exist_ok=True)
    try:
        if now.date().isoformat()>"2026-12-20":
            report["status"]="retry_window_closed"
            return
        missing=[(n,p,v,args) for n,p,v,args in CATEGORIES
                 if original["feeds"].get(n,{}).get("status")=="unavailable_or_delayed"]
        require(missing,"no eligible missing categories")
        api.attempts=0
        api.last=0
        api.CAP=20
        api.SPACING=13
        api.deadline=time.monotonic()+900
        ids=sorted(x["player_id"] for x in original["box_reconciliation"].values())
        for name,path,version,args in missing:
            api.ROOT="https://api.balldontlie.io/nba/"+version+"/"
            params={**args,"game_ids[]":[GAME]}
            if name!="player_matchups":params["player_ids[]"]=ids
            entry={"status":"pending"}
            report["feeds"][name]=entry
            try:
                rows=api.collect(path,params,OUT,name)
                require(all(isinstance(r,dict) for r in rows),"nonobject source row")
                # Identity is mandatory: do not trust a returned row with no game.
                if rows:
                    require(all(game_id(r)==GAME for r in rows),
                            "returned data lacks matching game identity")
                # Validate player identity in feeds that return player_id directly.
                if name!="player_matchups":
                    require(all(r.get("player_id") in (None,*ids) for r in rows),
                            "unexpected player identity")
                entry.update({"status":"new_candidate_needs_field_reconciliation" if rows
                              else "still_unavailable_or_delayed","row_count":len(rows),
                              "game_ids_verified":len(rows) if rows else 0,
                              "player_field_coverage":"pending_manual_review"})
                print(name,entry["status"],len(rows),flush=True)
            except (ValueError,KeyError,TypeError) as exc:
                entry.update(status="blocked",reason=str(exc))
                print(name,"blocked",str(exc),flush=True)
                if any(x in str(exc) for x in ("budget","deadline","HTTP 429","HTTP 401","HTTP 403")):
                    report["status"]="rate_or_access_blocked"
                    break
    finally:
        report["requests"]=api.attempts
        report["finished_utc"]=datetime.now(timezone.utc).isoformat()
        api.write(OUT/"retry_summary.json",report)
        print("RETRY SUMMARY",json.dumps({"requests":report["requests"],"feeds":report["feeds"],
                                           "status":report["status"]}),flush=True)
if __name__=="__main__":
    require(len(sys.argv)==2,"usage: python script.py prior_summary.json")
    run(sys.argv[1])
