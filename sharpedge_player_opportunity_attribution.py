"""Offline SAS/CLE player opportunity attribution. Descriptive, not predictive."""
import csv
import hashlib
import json
import math
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

SOURCE_ARTIFACT=16949040280
CUTOFF="2026-12-15"
SAS=27
CLE=6
HASHES={
 "summary.json":"a461dfb73c4619acdf8741566cf49335957559296939b10e4ccb5188f3129fe9",
 "box_cohort.json":"c59eca42b6d9e0dacc0ac3f88b610c3024b078939da797e3ce3afc1ffce1eb61",
 "catchshoot_matched.json":"a485f34438ab70f22ce0c4723bc4c9eb4cddd1f5b5565e4a63aaae9c081b6a51",
 "passing_matched.json":"1a1c41d4fa797d2deb241faa6b4a7d89cae04a2186cf29820576570a98e91451",
 "pullupshot_matched.json":"e0d25645d80cc99c6437fce3d5ce3b19ab8254c2afb8a6a8080a19679de1edd3"
}
METRICS=("minutes","assists","potential_assists","passes_made","passes_received",
         "catch_shoot_3pa","catch_shoot_3pm","pull_up_3pa","pull_up_3pm",
         "total_3pa","total_3pm")

def require(cond,msg):
    if not cond: raise ValueError(msg)

def load(root,name):
    raw=(root/name).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==HASHES[name],"frozen input SHA mismatch: "+name)
    return json.loads(raw)

def nonnegative(v,name):
    require(type(v) in (int,float) and math.isfinite(v) and v>=0,"invalid "+name)
    return v

def index(records,box,category):
    result={}
    for r in records:
        require(r["type"]==category and r["team_id"] in (SAS,CLE),"tracking identity")
        k=(r["game_id"],r["player_id"],r["team_id"])
        require(k not in result and k in box,"tracking key mismatch or duplicate")
        result[k]=r["stats"]
    require(set(result)==set(box),"incomplete tracking "+category)
    return result

def interval_bernoulli(k,n):
    if not n: return None
    z=1.95996398454
    p=k/n
    mid=(p+z*z/(2*n))/(1+z*z/n)
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [max(0,mid-half),min(1,mid+half)]

def summarize(rows,metric,threshold=None,seed=20261215):
    vals=sorted(float(r[metric]) for r in rows if r[metric] is not None)
    if not vals: return {"n":0,"missing":len(rows),"status":"unavailable"}
    n=len(vals)
    rng=random.Random(seed+sum(ord(c) for c in metric)+n)
    boot=[sum(vals[rng.randrange(n)] for _ in range(n))/n for _ in range(2000)]
    boot.sort()
    d={"n":n,"missing":len(rows)-n,"mean":st.mean(vals),"median":st.median(vals),
       "sample_sd":st.stdev(vals) if n>1 else None,
       "min":min(vals),"max":max(vals),
       "empirical_p10":vals[max(0,math.ceil(.1*n)-1)],
       "empirical_p90":vals[min(n-1,math.ceil(.9*n)-1)],
       "bootstrap_mean_ci95":[boot[50],boot[1949]],"bootstrap_iterations":2000,
       "observations":vals}
    if threshold is not None:
        wins=sum(v>threshold for v in vals)
        d["historical_over_"+str(threshold)]={"count":wins,"n":n,
           "frequency":wins/n,"wilson_ci95":interval_bernoulli(wins,n)}
    return d

def summarize_group(rows):
    result={"n":len(rows),"status":"descriptive_only" if len(rows)>=3 else "small_sample_do_not_extrapolate"}
    if not rows:return result
    result["metrics"]={m:summarize(rows,m,7.5 if m=="assists" else (2.5 if m=="catch_shoot_3pm" else None)) for m in METRICS}
    result["per36"]={}
    for m in ("assists","potential_assists","catch_shoot_3pa","catch_shoot_3pm","passes_made"):
        a=[r[m]/r["minutes"]*36 for r in rows if r[m] is not None]
        result["per36"][m]={"n":len(a),"missing":len(rows)-len(a),
            "mean":st.mean(a) if a else None,"median":st.median(a) if a else None}
    return result

def main(root,out,rank_path):
    summary=load(root,"summary.json")
    require(summary["status"]=="diagnostic_completed" and summary["attempts"]<=48,"invalid original run")
    require(summary["probes"]["box"]["status"]=="observed_cohort","unqualified box")
    for p in ("catchshoot","passing","pullupshot"):
        require(summary["probes"][p]["status"]=="matched_complete","unqualified tracking "+p)
    b=load(root,"box_cohort.json")
    box={}
    for r in b:
        k=(r["game_id"],r["player_id"],r["team_id"])
        require(k not in box and r["team_id"] in (SAS,CLE),"invalid box key")
        require(nonnegative(r["minutes"],"minutes")>0,"zero active minutes")
        require(type(r["player"]["id"]) is int and r["player"]["id"]==r["player_id"],"player ID mismatch")
        box[k]=r
    require(len(box)==216,"unexpected source cohort size")
    cs=index(load(root,"catchshoot_matched.json"),box,"catchshoot")
    ps=index(load(root,"passing_matched.json"),box,"passing")
    pu=index(load(root,"pullupshot_matched.json"),box,"pullupshot")
    active=defaultdict(set)
    names={}
    for k,bx in box.items():
        active[(k[0],k[2])].add(k[1])
        n=bx["player"]["first_name"]+" "+bx["player"]["last_name"]
        require(k[1] not in names or names[k[1]]==n,"name unstable")
        names[k[1]]=n
    spurs={name:pid for pid,name in names.items() if name in ("De'Aaron Fox","Dylan Harper")}
    # Presence is inferred ONLY from observed active box-score participants.
    fox_id=spurs.get("De'Aaron Fox")
    harper_id=spurs.get("Dylan Harper")
    require(harper_id is not None,"Harper missing from historic cohort")
    require(fox_id is not None,"Fox missing from historic cohort")
    per_player=defaultdict(list)
    for k,bx in box.items():
        game_id,pid,team_id=k
        c,p,u=cs[k],ps[k],pu[k]
        for v,lab in [(c["catch_shoot_fg3_a"],"catch3a"),(c["catch_shoot_fg3_m"],"catch3m"),
                      (u["pull_up_fg3_a"],"pull3a"),(u["pull_up_fg3_m"],"pull3m"),
                      (p["potential_ast"],"potential_ast"),(p["ast"],"ast"),
                      (p["passes_made"],"passes_made"),(p["passes_received"],"passes_received")]:
            if v is not None: nonnegative(v,lab)
        for prefix,rec in (("catch_shoot",c),("pull_up",u)):
            require((rec[prefix+"_fg3_a"] is None)==(rec[prefix+"_fg3_m"] is None),
                    "partial third-point record")
            if rec[prefix+"_fg3_a"] is not None:
                require(rec[prefix+"_fg3_m"]<=rec[prefix+"_fg3_a"] and
                        rec[prefix+"_fg3_a"]<=bx["fg3a"],"3PA subgroup bound")
        require(p["ast"]<=p["potential_ast"]+5,"potential assist disagreement")
        others=active[(game_id,team_id)]
        rec={"game_id":game_id,"team":"SAS" if team_id==SAS else "CLE","player_id":pid,
             "player":names[pid],"minutes":bx["minutes"],
             "assists":p["ast"],"potential_assists":p["potential_ast"],
             "passes_made":p["passes_made"],"passes_received":p["passes_received"],
             "catch_shoot_3pa":c["catch_shoot_fg3_a"],"catch_shoot_3pm":c["catch_shoot_fg3_m"],
             "pull_up_3pa":u["pull_up_fg3_a"],"pull_up_3pm":u["pull_up_fg3_m"],
             "total_3pa":bx["fg3a"],"total_3pm":bx["fg3m"],
             "fox_not_in_active_box":fox_id not in others if team_id==SAS else None,
             "harper_not_in_active_box":harper_id not in others if team_id==SAS else None}
        per_player[(team_id,pid)].append(rec)
    ranks=json.loads(rank_path.read_text())
    require(ranks["source"]=="user_supplied_PropsMadness_screenshots" and
            ranks["matchup"]=="SAS@CLE" and ranks["season"]=="2026-27","rank provenance")
    for team in ("CLE","SAS"):
        for win in ("season","L10","L5"):
            zone=ranks["teams"][team][win]
            require(set(zone)=={"visual_left_corner","visual_right_corner","restricted_area",
                                "paint_non_restricted","midrange","above_break_perimeter"},"zone field coverage")
            require(all(type(v) is int and 1<=v<=30 for v in zone.values()),"rank invalid")
    output={"status":"descriptive_only_no_qualified_edge","source_artifact":SOURCE_ARTIFACT,
       "source_files_sha256":HASHES,"team_games_sampled":20,"active_player_games":216,
       "team_game_window_not_player_last_ten":True,
       "historical_game_date_cutoff_exclusive":CUTOFF,
       "propsmadness_user_ranks":ranks,
       "players":{},"focus":{},"limitations":[
          "Historical participation, not an injury-certified absence: observed nonappearance cannot prove an out designation.",
          "Rotation-group conditioning is observational and may be confounded by opponent or game state.",
          "No prospective predictive probability, calibrated line edge, or EV computed.",
          "PropsMadness rank direction/metric and screenshot capture chronology unverified.",
          "Catch-and-shoot attempts are not confirmed corner-zone attempts.",
          "Nullable shooting counts are not zeros; report missingness separately per statistic.",
          "Source captured pregame but external screenshot chronology is not verified.",
          "Team L10 games not each player's last ten appearances.",
          "Samples below three games marked too small to extrapolate."]}
    for (tid,pid),rows in sorted(per_player.items()):
        rows.sort(key=lambda r:r["game_id"])
        group={"all_appearances":summarize_group(rows)}
        if tid==SAS:
            group["fox_and_harper_not_in_active_box"]=summarize_group(
                [r for r in rows if r["fox_not_in_active_box"] and r["harper_not_in_active_box"]])
            group["fox_or_harper_in_active_box"]=summarize_group(
                [r for r in rows if not (r["fox_not_in_active_box"] and r["harper_not_in_active_box"])])
        output["players"][str(pid)]={"name":names[pid],"team":"SAS" if tid==SAS else "CLE","groups":group}
        if names[pid] in ("Stephon Castle","Julian Champagnie"):
            output["focus"][names[pid]]={"player_id":pid,"groups":group,"opportunity_mechanism":
              "passing_potential_assists" if names[pid]=="Stephon Castle" else "catch_shoot_3pa"}
    require(set(output["focus"])=={"Stephon Castle","Julian Champagnie"},"missing focus players")
    out.mkdir(parents=True,exist_ok=True)
    (out/"attribution_summary.json").write_text(json.dumps(output,indent=2,allow_nan=False))
    with (out/"player_game_opportunities.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(next(iter(per_player.values()))[0].keys()))
        writer.writeheader()
        for rows in per_player.values():writer.writerows(rows)
    (out/"sas_cle_focus.json").write_text(json.dumps(output["focus"],indent=2,allow_nan=False))
    print("qualified source match: 216 player-games, 3 tracking categories",flush=True)
    for name,rec in output["focus"].items():
        print(name,{group:{k:v for k,v in d.items() if k in ("n","status")} for group,d in rec["groups"].items()},flush=True)
    print("0 API requests. No production model or odds comparisons.",flush=True)

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
