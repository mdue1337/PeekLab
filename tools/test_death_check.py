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

    def test_pick_state_rare_first_and_restart(self):
        def state(tick, reloading="0", cls="gun", mates="2", rnd="2"):
            d = death(tick, "1")
            d.update(round=rnd, victim_reloading=reloading, victim_item_class=cls, victim_teammates_alive=mates)
            return d

        deaths = [state(t) for t in range(100)] + [state(200, reloading="1"), state(201, cls="knife"),
                                                   state(202, mates="0"), state(203, mates=""),
                                                   state(5, reloading="1", rnd="1")]  # before round 1's restart
        chosen = death_check.pick_state(deaths, {ME}, 8, {("d", "1"): 50})
        ticks = [int(d["tick"]) for d in chosen]
        self.assertEqual(len(chosen), 8)
        self.assertTrue({200, 201, 202} <= set(ticks))
        self.assertNotIn(203, ticks)
        self.assertNotIn(5, ticks)

    def test_score_state(self):
        self.assertEqual(death_check.score_state([{"ok": "y"}, {"ok": "N"}, {"ok": ""}, {"ok": "yes"}]), (3, 2))


if __name__ == "__main__":
    unittest.main()
