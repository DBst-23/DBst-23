"""Offline reconcile recovered Dec 15 SAS@CLE BALLDONTLIE tracking.
Reads only GitHub Actions artifacts; makes zero new API calls.
"""
import hashlib,json,math,sys
from pathlib import Path
GAME=21718275
ORIGINAL_SHA="5e822a5a618ef8c6dac5eca457cb38db22b8e745540a0dd717e6a1c8f36cdd80"
CATS=("passing","catchshoot","pullupshot","drives","possessions","rebounding","shot_defense")
TRACK_FIELDS={
 "passing":("passes_made","passes_received","potential_ast","ast"),
 "catchshoot":("catch_shoot_fg3_a","catch_shoot_fg3_m"),
 "pullupshot":("pull_up_fg3_a","pull_up_fg3_m")
}
def require(c,m):
    if not c:raise ValueError(m)
def file_json(p):return json.loads(Path(p).read_text())
def gid(row):
    return row.get("game_id") if row.get("game_id") is not None else (
      row.get("game",{}).get("id") if isinstance(row.get("game"),dict) else None)
def pages(directory,label):
    paths=sorted(Path(directory).glob(label+"_page_*.json"))
    require(paths,"source pages missing: "+label)
    rows=[]
    for f in paths:
        o=file_json(f)
        require(isinstance(o.get("data"),list) and isinstance(o.get("meta"),dict),"bad envelope "+label)
        rows.extend(o["data"])
    return rows,paths
def valid_stat(v):
    return v is None or (type(v) in (int,float) and math.isfinite(v) and v>=0)
def main(original_dir,recovered_dir,out_dir):
    original_path=Path(original_dir)/"summary.json"
    require(hashlib.sha256(original_path.read_bytes()).hexdigest()==ORIGINAL_SHA,"original postgame SHA mismatch")
    original=file_json(original_path)
    retry=file_json(Path(recovered_dir)/"retry_summary.json")
    truth=file_json("research/sas_cle_20261215_official_truth.json")
    require(original["game_id"]==GAME and original["game_status"]=="final_score_reconciled"
      and all(v["check"]=="pass" for v in original["box_reconciliation"].values()),"original box not reconciled")
    require(retry["game_id"]==GAME and retry["original_summary_sha256"]==ORIGINAL_SHA
      and retry["status"]=="research_quarantined"
      and retry["requests"]<=20,"retry lineage invalid")
    identities={n:{"id":v["player_id"],"team_id":v["team_id"],"official":truth["focus"][n]}
                for n,v in original["box_reconciliation"].items()}
    require(len(identities)==5,"five focus players required")
    ids={v["id"]:n for n,v in identities.items()}
    report={"matchup":"SAS@CLE","date":"2026-12-15","game_id":GAME,
      "official_truth_pdf_sha256":truth["pdf_sha256"],"source_postgame_artifact":16968352987,
      "source_recovered_artifact":17049118514,"source_recovered_run":49734629402,
      "recovered_retry_summary_sha256":hashlib.sha256((Path(recovered_dir)/"retry_summary.json").read_bytes()).hexdigest(),
      "status":"research_reconciled_conditional","no_api_calls":True,
      "categories":{},"players":{n:{"player_id":v["id"],"team":v["official"]["team"],"metrics":{}}
                              for n,v in identities.items()},
      "warnings":[],
      "rules":["Postgame only; never change frozen pregame V2.1 input.",
               "Tracking field missing/null is unknown, not zero.",
               "Only verified player/game identities may be compared.",
               "Player matchup feed represents matchup rows; not automatic causation or a defensive scheme.",
               "No edge, odds, predictive calibration, or bet derived from one observed game."]}
    for cat in CATS:
        rows,paths=pages(recovered_dir,cat)
        require(len(rows)==5 and retry["feeds"][cat]["row_count"]==5,"unexpected "+cat+" sample size")
        found=set()
        for row in rows:
            require(isinstance(row,dict) and gid(row)==GAME,"mismatched game in "+cat)
            pid=row.get("player_id")
            require(pid in ids and pid not in found,"duplicate/foreign player in "+cat)
            found.add(pid)
            name=ids[pid]
            tid=row.get("team_id")
            require(tid is None or tid==identities[name]["team_id"],"team ID mismatch "+cat)
            stat=row.get("stats")
            require(isinstance(stat,dict),"tracking statistics missing in "+cat)
            if row.get("type") is not None:
                require(row["type"]==("overall" if cat=="shot_defense" else cat),
                        "tracking type mismatch "+cat)
            report["players"][name]["metrics"][cat]=stat
        require(found==set(ids),"incomplete focus player mapping: "+cat)
        summary={"status":"reconciled_identity_and_game","rows":len(rows),
                 "source_pages":len(paths),"keys":sorted(set().union(*(set(r["stats"]) for r in rows)))}
        report["categories"][cat]=summary
    for player,obj in report["players"].items():
        official=identities[player]["official"]
        metrics=obj["metrics"]
        passing=metrics["passing"]
        if passing.get("ast") is not None:
            if passing["ast"]!=official["ast"]:
                report["warnings"].append(f"{player} passing.ast differs from official: {passing['ast']} vs {official['ast']}")
        for cat,prefix in (("catchshoot","catch_shoot"),("pullupshot","pull_up")):
            a=metrics[cat].get(prefix+"_fg3_a")
            m=metrics[cat].get(prefix+"_fg3_m")
            require(valid_stat(a) and valid_stat(m),"negative or nonfinite 3P tracking "+player)
            if a is not None and m is not None:
                if m>a or a>official["fg3a"] or m>official["fg3m"]:
                    report["warnings"].append(f"{player} {cat} three-point subgroup mismatch")
        for key in TRACK_FIELDS["passing"]:
            v=passing.get(key)
            require(valid_stat(v),"negative/nonfinite passing stat "+player)
        pa=passing.get("potential_ast")
        ast=passing.get("ast")
        if pa is not None and ast is not None and pa+5<ast:
            report["warnings"].append(f"{player}: potential assists fewer than actual, check field semantics")
    matchup_rows,paths=pages(recovered_dir,"player_matchups")
    require(len(matchup_rows)==retry["feeds"]["player_matchups"]["row_count"]==193,
            "matchup row count changed")
    require(all(isinstance(r,dict) and gid(r)==GAME for r in matchup_rows),
            "matchup game mismatch")
    report["categories"]["player_matchups"]={"status":"game_id_reconciled_player_mapping_pending",
        "rows":len(matchup_rows),"source_pages":len(paths),
        "fields":sorted(set().union(*(set(r) for r in matchup_rows)))}
    # Never assert direct guard assignments until matchup row field semantics are documented.
    report["status"]=("reconciled_observed_tracking_with_warnings" if report["warnings"] else
                      "reconciled_observed_tracking_matchup_mapping_pending")
    out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    (out/"reconciled_tracking.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    focus=["Stephon Castle","Julian Champagnie"]
    lines=["# SAS@CLE — recovered BALLDONTLIE tracking",
           "",f"Official final SAS 117 – CLE 113; game {GAME}.",
           f"Status: {report['status']}. Postgame evidence only; zero new API calls.","",
           "## Main opportunities and conversion",""]
    for player in focus:
        m=report["players"][player]["metrics"]
        o=identities[player]["official"]
        lines.extend([f"### {player}",
          f"- NBA final: AST **{o['ast']}**; 3PM **{o['fg3m']}**; 3PA **{o['fg3a']}**.",
          "- BALLDONTLIE passing: "+", ".join(f"{k}={m['passing'].get(k,'unavailable')}" for k in TRACK_FIELDS["passing"]),
          "- BALLDONTLIE catch-shoot: "+", ".join(f"{k}={m['catchshoot'].get(k,'unavailable')}" for k in TRACK_FIELDS["catchshoot"]),
          "- BALLDONTLIE pull-up: "+", ".join(f"{k}={m['pullupshot'].get(k,'unavailable')}" for k in TRACK_FIELDS["pullupshot"]),
          ""])
    lines.extend(["## Evidence checks","",
      "- Seven specialized per-player feeds: five matched game/player identities each.",
      "- Player matchups: 193 rows matched to this game; direct matchup attribution requires separate schema documentation.",
      "- No pregame forecast was altered. No calibrated betting edge claimed.",
      "","## Warnings",""])
    lines.extend(["- "+w for w in report["warnings"]] or ["- None at current field-level tests."])
    (out/"reconciled_tracking_report.md").write_text("\n".join(lines)+"\n")
    print("RECONCILED TRACKING",report["status"],"player-feeds",len(CATS),"matchup_rows",len(matchup_rows),
          "warnings",len(report["warnings"]),flush=True)
    for n in focus:
        p=report["players"][n]["metrics"]["passing"]
        c=report["players"][n]["metrics"]["catchshoot"]
        print(n,"passing potential_ast",p.get("potential_ast"),"passes_made",p.get("passes_made"),
              "catch_shoot_fg3_a",c.get("catch_shoot_fg3_a"),flush=True)
if __name__=="__main__":
    require(len(sys.argv)==4,"usage: script original_dir recovered_dir output_dir")
    main(*sys.argv[1:])
