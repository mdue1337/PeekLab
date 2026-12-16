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

    def test_pick_sight_blocked_first(self):
        deaths = [{**death(t, "1"), "round": "2", "weapon": "AK-47"} for t in range(20)]
        deaths += [{**death(100, "1"), "round": "2", "weapon": "Knife"},  # not a gun
                   {**death(30, "1"), "round": "1", "weapon": "AK-47"}]  # before round 1's restart
        blocked = {3, 7, 100, 30}
        none = {11}
        chosen = death_check.pick_sight(deaths, {ME}, 10, {("d", "1"): 50},
                                        lambda d: None if int(d["tick"]) in none else int(d["tick"]) not in blocked)
        ticks = [int(d["tick"]) for d in chosen]
        self.assertEqual(len(ticks), 10)
        self.assertTrue({3, 7} <= set(ticks))
        self.assertFalse({100, 30, 11} & set(ticks))
        self.assertEqual(ticks, sorted(ticks))

    def test_score_sight(self):
        key = [{"demo": "d", "tick": "1", "clear": "1"}, {"demo": "d", "tick": "2", "clear": "0"}]
        sheet = [{"demo": "d", "tick": "1", "clear": "y"}, {"demo": "d", "tick": "2", "clear": "y"}]
        self.assertEqual(death_check.score(sheet, key, "clear", "clear"), (2, 1, {"1": (1, 1), "0": (1, 0)}))

    def test_score_state(self):
        self.assertEqual(death_check.score_state([{"ok": "y"}, {"ok": "N"}, {"ok": ""}, {"ok": "yes"}]), (3, 2))

    def test_utility_rows_newest_demo(self):
        def flash(demo, tick, who=ME, kind="flash"):
            return {"demo": demo, "tick": str(tick), "round": "1", "thrower_steamid": who, "kind": kind,
                    "after_round_end": "0", "throw_place": "A", "enemies_flashed": "1", "teammates_flashed": "0",
                    "blind_kills": "0"}

        grenades = [flash("a", 10), flash("b", 30), flash("b", 20), flash("b", 5, who="x"), flash("b", 6, kind="he")]
        deaths = [{**death(25, "1"), "demo": "b", "round": "1", "victim_place": "B", "victim_unused_grenades": "1",
                   "victim_unused_grenade_value": "300"}]
        players = [{"demo": "b", "steamid": ME, "slot": "4"}]
        demo, rows = death_check.utility_rows(grenades, deaths, players, {ME})
        self.assertEqual(demo, "b")
        self.assertEqual([(r["what"], r["tick"]) for r in rows], [("flash", "20"), ("death", "25"), ("flash", "30")])
        self.assertEqual(rows[0]["slot"], "4")


if __name__ == "__main__":
    unittest.main()
