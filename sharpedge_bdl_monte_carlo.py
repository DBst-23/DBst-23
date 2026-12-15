"""SharpEdge V1.0: offline, uncalibrated empirical bootstrap baseline.
Run: python3 sharpedge_bdl_monte_carlo.py feature-input simulation-output
"""
import csv
import hashlib
import json
import random
import statistics as st
import sys
from collections import Counter
from pathlib import Path
from math import ceil, isclose

N = 100000
SEED = 20261215
CUTOFF = "2026-12-15"
COUNTS = {"Mitchell": 24, "Wembanyama": 25, "Castle": 26, "Vassell": 25}
METRICS = ("pts", "reb", "ast", "pra", "pr", "pa", "ra")
SPURS = ("Wembanyama", "Castle", "Vassell")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def distribution(values):
    counts = Counter(values)
    n = len(values)
    require(n == N, "incorrect simulation count")
    ordered = sorted(counts)
    def quantile(p):
        rank = max(1, ceil(p*n))
        total = 0
        for v in ordered:
            total += counts[v]
            if total >= rank:
                return v
    lines = {}
    for tick in range(2*min(ordered)-1, 2*max(ordered)+2):
        line = tick/2
        over = sum(c for v,c in counts.items() if v > line)
        under = sum(c for v,c in counts.items() if v < line)
        push = n-over-under
        lines[str(line)] = {"over": over/n, "under": under/n, "push": push/n,
                            "fair_over_decimal": (over+under)/over if over else None,
                            "fair_under_decimal": (over+under)/under if under else None}
    return {"mean": st.mean(values), "median": st.median(values),
            "variance": st.pvariance(values), "sd": st.pstdev(values),
            "p05": quantile(.05), "p25": quantile(.25), "p75": quantile(.75),
            "p95": quantile(.95), "pmf": {str(v): counts[v]/n for v in ordered},
            "lines": lines}


def simulate(pool, rng):
    draws = rng.choices(pool, k=N)
    return {m: distribution([r[m] for r in draws]) for m in METRICS}


def main():
    root, out = map(Path, sys.argv[1:])
    raw = (root/"features.json").read_bytes()
    data = json.loads(raw)
    require(data["status"] == "research_only" and data["source_artifact"] == 16863988313
            and data["source_run"] == 49510794397 and data["cutoff_exclusive"] == CUTOFF,
            "unexpected feature provenance")
    raw_csv = (root/"player_games.csv").read_bytes()
    rows = {p: [] for p in COUNTS}
    seen = set()
    for row in csv.DictReader(raw_csv.decode("utf-8").splitlines()):
        p = row["player"]
        gid = int(row["game_id"])
        require(p in rows and (p,gid) not in seen and row["date"] < CUTOFF,
                "duplicate, identity or cutoff violation")
        seen.add((p,gid))
        r = {m:int(row[m]) for m in METRICS}
        r.update(game_id=gid, date=row["date"], overtime_periods=int(row["overtime_periods"]),
                 minutes_seconds=int(row["minutes_seconds"]))
        require(all(r[m]>=0 for m in METRICS) and r["overtime_periods"]>=0
                and 0<r["minutes_seconds"]<=60*(48+5*r["overtime_periods"]), "invalid row")
        a,b,c = (r[m] for m in ("pts","reb","ast"))
        require((r["pra"],r["pr"],r["pa"],r["ra"]) == (a+b+c,a+b,a+c,b+c), "combo mismatch")
        rows[p].append(r)
    rng = random.Random(SEED)
    result = {}
    windows = {}
    for p, games in rows.items():
        games.sort(key=lambda r:(r["date"],r["game_id"]),reverse=True)
        require(len(games)==COUNTS[p], "unexpected season count")
        require([r["game_id"] for r in games[:10]]==data["players"][p]["l10_game_ids"],
                "L10 provenance mismatch")
        windows[p] = {"season_to_cutoff":games,"l10":games[:10],"l5":games[:5],
                      "l10_non_ot":[r for r in games[:10] if not r["overtime_periods"]]}
        result[p]={}
        for name,pool in windows[p].items():
            if not pool:
                result[p][name]=None
                continue
            if name!="l10_non_ot":
                for m in METRICS:
                    expected=data["players"][p][name]["metrics"][m]["mean"]
                    require(isclose(st.mean(r[m] for r in pool),expected,abs_tol=1e-9),
                            "feature/CSV mismatch")
            result[p][name]={"historical_n":len(pool),"metrics":simulate(pool,rng)}
        print(p, "L10 PRA", {k:result[p]["l10"]["metrics"]["pra"][k]
                             for k in ("mean","median","sd","p05","p95")})
    joint={}
    for name in ("season_to_cutoff","l10","l5","l10_non_ot"):
        maps=[{r["game_id"]:r for r in windows[p][name]} for p in SPURS]
        common=sorted(set.intersection(*(set(m) for m in maps)))
        if not common:
            joint[name]=None
            continue
        pool=[]
        for gid in common:
            group=[m[gid] for m in maps]
            require(len({r["date"] for r in group})==1 and
                    len({r["overtime_periods"] for r in group})==1,"joint game mismatch")
            pool.append(group)
        draws=rng.choices(pool,k=N)
        joint[name]={"historical_n":len(pool),"game_ids":common,
                     "conditional_on_all_three_active":True,
                     "combined_pra":distribution([sum(r["pra"] for r in g) for g in draws]),
                     "player_pra":{p:distribution([g[i]["pra"] for g in draws])
                                   for i,p in enumerate(SPURS)}}
        print("Spurs joint", name, "shared games", len(pool))
    # Sanity checks: integer lines permit pushes; half points cannot push.
    test=distribution([0,1]* (N//2))
    require(test["lines"]["0.5"]["over"]==.5 and test["lines"]["0.5"]["push"]==0
            and test["lines"]["1.0"]["push"]==.5,"probability self-test")
    report={"status":"research_only_uncalibrated","iterations_per_scenario":N,"seed":SEED,
            "feature_run":49517324721,"feature_artifact":16867960220,"cutoff_exclusive":CUTOFF,
            "input_sha256":{"features.json":hashlib.sha256(raw).hexdigest(),
                            "player_games.csv":hashlib.sha256(raw_csv).hexdigest()},
            "limitations":["Historical resampling conditional on active appearances, not a matchup forecast.",
                           "No injury, opponent, pace or minutes adjustments; no novel tail outcomes.",
                           "Non-OT sensitivity excludes entire OT games.",
                           "Joint Spurs samples restricted to shared active games; Mitchell modeled separately.",
                           "100000 draws do not increase historical sample size.",
                           "Fair prices are model-implied, not calibrated; market edge and EV unavailable."],
            "players":result,"spurs_joint":joint,"market_edge":None,"expected_value":None}
    out.mkdir(parents=True,exist_ok=True)
    (out/"simulation.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Completed research bootstrap; zero provider requests")


if __name__=="__main__":
    main()
