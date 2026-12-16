"""Offline contract tests, including determinism and frozen lineage."""
import json
import tempfile
import unittest
from pathlib import Path
import sharpedge_rotation_opportunity_mc_v21 as model

class RotationSimulationTests(unittest.TestCase):
    def test_model_bounds(self):
        model.self_test()
        with self.assertRaises(ValueError):
            model.poisson(__import__("random").Random(1), -1)
        with self.assertRaises(ValueError):
            model.binomial(__import__("random").Random(1), -2, .5)

    def test_condition_shrinkage(self):
        self.assertAlmostEqual(3 / (3 + model.PRIOR_WEIGHT), 3 / 13)
        with self.assertRaises(ValueError):
            model.run_scenario([], [], __import__("random").Random(1), 1.1)

    def test_bad_join_rejected(self):
        fixture = {"Stephon Castle": 1028025261, "Julian Champagnie": 38017649}
        with self.assertRaises(ValueError):
            model.parse_rows(b"game_id,player\n2,Stephon Castle", fixture)

    def test_frozen_artifact_and_reproducible_distributions(self):
        root = Path(FROZEN_ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root_out = Path(directory)
            original = model.DRAWS
            try:
                model.DRAWS = 300
                model.main(root, root_out / "first")
                model.main(root, root_out / "second")
                for filename in ("simulation_v21.json", "illustrative_lines_v21.json", "run_manifest.json"):
                    self.assertEqual((root_out/"first"/filename).read_bytes(),
                                     (root_out/"second"/filename).read_bytes())
                report = json.loads((root_out/"first"/"simulation_v21.json").read_text())
                self.assertEqual(report["status"], "research_only_uncalibrated_no_wager_authorization")
                self.assertEqual(set(report["players"]), set(model.PLAYERS))
                for player in report["players"].values():
                    self.assertEqual(len(player["scenarios"]), 4)
                    for scenario in player["scenarios"].values():
                        for metric in ("assists", "catch_shoot_3pm", "total_3pm"):
                            stats = scenario["metrics"][metric]
                            self.assertAlmostEqual(sum(stats["pmf"].values()), 1)
                            self.assertAlmostEqual(stats["lines"]["2.5"]["over"] +
                                                   stats["lines"]["2.5"]["under"], 1)
            finally:
                model.DRAWS = original

    def test_source_integrity_rejects_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "attribution_summary.json"
            dest.write_bytes((Path(FROZEN_ROOT)/"attribution_summary.json").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "input hash mismatch"):
                model.read_checked(Path(d), "attribution_summary.json")

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_sharpedge_rotation_opportunity_mc_v21.py frozen_artifact_path")
    FROZEN_ROOT = sys.argv[1]
    unittest.main(argv=[sys.argv[0]], verbosity=2)
