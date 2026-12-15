"""Offline advanced features; descriptive research, not a pregame forecast."""
import csv
import hashlib
import json
import math
import statistics as st
import sys
from pathlib import Path
from bdl_offline_features import build, require

CUTOFF = "2026-12-15"
ADV = ("usage_percentage","true_shooting_percentage","assist_percentage","pace",
       "possessions","touches","passes","rebound_chances_def","rebound_chances_off",
       "rebound_chances_total")
REB = ("reb","oreb","dreb","reb_chances","oreb_chances","dreb_chances","reb_contest","reb_uncontest")
PASS = ("ast","potential_ast","passes_made","passes_received","secondary_ast")

def numeric(r, fields):
    for f in fields:
        v=r.get(f)
        require(type(v) in (int,float) and math.isfinite(v) and v>=0, "invalid field "+f)
    return {f:r[f] for f in fields}

def ratio(a,b):
    return a/b if b else None

def summary(values):
    x=[v for v in values if v is not None]
    return {"n":len(x),"missing":len(values)-len(x),"mean":st.mean(x) if x else None,
            "median":st.median(x) if x else None,"sample_sd":st.stdev(x) if len(x)>1 else None,
            "sample_variance":st.variance(x) if len(x)>1 else None}

def main():
    base, advanced, out = map(Path,sys.argv[1:])
    original, rows=build(base)
    all_rows={(r["player_id"],r["game_id"]):r for r in rows}
    expected={(r["player_id"],r["game_id"]) for r in rows
              if r["game_id"] in original["players"][r["player"]]["l10_game_ids"]}
    require(len(expected)==40,"wrong L10 target")
    hashes={}
    def read(name):
        raw=(advanced/name).read_bytes()
        hashes[name]=hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    diagnostic=read("summary.json")
    require(diagnostic["execution"]=="completed_diagnostic" and diagnostic["source_artifact"]==16863988313
            and diagnostic["cutoff_exclusive"]==CUTOFF,"bad diagnostic provenance")
    require({tuple(k) for k in diagnostic["expected_l10_keys"]}==expected,"target mismatch")
    maps={}
    extras={}
    excluded_discrepancies=[]
    for label in ("advanced","rebounding","passing"):
        e=diagnostic["endpoints"][label]
        require(not e["missing"] and not e["duplicates"] and not e["anomalies"],"diagnostic anomaly "+label)
        body=read(label+"_page_1.json")
        require(body["meta"].get("next_cursor") is None,"incomplete pages")
        m={}
        for r in body["data"]:
            if label=="advanced":
                g=r["game"]
                k=(r["player"]["id"],g["id"])
                tid=r["team"]["id"]
                require(r["period"]==0 and g["season"]==2026 and g["date"][:10]<CUTOFF
                        and (g.get("status_state") or g["status"].lower())=="final","advanced scope")
            else:
                k=(r["player_id"],r["game_id"])
                tid=r["team_id"]
                require(r["type"]==label,"tracking scope")
            require(k in all_rows and k not in m,"unknown or duplicate player-game")
            b=all_rows[k]
            require(tid=={"CLE":6,"SAS":27}[b["team"]],"team mismatch")
            if label=="advanced":
                require(g["date"][:10]==b["date"] and g["period"]-4==b["overtime_periods"],"game mismatch")
                m[k]=numeric(r,ADV)
            else:
                v=numeric(r["stats"],REB if label=="rebounding" else PASS)
                fields=("reb","oreb","dreb") if label=="rebounding" else ("ast",)
                differences={field:{"box_score":b[field],"tracking":v[field]}
                             for field in fields if v[field]!=b[field]}
                if differences:
                    require(k not in expected, f"target box-score mismatch {label} {k}: {differences}")
                    excluded_discrepancies.append({"endpoint":label,"player_id":k[0],
                        "game_id":k[1],"player":b["player"],"date":b["date"],
                        "differences":differences,"disposition":"outside_l10_excluded_unresolved"})
                    print("Excluded out-of-scope discrepancy",label,k,differences)
                m[k]=v
        require(expected<=set(m),"missing L10 row")
        extras[label]=sorted(set(m)-expected)
        maps[label]=m
    require(set(maps["advanced"])==set(maps["passing"])==set(maps["rebounding"]),"cross-endpoint coverage mismatch")
    joined=[]
    for k in sorted(expected):
        b=all_rows[k]
        a,r,p=(maps[l][k] for l in ("advanced","rebounding","passing"))
        require(r["reb_chances"]==r["oreb_chances"]+r["dreb_chances"]==a["rebound_chances_total"]
                and r["oreb_chances"]==a["rebound_chances_off"] and r["dreb_chances"]==a["rebound_chances_def"],
                "rebound chance mismatch")
        require(r["reb_contest"]+r["reb_uncontest"]==b["reb"],"contested rebound identity")
        require(0<=a["usage_percentage"]<=1 and 0<=a["assist_percentage"]<=1,"percentage unit mismatch")
        # Ratios beyond unity are retained and flagged rather than clipped: provider
        # opportunity definitions may differ from realized box-score outcomes.
        x={**b,**a,**r,**p}
        x.update(rebound_conversion=ratio(b["reb"],r["reb_chances"]),
                 assist_conversion=ratio(b["ast"],p["potential_ast"]),
                 points_per_minute=ratio(b["pts"],b["minutes"]),
                 fga_per_minute=ratio(b["fga"],b["minutes"]),
                 fg3a_per_minute=ratio(b["fg3a"],b["minutes"]),
                 fta_per_minute=ratio(b["fta"],b["minutes"]),
                 rebound_chances_per_minute=ratio(r["reb_chances"],b["minutes"]),
                 potential_ast_per_minute=ratio(p["potential_ast"],b["minutes"]),
                 touches_per_minute=ratio(a["touches"],b["minutes"]))
        x["conversion_review"]=any(x[f] is not None and x[f]>1 for f in ("rebound_conversion","assist_conversion"))
        joined.append(x)
    profiles={}
    metrics=ADV+REB+PASS+("minutes","pts","pra","rebound_conversion","assist_conversion",
        "points_per_minute","fga_per_minute","fg3a_per_minute","fta_per_minute",
        "rebound_chances_per_minute","potential_ast_per_minute","touches_per_minute")
    for name in original["players"]:
        games=sorted((r for r in joined if r["player"]==name),key=lambda r:(r["date"],r["game_id"]),reverse=True)
        require(len(games)==10,"player count")
        profiles[name]={}
        for window,g in (("l10",games),("l5",games[:5]),("l10_non_ot",[r for r in games if not r["overtime_periods"]])):
            profiles[name][window]={"n":len(g),"metrics":{f:summary([r[f] for r in g]) for f in metrics},
                "pooled_rebound_conversion":ratio(sum(r["reb"] for r in g),sum(r["reb_chances"] for r in g)),
                "pooled_assist_conversion":ratio(sum(r["ast"] for r in g),sum(r["potential_ast"] for r in g))}
        print(name, "L10", profiles[name]["l10"]["pooled_rebound_conversion"],profiles[name]["l10"]["pooled_assist_conversion"])
    snapshots={l:read(l+"_page_1.json") for l in ("team_advanced","injuries","projected_lineups")}
    out.mkdir(parents=True,exist_ok=True)
    report={"status":"research_only_descriptive","source_artifacts":[16863988313,16871394569],
            "cutoff_exclusive":CUTOFF,"advanced_capture":diagnostic["endpoints"],
            "base_sha256":original["input_sha256"],"advanced_sha256":hashes,
            "excluded_extra_keys":extras,"excluded_discrepancies":excluded_discrepancies,"joined_count":len(joined),"players":profiles,
            "conversion_review_keys":[[r["player_id"],r["game_id"]] for r in joined if r["conversion_review"]],
            "limitations":["L10 only; no season-wide advanced coverage.","Full game including OT.",
             "Same-game features are descriptive, must be lagged for predictive training.",
             "Snapshots excluded from historical joins; historical as-of availability unproven.",
             "No forecasts, calibration, market edge or production promotion."]}
    (out/"advanced_features.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    (out/"context_snapshots.json").write_text(json.dumps({"status":"quarantined_context_only","data":snapshots},indent=2))
    with (out/"advanced_player_games.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(joined[0]))
        writer.writeheader()
        writer.writerows(joined)
    require(len(joined)==40,"unexpected joined count")
    print("Joined",len(joined),"L10 records; zero provider requests")

if __name__=="__main__":
    main()
