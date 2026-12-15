"""Offline research features for the qualified frozen BALLDONTLIE cohort.
Usage: python bdl_offline_features.py INPUT_DIRECTORY OUTPUT_DIRECTORY
No network calls, credentials, or production promotion.
"""
import csv
import hashlib
import json
import re
import statistics as st
import sys
from collections import Counter
from pathlib import Path
from datetime import date

COHORT = {
    "Mitchell": (322, "CLE", {21718105}, set()),
    "Wembanyama": (56677822, "SAS", {21718180, 21718224}, set()),
    "Castle": (1028025261, "SAS", {21718247}, set()),
    "Vassell": (3547246, "SAS", set(), {21718072, 21718084}),
}
FIELDS = ("pts", "reb", "ast", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta",
          "oreb", "dreb", "stl", "blk", "turnover", "pf")
METRICS = ("minutes",) + FIELDS + ("pra", "pr", "pa", "ra")
CUTOFF = "2026-12-15"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def minute_seconds(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]+(?::[0-5][0-9])?", value),
            "invalid minutes")
    p = value.split(":")
    return int(p[0]) * 60 + (int(p[1]) if len(p) == 2 else 0)


def final(g):
    return g.get("status_state") == "final" if g.get("status_state") else g.get("status") == "Final"


def summarize(values):
    n = len(values)
    return {"n": n, "mean": st.mean(values), "median": st.median(values),
            "sample_sd": st.stdev(values) if n > 1 else None,
            "sample_variance": st.variance(values) if n > 1 else None,
            "min": min(values), "max": max(values)}


def features(rows):
    out = {m: summarize([r[m] for r in rows]) for m in METRICS}
    for m in METRICS:
        if m == "minutes":
            continue
        values = [r[m] for r in rows]
        out[m]["pooled_per_minute"] = sum(values) / sum(r["minutes"] for r in rows)
        counts = Counter(values)
        out[m]["empirical_pmf"] = {str(k): v / len(rows) for k, v in sorted(counts.items())}
        out[m]["historical_over_rates"] = {str(k + 0.5): sum(v > k for v in values) / len(rows)
                                           for k in range(min(values)-1, max(values)+1)}
    return {"n": len(rows), "ot_games": sum(r["overtime_periods"] > 0 for r in rows),
            "metrics": out}


def build(root):
    hashes = {}
    def read(name):
        raw = (root / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    def pages(prefix):
        rows = []
        files = sorted(root.glob(prefix + "_page_*.json"),
                       key=lambda p: int(p.stem.rsplit("_", 1)[1]))
        require(bool(files), "missing pages " + prefix)
        cursors = set()
        for i, p in enumerate(files, 1):
            require(p.name == f"{prefix}_page_{i}.json", "page gap")
            body = read(p.name)
            rows.extend(body["data"])
            cursor = body["meta"].get("next_cursor")
            require((cursor is None) == (i == len(files)), "incomplete pagination")
            if cursor is not None:
                require(type(cursor) is int and cursor not in cursors, "bad cursor")
                cursors.add(cursor)
        return rows

    summary = read("summary.json")
    require(summary["internal_checks"] == "pass" and summary["season"] == 2026
            and summary["cutoff_exclusive"] == CUTOFF, "unqualified snapshot")
    require(set(summary["players"]) == set(COHORT), "unexpected cohort")
    schedules = {}
    for team in ("CLE", "SAS"):
        games = [g for g in pages(team + "_schedule") if final(g) and g["season"] == 2026
                 and g["date"][:10] < CUTOFF]
        schedules[team] = {g["id"]: g for g in games}
        require(len(games) == len(schedules[team]), "duplicate schedule game")

    result = {}
    joint = []
    for name, (pid, team, expected_zero, expected_missing) in COHORT.items():
        label = name.lower()
        report = summary["players"][name]
        require(report["player_id"] == pid and report["team"] == team, "summary identity")
        raw = pages(label + "_stats")
        seen, zero, active = set(), set(), []
        for s in raw:
            g = s["game"]
            gid = g["id"]
            day = g["date"][:10]
            date.fromisoformat(day)
            require(gid not in seen and gid in schedules[team], "duplicate/unmatched game")
            seen.add(gid)
            require(s["player"]["id"] == pid and s["team"]["abbreviation"] == team
                    and g["season"] == 2026 and final(g) and day < CUTOFF
                    and day == schedules[team][gid]["date"][:10], "identity/date violation")
            sec = minute_seconds(s["min"])
            require(all(type(s.get(k)) is int and s[k] >= 0 for k in FIELDS), "invalid counting stat")
            require(s["pts"] == 2*s["fgm"] + s["fg3m"] + s["ftm"]
                    and s["reb"] == s["oreb"] + s["dreb"], "stat identity")
            require(s["fg3m"] <= s["fgm"] <= s["fga"] and s["fg3m"] <= s["fg3a"] <= s["fga"]
                    and s["ftm"] <= s["fta"] and s["fgm"]-s["fg3m"] <= s["fga"]-s["fg3a"],
                    "shooting bounds")
            period = g["period"]
            require(type(period) is int and period >= 4, "invalid final period")
            require(sec <= (48 + 5*(period-4))*60, "minutes exceed game duration")
            if not sec:
                require(all(s[k] == 0 for k in FIELDS), "nonzero stats in inactive row")
                zero.add(gid)
                continue
            r = {"player": name, "player_id": pid, "team": team, "game_id": gid, "date": day,
                 "minutes": sec / 60, "minutes_seconds": sec, "overtime_periods": period-4,
                 **{k: s[k] for k in FIELDS}}
            r.update(pra=r["pts"]+r["reb"]+r["ast"], pr=r["pts"]+r["reb"],
                     pa=r["pts"]+r["ast"], ra=r["reb"]+r["ast"])
            active.append((s, r))
        missing = set(schedules[team]) - seen
        require(zero == expected_zero == set(report["zero_minute_game_ids"])
                and missing == expected_missing == set(report["schedule_games_without_stat_row"]),
                "unreconciled absence")
        require(len(active) == report["valid_appearances"] >= 10
                and len(schedules[team]) == report["schedule_final_games"], "coverage count mismatch")
        active.sort(key=lambda pair: (pair[0]["game"]["date"], pair[0]["game"]["id"]), reverse=True)
        require([s for s, _ in active[:10]] == read(label + "_l10_quarantined.json"),
                "frozen L10 mismatch")
        rows = [r for _, r in active]
        joint.extend(rows)
        result[name] = {"season_to_cutoff": features(rows), "l10": features(rows[:10]),
                        "l5": features(rows[:5]),
                        "l10_non_ot_sensitivity": features([r for r in rows[:10] if not r["overtime_periods"]])
                        if any(not r["overtime_periods"] for r in rows[:10]) else None,
                        "l10_game_ids": [r["game_id"] for r in rows[:10]],
                        "reconciled_absence_ids": sorted(zero | missing)}
    require(len(joint) == 100, "unexpected active count")
    return {"status": "research_only", "source_run": 49510794397, "source_artifact": 16863988313,
            "qualification_issue": 77, "cutoff_exclusive": CUTOFF,
            "scope": "provider full-game counts including OT; season-to-cutoff is not full season",
            "limitations": ["empirical frequencies are not calibrated predictions",
                            "non-OT sensitivity excludes entire OT games, not regulation-only extraction",
                            "no market prices, EV, or production authorization"],
            "input_sha256": hashes, "players": result}, joint


def main():
    root, output = map(Path, sys.argv[1:])
    report, rows = build(root)
    output.mkdir(parents=True, exist_ok=True)
    (output / "features.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    with (output / "player_games.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for name, p in report["players"].items():
        print(name, "L10", {k: p["l10"]["metrics"][k]["mean"] for k in ("minutes", "pts", "reb", "ast", "pra")})
    print("Research features:", len(rows), "active records; 40 L10; zero provider requests")


if __name__ == "__main__":
    main()
