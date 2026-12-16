"""Availability-gate safety contracts; no BALLDONTLIE calls."""
import unittest
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from sharpedge_candidate_availability_gate_v1 import (
    eligibility,parse_roster,parse_injuries,validate_source,build_report)
from test_sharpedge_matchup_discovery_v1 import fixture
from sharpedge_matchup_discovery_v1 import discover

class EligibilityGateTests(unittest.TestCase):
    def setUp(self):
        self.player_id=31
        self.roster={31:{"team":"SAS","team_id":27,"name":"Guard X"}}
    def test_active_no_injury_record_is_only_provisional(self):
        self.assertEqual(eligibility(31,"SAS",self.roster,{},True),
                         "eligible_for_provisional_research_simulation")
    def test_injury_uncertainty_blocks(self):
        for status in ("Out","Questionable","Doubtful","Probable","Day-To-Day","Injured","mystery"):
            self.assertTrue(eligibility(31,"SAS",self.roster,
                {31:[{"status":status}]},True).startswith("blocked"),status)
    def test_confirmed_available_only_provisional(self):
        self.assertEqual(eligibility(31,"SAS",self.roster,
          {31:[{"status":"Available"}]},True),
          "eligible_for_provisional_research_simulation")
    def test_nonpregame_blocks(self):
        self.assertTrue(eligibility(31,"SAS",self.roster,{},False).startswith("blocked"))
    def test_traded_player_does_not_match_historical_team(self):
        self.assertEqual(eligibility(31,"SAS",
          {31:{"team":"TOR","team_id":28}}, {},True),
          "blocked_historical_team_differs_from_current_roster")
    def test_missing_roster_blocks(self):
        self.assertEqual(eligibility(31,"SAS",{}, {},True),
                         "blocked_not_in_active_roster_response")
    def test_duplicate_injuries_block(self):
        self.assertEqual(eligibility(31,"SAS",self.roster,
          {31:[{"status":"Available"},{"status":"Out"}]},True),
          "blocked_ambiguous_injury_reports")
    def test_roster_parser_checks_team_identity(self):
        good=[{"id":31,"team":{"id":27,"abbreviation":"SAS"},
          "first_name":"Guard","last_name":"X"}]
        self.assertEqual(parse_roster(good,{31})[31]["team"],"SAS")
        with self.assertRaisesRegex(ValueError,"foreign or duplicate"):
            parse_roster(good+good,{31})
        with self.assertRaisesRegex(ValueError,"current team identity"):
            parse_roster([{"id":31,"team":{}}],{31})
    def test_injury_parser_checks_player_and_team(self):
        one=[{"player":{"id":31,"team_id":27},"status":"Out",
          "description":"Ankle","return_date":None}]
        self.assertEqual(parse_injuries(one,{31},self.roster)[31][0]["status"],"Out")
        with self.assertRaisesRegex(ValueError,"conflicts"):
            parse_injuries([{"player":{"id":31,"team_id":28},"status":"Out"}],
                           {31},self.roster)
    def test_report_promotes_only_valid_pretip(self):
        snapshot=fixture()
        d=discover(snapshot)
        statuses={111:"pre",112:"in_progress"}
        rosters={31:{"team":"SAS","team_id":27,"name":"Guard X"},
                 32:{"team":"TOR","team_id":28,"name":"Shooter Y"},
                 33:{"team":"ATL","team_id":1,"name":"Scorer Z"}}
        report=build_report(snapshot,d,rosters,{32:[{"status":"Questionable"}]},
                            statuses,{31,32,33},"2026-12-16T16:07:00+00:00",
                            {"slate_snapshot.json":"a","matchup_discovery.json":"b"})
        self.assertEqual({x["player_id"] for x in report["model_handoff"]},{31})
        self.assertTrue(all(not x["wager_authorized"] for x in report["model_handoff"]))
        self.assertGreater(report["coverage"]["blocked_candidates"],0)
    def test_provider_failure_quarantines_everything(self):
        source=fixture()
        d=discover(source)
        report=build_report(source,d,self.roster,{}, {111:"pre",112:"pre"},
                            {31,32,33},"2026-12-16T16:07:00+00:00",
                            {"slate_snapshot.json":"a","matchup_discovery.json":"b"},
                            ["HTTP 403"])
        self.assertEqual(report["model_handoff"],[])
        self.assertEqual(report["status"],"source_unavailable_all_candidates_quarantined")
    def test_old_slate_rejected_with_current_injury_data(self):
        source=fixture()
        d=discover(source)
        now=datetime(2026,12,17,17,0,tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError,"older slate"):
            validate_source(source,d,now)
    def test_stale_same_day_source_rejected(self):
        source=fixture()
        d=discover(source)
        now=datetime(2026,12,16,22,0,tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError,"stale"):
            validate_source(source,d,now)
if __name__=="__main__":
    unittest.main(verbosity=2)
