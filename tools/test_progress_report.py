import random
import tempfile
import unittest
from pathlib import Path

import progress_report
import shot_report

ME = "76561198000000001"


def games(rate, count=15, rounds=23, seed=0):
    """Per-game (rows counted, denominator) for a rate: each game's count drawn around rate."""
    rng = random.Random(seed)
    return [([{}] * sum(rng.random() < rate for _ in range(rounds)), rounds) for _ in range(count)]


class Bootstrap(unittest.TestCase):
    def test_clear_change(self):
        change = progress_report.compare("rate", games(0.5, seed=1), games(0.7, seed=2), random.Random(1))
        self.assertGreater(change[1], 0)
        self.assertEqual(progress_report.verdict(False, change), "better")
        self.assertEqual(progress_report.verdict(True, change), "worse")

    def test_no_change(self):
        change = progress_report.compare("rate", games(0.6, seed=3), games(0.6, seed=4), random.Random(1))
        self.assertLess(change[1], 0)
        self.assertGreater(change[2], 0)
        self.assertEqual(progress_report.verdict(False, change), "same")

    def test_median_pools_games(self):
        self.assertEqual(progress_report.estimate("median", [([1, 2], None), ([9], None)]), 2)
        self.assertEqual(progress_report.estimate("rate", [([{}], 4), ([{}, {}, {}], 4)]), 0.5)


class LoadGame(unittest.TestCase):
    def test_knife_round_side_and_buy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            shot_report.write_rows(folder / "g.rounds.csv", [
                {"round": "1", "start_tick": "500", "winner": "T", "t_equipment_value": "4000",
                 "ct_equipment_value": "4200", "t_steamids": f"{ME} 2", "ct_steamids": "3 4"},
                {"round": "2", "start_tick": "900", "winner": "CT", "t_equipment_value": "20000",
                 "ct_equipment_value": "4000", "t_steamids": f"{ME} 2", "ct_steamids": "3 4"},
            ])
            death = {"map": "de_x", "after_round_end": "0", "opening": "1", "enemy_kill": "1",
                     "victim_steamid": ME, "killer_steamid": "3"}
            shot_report.write_rows(folder / "g.deaths.csv", [
                {**death, "round": "1", "tick": "100"},  # the knife round's
                {**death, "round": "1", "tick": "600"},
            ])
            for table in ("shots", "utility", "damage", "duels"):
                shot_report.write_rows(folder / f"g.{table}.csv", [], ["steamid"])
            g = progress_report.load_game(folder, "g", {ME})
            self.assertEqual([d["tick"] for d in g.deaths], ["600"])
            self.assertEqual(g.rounds["1"], {"round": "1", "side": "T", "won": True, "buy": "equal"})
            self.assertEqual(g.rounds["2"]["buy"], "ahead")
            self.assertFalse(g.rounds["2"]["won"])
            self.assertIsNone(progress_report.load_game(folder, "g", {"someone else"}))


if __name__ == "__main__":
    unittest.main()
