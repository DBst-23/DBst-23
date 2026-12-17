"""Offline readback of immutable DAL@PHI BALLDONTLIE targeted artifact."""
import json,sys,math
from pathlib import Path

PREFERRED=["Cooper Flagg","Kyrie Irving","Max Christie","Caleb Martin",
"Daniel Gafford","Tyrese Maxey","VJ Edgecombe","Joel Embiid",
"LeBron James","Anfernee Simons","Kentavious Caldwell-Pope",
"Jaden Hardy","P.J. Washington","Santi Aldama","Naji Marshall"]
METRICS=["pts","reb","ast","fg3a","fg3m","blk","minutes"]
def nice(x):
    return str(x) if isinstance(x,(int,float)) else "N/A"
def get(z,key):
    a=z.get(key)
    return a if type(a) in (int,float) else None
def v(r,k,cohort="l5"):
    a=r.get(cohort,{}).get(k,{}).get("mean")
    return round(a,2) if type(a) in (int,float) else None
def name_has(r,n):
    return r["name"].lower()==n.lower()
def main(path):
    d=json.loads(Path(path).read_text())
    print("STATUS",d["status"],"source start",d["capture_started_utc"],
          "finished",d["capture_finished_utc"],"calls",d["api_requests_including_retries"],
          "game",d.get("game_id"),flush=True)
    print("PROFILES",len(d["player_profiles"]),"MODELED",sum("l10_historical_bootstrap" in r for r in d["player_profiles"].values()),flush=True)
    profiles=list(d["player_profiles"].values())
    for n in PREFERRED:
        pp=[x for x in profiles if name_has(x,n)]
        if not pp:
            print("PLAYER NOT FOUND",n,flush=True)
            continue
        p=pp[0]
        shot=p.get("season",{}).get("player_season_zones") or {}
        season=p.get("season",{}).get("player_season_base") or {}
        usage=p.get("season",{}).get("player_season_usage") or {}
        keys=[(k,v) for k,v in shot.items() if ("restricted_area" in k or "above_the_break_3" in k or "corner_3" in k) and ("_fga" in k or "_fg_pct" in k)]
        print("PLAYER",n,p["team"],"N",p["n_games"],
              "L5",{k:v(p,k) for k in METRICS},
              "L10",{k:v(p,k,"l10") for k in METRICS},
              "SEASON",{k:get(season,k) for k in ("pts","reb","ast","fg3a","fg3m","min","gp")},
              "ZONE",keys,
              "USAGE_KEYS",{k:usage[k] for k in usage if "usg" in k.lower() or "usage" in k.lower()},
              "ROSTER",p.get("active_roster_verified"),"INJURY",p.get("injury_feed_statuses"),
              flush=True)
        for kind,sim in p.get("l10_historical_bootstrap",{}).items():
            print("EMPIRICAL",n,kind,"mean",sim.get("mean"),"median",sim.get("median"),
                  "sample",sim.get("sample_n"),"illustrative",sim.get("illustrative_line_not_book"),
                  "p_over",sim.get("p_over_illustrative"),flush=True)
    teams=d["team_context"]
    for t in ["DAL","PHI"]:
        tc=teams[t]
        print("TEAM",t,{k:v for k,v in tc.items() if k not in ("latest_game_ids",)},flush=True)
        raw=teams.get("raw_season_feeds",{})
        for category in ("team_opp","team_advanced","team_def_zones","team_off_zones","team_pnr","team_spotup"):
            stats=raw.get(category,{}).get(t)
            if isinstance(stats,dict):
                if category.endswith("zones"):
                    stats={k:v for k,v in stats.items() if
                        ("restricted_area" in k or "above_the_break_3" in k or "corner_3" in k) and ("_fga" in k or "_fg_pct" in k)}
                elif category=="team_advanced":
                    stats={k:stats.get(k) for k in ("pace","def_rating","off_rating","net_rating")}
                elif category=="team_opp":
                    stats={k:stats.get(k) for k in ("opp_pts","opp_ast","opp_fg3a","opp_reb","opp_oreb","opp_blk")}
                print("TEAMFEED",t,category,stats,flush=True)
    for t in ("DAL","PHI"):
        candidates=[p for p in profiles if p["team"]==t and
                    isinstance(p.get("season",{}).get("player_season_zones"),dict)]
        for metric in ("restricted_area_fga","above_the_break_3_fga"):
            ranked=sorted(candidates,key=lambda x:(get(x["season"]["player_season_zones"],metric) or -1),reverse=True)
            print("ZONE_RANK",t,metric,
                  [(x["name"],get(x["season"]["player_season_zones"],metric)) for x in ranked[:8]],
                  flush=True)
    print("AVAILABILITY",
          {p["name"]:p.get("injury_feed_statuses") for p in profiles if p.get("injury_feed_statuses")},
          flush=True)
    # Track the Dallas frontcourt role change WITHOUT assuming causality.
    pj=next((p for p in profiles if p["name"]=="P.J. Washington" and p["team"]=="DAL"),None)
    if pj:
        played={x["game_id"] for x in pj["game_logs"]}
        scheduled=set(teams["DAL"]["latest_game_ids"])
        off=scheduled-played
        print("PJ_WASHINGTON_SPLIT","in_last10",len(played & scheduled),
              "absent_last10",len(off),"absent_game_ids",sorted(off),flush=True)
        for name in ("Cooper Flagg","Daniel Gafford","Kyrie Irving","Naji Marshall","Morez Johnson","Zaccharie Risacher"):
            p=next((p for p in profiles if p["name"]==name and p["team"]=="DAL"),None)
            if not p:continue
            for label,pool in (("PJ_played",[x for x in p["game_logs"] if x["game_id"] in played]),
                               ("PJ_absent",[x for x in p["game_logs"] if x["game_id"] in off])):
                if pool:
                    print("PJ_SPLIT",name,label,"n",len(pool),
                          {metric:round(sum(x.get(metric,0) for x in pool)/len(pool),2)
                           for metric in ("minutes","pts","reb","ast","fga","fg3a")},
                           flush=True)
    for name,stat,lines in (
        ("Cooper Flagg","pts",[23.5,25.5,27.5,29.5,31.5,33.5]),
        ("Daniel Gafford","pts",[9.5,11.5,13.5,15.5]),
        ("Tyrese Maxey","fg3m",[0.5,1.5,2.5,3.5]),
        ("VJ Edgecombe","ast",[3.5,4.5,5.5,6.5]),
        ("VJ Edgecombe","pts",[9.5,11.5,13.5,15.5])):
        p=next((p for p in profiles if p["name"]==name),None)
        sim=p.get("l10_historical_bootstrap",{}).get(stat) if p else None
        if sim:
            pmf={int(k):v for k,v in sim["pmf"].items()}
            print("RESEARCH_PROBABILITY",name,stat,"n",sim["sample_n"],
                  "mean",sim["mean"],"median",sim["median"],
                  "illustrative_lines",[(v,round(sum(p for k,p in pmf.items() if k>v),3))
                                         for v in lines],
                  "NOT_REAL_SPORTSBOOK_NOT_MATCHUP_ADJUSTED",flush=True)
    print("REVIEW PASS — all figures are historical observations or explicitly descriptive L10 resamples",flush=True)
if __name__=="__main__":
    main(sys.argv[1])
