"""SharpEdge authenticated BDL last-20 game logs for DEN@GSW (Christmas 2026).

Historic cutoff is exclusive 2026-12-25. Research only; never label a
post-tip run as pregame-frozen. Uses existing bounded rate-aware BDL collector.
"""
import json
import math
import statistics as st
import time
from datetime import datetime,timezone
from pathlib import Path
import sharpedge_defensive_vulnerability as api

OUT=Path("research-output/den_gsw_20261225_player_l20")
CUTOFF="2026-12-25"
COHORT=[
    ("Jamal","Murray","DEN","fg3m",2.5,"under"),
    ("Brandin","Podziemski","GSW","fg3m",2.5,"over"),
    ("Yaxel","Lendeborg","GSW","reb",7.5,"over"),
]
FIELDS=("pts","fgm","fga","fg3m","fg3a","ftm","fta","oreb","dreb","reb","ast","stl","blk","turnover")

def check(ok,message):
    if not ok:raise ValueError(message)

def minutes(x):
    if isinstance(x,str):
        v=x.split(":")
        if len(v)==1 and v[0].isdigit(): return float(int(v[0]))
        if len(v)==2 and v[0].isdigit() and v[1].isdigit() and int(v[1])<60:
            return int(v[0])+int(v[1])/60
    return None

def is_final(g):
    return str(g.get("status_state") or g.get("status") or "").lower()=="final"

def validate(row,pid):
    check(row.get("player",{}).get("id")==pid,"wrong player ID")
    g=row.get("game") or {}
    check(g.get("season")==2026 and str(g.get("date",""))[:10]<CUTOFF and is_final(g),"invalid game cutoff / status")
    m=minutes(row.get("min"))
    check(m is not None and 0<=m<=53,"invalid minutes")
    if m==0:return None
    for k in FIELDS:
        check(type(row.get(k)) is int and row[k]>=0,"invalid or missing "+k)
    check(row["fg3m"]<=row["fg3a"]<=row["fga"],"invalid 3pt shooting")
    check(row["fg3m"]<=row["fgm"]<=row["fga"],"invalid FG shooting")
    check(row["ftm"]<=row["fta"] and row["oreb"]+row["dreb"]==row["reb"],"rebound/FT inconsistency")
    check(row["pts"]==2*row["fgm"]+row["fg3m"]+row["ftm"],"scoring identity mismatch")
    return round(m,3)

def calculate(rows,stat,line,side):
    vals=[r[stat] for r in rows]
    n=len(vals)
    return {"n":n,"mean":st.mean(vals) if vals else None,
            "median":st.median(vals) if vals else None,
            "std":st.stdev(vals) if n>1 else None,
            "sample_hit_rate":sum((v<line if side=="under" else v>line) for v in vals)/n if n else None}

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    api.ROOT="https://api.balldontlie.io/nba/v1/"
    api.CAP=35
    api.SPACING=13
    api.attempts=0
    api.last=0
    api.deadline=time.monotonic()+1000
    report={"schema":"sharpedge.bdl_player_l20.v1","fixture":"DEN@GSW","fixture_date":"2026-12-25",
            "cutoff_exclusive":CUTOFF,"captured_at_utc":datetime.now(timezone.utc).isoformat(),
            "source":"BALLDONTLIE authenticated GitHub Actions","status":"collecting",
            "players":{},"probabilities":None,"market_odds":None,
            "notes":["Retrospective collection if execution is after tip; never claim pregame freeze.",
                     "Only player appearances with positive minutes; missing games not equivalent to DNP.",
                     "Observed hit frequencies are not calibrated predictive probabilities."]}
    try:
        for first,last,expected_team,stat,line,side in COHORT:
            name=first+" "+last
            label=(first+"_"+last).lower()
            matched=api.collect("players",{"first_name":first,"last_name":last},OUT,label+"_identity")
            identity=[x for x in matched if x.get("first_name")==first and x.get("last_name")==last]
            check(len(identity)==1,"ambiguous identity for "+name)
            player=identity[0]
            pid=player["id"]
            raw=api.collect("stats",{"player_ids[]":[pid],"seasons[]":[2026],"end_date":"2026-12-24","period":0},OUT,label+"_stats")
            good=[]
            seen=set()
            for row in raw:
                gid=row.get("game",{}).get("id")
                check(type(gid) is int and gid not in seen,"duplicate game ID for "+name)
                seen.add(gid)
                mins=validate(row,pid)
                if mins is None:continue
                team=row.get("team",{}).get("abbreviation")
                game=row["game"]
                home=game.get("home_team",{}).get("abbreviation")
                away=game.get("visitor_team",{}).get("abbreviation")
                opponent=away if team==home else home if team==away else None
                check(opponent is not None,"team/schedule mismatch")
                good.append({"game_id":gid,"date":game["date"][:10],"team":team,"opponent":opponent,
                             "minutes":mins,**{k:row[k] for k in FIELDS}})
            good.sort(key=lambda x:(x["date"],x["game_id"]),reverse=True)
            twenty=good[:20]
            check(len(twenty)==20,"fewer than 20 qualifying appearances for "+name+": "+str(len(twenty)))
            # A player's current team should be checked separately; trades can exist within a 20-game window.
            OUT.joinpath(label+"_l20.json").write_text(json.dumps(twenty,indent=2))
            metrics={k:calculate(twenty,k,line if k==stat else 0,side) for k in ("fg3m","fg3a","reb","oreb","dreb","pts","ast")}
            market=calculate(twenty,stat,line,side)
            report["players"][name]={"player_id":pid,"expected_fixture_team":expected_team,
                                    "provider_current_team":player.get("team",{}).get("abbreviation"),
                                    "teams_in_l20":sorted(set(r["team"] for r in twenty)),
                                    "latest_game_date":twenty[0]["date"],"oldest_game_date":twenty[-1]["date"],
                                    "n":20,"market_stat":stat,"market_line":line,"side":side,
                                    "market_summary":market,"minutes_mean":st.mean(r["minutes"] for r in twenty),
                                    "minutes_median":st.median(r["minutes"] for r in twenty),
                                    "minutes_l5_mean":st.mean(r["minutes"] for r in twenty[:5]),
                                    "minutes_l10_mean":st.mean(r["minutes"] for r in twenty[:10]),
                                    "market_l5":calculate(twenty[:5],stat,line,side),
                                    "market_l10":calculate(twenty[:10],stat,line,side),
                                    "metrics":metrics,"game_log_file":label+"_l20.json"}
            check(twenty[0]["team"]==expected_team,"latest team mismatch for "+name)
            print("PLAYER",name,"L20",len(twenty),"mean",market["mean"],"sample_hit_rate",market["sample_hit_rate"],flush=True)
        report["status"]="historical_player_l20_source_collected_research_only"
    except Exception as e:
        report["status"]="blocked_do_not_promote"
        report["error"]=str(e)
        raise
    finally:
        report["api_requests_including_retries"]=api.attempts
        report["finished_at_utc"]=datetime.now(timezone.utc).isoformat()
        OUT.joinpath("summary.json").write_text(json.dumps(report,indent=2))
        print("STATUS",report["status"],"REQUESTS",api.attempts,flush=True)

if __name__=="__main__": main()
