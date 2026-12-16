"""SAS/CLE source qualification only; no forecasts or inferred schemes."""
import json, time, hashlib
from pathlib import Path
from datetime import datetime, timezone
import sharpedge_defensive_vulnerability as api

OUT=Path("opportunity-diagnostic")
TEAMS={"SAS","CLE"}
TIP=datetime.fromisoformat("2026-12-16T01:00:00+00:00")

def main():
    OUT.mkdir(exist_ok=True)
    api.deadline=time.monotonic()+1100
    api.CAP=48
    report={"status":"diagnostic_only","source_artifact":16943977986,
            "started":datetime.now(timezone.utc).isoformat(),"probes":{},
            "limitations":["Defensive direction parameter is experimental and undocumented.",
              "Game tracking does not identify exact offensive playtypes or coverage schemes.",
              "Team L10 games, not individual last ten appearances.",
              "Historical rows retrieved now; original pregame availability not established."]}
    try:
        root=Path("normalized-input")
        raw=(root/"normalized_team_profiles.json").read_bytes()
        d=json.loads(raw)
        api.require(d["status"]=="research_only_descriptive" and d["cutoff_exclusive"]=="2026-12-15","source scope")
        report["source_sha256"]=hashlib.sha256(raw).hexdigest()
        schedules={t:{g["game_id"]:g for g in d["profiles"][t]["l10_games"]} for t in TEAMS}
        api.require(all(len(g)==10 for g in schedules.values()),"L10 scope")
        ids=sorted(set().union(*(set(g) for g in schedules.values())))
        # Obtain team identities from documented schedule endpoint, not hardcoded IDs.
        def probe(label,path,params,check):
            entry={"params":params,"status":"pending"}
            report["probes"][label]=entry
            try:
                rows=api.collect(path,params,OUT,label)
                entry.update(rows=len(rows),fields=sorted(set().union(*(set(r.get("stats",{})) for r in rows))))
                entry.update(check(rows))
            except (ValueError,KeyError,TypeError) as e:
                entry.update(status="blocked",reason=str(e))
                if any(s in str(e) for s in ("budget","deadline","HTTP 429")): raise
            print(label,entry["status"],entry.get("rows"),flush=True)
        # Resolve team IDs from the hash-pinned frozen source; no /teams API call.
        identity_path=Path("defense-input/general_advanced_page_1.json")
        identity_bytes=identity_path.read_bytes()
        api.require(hashlib.sha256(identity_bytes).hexdigest() ==
                    d["input_sha256"]["general_advanced_page_1.json"],
                    "frozen team source hash mismatch")
        identity=json.loads(identity_bytes)
        api.require(identity.get("meta",{}).get("next_cursor") is None,
                    "incomplete frozen team identity page")
        team_ids={}
        all_ids=set()
        for r in identity["data"]:
            t=r["team"]["abbreviation"]
            tid=r["team"]["id"]
            api.require(t not in team_ids and type(tid) is int and tid not in all_ids,
                        "duplicate or invalid frozen team identity")
            api.require(r["season"]==2026 and r["season_type"]=="regular",
                        "frozen team identity season mismatch")
            team_ids[t]=tid
            all_ids.add(tid)
        api.require(len(identity["data"])==30 and set(team_ids)==api.TEAMS,
                    "incomplete frozen 30-team identity cohort")
        report["probes"]["team_identity"]={
            "status":"complete_from_frozen_source","api_attempts":0,
            "source":"general_advanced_page_1.json",
            "sha256":hashlib.sha256(identity_bytes).hexdigest(),
            "teams":{t:team_ids[t] for t in sorted(TEAMS)}}
        tids=sorted(team_ids[t] for t in TEAMS)
        common={"team_ids[]":tids,"season":2026,"season_type":"regular"}
        def direction(rows):
            found={r["team"]["abbreviation"] for r in rows}
            api.require(found==TEAMS and len(rows)==2,"team filter or duplicate")
            groups=sorted({str(r["stats"].get("type_grouping")) for r in rows})
            api.require(all(r["season"]==2026 and r["season_type"]=="regular" for r in rows),"scope")
            return {"status":"defensive_direction_returned" if groups==["Defensive"] else "direction_unqualified",
                    "directions":groups,"pregame_capture":datetime.now(timezone.utc)<TIP}
        for typ in ("spotup","isolation","prballhandler"):
            probe("defensive_"+typ,"team_season_averages/playtype",
                  dict(common,type=typ,type_grouping="Defensive"),direction)
        # Historical box scores establish actual player-game participation and names.
        expected={}
        def box(rows):
            for r in rows:
                g=r["game"]; t=r["team"]["abbreviation"]
                if t not in TEAMS or g["id"] not in schedules[t]: continue
                api.require(g["date"][:10]==schedules[t][g["id"]]["date"] and g["season"]==2026,"box chronology")
                api.require((g.get("status_state") or str(g.get("status","")).lower())=="final","box final")
                m=r.get("min")
                if m is None or m in ("0","0:00","00:00"): continue
                parts=str(m).split(":")
                minutes=int(parts[0])+(int(parts[1])/60 if len(parts)==2 else 0)
                if minutes<=0: continue
                k=(g["id"],r["player"]["id"],team_ids[t])
                api.require(k not in expected,"duplicate box row")
                expected[k]={"player":r["player"],"minutes":minutes,"pts":r["pts"],"fg3a":r["fg3a"],"fg3m":r["fg3m"]}
            api.require(expected,"empty box cohort")
            api.write(OUT/"box_cohort.json",[dict(game_id=k[0],player_id=k[1],team_id=k[2],**v) for k,v in expected.items()])
            return {"status":"observed_cohort","active_rows":len(expected),"games":len({k[0] for k in expected})}
        probe("box","stats",{"game_ids[]":ids,"period":0},box)
        api.require(expected,"box cohort unavailable")
        def tracking(typ):
            def check(rows):
                seen=set(); accepted=[]
                for r in rows:
                    k=(r["game_id"],r["player_id"],r["team_id"])
                    api.require(r["type"]==typ and k[0] in ids and k[2] in tids,"tracking scope")
                    if k[0] not in schedules[next(t for t in TEAMS if team_ids[t]==k[2])]: continue
                    api.require(k not in seen,"duplicate tracking")
                    seen.add(k)
                    if k in expected: accepted.append(r)
                api.write(OUT/(typ+"_matched.json"),accepted)
                return {"status":"matched_partial" if set(expected)!=seen else "matched_complete",
                        "matched":len(accepted),"expected":len(expected),"missing":len(set(expected)-seen),
                        "unmatched":len(seen-set(expected))}
            return check
        for typ in ("catchshoot","pullupshot","passing"):
            probe(typ,"stats/tracking",{"game_ids[]":ids,"team_ids[]":tids,"type":typ},tracking(typ))
        # Coordinates and participant ordering require separate qualification.
        for t in sorted(TEAMS):
            gid=next(iter(schedules[t]))
            body=api.page("plays",{"game_id":gid})
            api.write(OUT/(t+"_plays_sample.json"),body)
            shots=[r for r in body["data"] if r.get("shooting_play")]
            report["probes"][t+"_plays"]={"status":"raw_sample_only","game_id":gid,"shots":len(shots),
                "coordinates_present":sum(r.get("coordinate_x") is not None and r.get("coordinate_y") is not None for r in shots)}
        report["status"]="diagnostic_completed"
    finally:
        report["attempts"]=api.attempts
        report["finished"]=datetime.now(timezone.utc).isoformat()
        api.write(OUT/"summary.json",report)
        print("Attempts",api.attempts,report["status"],flush=True)

if __name__=="__main__":
    main()
