"""Offline market comparison; research only, no betting execution.
Usage: python sharpedge_market_evaluation.py simulation.json quotes.json output.json
"""
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

WINDOWS = ("season_to_cutoff", "l10", "l5", "l10_non_ot")
METRICS = ("pts", "reb", "ast", "pra", "pr", "pa", "ra")
FROZEN_AT = datetime.fromisoformat("2026-12-15T10:29:46.207604+00:00")
SLATE_TZ = ZoneInfo("America/Los_Angeles")
SLATE_DATE = "2026-12-15"


def validate_chronology(captured, start):
    require(FROZEN_AT <= captured < start, "quote outside frozen pregame chronology")
    require(start.astimezone(SLATE_TZ).date().isoformat() == SLATE_DATE,
            "snapshot limited to target Pacific slate date")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def timestamp(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    require(t.tzinfo is not None, "timestamp must have timezone")
    return t.astimezone(timezone.utc)


def price(v):
    require(type(v) in (float, int) and math.isfinite(v) and v > 1, "decimal odds must exceed 1")
    return float(v)


def evaluate(dist, line, over_price, under_price):
    pmf = [(int(k), v) for k, v in dist["pmf"].items()]
    require(all(type(p) in (int, float) and math.isfinite(p) and 0 <= p <= 1 for _, p in pmf)
            and math.isclose(sum(p for _, p in pmf), 1, abs_tol=1e-8), "invalid PMF")
    over = sum(p for x,p in pmf if x > line)
    under = sum(p for x,p in pmf if x < line)
    push = sum(p for x,p in pmf if x == line)
    q = [1/over_price, 1/under_price]
    vig = sum(q)-1
    sides = {}
    for side, win, lose, odds, implied in (("over",over,under,over_price,q[0]),
                                           ("under",under,over,under_price,q[1])):
        conditional = win/(win+lose) if win+lose else None
        no_vig = implied/sum(q)
        sides[side] = {"win":win,"loss":lose,"push":push,"decimal_odds":odds,
                       "raw_implied_conditional":implied,"no_vig_conditional":no_vig,
                       "model_conditional":conditional,
                       "edge_pp":100*(conditional-no_vig) if conditional is not None else None,
                       "fair_decimal":(win+lose)/win if win else None,
                       "hypothetical_ev_per_unit":win*(odds-1)-lose}
    return {"mean":dist["mean"],"median":dist["median"],"sd":dist["sd"],
            "market_overround":vig,"sides":sides}


def self_test():
    validate_chronology(timestamp("2026-12-15T02:49:00-08:00"),
                        timestamp("2026-12-16T01:00:00Z"))
    for captured, start in (("2026-12-15T10:00:00Z", "2026-12-16T01:00:00Z"),
                            ("2026-12-16T01:00:00Z", "2026-12-16T01:00:00Z"),
                            ("2026-12-15T10:49:00Z", "2026-12-17T01:00:00Z")):
        try:
            validate_chronology(timestamp(captured), timestamp(start))
        except ValueError:
            pass
        else:
            raise ValueError("chronology rejection self-test failed")
    d={"pmf":{"1":.2,"2":.3,"3":.5},"mean":2.3,"median":2,"sd":1}
    a=evaluate(d,2,2,2)["sides"]["over"]
    require(math.isclose(a["push"],.3) and math.isclose(a["hypothetical_ev_per_unit"],.3)
            and math.isclose(a["edge_pp"],100*(.5/.7-.5)), "push/EV test")
    b=evaluate(d,2.5,1.91,1.91)["sides"]["over"]
    require(b["push"]==0 and math.isclose(b["hypothetical_ev_per_unit"],-.045),"half-line test")
    require(evaluate(d,100,2,2)["sides"]["over"]["win"]==0,"outside support test")


def main():
    self_test()
    if sys.argv[1:] == ["--self-test"]:
        print("Synthetic arithmetic self-tests PASS; no real market evaluation")
        return
    simpath, quotepath, out = map(Path, sys.argv[1:])
    raw=simpath.read_bytes()
    sim=json.loads(raw)
    require(sim["status"]=="research_only_uncalibrated" and sim["feature_artifact"]==16867960220
            and sim["iterations_per_scenario"]==100000 and sim["cutoff_exclusive"]=="2026-12-15"
            and sim["seed"]==20261215, "wrong simulation provenance")
    quote_bytes=quotepath.read_bytes()
    quotes=json.loads(quote_bytes)
    require(isinstance(quotes,list) and 0<len(quotes)<=1000,"supply 1-1000 quotes")
    results=[]
    seen=set()
    for q in quotes:
        for k in ("event_id","book","jurisdiction","source","player","metric"):
            require(isinstance(q[k],str) and q[k].strip(), "missing "+k)
        require(q["player"] in sim["players"] and q["metric"] in METRICS,"unknown market")
        require(q["settlement"]=="full_game_including_ot_active_only", "unsupported settlement")
        captured=timestamp(q["captured_at"])
        start=timestamp(q["event_start"])
        validate_chronology(captured, start)
        line=q["line"]
        require(type(line) in (float,int) and math.isfinite(line) and line>=0
                and (line*2).is_integer() if type(line) is float else type(line) is int and line>=0,
                "line must be nonnegative integer or half-point")
        op,up=price(q["over_decimal"]),price(q["under_decimal"])
        key=(q["event_id"],q["book"],q["jurisdiction"],q["player"],q["metric"],line,captured)
        require(key not in seen,"duplicate quote")
        seen.add(key)
        windows={}
        for w in WINDOWS:
            pool=sim["players"][q["player"]][w]
            if pool:
                windows[w]={"historical_n":pool["historical_n"],
                            **evaluate(pool["metrics"][q["metric"]],line,op,up)}
        results.append({"quote":q,"scenarios":windows})
    report={"status":"research_only_uncalibrated","source_simulation_run":49519046829,
            "source_simulation_artifact":16868271375,
            "slate_timezone":"America/Los_Angeles", "slate_date":SLATE_DATE,
            "chronology_status":"consistent_with_supplied_times_not_independently_certified",
            "simulation_sha256":hashlib.sha256(raw).hexdigest(),
            "quotes_sha256":hashlib.sha256(quote_bytes).hexdigest(),
            "limitations":["User-supplied quotes and event identities are not independently verified.",
                           "Both prices must be from the same book, line, snapshot and settlement.",
                           "No-vig uses proportional normalization conditional on non-push.",
                           "Non-OT scenario is sensitivity only, not regulation settlement.",
                           "No calibration, matchup adjustment, live ingestion, closing line or realized ROI."],
            "results":results}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(report,indent=2,allow_nan=False))
    print("Research market comparisons:",len(results),"; zero provider requests")


if __name__=="__main__":
    main()
