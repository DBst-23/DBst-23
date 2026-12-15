"""Offline descriptive league profiles, with SAS at CLE as the focus."""
import csv
import hashlib
import json
import math
import statistics as st
import sys
from datetime import datetime
from pathlib import Path
from sharpedge_defensive_vulnerability import TEAMS, TYPES, schedule_profiles

TIP=datetime.fromisoformat("2026-12-16T01:00:00+00:00")
CUTOFF="2026-12-15"

def require(ok,msg):
    if not ok: raise ValueError(msg)

def num(x,lo=0,hi=math.inf):
    require(type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi,"invalid numeric value")
    return x

def rank(vals,high):
    require(set(vals)==TEAMS,"league coverage")
    avg=st.mean(vals.values())
    return {t:dict(value=v,league_mean=avg,difference=v-avg,
                   rank=1+sum((x>v if high else x<v) for x in vals.values()))
            for t,v in vals.items()}

def main(root,out):
    raw=(root/"defensive_profiles.json").read_bytes()
    d=json.loads(raw)
    require(d["status"]=="diagnostic_completed" and d["season"]==2026 and
            d["cutoff_exclusive"]==CUTOFF,"source scope")
    start=datetime.fromisoformat(d["capture_started_utc"])
    end=datetime.fromisoformat(d["capture_finished_utc"])
    require(start<=end<TIP,"capture not pre-tip")
    hashes={"defensive_profiles.json":hashlib.sha256(raw).hexdigest()}
    def read(p):
        b=p.read_bytes()
        hashes[p.name]=hashlib.sha256(b).hexdigest()
        return json.loads(b)
    games=[]
    cursor=None
    for i in range(1,21):
        p=root/f"schedule_page_{i}.json"
        page=read(p)
        games.extend(page["data"])
        cursor=page["meta"].get("next_cursor")
        if cursor is None: break
    require(cursor is None,"schedule pagination")
    schedule=schedule_profiles(games,2026,datetime.fromisoformat(CUTOFF).date())
    require(schedule==d["profiles"],"schedule reconciliation")
    endpoints={}
    coverage={}
    for cat,typ in TYPES:
        k=cat+"_"+typ
        e=d["endpoints"][k]
        require(e["status"]=="complete_raw","incomplete "+k)
        page=read(root/(k+"_page_1.json"))
        require(page["meta"].get("next_cursor") is None,"unexpected extra page")
        rows=page["data"]
        by={r["team"]["abbreviation"]:r["stats"] for r in rows}
        require(len(rows)==30 and set(by)==TEAMS and by==e["stats_by_team"],"raw mismatch "+k)
        require(all(r["season"]==2026 and r["season_type"]=="regular" for r in rows),"scope "+k)
        endpoints[k]=by
        coverage[k]={t:{"provider_gp":s.get("gp"),"schedule_gp":schedule[t]["season_candidate_n"],
                         "status":"unknown" if "gp" not in s else
                         "count_match_only" if s["gp"]==schedule[t]["season_candidate_n"] else "count_mismatch"}
                     for t,s in by.items()}
    profiles={t:{"defense":{},"offense":{},"offensive_playtypes":{},"opponent_shot_zones":{},
                 "opponent_shot_distances":{},"coverage":{k:v[t] for k,v in coverage.items()}} for t in sorted(TEAMS)}
    def metric(section,name,source,field,high,unit,hi=math.inf):
        vals={t:num(s[field],0,hi) for t,s in endpoints[source].items()}
        for t,r in rank(vals,high).items():
            profiles[t][section][name]={**r,"source":source,"field":field,"unit":unit}
    for f,high,unit,hi in [("def_rating",True,"points_per_100",math.inf),
                          ("dreb_pct",False,"fraction",1)]:
        metric("defense",f,"general_advanced",f,high,unit,hi)
    for f in ("opp_pts","opp_ast","opp_fg3a","opp_fg3m","opp_oreb","opp_fga","opp_fta"):
        metric("defense",f,"general_opponent",f,True,"provider_per_game")
    for f in ("opp_fg_pct","opp_fg3_pct"):
        metric("defense",f,"general_opponent",f,True,"fraction",1)
    for f in ("opp_pts_fb","opp_pts_paint","opp_pts_2nd_chance","opp_pts_off_tov"):
        metric("defense",f,"general_defense",f,True,"provider_per_game")
    for f in ("def_rim_fga","def_rim_fgm","def_rim_fg_pct"):
        metric("defense",f,"tracking_defense",f,True,"fraction" if f.endswith("pct") else "provider_per_game",1 if f.endswith("pct") else math.inf)
    for f in ("off_rating","pace","ts_pct","efg_pct","oreb_pct","ast_pct"):
        metric("offense",f,"general_advanced",f,True,"fraction" if f.endswith("pct") else "provider_native",1 if f.endswith("pct") else math.inf)
    for t,p in profiles.items():
        p["defense"]["l10_points_allowed"]={**schedule[t]["l10_points_allowed_rank"],
            "rank":schedule[t]["l10_points_allowed_rank"]["weakness_rank"],"unit":"points_per_game","source":"schedule"}
        p["l10_games"]=schedule[t]["l10"]
    for source,section in (("shooting_by_zone_opponent","opponent_shot_zones"),("shooting_5ft_range_opponent","opponent_shot_distances")):
        by=endpoints[source]
        fields=set.intersection(*(set(s) for s in by.values()))
        for f in sorted(fields):
            if not f.endswith("_opp_fga"): continue
            zone=f[:-8]
            made=zone+"_opp_fgm"
            pct=zone+"_opp_fg_pct"
            for t,s in by.items():
                a=num(s[f]); m=num(s[made]); q=num(s[pct],0,1)
                require(m<=a+.11,"shot makes exceed attempts")
            # Zero-volume percentages are not evidence of defensive strength.
            metric(section,zone+"_attempts",source,f,True,"provider_per_game")
            if all(s[f]>0 for s in by.values()):
                metric(section,zone+"_fg_pct",source,pct,True,"fraction",1)
            else:
                for t in profiles:
                    profiles[t][section][zone+"_fg_pct"]={"value":by[t][pct] if by[t][f]>0 else None,"rank":None,"reason":"zero-volume team in league"}
    for k,by in endpoints.items():
        if not k.startswith("playtype_"): continue
        typ=k[9:]
        for t,s in by.items():
            require(s["type_grouping"]=="Offensive","unexpected playtype direction")
            poss=num(s["poss"]); pts=num(s["pts"]); ppp=num(s["ppp"])
            require(abs(pts-poss*ppp)<=.051+.051*ppp+.00051*poss,"PPP rounding identity")
            num(s["poss_pct"],0,1)
        ranked={f:rank({t:s[f] for t,s in by.items()},True) for f in ("poss","poss_pct","ppp")}
        for t,s in by.items():
            profiles[t]["offensive_playtypes"][typ]={"gp":s["gp"],"direction":"Offensive",
                "metrics":{f:rs[t] for f,rs in ranked.items()},"coverage":coverage[k][t]}
    focus={"away":"SAS","home":"CLE","date":CUTOFF,"status":"descriptive_only",
           "directions":[{"offense":o,"defense":v,
             "offensive_playtypes":profiles[o]["offensive_playtypes"],
             "opponent_defensive_metrics":profiles[v]["defense"],
             "opponent_shot_zones":profiles[v]["opponent_shot_zones"],
             "defensive_playtype_compatibility":None,"player_attribution":None}
             for o,v in (("SAS","CLE"),("CLE","SAS"))]}
    out.mkdir(parents=True,exist_ok=True)
    report={"status":"research_only_descriptive","source_run":49658299863,"source_artifact":16935272043,
            "input_sha256":hashes,"capture_started_utc":start.isoformat(),"capture_finished_utc":end.isoformat(),
            "cutoff_exclusive":CUTOFF,"profiles":profiles,"rank_convention":"1 = highest volume/efficiency or weakest defense as specified; competition ties",
            "limitations":["Capture before user-attested tip, not before original 02:49 PT quote.",
              "League means unweighted across teams; no possession-weighted league baseline.",
              "Playtype count mismatches and unknown shot-zone game coverage retained.",
              "Defensive playtypes and coverage schemes unknown; L10 only schedule scoring.",
              "No matchup adjustment, player selection, simulation or market evaluation."]}
    for name,obj in (("normalized_team_profiles.json",report),("sas_cle_matchup.json",focus)):
        (out/name).write_text(json.dumps(obj,indent=2,allow_nan=False))
    with (out/"league_metrics.csv").open("w",newline="") as fp:
        writer=csv.writer(fp);writer.writerow(["team","section","metric","value","league_mean","rank"])
        for t,p in profiles.items():
            for section in ("defense","offense","opponent_shot_zones","opponent_shot_distances"):
                for f,r in p[section].items():
                    writer.writerow([t,section,f,r.get("value"),r.get("league_mean"),r.get("rank")])
    for t in ("SAS","CLE"):
        print(t,"playtype GP",profiles[t]["offensive_playtypes"]["spotup"]["gp"],
              "schedule GP",schedule[t]["season_candidate_n"])
    print("Normalized",len(profiles),"teams; zero provider requests; descriptive only")

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
