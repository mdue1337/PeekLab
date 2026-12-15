#!/usr/bin/env python3
"""Hand check of the deaths table's contact rule (docs/shot-report.md): does "contact" match whether the victim could
see their killer?

  python -I tools/death_check.py make ../reports/faceit.json --player Me [--count 50]
  python -I tools/death_check.py score ../reports/faceit.json

make picks the player's deaths to enemies, half with contact and half without (fixed seed), and writes a watch list
the HUD plugin plays to <out>/watch/death-check/: from the victim's view, 3 s before each death, slowed around it,
paused after it. Fill in sheet.csv's "saw" column (y: the killer was visible to the victim before the death, n: not)
in the order the deaths play. The rule's answers stay in key.csv, so the sheet doesn't give them away.

score compares the sheet with the key and prints the match rate for validation.md.
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_report  # noqa: E402
import watch_list  # noqa: E402

NAME = "death-check"


def pick(deaths, steamids, count, seed=1):
    """Up to count of the player's enemy-kill deaths before the round's end: half with contact, half without."""
    mine = [d for d in deaths if d["victim_steamid"] in steamids and d["enemy_kill"] == "1"
            and d["after_round_end"] == "0" and d["victim_slot"]]
    rng = random.Random(seed)
    chosen = []
    for flag in ("1", "0"):
        pool = [d for d in mine if d["contact"] == flag]
        chosen += rng.sample(pool, min(len(pool), count // 2))
    return sorted(chosen, key=lambda d: (d["demo"], int(d["tick"])))


def score(sheet, key):
    """(checked, agreed, by rule answer: {contact: (checked, agreed)}) over the rows with a y/n answer."""
    rule = {(k["demo"], k["tick"]): k["contact"] for k in key}
    checked = agreed = 0
    by = {"1": [0, 0], "0": [0, 0]}
    for row in sheet:
        saw = row["saw"].strip().lower()[:1]
        if saw not in ("y", "n"):
            continue
        contact = rule[(row["demo"], row["tick"])]
        match = (saw == "y") == (contact == "1")
        checked += 1
        agreed += match
        by[contact][0] += 1
        by[contact][1] += match
    return checked, agreed, {k: tuple(v) for k, v in by.items()}


def load_deaths(manifest):
    rows = []
    for g in manifest["groups"]:
        folder = manifest["out"] / "tables" / g["slug"]
        for demo in g["demos"]:
            rows += shot_report.read_csv(folder / (demo.stem + ".deaths.csv"))
    return rows


def make(manifest, player, count):
    named = {p["label"].lower(): p["steamids"] for p in manifest["players"]}
    steamids = set(named.get(player.lower(), [player]))
    shot_report.build_tool()
    shot_report.ensure_tables(manifest["groups"], manifest["out"], 3, False)
    _, _, metas = shot_report.load_tables(manifest["groups"], manifest["out"])
    chosen = pick(load_deaths(manifest), steamids, count)
    if not chosen:
        print("No deaths to check.")
        return 1

    paths = {d.stem: d for g in manifest["groups"] for d in g["demos"]}
    rates = {Path(m["demo"]).stem: m["tick_rate"] for m in metas}
    folder = manifest["out"] / "watch" / NAME
    folder.mkdir(parents=True, exist_ok=True)
    by_demo = {}
    for d in chosen:
        by_demo.setdefault(d["demo"], []).append(d)
    for demo, items in sorted(by_demo.items()):
        source = paths[demo]
        watch_list.link_demo(source, folder / source.name)
        clips = [{"start": int(d["tick"]), "end": int(d["tick"]), "shot": int(d["tick"]), "slot": int(d["victim_slot"])}
                 for d in items]
        actions = watch_list.build_actions(clips, rates[demo], before=3.0, after=1.0, slowmo=0.25, pause=True)
        (folder / (source.name + ".json")).write_text(
            json.dumps([{"actions": actions}], indent=2) + "\n", encoding="utf-8", newline="\n")

    shot_report.write_rows(folder / "sheet.csv", [
        {"n": i + 1, "demo": d["demo"], "round": d["round"], "tick": d["tick"], "place": d["victim_place"],
         "killer": d["killer_name"], "saw": ""} for i, d in enumerate(chosen)])
    shot_report.write_rows(folder / "key.csv", [
        {"demo": d["demo"], "tick": d["tick"], "contact": d["contact"], "shots": d["victim_shots_at_killer"],
         "damage": d["victim_damage_to_killer"], "min_angle_deg": d["victim_min_angle_deg"]} for d in chosen])
    (folder / "README.txt").write_text(
        f"Contact check: {len(chosen)} of {player}'s deaths in {len(by_demo)} demo(s), in sheet.csv's order.\n\n"
        "Drag a .dem from this folder onto hud-launcher.exe. It jumps to 3 s before each death, spectates the\n"
        "victim, plays the death at 0.25x and pauses after it. Resume with the demo controls (Shift+F2).\n\n"
        "For each death, write y or n in sheet.csv's saw column: y if the killer was visible to the victim before the\n"
        "death (on screen, not behind a wall or smoke), n if not. Don't open key.csv until done. Then run:\n"
        "  python -I tools/death_check.py score <manifest>\n", encoding="utf-8", newline="\n")
    print(f"{len(chosen)} deaths in {len(by_demo)} demo(s) -> {folder}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["make", "score"])
    parser.add_argument("manifest")
    parser.add_argument("--player", help="make: a name from the manifest's players, or a Steam ID")
    parser.add_argument("--count", type=int, default=50, help="make: deaths to check (default 50)")
    args = parser.parse_args(argv)
    manifest = shot_report.load_manifest(args.manifest)
    if args.command == "make":
        if not args.player:
            parser.error("make needs --player")
        return make(manifest, args.player, args.count)

    folder = manifest["out"] / "watch" / NAME
    checked, agreed, by = score(shot_report.read_csv(folder / "sheet.csv"), shot_report.read_csv(folder / "key.csv"))
    if not checked:
        print("No y/n answers in sheet.csv yet.")
        return 1
    print(f"{agreed} of {checked} agree ({100 * agreed / checked:.0f}%)")
    for flag, label in (("1", "rule says contact"), ("0", "rule says no contact")):
        n, a = by[flag]
        if n:
            print(f"  {label}: {a} of {n} agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
