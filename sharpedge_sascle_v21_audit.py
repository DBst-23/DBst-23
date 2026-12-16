"""SAS@CLE retrospective frozen-simulation scorecard. Zero network calls.

WARNING: Simulation artifact created AFTER tipoff; this is retrospective model
diagnostics, NOT a prospectively frozen prediction, calibrated forecast or edge.
"""
import hashlib, json, math, sys
from pathlib import Path
from datetime import datetime, timezone
RUN_V21=49694903916
ART_V21=16951134576
RUN_V2=49519046829
ART_V2=16868271375
RUN_POST=49732525927
ART_POST=16968352987
EXPECTED={
"simulation_v21.json":"74ed1acf24d880a7a4974dc5e04b7f8ab444c3f43db7e7f1acf603fe7decb953",
"simulation.json":"ab48a6546a9dcbfc029cee59a0e5f66db59ab64a79dfd4acc635360168dd3241",
"summary.json":"5e822a5a618ef8c6dac5eca457cb38db22b8e745540a0dd717e6a1c8f36cdd80",
}
FIELDS={"Stephon Castle":{"ast":"assists","fg3a":"total_3pa","fg3m":"total_3pm"},
        "Julian Champagnie":{"fg3a":"total_3pa","fg3m":"total_3pm","ast":"assists"}}

def require(b,msg):
    if not b: raise ValueError(msg)
def checked(path,name):
    data=Path(path).read_bytes()
    require(hashlib.sha256(data).hexdigest()==EXPECTED[name],name+" frozen SHA mismatch")
    return json.loads(data)
def validate_dist(dist):
    require(isinstance(dist,dict) and isinstance(dist.get("pmf"),dict) and dist["pmf"],"missing PMF")
    pairs={}
    for k,v in dist["pmf"].items():
        require(str(int(k))==k and int(k)>=0 and type(v) in (float,int)
                and math.isfinite(v) and v>=0,"invalid PMF entry")
        pairs[int(k)]=v
    require(len(pairs)==len(dist["pmf"]) and math.isclose(sum(pairs.values()),1,abs_tol=1e-8),
            "PMF normalization failure")
    return pairs
def score(dist, observed):
    require(type(observed) is int and observed>=0,"invalid actual count")
    pmf=validate_dist(dist)
    mean=dist["mean"]
    require(type(mean) in (float,int) and math.isfinite(mean),"invalid model mean")
    cdf_below=sum(p for v,p in pmf.items() if v<observed)
    cdf_at=sum(p for v,p in pmf.items() if v<=observed)
    upper=sum(p for v,p in pmf.items() if v>=observed)
    return {"actual":observed,"mean":mean,"median":dist["median"],
            "sd":dist["sd"],"signed_error_pred_minus_actual":mean-observed,
            "absolute_error":abs(mean-observed),
            "outcome_probability_mass":pmf.get(observed,0),
            "cdf_below_actual":cdf_below,"cdf_at_actual":cdf_at,
            "upper_tail_at_least_actual":upper,
            "below_p05":observed<dist["p05"],
            "above_p95":observed>dist["p95"]}
def market_event(dist, actual, line):
    pmf=validate_dist(dist)
    require(math.isfinite(line) and 2*line==int(2*line),"line precision")
    p_over=sum(p for k,p in pmf.items() if k>line)
    p_under=sum(p for k,p in pmf.items() if k<line)
    p_push=sum(p for k,p in pmf.items() if k==line)
    outcome="over" if actual>line else "under" if actual<line else "push"
    # Per-game binary scoring is DESCRIPTIVE; do not call it calibration.
    brier_over=((p_over-(1 if outcome=="over" else 0))**2
                if outcome!="push" else None)
    return {"line":line,"actual_side":outcome,"model_over":p_over,
            "model_under":p_under,"model_push":p_push,
            "single_event_brier_over":brier_over,
            "fair_over_decimal_unqualified":(1/p_over if p_over>0 and p_push==0 else None)}
def run(v21dir,v2dir,postdir,outdir):
    v21=checked(Path(v21dir)/"simulation_v21.json","simulation_v21.json")
    legacy=checked(Path(v2dir)/"simulation.json","simulation.json")
    provider=checked(Path(postdir)/"summary.json","summary.json")
    truth=json.loads(Path("research/sas_cle_20261215_official_truth.json").read_text())
    require(v21["version"]=="V2.1" and v21["matchup"]=="SAS@CLE"
            and v21["historical_cutoff_exclusive"]=="2026-12-15"
            and v21["source_run"]==49692791895
            and v21["source_artifact"]==16950788769
            and v21["draws_per_scenario"]==25000
            and v21["status"]=="research_only_uncalibrated_no_wager_authorization",
            "V2.1 lineage mismatch")
    require(legacy["status"]=="research_only_uncalibrated"
            and legacy["cutoff_exclusive"]=="2026-12-15"
            and legacy["iterations_per_scenario"]==100000,
            "V2.0 lineage mismatch")
    require(provider["status"] in ("postgame_partial_missing_sources","postgame_advanced_candidate")
            and provider["game_id"]==21718275
            and provider["game_status"]=="final_score_reconciled"
            and provider["official_pdf_sha256"]==truth["pdf_sha256"],"postgame lineage mismatch")
    require(set(provider["box_reconciliation"])==set(truth["focus"])
            and all(s["check"]=="pass" for s in provider["box_reconciliation"].values()),
            "provider/gamebook box mismatch")
    results={}
    for player in FIELDS:
        target=truth["focus"][player]
        item=v21["players"][player]
        require(item["player_id"]==provider["box_reconciliation"][player]["player_id"],"player ID mismatch")
        require(item["n_rotation"]==3,"rotation count mismatch")
        result={"actual_minutes":target["min"],"actual_box":{x:target[x] for x in FIELDS[player]},
                "scenarios":{}}
        for scenario,entry in item["scenarios"].items():
            d=entry["metrics"]
            result["scenarios"][scenario]={
              "minutes":{"mean":d["minutes"]["mean"],
                         "actual":int(target["min"].split(":")[0])+int(target["min"].split(":")[1])/60,
                         "signed_error_pred_minus_actual":d["minutes"]["mean"]-(
                             int(target["min"].split(":")[0])+int(target["min"].split(":")[1])/60)},
              "metrics":{actual_key:score(d[metric],target[actual_key])
                         for actual_key,metric in FIELDS[player].items()},
              "illustrative_event":market_event(d["assists"],target["ast"],7.5)
                if player=="Stephon Castle" else market_event(d["total_3pm"],target["fg3m"],2.5),
              "rotation_sample_weight":entry["rotation_sample_weight"]}
        if player=="Stephon Castle":
            result["legacy_V2_Castle_assists"]={
                scenario:{"metric":score(sub["metrics"]["ast"],target["ast"]),
                          "illustrative_event":market_event(sub["metrics"]["ast"],target["ast"],7.5)}
                for scenario,sub in legacy["players"]["Castle"].items() if sub
            }
            result["comparison_scope"]="V2.0 Castle assists versus V2.1 Castle assists; different samples and model definitions; not paired holdout."
        else:
            result["comparison_scope"]="No V2.0 Champagnie baseline in frozen V2.0 artifact; not comparable."
        results[player]=result
    feeds=provider["feeds"]
    gaps={k:v["status"] for k,v in feeds.items()
          if v["status"] in ("unavailable_or_delayed","blocked","partial_unverified_rows")}
    output={"status":"retrospective_single_game_audit_not_calibration",
      "matchup":"SAS@CLE","date":"2026-12-15","game_id":21718275,
      "official_score":{"SAS":117,"CLE":113,"overtime":False},
      "inputs":{"V2.1":{"run":RUN_V21,"artifact":ART_V21,"sha256":EXPECTED["simulation_v21.json"]},
         "V2.0":{"run":RUN_V2,"artifact":ART_V2,"sha256":EXPECTED["simulation.json"]},
         "postgame":{"run":RUN_POST,"artifact":ART_POST,"sha256":EXPECTED["summary.json"]},
         "official_gamebook_sha256":truth["pdf_sha256"]},
      "chronology":{"training_data_excludes_event":True,"model_run_after_tipoff":True,
                    "prospective_forecast_qualification":False},
      "players":results,"missing_advanced_feeds":gaps,
      "not_measured":["historical calibration","closing line value","realized bet ROI",
                      "qualified no-vig sportsbook edge","true playtype defensive scheme"],
      "notes":["One outcome supports error diagnostics, NOT probabilistic calibration.",
               "A frozen model run performed after tipoff does not become a timestamp-certified pregame forecast.",
               "Missing BALLDONTLIE tracking observations are unavailable, not zero.",
               "Expected value needs authentic pregame quote provenance, model calibration, and appropriate settlement.",
               "Never overwrite original source artifacts with postgame data."]}
    out=Path(outdir);out.mkdir(parents=True,exist_ok=True)
    (out/"sascle_v21_retrospective_audit.json").write_text(json.dumps(output,indent=2,allow_nan=False))
    lines=["# SAS@CLE — Retrospective V2.1 audit (NOT calibrated prediction)","","Official final SAS 117 – CLE 113. Trained features exclude 2026-12-15, but V2.1 engine output was produced after tipoff. Do not promote it as a prospective prediction.","","| Player | Scenario | Stat | Mean | Median | Actual | Absolute Error |","|---|---|---|---:|---:|---:|---:|"]
    for name,p in results.items():
        metric="ast" if name=="Stephon Castle" else "fg3m"
        for scenario,sc in p["scenarios"].items():
            s=sc["metrics"][metric]
            lines.append(f"| {name} | {scenario} | {metric} | {s['mean']:.2f} | {s['median']} | {s['actual']} | {s['absolute_error']:.2f} |")
    lines.extend(["","No valid individual-game calibration assessment. V2.0 baseline supports Castle only; note non-identical training cohorts.",
                  "","## Missing tracking",""])
    lines += [f"- {k}: {v}" for k,v in gaps.items()]
    lines += ["","Do not treat unavailable data as zero or a statistical miss."]
    (out/"sascle_v21_audit.md").write_text("\n".join(lines)+"\n")
    print("Offline retrospective audit PASS:",len(results),"players, four V2.1 scenarios each, 0 API requests")
    for name,p in results.items():
        sc=p["scenarios"]["all_observed"]
        stat="ast" if name=="Stephon Castle" else "fg3m"
        print(name,stat,"actual",p["actual_box"][stat],"mean",round(sc["metrics"][stat]["mean"],3),
              "single_event_brier",round(sc["illustrative_event"]["single_event_brier_over"],4))
    return output

if __name__=="__main__":
    require(len(sys.argv)==5,"usage: ... v21_dir v20_dir postgame_dir output_dir")
    run(*sys.argv[1:])
