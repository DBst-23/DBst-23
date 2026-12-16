"""Read only the frozen SAS-CLE postgame artifact; zero API requests."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path("postgame-input")
OUT = Path("research")
GAME = 21718275
METRICS = (
    "usage_percentage","estimated_usage_percentage","assist_percentage",
    "assist_ratio","assist_to_turnover","offensive_rating","defensive_rating",
    "net_rating","pace","possessions","touches","passes","distance","speed",
    "points_paint","points_fast_break","points_second_chance",
    "contested_fga","uncontested_fga","rebound_chances_total",
    "rebound_chances_def","rebound_chances_off","deflections","pct_3pa",
    "pct_points","pct_assisted_3pt","pct_unassisted_3pt","switches_on"
)

def need(ok,msg):
    if not ok: raise ValueError(msg)

def gather(name):
    paths = sorted(ROOT.glob(name+"_page_*.json"),
                   key=lambda p:int(p.stem.split("_")[-1]))
    need(paths, "missing " + name + " raw input")
    rows=[]
    for path in paths:
        b=json.loads(path.read_text())
        need(isinstance(b.get("data"),list),path.name+" malformed")
        rows.extend(b["data"])
    return rows

def main():
    source=json.loads((ROOT/"summary.json").read_text())
    need(source["game_id"]==GAME and source["game_status"]=="final_score_reconciled",
         "wrong or unreconciled game")
    need(source["feeds"]["box"]["status"]=="reconciled", "box gate")
    need(len(source["box_reconciliation"])==5 and
         all(x["check"]=="pass" for x in source["box_reconciliation"].values()),
         "focus box mismatch")
    names={p["player_id"]:name for name,p in source["box_reconciliation"].items()}
    raw_adv=gather("v2_advanced")
    need(len(raw_adv)==5, "five V2 advanced rows required")
    v2={}
    for r in raw_adv:
        need(r.get("period")==0 and r.get("game",{}).get("id")==GAME,"V2 game/period")
        pid=r.get("player",{}).get("id")
        need(pid in names and pid not in v2,"V2 player id/duplicate")
        v2[pid]={k:r.get(k) for k in METRICS}
        v2[pid]["data_present_fields"]=[k for k in METRICS if r.get(k) is not None]
    need(set(v2)==set(names),"incomplete V2 focus")
    shots=gather("shot_charts")
    need(len(shots)==167,"unexpected shot-chart count")
    shot_seen=set()
    shot_metrics={pid:{"fga":0,"fgm":0,"fg3a":0,"fg3m":0,
                      "shot_zone_basic":Counter(),"attempts_by_period":Counter(),
                      "made_by_period":Counter()} for pid in names}
    for s in shots:
        need(s.get("game_id")==GAME and s.get("period") in (1,2,3,4),"shot game/period")
        need(s["id"] not in shot_seen,"duplicate shot")
        shot_seen.add(s["id"])
        pid=s.get("player_id")
        if pid not in shot_metrics:
            continue
        m=shot_metrics[pid]
        need(type(s.get("made")) is bool and s.get("shot_value") in (2,3),"shot fields")
        m["fga"]+=1
        m["fgm"]+=int(s["made"])
        m["fg3a"]+=int(s["shot_value"]==3)
        m["fg3m"]+=int(s["made"] and s["shot_value"]==3)
        m["attempts_by_period"][str(s["period"])]+=1
        m["made_by_period"][str(s["period"])]+=int(s["made"])
        m["shot_zone_basic"][str(s.get("shot_zone_basic"))]+=1
    official=json.loads(Path("research/sas_cle_20261215_official_truth.json").read_text())
    result={}
    for pid,name in names.items():
        a=official["focus"][name]
        m=shot_metrics[pid]
        gaps={k:{"official":a[k],"chart":m[k]} for k in ("fga","fgm","fg3a","fg3m")
              if m[k]!=a[k]}
        result[name]={
            "player_id":pid,
            "official":a,
            "v2_advanced":v2[pid],
            "shot_chart":dict(m),
            "shot_chart_box_reconciliation":"pass" if not gaps else "mismatch",
            "shot_chart_mismatches":gaps
        }
    lineups=gather("lineup_stats")
    need(len(lineups)==31,"unexpected lineup count")
    groups={"SAS":0,"CLE":0}
    top=[]
    reverse={v:k for k,v in source["teams"].items()}
    for r in lineups:
        need(r.get("game_id")==GAME,"lineup wrong game")
        t=reverse.get(r.get("team_id"))
        need(t in groups,"lineup wrong team")
        groups[t]+=1
        st=r.get("stats",{})
        top.append({
            "team":t,"player_ids":r.get("player_ids"),
            "minutes":st.get("min"),"possessions":st.get("poss"),
            "off_rating":st.get("off_rating"),"def_rating":st.get("def_rating"),
            "net_rating":st.get("net_rating"),"pace":st.get("pace")
        })
    top.sort(key=lambda x:float(x["minutes"]) if isinstance(x["minutes"],(float,int)) else 0,
             reverse=True)
    report={
        "event":"SAS@CLE","date":"2026-12-15","game_id":GAME,
        "status":"postgame_advanced_partial_validated",
        "source_run":49732525927,"source_artifact":16968352987,
        "source_pdf_sha256":source["official_pdf_sha256"],
        "requests_including_retries":source["requests_including_retries"],
        "feed_statuses":{k:v["status"] for k,v in source["feeds"].items()},
        "coverage":{"v2_advanced_focus":len(v2),"lineup_rows":len(lineups),
                    "lineup_rows_by_team":groups,"shot_attempts":len(shots)},
        "focus":result,"top_lineups":top[:8],
        "caveats":[
           "Official box reconciled independently; no overtime.",
           "Absent passing/catchshoot/pullup/drives/possession/rebounding tracking is unavailable, not zero.",
           "No catch-and-shoot/potential-assist or exact defensive-scheme attribution yet.",
           "These are observed postgame metrics, never frozen pregame features.",
           "No model/market probability or EV re-estimation in this artifact."
        ]
    }
    OUT.mkdir(exist_ok=True)
    (OUT/"sas_cle_20261215_bdl_postgame.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    body=["# SAS@CLE — BALLDONTLIE advanced postgame report",
          "Final official score **SAS 117–CLE 113**. BDL game ID **21718275**.",
          "Data source: GitHub Actions run 49732525927, artifact 16968352987.",
          "", "## Observed focus-player advanced and shot data", ""]
    keys=("usage_percentage","estimated_usage_percentage","assist_percentage",
          "touches","passes","rebound_chances_total","points_paint",
          "offensive_rating","defensive_rating")
    body.append("| Player | PTS | AST | 3PM/3PA | usage | touches | passes | rebound chances | shot-chart check |")
    body.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for name,rec in result.items():
        a=rec["official"];v=rec["v2_advanced"];m=rec["shot_chart"]
        body.append("| "+name+" | "+str(a["pts"])+" | "+str(a["ast"])+
                    " | "+str(m["fg3m"])+"/"+str(m["fg3a"])+
                    " | "+str(v["usage_percentage"])+
                    " | "+str(v["touches"])+
                    " | "+str(v["passes"])+
                    " | "+str(v["rebound_chances_total"])+
                    " | "+rec["shot_chart_box_reconciliation"]+" |")
    body+=["", "## Provider feed status", ""]
    for k,v in report["feed_statuses"].items():
        body.append("- **"+k+"**: "+v)
    body+=["","## Qualification","Tracking gaps are missing/delayed, not zero. "+
           "Observed V2 advanced, lineups and shot charts are postgame only; "+
           "no forecasting calibration or market-EV promotion from one game.",""]
    (OUT/"sas_cle_20261215_bdl_postgame.md").write_text("\n".join(body))
    print("Published",len(v2),"V2 players,",len(lineups),"lineups,",len(shots),"shots")
    print("Shot chart checks:",{k:v["shot_chart_box_reconciliation"] for k,v in result.items()})

if __name__=="__main__": main()
