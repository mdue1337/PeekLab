"""Release picking and sight points for los_check.py; awpy is faked, so this runs without it."""

import types
import unittest
from datetime import date
from unittest import mock

import los_check

MANIFESTS = {
    3: {"version_date": "Dec 07 2026", "maps": ["de_inferno"], "artifacts": {"geometry.zip": {"maps": ["de_nuke"]}}},
    2: {"version_date": "Nov 19 2026", "maps": ["de_inferno"], "artifacts": {"geometry.zip": {}}},
    1: {"version_date": "Oct 15 2026", "maps": ["de_inferno"], "artifacts": {"geometry.zip": {}}},
}


def mesh_path(map_name, version):
    if version == 2:
        raise FileNotFoundError  # listed, yet missing, as 2000948's Inferno


class PickRelease(unittest.TestCase):
    def pick(self, map_name, day):
        fake = types.SimpleNamespace(manifest=MANIFESTS.get, mesh_path=mesh_path)
        with mock.patch.object(los_check, "data", fake):
            return los_check.pick_release(["3", "2", "1"], map_name, day)

    def test_newest_on_or_before_the_day(self):
        self.assertEqual(self.pick("de_nuke", date(2026, 12, 7)), "3")
        self.assertIsNone(self.pick("de_nuke", date(2026, 12, 6)))

    def test_skips_a_release_without_the_map(self):
        self.assertEqual(self.pick("de_inferno", date(2026, 12, 9)), "1")

    def test_chest_is_halfway_from_feet_to_eyes(self):
        row = {"killer_eye_x": "0", "killer_eye_y": "0", "killer_eye_z": "64",
               "victim_eye_x": "100", "victim_eye_y": "5", "victim_eye_z": "164", "victim_z": "100"}
        self.assertEqual(los_check.lines(row), ((0, 0, 64), (100, 5, 164), (100, 5, 132)))


if __name__ == "__main__":
    unittest.main()
