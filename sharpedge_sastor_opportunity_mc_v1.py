"""SharpEdge SAS@TOR opportunity-rate proxy Monte Carlo — frozen research V1.

No BALLDONTLIE/odds network calls. Reads only pre-tip GitHub Actions artifact
17050443642 (run 49908366914); frozen before 2026-12-17 00:30 UTC.

The frozen SAS@TOR artifact has historical realized assists and minutes, NOT
potential assists. Thus the opportunity rate here is a *realized AST/min proxy*,
not documented passing chances. Rotation effects are transparent stress
assumptions, NOT empirical on/off estimates. No wager authorization.
"""
import hashlib
import json
import math
import random
import statistics
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SOURCE_RUN=49908366914
SOURCE_ARTIFACT=17050443642
SOURCE_SHA={
    "summary.json":"62915367044edce7407f62a91fadaddb573c8a83807e5b651d649adf129f88a5",
    "castle_historical_l10.json":"53ab88005cb4e19a79eec210aff98fa1dbdfb4d2fadfff73593cfc2b2a78fe6a",
}
GAME_ID=21718283
TIPOFF_UTC=datetime.fromisoformat("2026-12-17T00:30:00+00:00")
CUTOFF="2026-12-16"
SEED=20261216
DRAWS=25000
PRIOR_MINUTES=12.0
REFERENCE_LINES=[float(x)+.5 for x in range(4,15)]
# Illustrative *stress multipliers*; not BALLDONTLIE-measured player on/off effects.
SCENARIOS={
    "wembanyama_active_harper_active":{"wembanyama":"active","harper":"active","assists_rate_multiplier":1.00},
    "wembanyama_active_harper_out":{"wembanyama":"active","harper":"out","assists_rate_multiplier":1.07},
    "wembanyama_out_harper_active":{"wembanyama":"out","harper":"active","assists_rate_multiplier":0.95},
    "wembanyama_out_harper_out":{"wembanyama":"out","harper":"out","assists_rate_multiplier":round(1.07*.95,4)},
}
def require(ok,message):
    if not ok:raise ValueError(message)
def checked(root,name):
    raw=(root/name).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==SOURCE_SHA[name],"frozen SHA mismatch: "+name)
    return json.loads(raw)
def parse_minutes(value):
    require(isinstance(value,str),"invalid minutes type")
    parts=value.split(":")
    require(len(parts) in (1,2) and all(p.isdigit() for p in parts),"invalid minutes format")
    if len(parts)==2:require(int(parts[1])<60,"invalid seconds")
    m=float(int(parts[0]))+(int(parts[1])/60 if len(parts)==2 else 0)
    require(0<m<=53,"invalid minutes range")
    return m
def load_frozen(root):
    report=checked(root,"summary.json")
    raw=checked(root,"castle_historical_l10.json")
    require(report["status"]=="pregame_source_snapshot_frozen_research_only"
            and report["game_id"]==GAME_ID
            and report["matchup"]=="SAS@TOR"
            and report["cutoff_exclusive"]==CUTOFF
            and report["season"]==2026
            and report["pregame_sources_only"] is True,
            "pregame source status / chronology mismatch")
    start=datetime.fromisoformat(report["started_utc"])
    end=datetime.fromisoformat(report["finished_utc"])
    require(start.tzinfo is not None and end.tzinfo is not None and
            start<end<TIPOFF_UTC,"source freeze not safely pre-tip")
    require(report["predictions"] is None and report["odds"] is None and report["edge"] is None,
            "frozen research source has unexpected prices/model")
    require(report["team_ids"]=={"SAS":27,"TOR":28},"team identity mismatch")
    player=report["players"]["Stephon Castle"]
    require(player["team"]=="SAS" and player["player_id"]==1028025261,
            "player identity mismatch")
    require(raw["identity"]["id"]==player["player_id"]
            and raw["identity"]["team"]["id"]==27,
            "identity in raw stats mismatch")
    require(raw["summary"]=={k:v for k,v in player.items()
                            if k not in ("player_id","team")},
            "frozen summary / L10 mismatch")
    ids=player["game_ids"]
    require(len(ids)==10 and len(set(ids))==10,"expected ten unique appearances")
    by={}
    for item in raw["observations"]:
        g=item["game"]
        require(g["date"][:10]<CUTOFF and g["season"]==2026,
                "future game in historical source")
        gid=g["id"]
        require(gid not in by,"duplicate game stat")
        by[gid]=item
    rows=[]
    for gid in ids:
        require(gid in by,"L10 game missing")
        s=by[gid]
        require(s["player"]["id"]==player["player_id"]
                and s["team"]["id"]==27
                and (s["game"].get("status_state")=="final" or s["game"].get("status")=="Final"),
                "L10 game player/team/final mismatch")
        require(type(s["ast"]) is int and s["ast"]>=0,"invalid historical assists")
        rows.append({"game_id":gid,"date":s["game"]["date"][:10],
                     "minutes":parse_minutes(s["min"]),"assists":s["ast"]})
    mean_ast=statistics.mean(r["assists"] for r in rows)
    mean_min=statistics.mean(r["minutes"] for r in rows)
    require(abs(mean_ast-player["mean"]["ast"])<1e-10
            and abs(mean_min-player["minutes_mean"])<1e-10,
            "raw rows / reported summary means mismatch")
    sas=report["season_advanced_raw"]["SAS"]
    tor=report["season_advanced_raw"]["TOR"]
    require(report["team_advanced_status"]=="available_raw_unverified_asof"
            and all(type(a["pace"]) in (int,float) and a["pace"]>0 for a in (sas,tor)),
            "opponent pace unavailable")
    # Opponent tempo factor, descriptive only; not falsely equated with AST allowed.
    pace_factor=math.sqrt(tor["pace"]/sas["pace"])
    require(.90<=pace_factor<=1.10,"unsupported tempo ratio")
    return report,rows,pace_factor
def poisson(rng,lam):
    require(math.isfinite(lam) and 0<=lam<=65,"bad Poisson parameter")
    if lam==0:return 0
    t=math.exp(-lam);prod=1.;n=0
    while prod>t:
        n+=1
        prod*=rng.random()
    return n-1
def summarize(samples):
    n=len(samples)
    require(n==DRAWS and all(type(x) is int and x>=0 for x in samples),
            "invalid simulated sample")
    ordered=sorted(samples)
    counts=Counter(ordered)
    pmf={str(k):v/n for k,v in sorted(counts.items())}
    require(abs(sum(pmf.values())-1)<1e-10,"invalid PMF")
    lines={}
    for line in REFERENCE_LINES:
        p=sum(count for k,count in counts.items() if k>line)/n
        lines[str(line)]={"over":p,"under":1-p,"push":0.0,
                          "fair_decimal_over":round(1/p,4) if p>0 else None,
                          "fair_decimal_under":round(1/(1-p),4) if p<1 else None,
                          "mc_se_over":math.sqrt(p*(1-p)/n)}
    return {"mean":statistics.mean(samples),"median":statistics.median(samples),
            "p05":ordered[math.ceil(.05*n)-1],
            "p25":ordered[math.ceil(.25*n)-1],
            "p75":ordered[math.ceil(.75*n)-1],
            "p95":ordered[math.ceil(.95*n)-1],
            "sd":statistics.pstdev(samples),"pmf":pmf,"lines":lines}
def simulate(rows,pace_factor,multiplier,seed):
    require(.5<=multiplier<=1.5,"stress multiplier out of bounds")
    rng=random.Random(seed)
    total_m=sum(r["minutes"] for r in rows)
    total_ast=sum(r["assists"] for r in rows)
    base_rate=total_ast/total_m
    out=[]
    for _ in range(DRAWS):
        sampled=rng.choice(rows)
        m=sampled["minutes"]
        # Historical same-game AST rate shrunk to pooled rate; rate * minutes
        # is a realized-assists opportunity proxy, not a passing potential AST.
        rate=(sampled["assists"]+PRIOR_MINUTES*base_rate)/(m+PRIOR_MINUTES)
        lam=rate*m*pace_factor*multiplier
        out.append(poisson(rng,lam))
    result=summarize(out)
    result["minutes_mean_source_L10"]=statistics.mean(r["minutes"] for r in rows)
    result["pooled_realized_assists_per_minute"]=base_rate
    result["effective_pace_factor"]=pace_factor
    result["assists_opportunity_proxy_not_actual_potential_assists"]=True
    return result
def self_test():
    require(poisson(random.Random(1),0)==0,"Poisson zero")
    a=summarize([0]*DRAWS)
    require(a["lines"]["4.5"]["over"]==0 and a["pmf"]=={"0":1.0},
            "zero distribution and O/U conservation")
    b=summarize([9]*DRAWS)
    require(b["lines"]["8.5"]["over"]==1 and b["median"]==9,"certain over")
    fake=[{"minutes":30.0,"assists":8}]
    require(simulate(fake,1,1,42)==simulate(fake,1,1,42),"fixed-seed reproducibility")
def main(root,out):
    self_test()
    source,rows,pace=load_frozen(root)
    actual=datetime.now(timezone.utc)
    # A source captured pregame does NOT imply a simulation run pregame.
    classification=("prospective_simulation_frozen_before_tip" if actual<TIPOFF_UTC
                    else "retrospective_reconstruction_from_pretip_source")
    data={
      "version":"SharpEdge_SAS_TOR_opportunity_MC_v1",
      "matchup":"SAS@TOR","game_date":"2026-12-16","game_id":GAME_ID,
      "status":"uncalibrated_research_no_wager_authorization",
      "chronological_classification":classification,
      "simulation_created_utc":actual.isoformat(),
      "tipoff_utc":TIPOFF_UTC.isoformat(),
      "data_frozen_before_tip":True,
      "model_frozen_before_tip":actual<TIPOFF_UTC,
      "source_run":SOURCE_RUN,"source_artifact":SOURCE_ARTIFACT,
      "source_file_sha256":SOURCE_SHA,"source_freeze_end_utc":source["finished_utc"],
      "seed":SEED,"draws_per_scenario":DRAWS,"n_historical_L10":len(rows),
      "historical_observations":rows,
      "player":"Stephon Castle","player_id":1028025261,
      "historical_L10_mean_assists":statistics.mean(r["assists"] for r in rows),
      "historical_L10_median_assists":statistics.median(r["assists"] for r in rows),
      "historical_L10_mean_minutes":statistics.mean(r["minutes"] for r in rows),
      "toronto_def_rating_raw_unverified_asof":source["season_advanced_raw"]["TOR"]["def_rating"],
      "sas_pace_raw_unverified_asof":source["season_advanced_raw"]["SAS"]["pace"],
      "tor_pace_raw_unverified_asof":source["season_advanced_raw"]["TOR"]["pace"],
      "tor_L10_points_allowed":source["team_l10_points_allowed"]["TOR"]["l10_points_allowed_mean"],
      "source_injury_statuses":source["injuries_asof_report"]["SAS"],
      "market_lines_kind":"ILLUSTRATIVE_ONLY_NOT_VERIFIED_WILLIAM_HILL_QUOTES",
      "real_market_quotes":None,"edge":None,"expected_value":None,
      "rotation_probabilities":None,"scenarios":{},
      "limitations":[
       "Only historical realized AST and minutes are available in this frozen data; potential assists and passes made are NOT observed here.",
       "Scenario effects are assumed +/- 5–7% rates, not identified causal on/off impact.",
       "No probability of questionable-player availability is inferred from status.",
       "Opponent tempo uses sqrt(TOR pace / SAS pace), descriptive and not a verified assist-allowed adjustment.",
       "Frozen 2026 season advanced values are not historical-as-of independently verified; no scheme or positional vulnerability assumed.",
       "Historical sample n=10 with Poisson variance and shrinkage is small and uncalibrated.",
       "Probability lines are research distributions, not verified fair betting prices.",
       "No live William Hill book price or timestamps, and no qualified EV, betting edge or staking decision.",
       "Simulation run post-tip must be retrospectively classified even if its inputs were frozen pre-tip."
      ]}
    for ix,(label,conf) in enumerate(SCENARIOS.items()):
        sim=simulate(rows,pace,conf["assists_rate_multiplier"],SEED+ix*100003)
        data["scenarios"][label]={**conf,"simulated_assists":sim}
    out.mkdir(parents=True,exist_ok=True)
    (out/"sastor_castle_assists_mc_v1.json").write_text(json.dumps(data,indent=2,allow_nan=False))
    lines=["# SAS@TOR — Stephon Castle Assists Opportunity-Proxy Monte Carlo",
           "",f"- Classification: **{classification}**.",
           "- Source run **49908366914** and artifact **17050443642** (pre-tip source).",
           f"- Historical L10 AST **mean {data['historical_L10_mean_assists']:.2f}**, median **{data['historical_L10_median_assists']:.1f}**; minutes mean **{data['historical_L10_mean_minutes']:.2f}**.",
           "- 25,000 draws per injury-availability scenario, deterministic seed and SHA-256 locked source.",
           "- **Opportunity is a realized assists/minute proxy, not verified potential assists.**",
           "- Wembanyama/Harper scenario shifts are **hypothetical stress assumptions**, not empirical effects.",
           "- Rotation statuses unresolved. No William Hill market quote and **no qualified edge**.",
           "","## Simulation results (research only)","",
           "| Scenario (Wembanyama / Harper) | Multiplier | AST mean | Median | P(>6.5) | P(>7.5) | P(>8.5) |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for key,item in data["scenarios"].items():
        d=item["simulated_assists"]
        lines.append(f"| {item['wembanyama']} / {item['harper']} | {item['assists_rate_multiplier']:.3f} | {d['mean']:.2f} | {d['median']:.1f} | {d['lines']['6.5']['over']:.1%} | {d['lines']['7.5']['over']:.1%} | {d['lines']['8.5']['over']:.1%} |")
    lines.extend(["","Full PMF and over/under probabilities for 4.5–14.5 in JSON.",
                  "Do not substitute model fair decimal prices for a real sportsbook price.",
                  "Do not confuse historical source timestamp with model simulation timestamp.",""])
    (out/"sastor_castle_assists_mc_v1_report.md").write_text("\n".join(lines))
    (out/"run_manifest.json").write_text(json.dumps({
     "source_artifact_id":SOURCE_ARTIFACT,"source_sha256":SOURCE_SHA,
     "seed":SEED,"draws":DRAWS,"scenario_count":4,
     "api_requests":0,"odds_requests":0,"classification":classification,
     "status":"research_only_no_qualified_edge"},indent=2))
    print("MONTE CARLO PASS",classification,"0 API calls","4 scenarios",DRAWS,"draws each",flush=True)
    for k,item in data["scenarios"].items():
        d=item["simulated_assists"]
        print(k,"mean",round(d["mean"],3),"median",d["median"],
              "P(>7.5)",round(d["lines"]["7.5"]["over"],4),flush=True)
if __name__=="__main__":
    require(len(sys.argv)==3,"usage: python sharpedge_sastor_opportunity_mc_v1.py FROZEN_ARTIFACT_DIR OUTPUT_DIR")
    main(Path(sys.argv[1]),Path(sys.argv[2]))
