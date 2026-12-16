"""Automatic bounded BALLDONTLIE slate snapshot; research-only, no betting."""
import json,math,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import sharpedge_defensive_vulnerability as api

OUT=Path("automatic-matchup-discovery")
STYLES=("spotup","isolation","prballhandler","transition")

def need(b,m):
    if not b:raise ValueError(m)
def season_for(day):
    return day.year if day.month>=7 else day.year-1
def final(g):
    return str(g.get("status_state") or g.get("status") or "").lower()=="final"
def minutes(value):
    if not isinstance(value,str):return None
    parts=value.split(":")
    if len(parts) not in (1,2) or not all(x.isdigit() for x in parts):return None
    if len(parts)==2 and int(parts[1])>=60:return None
    result=int(parts[0])+(int(parts[1])/60 if len(parts)==2 else 0)
    return result if 0<=result<=53 else None

def fetch_selected_stats(selected, batch_size=5):
    """Retrieve selected game boxes in bounded groups, with strict completeness.

    Each query uses the existing 20-page guarded api.collect mechanism. The
    per-game batch is small enough for typical NBA team player participation;
    the function explicitly detects missing games, duplicate rows and ignored
    game-ID filters rather than silently returning a partial source.
    """
    need(type(batch_size) is int and 1 <= batch_size <= 5,"invalid box batch size")
    ids=sorted(selected)
    need(ids and all(type(gid) is int for gid in ids),"invalid selected game IDs")
    output=[]
    seen_games=set()
    seen_rows=set()
    for index in range(0,len(ids),batch_size):
        chunk=ids[index:index+batch_size]
        label=f"recent_player_box_batch_{index//batch_size+1:02d}"
        rows=api.collect("stats",{"game_ids[]":chunk,"period":0},OUT,label)
        observed=set()
        for item in rows:
            game=item.get("game") or {}
            player=item.get("player") or {}
            gid=game.get("id")
            pid=player.get("id")
            need(gid in chunk,"stats endpoint returned game outside requested batch")
            need(type(pid) is int,"stats endpoint omitted player identity")
            key=(gid,pid)
            need(key not in seen_rows,"duplicate player-game across box batches")
            seen_rows.add(key)
            observed.add(gid)
        need(observed==set(chunk),
             f"incomplete box batch {index//batch_size+1}: expected {chunk}, observed {sorted(observed)}")
        seen_games.update(observed)
        output.extend(rows)
        print("BOX BATCH",index//batch_size+1,"games",len(chunk),
              "rows",len(rows),flush=True)
    need(seen_games==set(ids),"missing selected games in stats extraction")
    return output

def collect():
    OUT.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc)
    date=now.astimezone(ZoneInfo("America/New_York")).date()
    cutoff=date.isoformat()
    season=season_for(date)
    end=(date-timedelta(days=1)).isoformat()
    api.ROOT="https://api.balldontlie.io/nba/v1/"
    api.attempts=0
    api.last=0
    api.CAP=68
    api.SPACING=13
    api.deadline=time.monotonic()+1620
    d={"schema":"sharpedge.matchup_slate_snapshot.v1","status":"collecting",
       "slate_date":cutoff,"season":season,"historical_cutoff_exclusive":cutoff,
       "capture_started_utc":now.isoformat(),"capture_finished_utc":None,
       "games":[],"historical_player_games":[],"league":{},
       "offensive_playtypes":{},"opponent_shot_zones":{},
       "active_roster_verified":False,"injury_status_verified":False,
       "market_lines_verified":False,"model_probabilities":None,
       "warnings":["Season aggregates are current as-of download only; no certified previous-date filter.",
          "Historical player team association is not current roster confirmation.",
          "Team offensive playtypes are not player-specific actions.",
          "Incomplete, stale or postcutoff observations block numerical discovery.",
          "No live odds, predictive EV, player recommendation or wager."]}
    try:
        slate=api.collect("games",{"start_date":cutoff,"end_date":cutoff},OUT,"slate_games")
        active=set()
        seen=set()
        for game in slate:
            if game.get("season")!=season:continue
            home=game["home_team"]["abbreviation"];away=game["visitor_team"]["abbreviation"]
            need(home in api.TEAMS and away in api.TEAMS and home!=away,"slate teams")
            gid=game["id"]
            need(gid not in seen,"duplicate slate game")
            seen.add(gid)
            if final(game):continue
            active.update((home,away))
            d["games"].append({"game_id":gid,"home":home,"away":away,
                "provider_status":game.get("status_state") or game.get("status")})
        if not d["games"]:
            d["status"]="no_games_to_scan"
            return
        opponent=api.collect("team_season_averages/general",
            {"season":season,"season_type":"regular","type":"opponent"},OUT,"opponent")
        for rec in opponent:
            team=rec["team"]["abbreviation"]
            need(team in api.TEAMS and team not in d["league"]
                and rec["season"]==season and rec["season_type"]=="regular",
                "opponent league scope")
            s=rec["stats"]
            for field in ("opp_ast","opp_fg3a","opp_pts"):
                need(type(s.get(field)) in (float,int) and math.isfinite(s[field])
                    and s[field]>=0,"missing allowance stat "+field)
            d["league"][team]={k:s[k] for k in ("opp_ast","opp_fg3a","opp_pts")}
            d["league"][team]["provider_gp"]=s.get("gp")
        need(set(d["league"])==api.TEAMS,"opponent league coverage missing")
        zones=api.collect("team_season_averages/shooting",
            {"season":season,"season_type":"regular","type":"by_zone_opponent"},
            OUT,"opponent_zones")
        for r in zones:
            t=r["team"]["abbreviation"]
            need(t in api.TEAMS and t not in d["opponent_shot_zones"]
                 and r["season"]==season,"shot-zone identity")
            d["opponent_shot_zones"][t]=r.get("stats",{})
        need(set(d["opponent_shot_zones"])==api.TEAMS,"shot zone league coverage")
        for style in STYLES:
            rows=api.collect("team_season_averages/playtype",
                {"season":season,"season_type":"regular","type":style},
                OUT,"offense_"+style)
            found=set()
            for rec in rows:
                t=rec["team"]["abbreviation"]
                need(t in api.TEAMS and t not in found and rec["season"]==season,
                     "offensive style team coverage")
                found.add(t)
                s=rec["stats"]
                need(s.get("type_grouping")=="Offensive","unqualified playtype direction")
                d["offensive_playtypes"].setdefault(t,{})[style]={
                    k:s.get(k) for k in ("poss_pct","ppp","gp")}
            need(found==api.TEAMS,"offensive playtype league coverage missing")
        history=api.collect("games",{"seasons[]":[season],"end_date":end},
                            OUT,"historical_games")
        eligible={team:[] for team in active}
        all_game_ids=set()
        for g in history:
            if not final(g) or g.get("season")!=season or g.get("postseason"):continue
            need(g["date"][:10]<cutoff,"postcutoff historical game")
            gid=g["id"]
            need(gid not in all_game_ids,"duplicate historical game")
            all_game_ids.add(gid)
            for team in (g["home_team"]["abbreviation"],g["visitor_team"]["abbreviation"]):
                if team in active:eligible[team].append((g["date"][:10],gid))
        selected=set()
        for team,arr in eligible.items():
            arr.sort(reverse=True)
            selected.update(gid for _,gid in arr[:5])
            if len(arr)<5:d["warnings"].append("fewer than five eligible games for "+team)
        need(selected,"no eligible historical games")
        # BALLDONTLIE may paginate a full-slate player box cohort beyond the
        # shared collector's twenty-page limit. Fetch a bounded game batch at a
        # time. Every selected game must have at least one returned player row;
        # otherwise fail closed, never rank a partial statistical cohort.
        box=fetch_selected_stats(selected)
        game_ids={team:{gid for _,gid in arr[:5]} for team,arr in eligible.items()}
        seen=set()
        for row in box:
            g=row.get("game",{})
            team=row.get("team",{}).get("abbreviation")
            p=row.get("player",{})
            if team not in active or g.get("id") not in game_ids[team]:continue
            need(type(p.get("id")) is int,"player id")
            key=(g["id"],p["id"])
            need(key not in seen,"duplicate player-game")
            seen.add(key)
            need(g["date"][:10]<cutoff and final(g),"player chronology/final")
            m=minutes(row.get("min"))
            if m is None or m<=0:continue
            for field in ("ast","fg3a","pts","reb"):
                need(type(row.get(field)) is int and row[field]>=0,"invalid player stat")
            d["historical_player_games"].append({"game_id":g["id"],
                "date":g["date"][:10],"team":team,"player_id":p["id"],
                "name":p["first_name"]+" "+p["last_name"],"minutes":m,
                **{field:row[field] for field in ("ast","fg3a","pts","reb")}})
        need(d["historical_player_games"],"no player opportunity history")
        d["status"]="pregame_research_candidate"
    except Exception as e:
        d["status"]="blocked_do_not_promote"
        d["error"]=str(e)
        raise
    finally:
        d["capture_finished_utc"]=datetime.now(timezone.utc).isoformat()
        d["api_attempts_including_retries"]=api.attempts
        api.write(OUT/"slate_snapshot.json",d)
        print("AUTO SLATE",d["status"],"games",len(d["games"]),
              "players",len(d["historical_player_games"]),"API",api.attempts,flush=True)

if __name__=="__main__":
    collect()
