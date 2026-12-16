"""SharpEdge matchup-first automatic discovery, research only. No sportsbook actions."""
import argparse,hashlib,json,math,statistics as st
from collections import defaultdict
from datetime import datetime
from pathlib import Path

CATEGORIES={"assists":("ast","opp_ast",7.0,3.0),
            "three_point_attempts":("fg3a","opp_fg3a",7.0,3.5),
            "points":("pts","opp_pts",23.0,10.0)}

def require(b,m):
    if not b:raise ValueError(m)
def positive(v):return type(v) in (int,float) and math.isfinite(v) and v>=0
def day(s):return datetime.fromisoformat(str(s)[:10]).date()
def league_rank(values):
    require(len(values)==30 and all(positive(v) for v in values.values()),"incomplete 30-team ranking")
    avg=st.mean(values.values())
    require(avg>0,"empty mean")
    return {t:{"value":v,"league_mean":avg,
               "weakness_rank":1+sum(x>v for x in values.values()),
               "relative_difference_pct":100*(v/avg-1)} for t,v in values.items()}
def discover(src):
    require(src.get("schema")=="sharpedge.matchup_slate_snapshot.v1" and
            src.get("status")=="pregame_research_candidate","invalid source status")
    start=datetime.fromisoformat(src["capture_started_utc"])
    finish=datetime.fromisoformat(src["capture_finished_utc"])
    require(start.tzinfo and finish.tzinfo and start<=finish,"timestamp failure")
    cutoff=day(src["slate_date"])
    require(day(src["historical_cutoff_exclusive"])==cutoff,"historical cutoff")
    league=src["league"]
    fields={v[1] for v in CATEGORIES.values()}
    require(len(league)==30 and all(all(positive(x.get(f)) for f in fields)
                                   for x in league.values()),"incomplete opponent team coverage")
    ranks={cat:league_rank({t:record[field] for t,record in league.items()})
           for cat,(_,field,_,_) in CATEGORIES.items()}
    players=defaultdict(lambda:defaultdict(list))
    seen=set()
    for row in src["historical_player_games"]:
        t,pid,gid=row["team"],row["player_id"],row["game_id"]
        require(t in league and type(pid) is int and type(gid) is int,"player-game identity")
        require(day(row["date"])<cutoff,"post-cutoff leakage")
        require(all(positive(row.get(f)) for f in ("minutes","ast","fg3a","pts","reb")),
                "missing/nonfinite player stat")
        require((t,pid,gid) not in seen,"duplicate player-game")
        seen.add((t,pid,gid))
        if row["minutes"]>0:players[t][(pid,row["name"])].append(row)
    scanned=[]
    ids=set()
    for g in src["games"]:
        gid,away,home=g["game_id"],g["away"],g["home"]
        require(type(gid) is int and gid not in ids,"duplicate game")
        ids.add(gid)
        require(away in league and home in league and away!=home,"game identity")
        options=[]
        for offense,defense in ((away,home),(home,away)):
            for (pid,name),history in players[offense].items():
                history.sort(key=lambda r:(r["date"],r["game_id"]),reverse=True)
                last5=history[:5]
                if len(last5)<3 or (cutoff-day(last5[0]["date"])).days>21:continue
                avg_minutes=st.mean(r["minutes"] for r in last5)
                if avg_minutes<16:continue
                for cat,(field,opp_field,base,minimum) in CATEGORIES.items():
                    mean=st.mean(r[field] for r in last5)
                    if mean<minimum:continue
                    weak=ranks[cat][defense]
                    bounded=max(-.2,min(.2,weak["relative_difference_pct"]/100))
                    # A research priority is NOT a simulation mean or a win probability.
                    priority=round(100*min(mean/base,1.6)*(1+bounded)*len(last5)/5,2)
                    options.append({"player":name,"player_id":pid,"historical_team":offense,
                      "opponent":defense,"category":cat,
                      "L5_mean":round(mean,3),"L5_median":st.median(r[field] for r in last5),
                      "L5_minutes_mean":round(avg_minutes,2),"L5_sample":len(last5),
                      "last_observed_date":last5[0]["date"],
                      "opponent_allowed":weak,
                      "research_priority_not_probability":priority,
                      "active_roster_confirmed":False,"injury_status_confirmed":False,
                      "player_specific_playtype_match_confirmed":False,
                      "eligibility":"research_only_not_a_qualified_wager"})
        options.sort(key=lambda c:(-c["research_priority_not_probability"],c["player"],c["category"]))
        directions=[{"offense":a,"defense":b,
          "team_offensive_playtypes_context_only":src.get("offensive_playtypes",{}).get(a),
          "defensive_shot_zones_context_only":src.get("opponent_shot_zones",{}).get(b),
          "individual_playtype_match_verified":False}
          for a,b in ((away,home),(home,away))]
        scanned.append({"game_id":gid,"away":away,"home":home,"directions":directions,
                        "candidates":options[:12],"candidate_count":len(options),
                        "top_research_candidate":options[0] if options else None})
    scanned.sort(key=lambda x:(-x["top_research_candidate"]["research_priority_not_probability"]
                                if x["top_research_candidate"] else 0,x["game_id"]))
    return {"status":"automatic_research_queue_no_bets","slate_date":str(cutoff),
      "snapshot_utc":src["capture_finished_utc"],"matchups":scanned,"games_scanned":len(scanned),
      "top_game_id":scanned[0]["game_id"] if scanned else None,
      "league_defensive_rankings":ranks,
      "ranking_method":"historical L5 volume x capped relative opponent allowance; descriptive, uncalibrated",
      "limitations":["No inherited previous-day player preference; both sides of every game evaluated.",
        "Roster status and injuries not yet verified; no candidate may be promoted to a wager.",
        "Team offensive playtype is context, not a verified individual playtype.",
        "No validated defensive playtype, drop/switch scheme or player shot zone.",
        "Rebounds excluded: opponent OREB cannot represent full rebounds allowed.",
        "No mean/median prospective projection, line probabilities, sportsbook prices, edge or EV."]}
def run(source,out):
    raw=source.read_bytes()
    result=discover(json.loads(raw))
    result["input_sha256"]=hashlib.sha256(raw).hexdigest()
    out.mkdir(parents=True,exist_ok=True)
    (out/"matchup_discovery.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    lines=["# SharpEdge automatic daily matchup discovery","",
      f"Slate {result['slate_date']}; capture {result['snapshot_utc']}",
      f"Games scanned: {result['games_scanned']}. Research ranking ONLY, no wagering.",
      "","| Game | Leading player | Category | L5 mean | Opponent weakness rank | Priority |",
      "|---|---|---|---:|---:|---:|"]
    for g in result["matchups"]:
        c=g["top_research_candidate"]
        if not c:
            lines.append(f"| {g['away']} @ {g['home']} | unavailable | — | — | — | — |")
            continue
        lines.append(f"| {g['away']} @ {g['home']} | {c['player']} | {c['category']} | "+
            f"{c['L5_mean']:.2f} | {c['opponent_allowed']['weakness_rank']}/30 | "+
            f"{c['research_priority_not_probability']:.2f} |")
    lines.extend(["","**Research queue, not a ranked betting slate.**",
                  "Await roster, injury, player-specific fit, independent simulation and real two-sided market quotes."])
    (out/"matchup_discovery.md").write_text("\n".join(lines)+"\n")
    print("MATCHUP DISCOVERY PASS",result["games_scanned"],"games; 0 betting edges")
def selftest():
    names="ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split()
    league={n:{"opp_ast":23+i*.3,"opp_fg3a":30+i*.3,"opp_pts":104+i*.3}
            for i,n in enumerate(names)}
    games=[{"game_id":10,"away":"SAS","home":"TOR"},{"game_id":11,"away":"ATL","home":"BOS"}]
    rows=[{"team":"SAS","player_id":1,"name":"Player Test","game_id":100+i,
           "date":f"2026-12-{i+5:02d}","minutes":33,"ast":8,"fg3a":4,"pts":22,"reb":6}
          for i in range(5)]
    x={"schema":"sharpedge.matchup_slate_snapshot.v1","status":"pregame_research_candidate",
      "slate_date":"2026-12-16","historical_cutoff_exclusive":"2026-12-16",
      "capture_started_utc":"2026-12-16T16:00:00+00:00",
      "capture_finished_utc":"2026-12-16T16:05:00+00:00",
      "league":league,"games":games,"historical_player_games":rows}
    y=discover(x)
    require(y["games_scanned"]==2 and {g["game_id"] for g in y["matchups"]}=={10,11},
            "missing game from slate")
    require(any(g["top_research_candidate"] for g in y["matchups"]),"missing qualified research candidate")
    x["historical_player_games"][0]["date"]="2026-12-16"
    try:discover(x)
    except ValueError as e:require("leakage" in str(e),"wrong chronology test")
    else:raise AssertionError("leakage gate failed")
    print("MATCHUP DISCOVERY SELFTEST PASS")
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--selftest",action="store_true")
    parser.add_argument("source",nargs="?")
    parser.add_argument("output",nargs="?")
    args=parser.parse_args()
    if args.selftest:selftest()
    else:
        require(args.source and args.output,"source and output required")
        run(Path(args.source),Path(args.output))
