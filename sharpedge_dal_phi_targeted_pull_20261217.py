"""Single-matchup BALLDONTLIE snapshot: DAL@PHI Dec 17 2026.
One bounded GitHub run. Raw data plus L5/L10/season summaries, not a wager model.
Sources are frozen only as-of runtime; snapshots after tipoff are NOT pregame.
"""
import json,math,statistics,time,hashlib,random
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import sharpedge_defensive_vulnerability as api

ROOT=Path("research-output/dal_phi_20261217")
DATE="2026-12-17"; END="2026-12-16"; SEASON=2026
TIP_UTC=datetime.fromisoformat("2026-12-18T00:00:00+00:00")
POSITIONS={
 "PHI": {"PG":{"opp":"DAL","weakness":"PG rebounds #28, +0.8","markets":["reb"]},
         "SG":{"opp":"DAL","weakness":"SG points #25, +2.2; assists #25, +0.7","markets":["pts","ast","fg3m"]},
         "C":{"opp":"DAL","weakness":"C blocks #27, +0.47","markets":["blk"]}},
 "DAL": {"PG":{"opp":"PHI","weakness":"PG rebounds #30, +1.4","markets":["reb"]},
         "SG":{"opp":"PHI","weakness":"SG points #27, +2.7; threes #26, +0.4","markets":["pts","fg3m"]}}
}
# Raw user images contain positions and chart ranks; they are manually transcribed
# contextual hypotheses, not independent opponent-vs-individual stats.
USER_CONTEXT={
 "PHI_vs_SG":{"pts_allowed":27.6,"rank_weakness":27,"differential":2.7,
              "threes_allowed":4.0,"threes_rank":26,"threes_diff":0.4},
 "PHI_vs_PG_reb":{"reb_allowed":6.7,"rank_weakness":30,"differential":1.4},
 "DAL_vs_SG":{"pts_allowed":27.0,"rank_weakness":25,"differential":2.2,
              "ast_allowed":6.5,"ast_rank":25,"ast_diff":0.7},
 "DAL_vs_PG_reb":{"reb_allowed":6.1,"rank_weakness":28,"differential":0.8},
 "DAL_vs_C_blocks":{"blocks_allowed":2.25,"rank_weakness":27,"differential":0.47},
 "DAL_defense_restricted_area":{"season_rank":17,"l10_rank":4,"l5_rank":6},
 "DAL_defense_above_break_three":{"season_rank":15,"l10_rank":10,"l5_rank":5},
 "DAL_defense_corner_threes":{"left_l5_rank":28,"right_l5_rank":25},
 "PHI_shooting_mix_from_vs_tab":{"rim_pct":39,"paint_pct":22,"mid_pct":15,
                                 "above_break_three_pct":20,"corners_pct_each":2}
}
def req(ok,msg):
    if not ok:raise ValueError(msg)
def minutes(v):
    if isinstance(v,str):
        arr=v.split(":")
        if len(arr) in (1,2) and all(x.isdigit() for x in arr) and (len(arr)==1 or int(arr[1])<60):
            return int(arr[0])+(int(arr[1])/60 if len(arr)==2 else 0)
    return None
def collect(path,params,label,strict=True):
    # Reuse complete, source-frozen raw responses from the previous job instead
    # of repeating successful API requests during the remaining trial period.
    previous=sorted(ROOT.glob(label+"_page_*.json"),
                    key=lambda p:int(p.stem.rsplit("_",1)[-1]))
    if previous:
        pages=[json.loads(p.read_text()) for p in previous]
        req(all(isinstance(p.get("data"),list) and isinstance(p.get("meta"),dict)
                for p in pages),"invalid cached API envelope")
        req(pages[-1]["meta"].get("next_cursor") is None,
            "incomplete cached API pagination: "+label)
        values=[r for p in pages for r in p["data"]]
        print("REUSE CACHED",label,len(values),"pages",len(pages),flush=True)
        return values
    try:
        rows=api.collect(path,params,ROOT,label)
        print("FETCH",label,len(rows),flush=True)
        return rows
    except Exception as e:
        if strict:raise
        print("OPTIONAL FEED UNAVAILABLE",label,str(e),flush=True)
        return None
def mean(items,key):
    values=[x[key] for x in items if type(x.get(key)) in (int,float)]
    return round(statistics.mean(values),3) if values else None
def median(items,key):
    values=[x[key] for x in items if type(x.get(key)) in (int,float)]
    return statistics.median(values) if values else None
def summary(rows):
    return {k:{"mean":mean(rows,k),"median":median(rows,k)}
           for k in ("minutes","pts","reb","ast","fg3m","fg3a","fga","fta","blk")}
def verify_rows(rows,selected,ids):
    by=defaultdict(list);seen=set();games=set()
    for row in rows:
        g=row["game"]; p=row["player"];t=row["team"]
        gid=g["id"];pid=p["id"];tid=t["id"]
        req(gid in selected,"unrequested game")
        # The /stats endpoint returns players from BOTH clubs in each game.
        # Retain completeness, then skip the non-target opponent's players.
        games.add(gid)
        if tid not in ids.values():
            continue
        req(g.get("season")==SEASON and g["date"][:10]<DATE,"data leakage")
        req((g.get("status_state") or str(g.get("status","")).lower())=="final",
            "non-final historical game")
        key=(gid,pid);req(key not in seen,"duplicate player-game")
        seen.add(key);games.add(gid)
        m=minutes(row.get("min"))
        if m is None or m<=0:continue
        req(all(type(row.get(f)) is int and row[f]>=0 for f in
                ("pts","reb","ast","fg3m","fg3a","fga","fta","blk")),"invalid counting stats")
        req(row["fg3m"]<=row["fg3a"]<=row["fga"],"invalid shooting bounds")
        by[(t["abbreviation"],pid,p["first_name"]+" "+p["last_name"])].append({
          "game_id":gid,"date":g["date"][:10],"minutes":round(m,4),
          **{f:row[f] for f in ("pts","reb","ast","fg3m","fg3a","fga","fta","blk","stl","tov")
             if type(row.get(f)) is int}})
    req(games==selected,"selected historical games incomplete")
    return by
def simulation(series,stat,seed):
    # Descriptive L10 historical resampling; not a calibrated forward projection.
    rng=random.Random(seed);values=[x[stat] for x in series]
    samples=[values[rng.randrange(len(values))] for _ in range(25000)]
    counts={str(k):samples.count(k) for k in set(samples)}
    line=math.floor(statistics.mean(values))+.5
    p=sum(v>line for v in samples)/len(samples)
    return {"type":"L10_empirical_bootstrap_descriptive_only",
      "draws":len(samples),"mean":round(statistics.mean(samples),3),
      "median":statistics.median(samples),
      "sample_n":len(values),"illustrative_line_not_book":line,
      "p_over_illustrative":round(p,4),"p_under_illustrative":round(1-p,4),
      "pmf":{k:round(count/len(samples),4) for k,count in sorted(counts.items(),key=lambda kv:int(kv[0]))}}
def main():
    start=datetime.now(timezone.utc);ROOT.mkdir(parents=True,exist_ok=True)
    api.ROOT="https://api.balldontlie.io/nba/v1/"
    api.attempts=0;api.last=0;api.CAP=45;api.SPACING=13;api.deadline=time.monotonic()+900
    doc={"matchup":"DAL@PHI","date":DATE,"status":"collecting",
      "capture_started_utc":start.isoformat(),"tipoff_utc":TIP_UTC.isoformat(),
      "pregame_certified":False,"team_ids":{},"warnings":[],
      "user_screenshot_context":USER_CONTEXT,"team_context":{},
      "player_profiles":{},"candidate_hypotheses":[],"provider_feeds":{},
      "qualifying_market_prices":None,"qualified_edge":None,
      "model_classification":"historical_descriptive_research_only"}
    try:
        schedule=collect("games",{"start_date":DATE,"end_date":DATE},"event")
        matches=[g for g in schedule if g.get("season")==SEASON and
           g["home_team"]["abbreviation"]=="PHI" and g["visitor_team"]["abbreviation"]=="DAL"]
        req(len(matches)==1,"missing/ambiguous DAL@PHI game")
        event=matches[0];ids={"DAL":event["visitor_team"]["id"],"PHI":event["home_team"]["id"]}
        doc["team_ids"]=ids;doc["game_id"]=event["id"];doc["event_status"]=event.get("status_state")
        history=collect("games",{"team_ids[]":list(ids.values()),"seasons[]":[SEASON],
                                 "end_date":END},"history")
        past={};selected=set();team_game_history={}
        for team,tid in ids.items():
            games={}
            for g in history:
                if (g.get("season")!=SEASON or g["date"][:10]>=DATE or
                    (g.get("status_state") or str(g.get("status","")).lower())!="final"):
                    continue
                h=g["home_team"]["id"];v=g["visitor_team"]["id"]
                if tid not in (h,v):continue
                games[g["id"]]=g
            arr=sorted(games.values(),key=lambda g:(g["date"],g["id"]),reverse=True)
            req(len(arr)>=10,"missing 10 previous matches: "+team)
            ten=arr[:10];selected.update(g["id"] for g in ten)
            team_game_history[team]=[
              {"date":g["date"][:10],"id":g["id"],"allowed":
                g["visitor_team_score"] if g["home_team"]["id"]==tid else g["home_team_score"],
               "scored":g["home_team_score"] if g["home_team"]["id"]==tid else g["visitor_team_score"]}
              for g in ten]
        doc["team_context"]={
          t:{"l10_pts_allowed":mean(arr,"allowed"),
             "l5_pts_allowed":mean(arr[:5],"allowed"),
             "l10_scored":mean(arr,"scored"),
             "l5_scored":mean(arr[:5],"scored"),"latest_game_ids":[g["id"] for g in arr]}
          for t,arr in team_game_history.items()}
        logs=[];selected=sorted(selected)
        for i in range(0,len(selected),4):
            chunk=selected[i:i+4]
            got=collect("stats",{"game_ids[]":chunk,"period":0},
                        f"box_batch_{1+i//4:02d}")
            req({g["game"]["id"] for g in got}==set(chunk),"box batch incomplete")
            logs.extend(got)
        by=verify_rows(logs,set(selected),ids)
        important=[]
        for (team,pid,name),games in by.items():
            games.sort(key=lambda x:(x["date"],x["game_id"]),reverse=True)
            if len(games)<3:continue
            record={"team":team,"name":name,"player_id":pid,"n_games":len(games),
             "l5":summary(games[:5]),"l10":summary(games[:10]),
             "last_game_date":games[0]["date"],"game_logs":games[:10]}
            doc["player_profiles"][str(pid)]=record
            if (record["l5"]["minutes"]["mean"] or 0)>=18:
                important.append(record)
        important.sort(key=lambda r:-(r["l5"]["minutes"]["mean"] or 0))
        require_players=important[:24]
        req(len(require_players)>=10,"insufficient rotation cohorts")
        pids=[r["player_id"] for r in require_players]
        def season(category,typ,label,team=False):
            path=("team_season_averages" if team else "season_averages")+"/"+category
            params={"season":SEASON,"season_type":"regular","type":typ}
            params[("team_ids[]" if team else "player_ids[]")]=(
              list(ids.values()) if team else pids)
            recs=collect(path,params,label,strict=False)
            doc["provider_feeds"][label]={"status":"available" if recs is not None else "unavailable",
                                         "rows":len(recs) if recs is not None else None}
            if recs is not None and not team:
                for r in recs:
                    p=r.get("player",{}).get("id")
                    if str(p) in doc["player_profiles"]:
                        doc["player_profiles"][str(p)].setdefault("season",{})[label]=r.get("stats")
            if recs is not None and team:
                doc["team_context"].setdefault("raw_season_feeds",{})[label]={
                    r["team"]["abbreviation"]:r.get("stats") for r in recs}
            return recs
        # Season-long player volume/usage and shot-zone compatibility.
        season("general","base","player_season_base")
        season("general","usage","player_season_usage")
        season("shooting","by_zone","player_season_zones")
        season("playtype","spotup","player_playtype_spotup")
        season("playtype","prballhandler","player_playtype_prballhandler")
        season("playtype","isolation","player_playtype_isolation")
        # Opponent league context, team defensive and offensive zone context.
        season("general","opponent","team_opp",True)
        season("general","advanced","team_advanced",True)
        season("shooting","by_zone_opponent","team_def_zones",True)
        season("shooting","by_zone_base","team_off_zones",True)
        season("playtype","spotup","team_spotup",True)
        season("playtype","prballhandler","team_pnr",True)
        # Separate report from this BDL access; not official game-day injuries.
        inj=collect("player_injuries",{"player_ids[]":pids},
                    "candidate_injuries",strict=False)
        active=collect("players/active",{"player_ids[]":pids},
                       "candidate_rosters",strict=False)
        present={} if active is None else {r["id"]:r["team"]["abbreviation"] for r in active}
        injuries=defaultdict(list)
        if inj is not None:
            for r in inj:
                injuries[r["player"]["id"]].append(r.get("status"))
        for p in require_players:
            p["active_roster_verified"]=present.get(p["player_id"])==p["team"]
            p["injury_feed_statuses"]=injuries.get(p["player_id"],[])
            p["injury_feed_observed"]=inj is not None
            p["model_gate"]="research_only_pending_official_injury_confirmation"
        # Compare rival team allowance to observed player production, no invented
        # shot-type identity or categorical misassignment from roster photos.
        for team,positions in POSITIONS.items():
            for position,desc in positions.items():
                for p in require_players:
                    if p["team"]!=team:continue
                    candidate={"team":team,"opponent":desc["opp"],"player":p["name"],
                      "player_id":p["player_id"],"hypothesized_position":position,
                      "position_verified_by_provider":False,"screenshot_weakness":desc["weakness"],
                      "markets_to_test":desc["markets"],"l5":p["l5"],
                      "l10":p["l10"],"season_stats":p.get("season",{}).get("player_season_base"),
                      "injury_statuses":p.get("injury_feed_statuses",[])}
                    doc["candidate_hypotheses"].append(candidate)
        doc["candidate_hypotheses"]=sorted(doc["candidate_hypotheses"],
            key=lambda x:-(x["l5"]["minutes"]["mean"] or 0))
        # Research-only scenario distributions of realized form; no pricing.
        for p in require_players[:10]:
            logs=p["game_logs"]
            if len(logs)==10:
                p["l10_historical_bootstrap"]={
                   k:simulation(logs,k,20261217+p["player_id"]+(i*100003))
                   for i,k in enumerate(("pts","reb","ast","fg3m"))}
        finish=datetime.now(timezone.utc)
        doc["pregame_certified"]=start<TIP_UTC and finish<TIP_UTC
        doc["status"]="research_snapshot_completed" if doc["pregame_certified"] else "post_tip_unqualified"
        doc["warnings"].extend([
         "Screenshot rank semantics, positional assignment and shot-zone unit definitions require independent reconciliation.",
         "Season averages snapshots are as-of fetch, not reconstructible pregame historical tables.",
         "Screenshots do not establish active starters; official injury report Dallas not yet submitted.",
         "Historical bootstrap is descriptive, uncalibrated; no William Hill quote or qualified EV.",
         "Recent player-game logs may span multiple team contexts; current team independently checked only for selected players."])
    except Exception as e:
        doc["status"]="blocked_partial_unqualified";doc["error"]=str(e)
        print("SOURCE ERROR",str(e),flush=True)
    finally:
        doc["capture_finished_utc"]=datetime.now(timezone.utc).isoformat()
        doc["api_requests_including_retries"]=api.attempts
        (ROOT/"dal_phi_targeted_research.json").write_text(json.dumps(doc,indent=2,allow_nan=False))
        lines=["# DAL @ PHI — targeted BALLDONTLIE matchup audit","",
          f"Capture {doc['capture_started_utc']} — {doc['capture_finished_utc']}",
          f"**Status: {doc['status']}**; API requests {doc['api_requests_including_retries']}.","",
          "Research only — no sportsbook quote or wager authorization.","",
          "| Player | Team | L5 PTS | L10 PTS | L5 REB | L5 AST | L5 3PA | L5 Minutes |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
        for p in sorted(doc["player_profiles"].values(),
                        key=lambda q:-(q["l5"]["minutes"]["mean"] or 0))[:24]:
            def v(a,k):return f"{a[k]['mean']:.1f}" if a[k]["mean"] is not None else "—"
            lines.append(f"| {p['name']} | {p['team']} | {v(p['l5'],'pts')} | {v(p['l10'],'pts')} | {v(p['l5'],'reb')} | {v(p['l5'],'ast')} | {v(p['l5'],'fg3a')} | {v(p['l5'],'minutes')} |")
        lines+=["","The shooting and playtype fields, if available, are preserved in the JSON, not assigned to an individual defender without evidence.",
                "Do not equate positional allowances with a player's direct personal matchup."]
        if doc.get("error"):lines+=["","Error: "+doc["error"]]
        (ROOT/"dal_phi_targeted_research.md").write_text("\n".join(lines)+"\n")
        print("DALPHI OUTPUT",doc["status"],"players",len(doc["player_profiles"]),
              "queries",api.attempts,"error",doc.get("error"),flush=True)
if __name__=="__main__": main()
