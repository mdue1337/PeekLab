"""Line of sight with awpy's collision meshes (progress report step 5).

Check 1: gun kills that went through no object and no smoke should almost all have a clear line from the killer's
eyes to the victim's head or chest. Prints the share per map and lists the blocked ones.

Needs awpy (not stdlib): run with the repo's venv, `.venv\\Scripts\\python tools\\los_check.py <tables folder>`.
Meshes download into awpy's cache (~/.awpy); they are Valve's map data, so don't commit or ship them.
"""

import argparse
import csv
import json
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path

try:
    from awpy import VisibilityChecker, data
except ImportError:  # CI's tests run without awpy
    VisibilityChecker = data = None

NOT_GUNS = {"Knife", "HE Grenade", "Molotov", "Incendiary Grenade", "World", "C4", "Zeus x27", ""}


def releases():
    """awpy-data release tags, newest first."""
    url = "https://api.github.com/repos/pnxenopoulos/awpy-data/releases?per_page=100"
    req = urllib.request.Request(url, headers={"User-Agent": "awpy"})
    with urllib.request.urlopen(req) as resp:
        tags = [r["tag_name"] for r in json.load(resp)]
    return sorted(tags, key=int, reverse=True)


def pick_release(tags, map_name, day):
    """The newest release built on or before the demo's day that has the map's mesh, or None."""
    for tag in tags:
        m = data.manifest(int(tag))
        if datetime.strptime(m["version_date"], "%b %d %Y").date() > day:
            continue
        # Older manifests list maps only across all archives; a release can still lack a map (2000948: Inferno).
        if map_name in m["artifacts"]["geometry.zip"].get("maps", m.get("maps", [])):
            try:
                data.mesh_path(map_name, int(tag))
                return tag
            except FileNotFoundError:
                continue
    return None


def point(row, prefix):
    return tuple(float(row[prefix + k]) for k in "xyz")


def lines(row):
    """Killer eyes to the victim's head and chest (halfway from feet to eyes, as aimAt in the shot report)."""
    eye, head = point(row, "killer_eye_"), point(row, "victim_eye_")
    chest = (head[0], head[1], (head[2] + float(row["victim_z"])) / 2)
    return eye, head, chest


class Sight:
    """Clear-line answers for deaths rows, one mesh per map and release (death_check.py --check sight)."""

    def __init__(self):
        if data is None:
            sys.exit("needs awpy: run with .venv\\Scripts\\python (see the top of los_check.py)")
        self.tags, self.picked, self.checkers = releases(), {}, {}

    def clear(self, row):
        """Whether the killer's eyes see the victim's head or chest; None without eyes or a mesh."""
        if not row.get("killer_eye_x") or not row.get("victim_eye_x"):
            return None
        key = row["map"], row["demo"][:10]
        if key not in self.picked:
            self.picked[key] = pick_release(self.tags, row["map"], date.fromisoformat(row["demo"][:10]))
        tag = self.picked[key]
        if tag is None:
            return None
        if (row["map"], tag) not in self.checkers:
            self.checkers[row["map"], tag] = VisibilityChecker(row["map"], version=int(tag))
        vis = self.checkers[row["map"], tag]
        eye, head, chest = lines(row)
        return vis.is_visible(eye, head) or vis.is_visible(eye, chest)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tables", type=Path, help="folder with <demo>.deaths.csv (format 14 or newer)")
    ap.add_argument("--version", type=int, help="also check every line against this release, to compare")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if data is None:
        sys.exit("needs awpy: run with .venv\\Scripts\\python (see the top of this file)")

    tags = releases()
    checkers = {}
    totals = {}
    blocked = []
    differ = [0, 0]
    for path in sorted(args.tables.glob("*.deaths.csv")):
        rows = list(csv.DictReader(path.open(encoding="utf-8", newline="")))
        if not rows or "killer_eye_x" not in rows[0]:
            sys.exit(f"{path.name}: no eye columns; read the demos again (format 14)")
        map_name = rows[0]["map"]
        day = date.fromisoformat(path.name[:10])
        tag = pick_release(tags, map_name, day)
        if tag is None:
            print(f"{path.name}: no mesh for {map_name} on {day}, skipped")
            continue
        for t in {tag, str(args.version)} if args.version else {tag}:
            if (map_name, t) not in checkers:
                checkers[map_name, t] = VisibilityChecker(map_name, version=int(t))
        for row in rows:
            if (row["enemy_kill"] != "1" or row["weapon"] in NOT_GUNS or row["penetrated"] != "0"
                    or row["through_smoke"] != "0" or not row["killer_eye_x"] or not row["victim_eye_x"]):
                continue
            eye, head, chest = lines(row)
            vis = checkers[map_name, tag]
            clear = vis.is_visible(eye, head) or vis.is_visible(eye, chest)
            t = totals.setdefault(f"{map_name} ({tag})", [0, 0])
            t[0] += 1
            t[1] += clear
            if not clear:
                blocked.append((path.name[:10], map_name, row["round"], row["tick"], row["killer_name"],
                                row["victim_name"], row["weapon"], row["distance_m"]))
            if args.version and str(args.version) != tag:
                other = checkers[map_name, str(args.version)]
                differ[0] += 1
                differ[1] += clear != (other.is_visible(eye, head) or other.is_visible(eye, chest))

    n = sum(t[0] for t in totals.values())
    ok = sum(t[1] for t in totals.values())
    for name, (count, clear) in sorted(totals.items()):
        print(f"{name}: {clear}/{count} clear ({100 * clear / count:.1f}%)")
    if n:
        print(f"all: {ok}/{n} clear ({100 * ok / n:.1f}%)")
    if args.version:
        print(f"release {args.version} answers differently on {differ[1]} of {differ[0]} lines")
    print("\nblocked (date, map, round, tick, killer, victim, weapon, m):")
    for b in blocked:
        print("  " + ", ".join(b))


if __name__ == "__main__":
    main()
