#!/usr/bin/env python3
"""Hand checks of the deaths table (docs/shot-report.md).

  python -I tools/death_check.py make ../reports/faceit.json --player Me [--count 50] [--check contact|state]
  python -I tools/death_check.py score ../reports/faceit.json [--check contact|state]

--check contact (default): does "contact" match whether the victim could see their killer?
--check state: are the victim's state columns right (teammates and enemies alive, nearest teammate, item in hand,
reloading)? The sheet shows the table's values; write y or n in its ok column. Picks reloading deaths, deaths not
holding a gun and deaths as the last one alive first, a quarter of the count each, then any other.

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

FOLDERS = {"contact": "death-check", "state": "death-state"}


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


def pick_state(deaths, steamids, count, starts, seed=1):
    """Up to count of the player's deaths in play with a last tick alive, rare cases first. starts: (demo, round) to
    the round's start tick; deaths before it belong to a restarted round (FACEIT's knife round)."""
    mine = [d for d in deaths if d["victim_steamid"] in steamids and d["after_round_end"] == "0" and d["victim_slot"]
            and d["victim_teammates_alive"] and int(d["tick"]) >= starts.get((d["demo"], d["round"]), 0)]
    rng = random.Random(seed)
    chosen = []
    for k, rare in enumerate((lambda d: d["victim_reloading"] == "1", lambda d: d["victim_item_class"] != "gun",
                              lambda d: d["victim_teammates_alive"] == "0", lambda d: True)):
        pool = [d for d in mine if rare(d) and d not in chosen]
        chosen += rng.sample(pool, min(len(pool), count // 4 if k < 3 else count - len(chosen)))
    return sorted(chosen, key=lambda d: (d["demo"], int(d["tick"])))


def score_state(sheet):
    """(checked, ok) over the rows with a y/n answer."""
    answers = [row["ok"].strip().lower()[:1] for row in sheet]
    return sum(a in ("y", "n") for a in answers), answers.count("y")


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


def load_table(manifest, table):
    rows = []
    for g in manifest["groups"]:
        folder = manifest["out"] / "tables" / g["slug"]
        for demo in g["demos"]:
            rows += shot_report.read_csv(folder / (demo.stem + f".{table}.csv"))
    return rows


def make(manifest, player, count, check):
    named = {p["label"].lower(): p["steamids"] for p in manifest["players"]}
    steamids = set(named.get(player.lower(), [player]))
    shot_report.build_tool()
    shot_report.ensure_tables(manifest["groups"], manifest["out"], 3, False)
    _, _, metas = shot_report.load_tables(manifest["groups"], manifest["out"])
    deaths = load_table(manifest, "deaths")
    if check == "state":
        starts = {(r["demo"], r["round"]): int(r["start_tick"]) for r in load_table(manifest, "rounds")}
        chosen = pick_state(deaths, steamids, count, starts)
    else:
        chosen = pick(deaths, steamids, count)
    if not chosen:
        print("No deaths to check.")
        return 1

    paths = {d.stem: d for g in manifest["groups"] for d in g["demos"]}
    rates = {Path(m["demo"]).stem: m["tick_rate"] for m in metas}
    folder = manifest["out"] / "watch" / FOLDERS[check]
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

    if check == "state":
        shot_report.write_rows(folder / "sheet.csv", [
            {"n": i + 1, "demo": d["demo"], "round": d["round"], "tick": d["tick"], "place": d["victim_place"],
             "killer": d["killer_name"], "teammates_alive": d["victim_teammates_alive"],
             "enemies_alive": d["victim_enemies_alive"],
             "nearest_teammate_m": f"{float(d['nearest_teammate_units']) * 0.0254:.0f}"
             if d["nearest_teammate_units"] else "", "item": d["victim_item"], "reloading": d["victim_reloading"],
             "ok": "", "note": ""} for i, d in enumerate(chosen)])
        (folder / "README.txt").write_text(
            f"State check: {len(chosen)} of {player}'s deaths in {len(by_demo)} demo(s), in sheet.csv's order.\n\n"
            "Drag a .dem from this folder onto hud-launcher.exe. It jumps to 3 s before each death, spectates the\n"
            "victim, plays the death at 0.25x and pauses after it. Resume with the demo controls (Shift+F2).\n\n"
            "For each death, check the row against the moment just before it: teammates and enemies alive (the\n"
            "victim not counted), the nearest living teammate in metres (rough, from the radar), the item in hand and\n"
            "whether the victim was reloading. Write y in ok if all are right, n and what is wrong in note if not.\n"
            "Then run:\n  python -I tools/death_check.py score <manifest> --check state\n",
            encoding="utf-8", newline="\n")
        print(f"{len(chosen)} deaths in {len(by_demo)} demo(s) -> {folder}")
        return 0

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
    parser.add_argument("--check", choices=sorted(FOLDERS), default="contact", help="what to check (default contact)")
    args = parser.parse_args(argv)
    manifest = shot_report.load_manifest(args.manifest)
    if args.command == "make":
        if not args.player:
            parser.error("make needs --player")
        return make(manifest, args.player, args.count, args.check)

    folder = manifest["out"] / "watch" / FOLDERS[args.check]
    if args.check == "state":
        checked, ok = score_state(shot_report.read_csv(folder / "sheet.csv"))
        if not checked:
            print("No y/n answers in sheet.csv yet.")
            return 1
        print(f"{ok} of {checked} right ({100 * ok / checked:.0f}%)")
        return 0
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
