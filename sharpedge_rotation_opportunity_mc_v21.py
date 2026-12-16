"""SharpEdge Rotation-Conditioned Opportunity Monte Carlo V2.1.

Manual, offline, reproducible *research* simulation; no odds/API/production actions.
SAS @ CLE, pre-tipoff cutoff exclusively December 15 2026.
Uncalibrated model distributions are NOT validated betting probabilities.
"""
import csv
import hashlib
import io
import json
import math
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

SEED = 20261215
DRAWS = 25000
SOURCE_RUN = 49692791895
SOURCE_ARTIFACT = 16950788769
SHA256 = {
    "attribution_summary.json": "7450ab7155b58818f1f984fe4c3d7e265a65505b04893b2a65f0794892aa12e3",
    "player_game_opportunities.csv": "486bd99f99fe888d6b2bfbe13298db2f8c6b3adf93beffe84ebf46e912e3cef4",
    "sas_cle_focus.json": "e59080031d23017c668049c447a4191df2e900d441f4805567fd690d6052ebfc",
}
PLAYERS = ("Stephon Castle", "Julian Champagnie")
SCENARIOS = {
    "all_observed": None,
    "conservative_rotation": "shrink",
    "balanced_sensitivity": 0.5,
    "full_rotation_stress": 1.0,
}
RATE_PRIOR_MINUTES = 18.0
PRIOR_WEIGHT = 10

def require(condition, message):
    if not condition:
        raise ValueError(message)

def read_checked(root, name):
    blob = (root / name).read_bytes()
    require(hashlib.sha256(blob).hexdigest() == SHA256[name], "input hash mismatch: " + name)
    return blob

def as_number(v, key, integer=False):
    require(v not in (None, ""), "missing required " + key)
    try:
        value = int(v) if integer else float(v)
    except (ValueError, TypeError):
        raise ValueError("invalid numeric " + key) from None
    require(math.isfinite(value) and value >= 0, "nonnegative numeric required: " + key)
    return value

def parse_rows(blob, focus_ids):
    reader = csv.DictReader(io.StringIO(blob.decode("utf-8")))
    required = {"game_id", "team", "player_id", "player", "minutes", "assists", "potential_assists",
                "catch_shoot_3pa", "catch_shoot_3pm", "pull_up_3pa", "pull_up_3pm",
                "total_3pa", "total_3pm", "fox_not_in_active_box", "harper_not_in_active_box"}
    require(required.issubset(reader.fieldnames or []), "CSV schema incomplete")
    all_rows = list(reader)
    require(len(all_rows) == 216, "expected 216 frozen player-game rows")
    seen = set()
    out = {name: [] for name in PLAYERS}
    for raw in all_rows:
        key = (raw["game_id"], raw["team"], raw["player_id"])
        require(key not in seen, "duplicate player-game key")
        seen.add(key)
        if raw["player"] not in out:
            continue
        name = raw["player"]
        require(raw["team"] == "SAS" and int(raw["player_id"]) == focus_ids[name], "focus player identity")
        r = {"game_id": int(raw["game_id"]), "player": name}
        for column in ("minutes", "assists", "potential_assists", "catch_shoot_3pa", "catch_shoot_3pm",
                       "pull_up_3pa", "pull_up_3pm", "total_3pa", "total_3pm"):
            r[column] = as_number(raw[column], column, integer=column != "minutes")
        require(0 < r["minutes"] <= 53, "invalid game minutes")
        for prefix in ("catch_shoot", "pull_up", "total"):
            require(r[prefix + "_3pm"] <= r[prefix + "_3pa"], "made > attempted")
        require(r["catch_shoot_3pa"] + r["pull_up_3pa"] <= r["total_3pa"],
                "component 3PA exceed total 3PA")
        require(r["catch_shoot_3pm"] + r["pull_up_3pm"] <= r["total_3pm"],
                "component 3PM exceed total 3PM")
        require(r["assists"] <= r["potential_assists"], "unmodeled assist > potential-assist residual")
        require(raw["fox_not_in_active_box"] in ("True", "False") and
                raw["harper_not_in_active_box"] in ("True", "False"), "invalid rotation flags")
        r["rotation_condition"] = (raw["fox_not_in_active_box"] == "True" and
                                   raw["harper_not_in_active_box"] == "True")
        r["other_3pa"] = r["total_3pa"] - r["catch_shoot_3pa"] - r["pull_up_3pa"]
        r["other_3pm"] = r["total_3pm"] - r["catch_shoot_3pm"] - r["pull_up_3pm"]
        require(0 <= r["other_3pm"] <= r["other_3pa"], "unmodeled other-3P conservation")
        out[name].append(r)
    require(len(out["Stephon Castle"]) == 9 and len(out["Julian Champagnie"]) == 10,
            "unexpected focus sample count")
    require(all(sum(r["rotation_condition"] for r in rows) == 3 for rows in out.values()),
            "unexpected conditioned sample count")
    return out

def poisson(rng, mu):
    """Exact simple Poisson sampler for small player-event counts."""
    require(math.isfinite(mu) and 0 <= mu <= 100, "invalid Poisson mean")
    if mu == 0:
        return 0
    threshold = math.exp(-mu)
    total = 1.0
    k = 0
    while total > threshold:
        k += 1
        total *= rng.random()
    return k - 1

def binomial(rng, n, p):
    require(isinstance(n, int) and n >= 0 and math.isfinite(p) and 0 <= p <= 1, "invalid binomial")
    return sum(rng.random() < p for _ in range(n))

def rates(pool):
    """Per-minute opportunity rates and Jeffreys-smoothed conversion counts."""
    minutes = sum(r["minutes"] for r in pool)
    require(minutes > 0, "empty pool")
    opps = ("potential_assists", "catch_shoot_3pa", "pull_up_3pa", "other_3pa")
    conv = (("assists", "potential_assists"),
            ("catch_shoot_3pm", "catch_shoot_3pa"),
            ("pull_up_3pm", "pull_up_3pa"),
            ("other_3pm", "other_3pa"))
    return {"opportunity_per_minute": {k: sum(r[k] for r in pool) / minutes for k in opps},
            "conversions": {
                m: (sum(r[m] for r in pool) + 0.5,
                    sum(r[a] - r[m] for r in pool) + 0.5)
                for m, a in conv},
            "pool_games": len(pool)}

def simulate_event(row, priors, rng):
    # Resample one coherent historical game for minutes and joint opportunity intensities.
    # Each observed rate is shrunk toward the full-window pooled rate.
    m = row["minutes"]
    out = {"minutes": m}
    for metric in ("potential_assists", "catch_shoot_3pa", "pull_up_3pa", "other_3pa"):
        mean = (row[metric] + RATE_PRIOR_MINUTES * priors["opportunity_per_minute"][metric]) / (m + RATE_PRIOR_MINUTES)
        out[metric] = poisson(rng, mean * m)
    for made, attempted in (("assists", "potential_assists"),
                            ("catch_shoot_3pm", "catch_shoot_3pa"),
                            ("pull_up_3pm", "pull_up_3pa"),
                            ("other_3pm", "other_3pa")):
        # Posterior conversion uncertainty with pooled Jeffreys beta smoothing.
        a, b = priors["conversions"][made]
        out[made] = binomial(rng, out[attempted], rng.betavariate(a, b))
    out["total_3pa"] = out["catch_shoot_3pa"] + out["pull_up_3pa"] + out["other_3pa"]
    out["total_3pm"] = out["catch_shoot_3pm"] + out["pull_up_3pm"] + out["other_3pm"]
    require(out["total_3pm"] <= out["total_3pa"] and out["assists"] <= out["potential_assists"],
            "draw count conservation")
    return out

def summarize(samples, count_stat=True):
    ordered = sorted(samples)
    n = len(ordered)
    require(n == DRAWS, "wrong sample size")
    mean = statistics.mean(ordered)
    def q(p):
        return ordered[max(0, math.ceil(p * n) - 1)]
    result = {"mean": mean, "median": statistics.median(ordered),
              "sd": statistics.pstdev(ordered), "p05": q(.05), "p25": q(.25),
              "p75": q(.75), "p95": q(.95)}
    if count_stat:
        counts = Counter(ordered)
        lines = {}
        for k in range(-1, max(ordered) * 2 + 2, 2):
            line = k / 2
            above = sum(c for v, c in counts.items() if v > line)
            below = sum(c for v, c in counts.items() if v < line)
            push = n - above - below
            lines[str(line)] = {"over": above / n, "under": below / n, "push": push / n}
        result["pmf"] = {str(i): c / n for i, c in sorted(counts.items())}
        result["lines"] = lines
        require(abs(sum(result["pmf"].values()) - 1) < 1e-10, "PMF normalization")
    return result

def run_scenario(full, conditioned, rng, weight):
    require(0 <= weight <= 1, "invalid scenario weight")
    prior = rates(full)
    fields = ("minutes", "assists", "potential_assists", "catch_shoot_3pa", "catch_shoot_3pm",
              "pull_up_3pa", "pull_up_3pm", "total_3pa", "total_3pm")
    simulations = {m: [] for m in fields}
    for _ in range(DRAWS):
        source = conditioned if rng.random() < weight else full
        r = rng.choice(source)
        draw = simulate_event(r, prior, rng)
        for field in fields:
            simulations[field].append(draw[field])
    return {"rotation_sample_weight": weight, "historical_n": len(full),
            "rotation_historical_n": len(conditioned),
            "metrics": {k: summarize(v, count_stat=k != "minutes") for k, v in simulations.items()}}

def self_test():
    rng = random.Random(23)
    require(poisson(rng, 0) == 0 and binomial(rng, 3, 0) == 0 and binomial(rng, 3, 1) == 3,
            "distribution boundary")
    require(abs(3 / (3 + PRIOR_WEIGHT) - .23076923076923078) < 1e-10, "shrink weight")
    record = {"minutes": 30.0, "potential_assists": 8, "assists": 5,
              "catch_shoot_3pa": 3, "catch_shoot_3pm": 1,
              "pull_up_3pa": 2, "pull_up_3pm": 1, "other_3pa": 1, "other_3pm": 0}
    prior = rates([record])
    for _ in range(100):
        d = simulate_event(record, prior, rng)
        require(d["total_3pa"] >= d["total_3pm"] and d["potential_assists"] >= d["assists"],
                "synthetic draw integrity")

def main(root, out):
    self_test()
    raw_summary = json.loads(read_checked(root, "attribution_summary.json"))
    raw_focus = json.loads(read_checked(root, "sas_cle_focus.json"))
    require(raw_summary["status"] == "descriptive_only_no_qualified_edge" and
            raw_summary["source_artifact"] == 16949040280 and
            raw_summary["historical_game_date_cutoff_exclusive"] == "2026-12-15" and
            set(raw_summary["focus"]) == set(PLAYERS), "source provenance mismatch")
    require(set(raw_focus) == set(PLAYERS), "focus cohort mismatch")
    require(all(raw_focus[n]["player_id"] == raw_summary["focus"][n]["player_id"] for n in PLAYERS),
            "focus identity mismatch")
    focus_ids = {n: raw_focus[n]["player_id"] for n in PLAYERS}
    per_player = parse_rows(read_checked(root, "player_game_opportunities.csv"), focus_ids)
    output = {"status": "research_only_uncalibrated_no_wager_authorization", "version": "V2.1",
              "matchup": "SAS@CLE", "historical_cutoff_exclusive": "2026-12-15",
              "source_run": SOURCE_RUN, "source_artifact": SOURCE_ARTIFACT,
              "sha256": SHA256, "seed": SEED, "draws_per_scenario": DRAWS,
              "rate_prior_minutes": RATE_PRIOR_MINUTES, "rotation_pseudogames": PRIOR_WEIGHT,
              "source": "frozen_player_game_opportunities_csv", "players": {},
              "model_assumptions": [
                  "Observed same-game minute and multi-opportunity rates are resampled together.",
                  "Opportunity counts are Poisson conditioned on observed game rate shrunk toward full-window per-minute mean; this is uncalibrated.",
                  "Success counts are binomial using Jeffreys beta posterior from overall sampled appearances.",
                  "Rotation condition means neither Fox nor Harper appears as active in historical box; this does not certify injury OUT.",
                  "Conditional n=3 is small; mixture scenarios, not a validated effect or posterior treatment estimate.",
                  "Simulation run after tip-off uses only frozen historical data; NOT prospective out-of-sample validation.",
                  "No opponent-specific playtype adjustment; no shot zone coordinates; no sportsbook price/edge/EV.",
                  "These Monte Carlo odds are assumptions-driven scenario probabilities, not calibrated winning probabilities."
              ]}
    for name in PLAYERS:
        full = per_player[name]
        rotation = [r for r in full if r["rotation_condition"]]
        for group_name, group_rows in (("all_appearances", full),
                                      ("fox_and_harper_not_in_active_box", rotation)):
            source_group = raw_focus[name]["groups"][group_name]
            require(source_group["n"] == len(group_rows), "frozen group count mismatch")
            for metric in ("minutes", "assists", "potential_assists", "catch_shoot_3pa", "total_3pm"):
                expected = source_group["metrics"][metric]["mean"]
                observed = statistics.mean(row[metric] for row in group_rows)
                require(math.isclose(expected, observed, rel_tol=0, abs_tol=1e-9),
                        "frozen grouped statistics mismatch: " + name + " " + metric)
        n_cond = len(rotation)
        shrink = n_cond / (n_cond + PRIOR_WEIGHT)
        weights = {"all_observed": 0.0, "conservative_rotation": shrink,
                   "balanced_sensitivity": .5, "full_rotation_stress": 1.0}
        p = {"player_id": focus_ids[name], "n_full": len(full), "n_rotation": n_cond,
             "historical_reference": {
                 "minutes_mean_all": statistics.mean(r["minutes"] for r in full),
                 "minutes_mean_rotation": statistics.mean(r["minutes"] for r in rotation),
                 "assists_mean_all": statistics.mean(r["assists"] for r in full),
                 "assists_mean_rotation": statistics.mean(r["assists"] for r in rotation),
                 "catch_shoot_3pa_mean_all": statistics.mean(r["catch_shoot_3pa"] for r in full),
                 "catch_shoot_3pa_mean_rotation": statistics.mean(r["catch_shoot_3pa"] for r in rotation)},
             "scenarios": {}}
        for i, (scenario, weight) in enumerate(weights.items()):
            rng = random.Random(SEED + i * 10007 + sum(ord(c) for c in name))
            p["scenarios"][scenario] = run_scenario(full, rotation, rng, weight)
        output["players"][name] = p
    out.mkdir(parents=True, exist_ok=True)
    (out / "simulation_v21.json").write_text(json.dumps(output, indent=2, allow_nan=False))
    lines = []
    for name, r in output["players"].items():
        stat, line = ("assists", "7.5") if name == "Stephon Castle" else ("total_3pm", "2.5")
        for scenario, d in r["scenarios"].items():
            m = d["metrics"][stat]
            q = m["lines"][line]
            lines.append({"player": name, "scenario": scenario, "metric": stat, "illustrative_line": float(line),
                          "mean": m["mean"], "median": m["median"], "p_over": q["over"],
                          "p_under": q["under"], "p_push": q["push"],
                          "mean_minutes": d["metrics"]["minutes"]["mean"],
                          "status": "UNCALIBRATED_RESEARCH_ONLY"})
    (out / "illustrative_lines_v21.json").write_text(json.dumps({"status":"uncalibrated_research_only", "quotes":None,
            "not_a_market_comparison":True, "results":lines}, indent=2, allow_nan=False))
    (out / "run_manifest.json").write_text(json.dumps({"source_run": SOURCE_RUN, "source_artifact": SOURCE_ARTIFACT,
          "source_file_sha256":SHA256, "seed":SEED, "draws_per_scenario":DRAWS,
          "api_requests":0, "odds_requests":0, "promotion":"blocked_pending_chronological_holdout_calibration"}, indent=2))
    print("offline checks PASS: 2 players, 4 scenarios, 25000 draws/scenario, zero API calls")
    for r in lines:
        print(r["player"],r["scenario"],r["metric"],"mean",round(r["mean"],2),"P(over)",round(r["p_over"],4))

if __name__ == "__main__":
    require(len(sys.argv) == 3, "usage: python script.py artifact_dir output_dir")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
