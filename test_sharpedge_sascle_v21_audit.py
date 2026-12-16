"""Source-independent arithmetic/guard tests for the SAS@CLE retrospective audit."""
import unittest
import tempfile
from pathlib import Path
import sharpedge_sascle_v21_audit as audit
import sharpedge_sascle_tracking_retry as retry

class AuditArithmetic(unittest.TestCase):
    def setUp(self):
        self.dist={"mean":1.4,"median":1,"sd":0.8,"p05":0,"p95":2,
                   "pmf":{"0":0.2,"1":0.4,"2":0.4}}
    def test_error_sign_and_upper_tail(self):
        d=audit.score(self.dist,2)
        self.assertAlmostEqual(d["signed_error_pred_minus_actual"],-.6)
        self.assertAlmostEqual(d["absolute_error"],.6)
        self.assertAlmostEqual(d["upper_tail_at_least_actual"],.4)
        self.assertAlmostEqual(d["outcome_probability_mass"],.4)
    def test_halfpoint_brier(self):
        e=audit.market_event(self.dist,2,1.5)
        self.assertEqual(e["actual_side"],"over")
        self.assertAlmostEqual(e["model_over"],.4)
        self.assertAlmostEqual(e["single_event_brier_over"],.36)
    def test_push_is_not_brier(self):
        e=audit.market_event(self.dist,1,1.)
        self.assertEqual(e["actual_side"],"push")
        self.assertIsNone(e["single_event_brier_over"])
    def test_invalid_pmf_fails_closed(self):
        invalid=dict(self.dist,pmf={"0":.9,"1":.9})
        with self.assertRaisesRegex(ValueError,"PMF normalization"):
            audit.score(invalid,1)
    def test_locked_hash_rejects_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/"simulation_v21.json"
            f.write_text('{"status":"fake"}')
            with self.assertRaisesRegex(ValueError,"frozen SHA mismatch"):
                audit.checked(f,"simulation_v21.json")
    def test_retry_game_identity(self):
        self.assertEqual(retry.game_id({"game_id":21718275}),21718275)
        self.assertEqual(retry.game_id({"game":{"id":21718275}}),21718275)
        self.assertIsNone(retry.game_id({"game":None}))
if __name__=="__main__":
    unittest.main(verbosity=2)
