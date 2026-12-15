"""Offline opportunity candidate V2: retrospective research, not calibrated forecasts."""
import csv
import hashlib
import json
import math
import random
import statistics
import sys
from pathlib import Path
from sharpedge_bdl_monte_carlo import N, METRICS, distribution, require

CUTOFF="2026-12-15"
PLAYERS=("Mitchell","Wembanyama","Castle","Vassell")
WINDOWS=("l10","l5","l10_non_ot")
SEED=20261216
PRIOR_WEIGHT=10  # fixed, unvalidated pseudo-attempts; never tuned to quotes
FIELDS=("minutes_seconds","overtime_periods","fgm","fga","fg3m","fg3a","ftm","fta",
        "reb","reb_chances","ast","potential_ast","pts","pra")

def binomial(rng,n,p):
    require(n>=0 and 0<=p<=1,"invalid binomial parameters")
    return sum(rng.random()<p for _ in range(n))

def opportunities(r):
    return (r["fga"]-r["fg3a"],r["fg3a"],r["fta"],r["reb_chances"],r["potential_ast"])

def successes(r):
    return (r["fgm"]-r["fg3m"],r["fg3m"],r["ftm"],r["reb"],min(r["ast"],r["potential_ast"]))

def valid(r):
    n,s=opportunities(r),successes(r)
    require(all(0<=a<=b for a,b in zip(s,n)),"invalid opportunity identity")
    require(r["pts"]==2*r["fgm"]+r["fg3m"]+r["ftm"] and
            r["pra"]==r["pts"]+r["reb"]+r["ast"],"box score identity")
    require(0<r["minutes_seconds"]<=60*(48+5*r["overtime_periods"]),"minute bounds")

def pooled(pool):
    return tuple((sum(successes(r)[i] for r in pool)+.5)/
                 (sum(opportunities(r)[i] for r in pool)+1) for i in range(5))

def draw(r,rng,prior):
    # Resample same-game minutes and opportunity vector together. Do not
    # independently resample the rate and its denominator.
    n,s=opportunities(r),successes(r)
    p=[(a+PRIOR_WEIGHT*q)/(b+PRIOR_WEIGHT) for a,b,q in zip(s,n,prior)]
    two,three,ft,reb,ast=[binomial(rng,b,q) for b,q in zip(n,p)]
    pts=2*two+3*three+ft
    # Tracking definition unresolved: excess official AST is an empirical
    # residual, not a claim that the extra assists are non-shot opportunities.
    ast+=max(0,r["ast"]-r["potential_ast"])
    return (pts,reb,ast,pts+reb+ast,pts+reb,pts+ast,reb+ast)

def self_test():
    r=dict(minutes_seconds=1800,overtime_periods=0,fgm=3,fga=5,fg3m=1,fg3a=2,
           ftm=1,fta=2,reb=3,reb_chances=5,ast=4,potential_ast=2,pts=8,pra=15)
    valid(r)
    rng=random.Random(1)
    for _ in range(100):
        p,b,a,pra,pr,pa,ra=draw(r,rng,pooled([r]))
        require(0<=p<=14 and 0<=b<=5 and 2<=a<=4,"draw bounds")
        require((pra,pr,pa,ra)==(p+b+a,p+b,p+a,b+a),"combo identity")
    require(binomial(rng,10,0)==0 and binomial(rng,10,1)==10,"binomial endpoints")

def main():
    self_test()
    advanced,workload,context,baseline,out=map(Path,sys.argv[1:])
    hashes={}
    def load(root,name):
        raw=(root/name).read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        return raw
    a=json.loads(load(advanced,"advanced_features.json"))
    w=json.loads(load(workload,"workload_rotation.json"))
    c=json.loads(load(context,"matchup_context.json"))
    b=json.loads(load(baseline,"simulation.json"))
    require(a["status"]=="research_only_descriptive" and a["joined_count"]==40
            and a["source_artifacts"]==[16863988313,16871394569],"advanced provenance")
    require(w["source_artifacts"]==[16867960220,16876649609] and
            w["input_sha256"]["advanced_features.json"]==hashes["advanced_features.json"],"workload lineage")
    require(c["source_artifacts"]==[16863988313,16876649609,16879172973] and
            c["input_sha256"]["workload_rotation.json"]==hashes["workload_rotation.json"]
            and c["input_sha256"]["advanced_features.json"]==hashes["advanced_features.json"]
            and all(v is None for v in c["adjustments"].values()),"context lineage or unauthorized adjustments")
    require(b["feature_artifact"]==16867960220 and b["status"]=="research_only_uncalibrated"
            and b["iterations_per_scenario"]==N,"baseline provenance")
    require(all(x["cutoff_exclusive"]==CUTOFF for x in (a,w,c,b)),"cutoff")
    raw=load(advanced,"advanced_player_games.csv")
    require(w["input_sha256"]["advanced_player_games.csv"]==hashes["advanced_player_games.csv"],"CSV lineage")
    rows={p:[] for p in PLAYERS}
    seen=set()
    residuals=[]
    for x in csv.DictReader(raw.decode().splitlines()):
        p=x["player"]
        r={f:int(x[f]) for f in FIELDS}
        r.update(game_id=int(x["game_id"]),date=x["date"])
        key=(p,r["game_id"])
        require(p in rows and key not in seen and r["date"]<CUTOFF,"identity/cutoff")
        seen.add(key)
        valid(r)
        if r["ast"]>r["potential_ast"]:
            residuals.append({"player":p,"game_id":r["game_id"],"ast":r["ast"],"potential_ast":r["potential_ast"]})
        rows[p].append(r)
    result={}
    rng=random.Random(SEED)
    for p,games in rows.items():
        games.sort(key=lambda r:(r["date"],r["game_id"]),reverse=True)
        require(len(games)==10,"L10 count")
        pools={"l10":games,"l5":games[:5],"l10_non_ot":[r for r in games if not r["overtime_periods"]]}
        result[p]={}
        for window in WINDOWS:
            pool=pools[window]
            role=w["players"][p]["role"][window]["joint_minutes_role_rows"]
            require({(r["game_id"],r["minutes_seconds"]) for r in pool}==
                    {(r["game_id"],r["minutes_seconds"]) for r in role},"workload join")
            old=b["players"][p][window]
            require(pool and len(pool)==old["historical_n"],"baseline window mismatch")
            prior=pooled(pool)
            sampled=rng.choices(pool,k=N)
            draws=[draw(r,rng,prior) for r in sampled]
            metrics={m:distribution([r[i] for r in draws]) for i,m in enumerate(METRICS)}
            result[p][window]={"historical_n":len(pool),"game_ids":[r["game_id"] for r in pool],
                "metrics":metrics,"pooled_conversion_priors":dict(zip(("2pt","3pt","ft","reb","ast_capped"),prior)),
                "baseline_comparison":{m:{"v1_mean":old["metrics"][m]["mean"],
                    "v2_minus_v1_mean":metrics[m]["mean"]-old["metrics"][m]["mean"],
                    "v1_sd":old["metrics"][m]["sd"],"v2_sd":metrics[m]["sd"]} for m in METRICS}}
            print(p,window,"PRA mean",round(metrics["pra"]["mean"],3),"n",len(pool),flush=True)
    report={"status":"research_only_uncalibrated_v2","cutoff_exclusive":CUTOFF,
        "source_artifacts":[16876649609,16879172973,16881510178,16868271375],
        "input_sha256":hashes,"seed":SEED,"iterations_per_scenario":N,
        "prior_weight":PRIOR_WEIGHT,"players":result,"assist_tracking_residuals":residuals,
        "matchup_adjustments":c["adjustments"],
        "limitations":["Retrospective candidate developed after V1 quotes were observed; not an independent prospective test.",
          "Joint within-player empirical minutes and opportunity counts; no future minutes prediction.",
          "Conditional binomial conversion draws with fixed unvalidated shrinkage; no cross-stat residual dependence modeled.",
          "Assist excess residual retained empirically; tracking definition unresolved.",
          "No season-wide advanced window, injury adjustment or fitted matchup coefficient.",
          "Non-OT excludes whole overtime games; all distributions conditional on active appearances.",
          "No cross-player joint simulation, no calibrated market probabilities or betting authorization."]}
    out.mkdir(parents=True,exist_ok=True)
    (out/"opportunity_simulation.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Completed",len(PLAYERS)*len(WINDOWS)*N,"candidate draws; zero provider requests")

if __name__=="__main__":
    main()
