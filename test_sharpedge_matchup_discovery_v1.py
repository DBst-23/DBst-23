"""Offline contract tests for daily matchup hunt, zero provider requests."""
import copy,unittest
from unittest.mock import patch
import sharpedge_matchup_discovery_v1 as d
import sharpedge_slate_auto_snapshot_v1 as collector
from datetime import date
TEAMS="ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split()
def fixture():
    league={t:{"opp_ast":23+i*.3,"opp_fg3a":30+i*.4,"opp_pts":105+i*.3}
            for i,t in enumerate(TEAMS)}
    rows=[]
    for team,pid,name,a,three,pts in (("SAS",31,"Guard X",10,2,14),
                                      ("TOR",32,"Shooter Y",2,11,20),
                                      ("ATL",33,"Scorer Z",3,3,30)):
        for i in range(5):
            rows.append({"game_id":pid*100+i,"date":f"2026-12-{i+6:02d}",
                 "team":team,"player_id":pid,"name":name,"minutes":34,
                 "ast":a,"fg3a":three,"pts":pts,"reb":5})
    return {"schema":"sharpedge.matchup_slate_snapshot.v1",
       "status":"pregame_research_candidate","slate_date":"2026-12-16",
       "historical_cutoff_exclusive":"2026-12-16",
       "capture_started_utc":"2026-12-16T16:00:00+00:00",
       "capture_finished_utc":"2026-12-16T16:05:00+00:00",
       "league":league,"historical_player_games":rows,
       "games":[{"game_id":111,"away":"SAS","home":"TOR"},
                {"game_id":112,"away":"ATL","home":"BOS"}]}
class Discovery(unittest.TestCase):
    def test_scans_every_game_both_directions(self):
        r=d.discover(fixture())
        self.assertEqual(r["games_scanned"],2)
        self.assertEqual({x["game_id"] for x in r["matchups"]},{111,112})
        self.assertTrue(all(len(x["directions"])==2 for x in r["matchups"]))
    def test_does_not_inherit_previous_matchup_player(self):
        r=d.discover(fixture())
        players={c["player"] for g in r["matchups"] for c in g["candidates"]}
        self.assertEqual(players,{"Guard X","Shooter Y","Scorer Z"})
    def test_no_wager_gate(self):
        r=d.discover(fixture())
        self.assertEqual(r["status"],"automatic_research_queue_no_bets")
        for g in r["matchups"]:
            for c in g["candidates"]:
                self.assertFalse(c["injury_status_confirmed"])
                self.assertFalse(c["active_roster_confirmed"])
                self.assertNotIn("ev",c)
    def test_cutoff(self):
        x=fixture();x["historical_player_games"][0]["date"]="2026-12-16"
        with self.assertRaisesRegex(ValueError,"leakage"):d.discover(x)
    def test_duplicate_game(self):
        x=fixture();x["games"].append(copy.deepcopy(x["games"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate game"):d.discover(x)
    def test_incomplete_league(self):
        x=fixture();del x["league"]["TOR"]
        with self.assertRaisesRegex(ValueError,"incomplete opponent"):d.discover(x)
    def test_missing_player_field(self):
        x=fixture();x["historical_player_games"][0]["ast"]=None
        with self.assertRaisesRegex(ValueError,"missing/nonfinite"):d.discover(x)
    def test_batches_complete_and_not_oversized(self):
        selected={101,102,103,104,105,106,107}
        calls=[]
        def fake(path, params, output_dir, label):
            self.assertEqual(path,"stats")
            ids=params["game_ids[]"]
            self.assertLessEqual(len(ids),5)
            calls.append(ids)
            return [{"game":{"id":gid},"player":{"id":500+gid}} for gid in ids]
        with patch.object(collector.api,"collect",side_effect=fake):
            rows=collector.fetch_selected_stats(selected)
        self.assertEqual(len(rows),len(selected))
        self.assertEqual(len(calls),2)
    def test_partial_batch_fails_closed(self):
        def fake(path,params,output_dir,label):
            ids=params["game_ids[]"]
            return [{"game":{"id":gid},"player":{"id":gid+500}} for gid in ids[:-1]]
        with patch.object(collector.api,"collect",side_effect=fake):
            with self.assertRaisesRegex(ValueError,"incomplete box batch"):
                collector.fetch_selected_stats({101,102,103})
    def test_wrong_game_filter_fails_closed(self):
        def fake(path,params,output_dir,label):
            return [{"game":{"id":999},"player":{"id":501}}]
        with patch.object(collector.api,"collect",side_effect=fake):
            with self.assertRaisesRegex(ValueError,"outside requested batch"):
                collector.fetch_selected_stats({101,102})
    def test_duplicate_stats_fail_closed(self):
        def fake(path,params,output_dir,label):
            gid=params["game_ids[]"][0]
            row={"game":{"id":gid},"player":{"id":501}}
            return [row,row]
        with patch.object(collector.api,"collect",side_effect=fake):
            with self.assertRaisesRegex(ValueError,"duplicate player-game"):
                collector.fetch_selected_stats({101})
    def test_season_rollover(self):
        self.assertEqual(collector.season_for(date(2026,12,16)),2026)
        self.assertEqual(collector.season_for(date(2027,4,1)),2026)
        self.assertEqual(collector.season_for(date(2027,10,1)),2027)
if __name__=="__main__":unittest.main(verbosity=2)
