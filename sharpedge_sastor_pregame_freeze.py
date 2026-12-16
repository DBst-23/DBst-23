"""SharpEdge SAS@TOR pregame source freeze, December 16, 2026.

Isolated pre-tip data collection. Does NOT place bets, assign defensive schemes,
make projections, or use later outcomes. Existing rate-aware BALLDONTLIE collector.
"""
import json,math,re,statistics,time
from datetime import datetime,timezone,date
from pathlib import Path
import sharpedge_defensive_vulnerability as api

OUT=Path("sastor-20261216-pregame")
CUTOFF_DATE="2026-12-16"
TIPOFF_UTC=datetime.fromisoformat("2026-12-17T00:30:00+00:00")
COHORT=(("Stephon","Castle","SAS"),("Julian","Champagnie","SAS"),
        ("Victor","Wembanyama","SAS"),("Devin","Vassell","SAS"),
        ("Scottie","Barnes","TOR"),("Immanuel","Quickley","TOR"))
FIELDS=("pts","reb","ast","fg3a","fg3m","fga","fgm","fta","ftm")
SOURCE={
  "schedule":"https://www.cbssports.com/nba/schedule/20261216/",
  "injury":"https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-16_03_15PM.pdf",
  "injury_report_asof":"2026-12-16T15:15:00-05:00"
}
INJURIES={
  "SAS":{"De'Aaron Fox":"out","Keldon Johnson":"out","Luke Kornet":"out",
         "Tobias Harris":"out","Jayden Quaintance":"out",
         "Victor Wembanyama":"questionable","Dylan Harper":"questionable"},
  "TOR":{"Jamison Battle":"questionable","Collin Murray-Boyles":"questionable",
         "Kawhi Leonard":"out","Trayce Jackson-Davis":"out"}
}
def require(condition,message):
    if not condition: raise ValueError(message)
def is_final(g):
    return (str(g.get("status_state","")).lower()=="final" if g.get("status_state")
            else str(g.get("status","")).lower()=="final")
def is_pre_tip():
    return datetime.now(timezone.utc)<TIPOFF_UTC
def minutes(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d+(?::[0-5]\d)?",value):
        raise ValueError("invalid minutes")
    p=value.split(":")
    return float(int(p[0]))+(int(p[1])/60 if len(p)>1 else 0)
def l10(rows,player_id,team,team_id):
    seen=set()
    good=[];zero=[]
    for s in rows:
        g=s.get("game",{})
        require(isinstance(g,dict) and isinstance(s.get("player"),dict)
                and isinstance(s.get("team"),dict),"missing player/game/team identity")
        require(s["player"]["id"]==player_id and s["team"]["id"]==team_id
                and s["team"]["abbreviation"]==team,"player/team mismatch")
        require(g["season"]==2026 and g["date"][:10]<CUTOFF_DATE
                and is_final(g),"historical cutoff or final status violation")
        gid=g["id"]
        require(gid not in seen,"duplicate player-game")
        seen.add(gid)
        require(all(type(s.get(k)) is int and s[k]>=0 for k in FIELDS),"invalid counting stats")
        require(s["fg3m"]<=s["fg3a"] and s["fgm"]<=s["fga"]
                and s["ftm"]<=s["fta"] and s["fg3m"]<=s["fgm"],"shooting bounds")
        require(s["pts"]==2*s["fgm"]+s["fg3m"]+s["ftm"],"points identity failed")
        min_played=minutes(s["min"])
        if min_played<=0:
            zero.append(gid)
        else:
            good.append(s)
    good.sort(key=lambda s:(s["game"]["date"],s["game"]["id"]),reverse=True)
    require(len(good)>=10,"insufficient valid historical player appearances: "+team)
    ten=good[:10]
    return {"game_ids":[x["game"]["id"] for x in ten],
            "game_dates":[x["game"]["date"] for x in ten],
            "n_valid_appearances":len(good),"n_zero_minute_stat_rows":len(zero),
            "zero_minute_game_ids":zero,
            "minutes_mean":statistics.mean(minutes(x["min"]) for x in ten),
            "minutes_median":statistics.median(minutes(x["min"]) for x in ten),
            "mean":{k:statistics.mean(x[k] for x in ten) for k in FIELDS},
            "median":{k:statistics.median(x[k] for x in ten) for k in FIELDS},
            "historical_only":True}
def main():
    started=datetime.now(timezone.utc)
    require(is_pre_tip(),"tipoff gate: cannot capture a pregame snapshot after tipoff")
    OUT.mkdir(parents=True,exist_ok=True)
    api.ROOT="https://api.balldontlie.io/nba/v1/"
    api.CAP=35
    api.SPACING=13
    api.attempts=0
    api.last=0
    api.deadline=time.monotonic()+850
    report={
     "matchup":"SAS@TOR","date_local":"2026-12-16","season":2026,
     "tipoff_utc":TIPOFF_UTC.isoformat(),
     "cutoff_exclusive":CUTOFF_DATE,
     "started_utc":started.isoformat(),"status":"quarantined_incomplete",
     "source_evidence":SOURCE,"injuries_asof_report":INJURIES,
     "injury_uncertainty_gates":{
       "Wembanyama":["active_confirmed","out_confirmed","unresolved"],
       "Harper":["active_confirmed","out_confirmed","unresolved"]},
     "pregame_sources_only":True,"predictions":None,"odds":None,"edge":None,
     "limitations":[
       "NBA injury statuses as of the linked official 3:15 PM ET report, not final lineup confirmation.",
       "Team season averages endpoint has no verified historical as-of filter; raw current snapshot only.",
       "Team L10 points allowed are pace-sensitive, not scheme or playtype vulnerability.",
       "Historical player L10 not injury-conditioned causal estimate.",
       "No William Hill prices or market capture timestamp; no actionable EV.",
       "After tipoff this code must fail closed instead of backdating snapshots.",
       "No pregame V2.1 forecast from the SAS@CLE simulation can be reused as SAS@TOR probabilities."
     ]}
    try:
        current=api.collect("games",{"start_date":"2026-12-16","end_date":"2026-12-17"},OUT,"today_schedule")
        games=[g for g in current if isinstance(g,dict)
               and isinstance(g.get("home_team"),dict)
               and isinstance(g.get("visitor_team"),dict)
               and g["home_team"].get("abbreviation")=="TOR"
               and g["visitor_team"].get("abbreviation")=="SAS"]
        require(len(games)==1,"SAS@TOR current game missing or ambiguous")
        g=games[0]
        require(g["season"]==2026,"current event season mismatch")
        report["game_id"]=g["id"]
        report["scheduled_status"]=g.get("status_state") or g.get("status")
        team_ids={"SAS":g["visitor_team"]["id"],"TOR":g["home_team"]["id"]}
        report["team_ids"]=team_ids
        report["players"]={}
        for first,last,team in COHORT:
            label=last.lower()
            players=api.collect("players",{"first_name":first,"last_name":last},OUT,label+"_player")
            matched=[p for p in players if p.get("first_name")==first
                     and p.get("last_name")==last
                     and p.get("team",{}).get("id")==team_ids[team]]
            require(len(matched)==1,"ambiguous current team player: "+first+" "+last)
            pid=matched[0]["id"]
            data=api.collect("stats",{"player_ids[]":[pid],"seasons[]":[2026],
                                      "end_date":"2026-12-15","period":0},
                             OUT,label+"_stats")
            record=l10(data,pid,team,team_ids[team])
            api.write(OUT/(label+"_historical_l10.json"),{"identity":matched[0],
                                                            "observations":data,
                                                            "summary":record})
            report["players"][first+" "+last]={"player_id":pid,"team":team,**record}
            print(first,last,"L10 valid",record["n_valid_appearances"],flush=True)
        # Current season team totals are raw snapshots, NOT verified historical-as-of facts.
        avgs=api.collect("team_season_averages/general",
                         {"season":2026,"season_type":"regular","type":"advanced"},
                         OUT,"season_general_advanced")
        by={}
        for row in avgs:
            require(row.get("season")==2026 and row.get("season_type")=="regular",
                    "season average scope mismatch")
            t=row.get("team",{}).get("abbreviation")
            require(t not in by,"duplicate team season advanced record")
            by[t]=row.get("stats",{})
        report["season_advanced_raw"]={t:by.get(t) for t in ("SAS","TOR")}
        report["team_advanced_status"]=("available_raw_unverified_asof" if all(
            isinstance(by.get(t),dict) and by[t] for t in ("SAS","TOR"))
             else "partial_unavailable")
        # A bounded historical schedule is used to describe L10 pace-sensitive PA.
        history=api.collect("games",{"team_ids[]":[team_ids["SAS"],team_ids["TOR"]],
                                      "seasons[]":[2026],"end_date":"2026-12-15"},
                            OUT,"historical_team_games")
        schedules={}
        for team,tid in team_ids.items():
            arr=[]
            seen=set()
            for game in history:
                if not is_final(game) or game.get("season")!=2026 or game["date"][:10]>=CUTOFF_DATE:
                    continue
                h=game["home_team"]["id"];v=game["visitor_team"]["id"]
                if tid not in (h,v):continue
                require(game["id"] not in seen,"duplicate team game id")
                seen.add(game["id"])
                own_home=tid==h
                allowed=game["visitor_team_score"] if own_home else game["home_team_score"]
                require(type(allowed) is int and allowed>=0,"invalid allowed points")
                arr.append((game["date"],game["id"],allowed))
            arr.sort(reverse=True)
            require(len(arr)>=10,"insufficient team L10: "+team)
            ten=arr[:10]
            schedules[team]={"l10_game_ids":[a[1] for a in ten],
                "l10_points_allowed_mean":statistics.mean(a[2] for a in ten),
                "l10_points_allowed_median":statistics.median(a[2] for a in ten),
                "season_final_games":len(arr)}
        report["team_l10_points_allowed"]=schedules
        require(is_pre_tip(),"tipoff crossed before snapshot completion; no pregame certification")
        report["status"]="pregame_source_snapshot_frozen_research_only"
    except Exception as exc:
        report["error"]=str(exc)
        report["status"]="blocked_no_pregame_promotion"
        raise
    finally:
        report["finished_utc"]=datetime.now(timezone.utc).isoformat()
        report["api_requests_including_retries"]=api.attempts
        api.write(OUT/"summary.json",report)
        print("SNAPSHOT",json.dumps({"status":report["status"],"api_calls":api.attempts,
            "game_id":report.get("game_id"),"players":list(report.get("players",{})),
            "error":report.get("error")}),flush=True)
if __name__=="__main__":main()
