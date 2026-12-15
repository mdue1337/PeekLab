import unittest

import death_check

ME = "76561198000000001"


def death(tick, contact, victim=ME, enemy="1", after="0", slot="3"):
    return {"demo": "d", "tick": str(tick), "victim_steamid": victim, "enemy_kill": enemy, "after_round_end": after,
            "victim_slot": slot, "contact": contact}


class DeathCheck(unittest.TestCase):
    def test_pick_balances_and_filters(self):
        deaths = [death(t, "1") for t in range(10)] + [death(100 + t, "0") for t in range(3)]
        deaths += [death(500, "0", victim="other"), death(501, "0", enemy="0"), death(502, "0", after="1"),
                   death(503, "0", slot="")]
        chosen = death_check.pick(deaths, {ME}, 6)
        self.assertEqual(sum(d["contact"] == "1" for d in chosen), 3)
        self.assertEqual(sorted(int(d["tick"]) for d in chosen if d["contact"] == "0"), [100, 101, 102])
        self.assertEqual([int(d["tick"]) for d in chosen], sorted(int(d["tick"]) for d in chosen))
        self.assertEqual(chosen, death_check.pick(deaths, {ME}, 6))

    def test_score(self):
        key = [{"demo": "d", "tick": "1", "contact": "1"}, {"demo": "d", "tick": "2", "contact": "0"},
               {"demo": "d", "tick": "3", "contact": "0"}, {"demo": "d", "tick": "4", "contact": "1"}]
        sheet = [{"demo": "d", "tick": "1", "saw": "y"}, {"demo": "d", "tick": "2", "saw": "Yes"},
                 {"demo": "d", "tick": "3", "saw": " n"}, {"demo": "d", "tick": "4", "saw": ""}]
        self.assertEqual(death_check.score(sheet, key), (3, 2, {"1": (1, 1), "0": (2, 1)}))


if __name__ == "__main__":
    unittest.main()
