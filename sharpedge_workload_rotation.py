"""Offline workload baseline; conditional on participation, not a lineup forecast."""
import csv
import hashlib
import json
import math
import statistics as st
import sys
from collections import Counter
from datetime import date
from pathlib import Path

CUTOFF="2026-12-15"
COUNTS={"Mitchell":24,"Wembanyama":25,"Castle":26,"Vassell":25}
RATES=("usage_percentage","touches_per_minute","fga_per_minute",
       "rebound_chances_per_minute","potential_ast_per_minute")

def require(ok,msg):
    if not ok: raise ValueError(msg)

def describe(values):
    if not values: return None
    x=sorted(values)
    n=len(x)
    return {"n":n,"mean":st.mean(x),"median":st.median(x),
            "sample_sd":st.stdev(x) if n>1 else None,
            "sample_variance":st.variance(x) if n>1 else None,
            "p10":x[max(0,math.ceil(.1*n)-1)],"p90":x[math.ceil(.9*n)-1],
            "min":x[0],"max":x[-1]}

def workload(rows):
    if not rows: return None
    secs=[int(r["minutes_seconds"]) for r in rows]
    return {"minutes":describe([v/60 for v in secs]),
            "minutes_seconds_pmf":{str(k):v/len(secs) for k,v in sorted(Counter(secs).items())},
            "ot_games":sum(int(r["overtime_periods"])>0 for r in rows),
            "short_appearance_under_20_min":sum(v<1200 for v in secs),
            "high_workload_36_min_or_more":sum(v>=2160 for v in secs)}

def load(root,name,hashes):
    raw=(root/name).read_bytes()
    hashes[name]=hashlib.sha256(raw).hexdigest()
    return raw

def read_rows(raw):
    return list(csv.DictReader(raw.decode("utf-8").splitlines()))

def index(rows):
    result={}
    for r in rows:
        key=(int(r["player_id"]),int(r["game_id"]))
        sec=int(r["minutes_seconds"])
        ot=int(r["overtime_periods"])
        require(r["player"] in COUNTS and key not in result and
                date.fromisoformat(r["date"])<date.fromisoformat(CUTOFF),"identity/date/duplicate")
        require(ot>=0 and 0<sec<=60*(48+5*ot) and
                math.isclose(float(r["minutes"]),sec/60,abs_tol=1e-9),"invalid minutes")
        result[key]=r
    return result

def self_test():
    x=[{"minutes_seconds":"1200","overtime_periods":"0"},
       {"minutes_seconds":"2400","overtime_periods":"1"}]
    a=workload(x)
    require(a["minutes"]["mean"]==30 and a["minutes"]["median"]==30
            and a["ot_games"]==1 and sum(a["minutes_seconds_pmf"].values())==1,"workload test")
    require(workload([]) is None and describe([1])["sample_sd"] is None,"empty/single test")
    try: index([{"player_id":"1","game_id":"1","player":"Mitchell","date":CUTOFF,
                 "minutes_seconds":"60","minutes":"1","overtime_periods":"0"}])
    except ValueError: pass
    else: raise ValueError("cutoff test failed")

def main():
    self_test()
    base,advanced,out=map(Path,sys.argv[1:])
    hashes={}
    b=json.loads(load(base,"features.json",hashes))
    a=json.loads(load(advanced,"advanced_features.json",hashes))
    require(b["status"]=="research_only" and b["source_artifact"]==16863988313
            and b["cutoff_exclusive"]==CUTOFF,"base provenance")
    require(a["status"]=="research_only_descriptive" and a["source_artifacts"]==[16863988313,16871394569]
            and a["cutoff_exclusive"]==CUTOFF and a["joined_count"]==40
            and a["base_sha256"]==b["input_sha256"],"advanced provenance")
    all_rows=index(read_rows(load(base,"player_games.csv",hashes)))
    adv_rows=index(read_rows(load(advanced,"advanced_player_games.csv",hashes)))
    require(len(all_rows)==100 and len(adv_rows)==40,"wrong row count")
    expected={k for k,r in all_rows.items() if k[1] in b["players"][r["player"]]["l10_game_ids"]}
    require(set(adv_rows)==expected,"L10 keys differ")
    for k,r in adv_rows.items():
        original=all_rows[k]
        for f in ("player","team","date","minutes_seconds","overtime_periods","pts","reb","ast","fga"):
            require(r[f]==original[f],"advanced/base mismatch "+f)
        for f in RATES:
            v=float(r[f])
            require(math.isfinite(v) and v>=0,"invalid rate "+f)
        require(float(r["usage_percentage"])<=1,"usage units")
        for f,n in (("touches_per_minute","touches"),("fga_per_minute","fga"),
                    ("rebound_chances_per_minute","reb_chances"),("potential_ast_per_minute","potential_ast")):
            require(math.isclose(float(r[f]),float(r[n])/float(r["minutes"]),abs_tol=1e-9),"rate mismatch "+f)
    players={}
    for p,count in COUNTS.items():
        games=sorted((r for r in all_rows.values() if r["player"]==p),
                     key=lambda r:(r["date"],int(r["game_id"])),reverse=True)
        require(len(games)==count,"season count")
        require([int(r["game_id"]) for r in games[:10]]==b["players"][p]["l10_game_ids"],"L10 order")
        windows={"season_to_cutoff":games,"l10":games[:10],"l5":games[:5],
                 "l10_non_ot":[r for r in games[:10] if int(r["overtime_periods"])==0]}
        profiles={w:workload(g) for w,g in windows.items()}
        roles={}
        for w,g in windows.items():
            if w=="season_to_cutoff": continue
            matched=[adv_rows[(int(r["player_id"]),int(r["game_id"]))] for r in g]
            roles[w]={"n":len(matched),"rates":{f:describe([float(r[f]) for r in matched]) for f in RATES},
                      "joint_minutes_role_rows":[{"game_id":int(r["game_id"]),"date":r["date"],
                         "minutes_seconds":int(r["minutes_seconds"]),**{f:float(r[f]) for f in RATES}} for r in matched]}
        # Appearance gaps are not team rest: missed games can inflate them.
        gaps=[(date.fromisoformat(games[i]["date"])-date.fromisoformat(games[i+1]["date"])).days
              for i in range(len(games)-1)]
        require(all(g>=0 for g in gaps),"negative gap")
        players[p]={"workload":profiles,"role":roles,"appearance_gap_days":describe(gaps),
                    "availability_adjustment":None,"projected_minutes":None}
        print(p,"minutes", {w:round(v["minutes"]["mean"],3) if v else None for w,v in profiles.items()})
    out.mkdir(parents=True,exist_ok=True)
    report={"status":"research_only_descriptive","source_artifacts":[16867960220,16876649609],
            "cutoff_exclusive":CUTOFF,"input_sha256":hashes,"players":players,
            "limitations":["Conditional on active appearances; no DNP probability.",
             "Historical minutes distributions, not confirmed future rotations.",
             "Advanced role coverage L10 only; no season role estimate.",
             "Appearance gaps are not team rest or verified back-to-back flags.",
             "Non-OT excludes whole overtime games; not regulation-only reconstruction.",
             "No injury redistribution, lineup projection, forecast, edge or EV."]}
    (out/"workload_rotation.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Validated 100 workload rows and 40 joint role rows; zero provider requests")

if __name__=="__main__":
    main()
