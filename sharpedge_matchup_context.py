"""Offline matchup context qualification; no fitted adjustments or forecasts."""
import hashlib
import json
import math
import statistics as st
import sys
from datetime import date, datetime
from pathlib import Path

CUTOFF="2026-12-15"
TEAMS={"SAS":27,"CLE":6}
FIELDS=("pace","off_rating","def_rating","net_rating","oreb_pct","dreb_pct","ts_pct","efg_pct")

def require(ok,msg):
    if not ok: raise ValueError(msg)

def regular(g):
    return not g["postseason"] and g.get("ist_stage")!="Championship"

def summarize(rows):
    if not rows: return {"n":0}
    return {"n":len(rows),"mean_points_for":st.mean(r["points_for"] for r in rows),
            "mean_points_against":st.mean(r["points_against"] for r in rows),
            "mean_margin":st.mean(r["points_for"]-r["points_against"] for r in rows),
            "mean_regulation_points_for":st.mean(r["regulation_points_for"] for r in rows),
            "mean_regulation_points_against":st.mean(r["regulation_points_against"] for r in rows)}

def schedule_rows(games,team):
    rows=[]
    seen=set()
    for g in games:
        day=date.fromisoformat(g["date"][:10])
        require(g["season"]==2026 and day<date.fromisoformat(CUTOFF)
                and (g.get("status_state") or g["status"].lower())=="final","schedule scope")
        require(g["id"] not in seen,"duplicate game")
        seen.add(g["id"])
        home=g["home_team"]["id"]==TEAMS[team]
        require(home != (g["visitor_team"]["id"]==TEAMS[team]),"team identity")
        own,opp=("home","visitor") if home else ("visitor","home")
        require(type(g["period"]) is int and g["period"]>=4,"invalid period")
        def scores(side):
            full=g[side+"_team_score"]
            quarters=[g[side+"_q"+str(i)] for i in range(1,5)]
            require(all(type(x) is int and x>=0 for x in [full,*quarters]),"invalid score")
            reg=sum(quarters)
            require(full>=reg and (g["period"]>4 or full==reg),"score integrity")
            return full,reg
        pf,rf=scores(own)
        pa,ra=scores(opp)
        rows.append({"game_id":g["id"],"date":day.isoformat(),"home":home,
                     "opponent":g[opp+"_team"]["abbreviation"],"regular_candidate":regular(g),
                     "ist_stage":g.get("ist_stage"),"ot_periods":g["period"]-4,
                     "points_for":pf,"points_against":pa,
                     "regulation_points_for":rf,"regulation_points_against":ra})
    return sorted(rows,key=lambda r:(r["date"],r["game_id"]))

def self_test():
    require(not regular({"postseason":False,"ist_stage":"Championship"}),"cup test")
    require(regular({"postseason":False,"ist_stage":"West Semifinal"}),"semifinal test")
    require(not regular({"postseason":True}),"postseason test")
    require(summarize([])=={"n":0},"empty test")

def main():
    self_test()
    base,advanced,workload,out=map(Path,sys.argv[1:])
    hashes={}
    def read(root,name):
        raw=(root/name).read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    b=read(base,"summary.json")
    a=read(advanced,"advanced_features.json")
    c=read(advanced,"context_snapshots.json")
    w=read(workload,"workload_rotation.json")
    require(b["internal_checks"]=="pass" and b["cutoff_exclusive"]==CUTOFF,"base scope")
    require(a["source_artifacts"]==[16863988313,16871394569] and a["joined_count"]==40
            and a["cutoff_exclusive"]==CUTOFF,"advanced scope")
    require(w["source_artifacts"]==[16867960220,16876649609]
            and w["cutoff_exclusive"]==CUTOFF and w["input_sha256"]["advanced_features.json"]==hashes["advanced_features.json"],"workload lineage")
    require(c["status"]=="quarantined_context_only","context scope")
    data=c["data"]
    snapshots={r["team"]["abbreviation"]:r for r in data["team_advanced"]["data"]}
    require(len(data["team_advanced"]["data"])==2 and set(snapshots)==set(TEAMS),"team snapshot coverage")
    teams={}
    for team,tid in TEAMS.items():
        body=read(base,team+"_schedule_page_1.json")
        require(body["meta"].get("next_cursor") is None,"incomplete schedule")
        rows=schedule_rows(body["data"],team)
        reg=[r for r in rows if r["regular_candidate"]]
        excluded=[r for r in rows if not r["regular_candidate"]]
        snap=snapshots[team]
        require(snap["team"]["id"]==tid and snap["season"]==2026 and snap["season_type"]=="regular","team snapshot identity")
        stats=snap["stats"]
        for f in FIELDS:
            require(type(stats.get(f)) in (int,float) and math.isfinite(stats[f]),"bad team stat "+f)
        require(stats["pace"]>0 and min(stats["off_rating"],stats["def_rating"])>0,"invalid rating")
        require(all(0<=stats[f]<=1 for f in ("oreb_pct","dreb_pct","ts_pct","efg_pct")),"percentage units")
        wins=sum(r["points_for"]>r["points_against"] for r in reg)
        losses=sum(r["points_for"]<r["points_against"] for r in reg)
        scope=(len(reg)==stats["gp"] and wins==stats["w"] and losses==stats["l"])
        teams[team]={"schedule_count":len(rows),"candidate_regular_count":len(reg),
                     "excluded_games":excluded,"provider_gp":stats["gp"],
                     "candidate_wins":wins,"candidate_losses":losses,
                     "provider_wins":stats["w"],"provider_losses":stats["l"],
                     "scope_status":"count_and_record_match_not_game_membership_proof" if scope else "unresolved",
                     "schedule_profiles":{"all_regular_candidate":summarize(reg),"l10":summarize(reg[-10:]),
                        "home":summarize([r for r in reg if r["home"]]),
                        "away":summarize([r for r in reg if not r["home"]])},
                     "provider_stats_quarantined":{f:stats[f] for f in FIELDS},
                     "last_game_date":rows[-1]["date"],
                     "calendar_days_since_last_game":(date.fromisoformat(CUTOFF)-date.fromisoformat(rows[-1]["date"])).days,
                     "schedule_rows":rows}
        print(team,"schedule",len(rows),"regular candidate",len(reg),"provider",stats["gp"],"scope",scope)
    injuries=[]
    for r in data["injuries"]["data"]:
        p=r["player"]
        require(p["team_id"] in TEAMS.values(),"injury team scope")
        injuries.append({"player_id":p["id"],"team_id":p["team_id"],"name":p["first_name"]+" "+p["last_name"],"status":r["status"]})
    report={"status":"research_only_context_qualification","source_artifacts":[16863988313,16876649609,16879172973],
            "input_sha256":hashes,"cutoff_exclusive":CUTOFF,"target":{"away":"SAS","home":"CLE","date":CUTOFF,"identity_status":"user_attested"},
            "teams":teams,"provider_capture_metadata":a["advanced_capture"],
            "injury_snapshot_quarantined":injuries,"projected_lineup_rows":len(data["projected_lineups"]["data"]),
            "adjustments":{"pace":None,"defense":None,"rebound_supply":None,"rest":None,"availability":None},
            "limitations":["Cup championship exclusion is a candidate scope rule; aggregate agreement is not proof of identical game membership.",
             "Team season snapshots are not lagged per historical game; no predictive training use.",
             "Schedule scores do not identify possessions, missed-shot supply or player-specific defense.",
             "Rest gaps use provider game dates; no travel or verified tipoff intervals.",
             "No fitted coefficients, forecasts, probabilities, edges, or EV."]}
    out.mkdir(parents=True,exist_ok=True)
    (out/"matchup_context.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Context qualification complete; adjustments disabled; zero provider requests")

if __name__=="__main__":
    main()
