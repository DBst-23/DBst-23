"""Bounded advanced-data discovery. No model updates or odds requests."""
import json, os, time, math, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from collections import Counter
from pathlib import Path

ROOT=Path("frozen-input")
OUT=Path("advanced-diagnostic")
CUTOFF="2026-12-15"
LIMIT=36
SPACING=13
attempts=0
last=None
deadline=time.monotonic()+1000
report={"status":"quarantined_diagnostic_only","source_run":49510794397,
        "source_artifact":16863988313,"cutoff_exclusive":CUTOFF,
        "request_cap":LIMIT,"endpoints":{},"rate_events":[]}
class Stop(Exception): pass

def save(name,obj):
    (OUT/name).write_text(json.dumps(obj,indent=2,allow_nan=False))

def delay(seconds):
    if time.monotonic()+seconds+20>deadline:
        raise Stop("time budget exhausted")
    time.sleep(seconds)

def fetch(path,params):
    global attempts,last
    url="https://api.balldontlie.io"+path+"?"+urllib.parse.urlencode(params,doseq=True)
    for retry in range(4):
        if attempts>=LIMIT: raise Stop("request budget exhausted")
        if last is not None: delay(max(0,SPACING-(time.monotonic()-last)))
        if time.monotonic()+20>deadline: raise Stop("time budget exhausted")
        attempts+=1
        last=time.monotonic()
        try:
            req=urllib.request.Request(url,headers={"Authorization":os.environ["BALLDONTLIE_API_KEY"]})
            with urllib.request.urlopen(req,timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            code=e.code
            header=e.headers.get("Retry-After")
            e.close()
            if code!=429: raise ValueError("HTTP "+str(code)) from None
            wait=60*2**retry
            if header:
                try: seconds=float(header)
                except ValueError:
                    try:
                        dt=parsedate_to_datetime(header)
                        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
                        seconds=(dt-datetime.now(timezone.utc)).total_seconds()
                    except (ValueError,TypeError,OverflowError): seconds=wait
                if math.isfinite(seconds): wait=max(wait,seconds)
            report["rate_events"].append({"path":path,"attempt":attempts,"delay":wait+1})
            if retry==3: raise Stop("429 retry budget exhausted") from None
            delay(wait+1)
        except urllib.error.URLError:
            raise ValueError("transport error") from None

def pages(label,path,params):
    result=[]
    cursors=set()
    params=dict(params,per_page=100)
    for i in range(1,5):
        body=fetch(path,params)
        save(label+"_page_"+str(i)+".json",body)
        if not isinstance(body.get("data"),list) or not isinstance(body.get("meta"),dict):
            raise ValueError("unexpected envelope")
        result.extend(body["data"])
        cursor=body["meta"].get("next_cursor")
        if cursor is None: return result
        if type(cursor) is not int or cursor in cursors: raise ValueError("invalid cursor")
        cursors.add(cursor)
        params["cursor"]=cursor
    raise ValueError("endpoint page cap reached; incomplete")

def profile(rows,fields):
    return {f:{"present":sum(f in r for r in rows),
               "null":sum(f in r and r[f] is None for r in rows),
               "finite_numeric":sum(type(r.get(f)) in (int,float) and math.isfinite(r[f]) for r in rows),
               "negative_numeric":sum(type(r.get(f)) in (int,float) and r[f]<0 for r in rows)}
            for f in fields}

def historical(rows,expected,kind,fields):
    seen=set()
    joined=[]
    extras=[]
    duplicates=[]
    anomalies=[]
    for r in rows:
        if kind=="advanced":
            g=r["game"]
            key=(r["player"]["id"],g["id"])
            values=r
            if (r.get("period")!=0 or g["date"][:10]>=CUTOFF or
                (g.get("status_state") or g.get("status","").lower())!="final"):
                anomalies.append({"key":key,"reason":"period/date/status"})
                continue
            tid=r["team"]["id"]
        else:
            key=(r["player_id"],r["game_id"])
            tid=r["team_id"]
            values=r["stats"]
            if r.get("type")!=kind:
                anomalies.append({"key":key,"reason":"tracking type"})
                continue
        if key not in expected:
            extras.append(key)
            continue
        if key in seen:
            duplicates.append(key)
            continue
        if expected[key]["team"]["id"]!=tid:
            anomalies.append({"key":key,"reason":"team mismatch"})
            continue
        base=expected[key]
        if kind=="advanced":
            if g["date"][:10]!=base["game"]["date"][:10] or g["season"]!=2026:
                anomalies.append({"key":key,"reason":"game date/season mismatch"})
                continue
        if kind=="passing" and values.get("ast") is not None and values["ast"]!=base["ast"]:
            anomalies.append({"key":key,"reason":"assist count differs"})
        if kind=="rebounding" and values.get("reb") is not None and values["reb"]!=base["reb"]:
            anomalies.append({"key":key,"reason":"rebound count differs"})
        if kind=="advanced":
            a,b,c=(values.get(f) for f in ("rebound_chances_def","rebound_chances_off","rebound_chances_total"))
            if all(type(x) in (int,float) for x in (a,b,c)) and (min(a,b,c)<0 or a+b!=c):
                anomalies.append({"key":key,"reason":"rebound chances identity"})
        seen.add(key)
        joined.append(values)
    return {"status":"complete_join" if seen==set(expected) and not (duplicates or anomalies or extras) else "coverage_or_integrity_review",
            "rows":len(rows),"matched":len(seen),"expected":len(expected),
            "missing":sorted(set(expected)-seen),"extra_rows":extras,"duplicates":duplicates,
            "anomalies":anomalies,"fields":profile(joined,fields),
            "per_player_matched":dict(Counter(str(k[0]) for k in seen))}

def probe(label,path,params,inspect):
    entry={"captured_start_utc":datetime.now(timezone.utc).isoformat()}
    report["endpoints"][label]=entry
    try:
        rows=pages(label,path,params)
        entry.update(inspect(rows))
    except Stop as e:
        entry.update(status="budget_stop",error=str(e))
        raise
    except (ValueError,KeyError,TypeError,AttributeError) as e:
        entry.update(status="failed_or_incomplete",error=type(e).__name__+": "+str(e)[:180])
    finally:
        entry["captured_end_utc"]=datetime.now(timezone.utc).isoformat()
        save("summary.json",report)
        print(label,entry.get("status"),"rows",entry.get("rows"),"matched",entry.get("matched"),flush=True)

def main():
    OUT.mkdir(exist_ok=True)
    try:
        if not os.environ.get("BALLDONTLIE_API_KEY"): raise Stop("missing secret")
        source=json.loads((ROOT/"summary.json").read_text())
        if source["internal_checks"]!="pass" or source["cutoff_exclusive"]!=CUTOFF:
            raise Stop("unexpected frozen source")
        expected={}
        teams=set()
        for name in ("Mitchell","Wembanyama","Castle","Vassell"):
            rows=json.loads((ROOT/(name.lower()+"_l10_quarantined.json")).read_text())
            if len(rows)!=10: raise Stop("wrong L10 count")
            for r in rows:
                pid=r["player"]["id"]
                g=r["game"]
                if pid!=source["players"][name]["player_id"] or g["date"][:10]>=CUTOFF:
                    raise Stop("frozen identity/cutoff mismatch")
                key=(pid,g["id"])
                if key in expected: raise Stop("duplicate frozen row")
                expected[key]=r
                teams.add(r["team"]["id"])
        if len(expected)!=40 or len(teams)!=2: raise Stop("wrong cohort")
        pids=sorted({k[0] for k in expected})
        gids=sorted({k[1] for k in expected})
        teams=sorted(teams)
        filters={"player_ids[]":pids,"game_ids[]":gids}
        # Cross-product filters can return additional legitimate games for a cohort player.
        # Use all known frozen active records for integrity, and L10 for coverage.
        report["expected_l10_keys"]=sorted(expected)
        for label,path,params,fields in [
            ("advanced","/nba/v2/stats/advanced",{**filters,"period":0},
             ("usage_percentage","pace","possessions","true_shooting_percentage","assist_percentage","touches","passes","rebound_chances_def","rebound_chances_off","rebound_chances_total")),
            ("rebounding","/nba/v1/stats/tracking",{**filters,"type":"rebounding"},
             ("min","reb","oreb","dreb","reb_chances","contested_reb")),
            ("passing","/nba/v1/stats/tracking",{**filters,"type":"passing"},
             ("min","ast","potential_ast","passes_made","passes_received","secondary_ast"))]:
            probe(label,path,params,lambda rows,l=label,f=fields:historical(rows,expected,l,f))
        def team_check(rows):
            ids=[r["team"]["id"] for r in rows]
            return {"status":"snapshot_only" if set(ids)==set(teams) and len(ids)==len(teams) else "coverage_review",
                    "rows":len(rows),"team_ids":ids,"fields":profile([r["stats"] for r in rows],("pace","off_rating","def_rating","net_rating","oreb_pct","dreb_pct"))}
        probe("team_advanced","/nba/v1/team_season_averages/general",
              {"season":2026,"season_type":"regular","type":"advanced","team_ids[]":teams},team_check)
        def injuries(rows):
            ids=[r["player"]["id"] for r in rows]
            return {"status":"snapshot_only" if all(r["player"].get("team_id") in teams for r in rows) else "scope_review",
                    "rows":len(rows),"player_ids":ids,"note":"No row does not prove healthy."}
        probe("injuries","/nba/v1/player_injuries",{"team_ids[]":teams},injuries)
        def lineup(rows):
            return {"status":"snapshot_only" if rows else "empty_snapshot",
                    "rows":len(rows),"note":"Projected, not confirmed; inspect raw game and team IDs before use."}
        probe("projected_lineups","/nba/v1/projected_lineups",
              {"dates[]":[CUTOFF],"team_ids[]":teams},lineup)
        report["execution"]="completed_diagnostic"
    except Stop as e:
        report["execution"]="stopped"
        report["error"]=str(e)
    finally:
        report["requests"]=attempts
        report["limitations"]=["Current snapshots are not historical as-of features; never attach to frozen V1.",
           "Historical rows retrieved now may have been revised; no point-in-time availability proof.",
           "Extra cross-product rows require review, not imputation.",
           "Field names for tracking rebounding are probes, not guaranteed schema.",
           "No production authorization or forecasts."]
        save("summary.json",report)
        print("DIAGNOSTIC",report["execution"],"requests",attempts)
    if report["execution"]!="completed_diagnostic": raise SystemExit(1)

if __name__=="__main__":
    main()
