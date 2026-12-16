#!/usr/bin/env python3
"""Hand checks of the deaths table (docs/shot-report.md).

  python -I tools/death_check.py make ../reports/faceit.json --player Me [--count 50] [--check contact|state|utility]
  python -I tools/death_check.py score ../reports/faceit.json [--check contact|state|utility|sight]
  .venv\\Scripts\\python tools/death_check.py make ../reports/faceit.json --player Me --check sight

--check contact (default): does "contact" match whether the victim could see their killer?
--check utility: in the player's newest game with a flash, are every flash's enemies and teammates flashed (1 s or
more) and kills on an enemy still blind from it right, and the grenades the player held at each death? Plays each
flash from the thrower's view and each death from the victim's.
--check sight: does awpy's line of sight (tools/los_check.py) match the demo? The player's gun deaths, half with
the line blocked (all of them if fewer), the rest clear. make needs awpy, so the repo's .venv; score doesn't.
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

FOLDERS = {"contact": "death-check", "sight": "sight-check", "state": "death-state", "utility": "utility-check"}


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


def pick_sight(deaths, steamids, count, starts, clear, seed=1):
    """Up to count of the player's gun deaths to enemies in play with a line answer: half blocked (all if fewer),
    the rest clear. clear: death to True, False or None (no eyes or mesh)."""
    import los_check

    mine = [d for d in deaths if d["victim_steamid"] in steamids and d["enemy_kill"] == "1"
            and d["after_round_end"] == "0" and d["victim_slot"] and d["weapon"] not in los_check.NOT_GUNS
            and int(d["tick"]) >= starts.get((d["demo"], d["round"]), 0)]
    rng = random.Random(seed)
    blocked = [d for d in mine if clear(d) is False]
    chosen = rng.sample(blocked, min(len(blocked), count // 2))
    open_ = [d for d in mine if clear(d) is True]
    chosen += rng.sample(open_, min(len(open_), count - len(chosen)))
    return sorted(chosen, key=lambda d: (d["demo"], int(d["tick"])))


def score_state(sheet):
    """(checked, ok) over the rows with a y/n answer."""
    answers = [row["ok"].strip().lower()[:1] for row in sheet]
    return sum(a in ("y", "n") for a in answers), answers.count("y")


def score(sheet, key, field="contact", answer="saw"):
    """(checked, agreed, by rule answer: {field: (checked, agreed)}) over the rows with a y/n answer."""
    rule = {(k["demo"], k["tick"]): k[field] for k in key}
    checked = agreed = 0
    by = {"1": [0, 0], "0": [0, 0]}
    for row in sheet:
        saw = row[answer].strip().lower()[:1]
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


def utility_rows(grenades, deaths, players, steamids):
    """The player's newest demo with a flash: its flashes and the player's deaths in play, by tick, as sheet rows
    with the player's slot."""
    flashes = [g for g in grenades if g["thrower_steamid"] in steamids and g["kind"] == "flash"
               and g["after_round_end"] == "0"]
    if not flashes:
        return None, []
    demo = max(g["demo"] for g in flashes)
    slot = next(p["slot"] for p in players if p["demo"] == demo and p["steamid"] in steamids)
    rows = [{"what": "flash", "demo": demo, "round": g["round"], "tick": g["tick"], "place": g["throw_place"],
             "enemies_flashed": g["enemies_flashed"], "teammates_flashed": g["teammates_flashed"],
             "blind_kills": g["blind_kills"], "slot": slot}
            for g in flashes if g["demo"] == demo]
    rows += [{"what": "death", "demo": demo, "round": d["round"], "tick": d["tick"], "place": d["victim_place"],
              "grenades_held": d["victim_unused_grenades"], "grenade_value": d["victim_unused_grenade_value"],
              "slot": slot}
             for d in deaths if d["demo"] == demo and d["victim_steamid"] in steamids and d["after_round_end"] == "0"]
    return demo, sorted(rows, key=lambda r: int(r["tick"]))


def make_utility(manifest, steamids, player, metas):
    demo, rows = utility_rows(load_table(manifest, "utility"), load_table(manifest, "deaths"),
                              load_table(manifest, "players"), steamids)
    if not rows:
        print("No flashes to check.")
        return 1
    starts = {r["round"]: int(r["start_tick"]) for r in load_table(manifest, "rounds") if r["demo"] == demo}
    rows = [r for r in rows if int(r["tick"]) >= starts.get(r["round"], 0)]
    source = next(d for g in manifest["groups"] for d in g["demos"] if d.stem == demo)
    rate = next(m["tick_rate"] for m in metas if Path(m["demo"]).stem == demo)
    folder = manifest["out"] / "watch" / FOLDERS["utility"]
    folder.mkdir(parents=True, exist_ok=True)
    watch_list.link_demo(source, folder / source.name)
    clips = [{"start": int(r["tick"]), "end": int(r["tick"]), "shot": int(r["tick"]), "slot": int(r["slot"])}
             for r in rows]
    actions = watch_list.build_actions(clips, rate, before=1.0, after=4.0, slowmo=0.5, pause=True)
    (folder / (source.name + ".json")).write_text(
        json.dumps([{"actions": actions}], indent=2) + "\n", encoding="utf-8", newline="\n")
    shot_report.write_rows(folder / "sheet.csv", [{"n": i + 1, **{k: v for k, v in r.items() if k != "slot"},
                                                   "ok": "", "note": ""} for i, r in enumerate(rows)],
                           ["n", "what", "demo", "round", "tick", "place", "enemies_flashed", "teammates_flashed",
                            "blind_kills", "grenades_held", "grenade_value", "ok", "note"])
    (folder / "README.txt").write_text(
        f"Utility check: {player}'s flashes and deaths in {demo}, in sheet.csv's order.\n\n"
        "Drag the .dem from this folder onto hud-launcher.exe. It jumps to 1 s before each flash is thrown or each\n"
        "death, from the player's view, plays it at 0.5x and pauses 4 s after. Resume with the demo controls\n"
        "(Shift+F2).\n\n"
        "Flash rows: enemies and teammates blinded 1 s or more (the white screen and the kill feed's blind icon),\n"
        "and kills by the player's team on an enemy still blind from it. Death rows: the grenades the player held\n"
        "(the inventory before the death). Write y in ok if the row is right, n and what is wrong in note if not.\n"
        "Then run:\n  python -I tools/death_check.py score <manifest> --check utility\n",
        encoding="utf-8", newline="\n")
    print(f"{len(rows)} flashes and deaths in {demo} -> {folder}")
    return 0


def make(manifest, player, count, check):
    named = {p["label"].lower(): p["steamids"] for p in manifest["players"]}
    steamids = set(named.get(player.lower(), [player]))
    shot_report.build_tool()
    shot_report.ensure_tables(manifest["groups"], manifest["out"], 3, False)
    _, _, metas = shot_report.load_tables(manifest["groups"], manifest["out"])
    if check == "utility":
        return make_utility(manifest, steamids, player, metas)
    deaths = load_table(manifest, "deaths")
    starts = {(r["demo"], r["round"]): int(r["start_tick"]) for r in load_table(manifest, "rounds")}
    answers = {}
    if check == "state":
        chosen = pick_state(deaths, steamids, count, starts)
    elif check == "sight":
        import los_check

        sight = los_check.Sight()

        def clear(d):
            if (d["demo"], d["tick"]) not in answers:
                answers[d["demo"], d["tick"]] = sight.clear(d)
            return answers[d["demo"], d["tick"]]

        chosen = pick_sight(deaths, steamids, count, starts, clear)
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

    if check == "sight":
        shot_report.write_rows(folder / "sheet.csv", [
            {"n": i + 1, "demo": d["demo"], "round": d["round"], "tick": d["tick"], "place": d["victim_place"],
             "killer": d["killer_name"], "weapon": d["weapon"], "clear": "", "note": ""} for i, d in enumerate(chosen)])
        shot_report.write_rows(folder / "key.csv", [
            {"demo": d["demo"], "tick": d["tick"], "clear": "1" if answers[d["demo"], d["tick"]] else "0",
             "penetrated": d["penetrated"], "through_smoke": d["through_smoke"], "distance_m": d["distance_m"]}
            for d in chosen])
        (folder / "README.txt").write_text(
            f"Sight check: {len(chosen)} of {player}'s deaths in {len(by_demo)} demo(s), in sheet.csv's order.\n\n"
            "Drag a .dem from this folder onto hud-launcher.exe. It jumps to 3 s before each death, spectates the\n"
            "victim, plays the death at 0.25x and pauses after it. Resume with the demo controls (Shift+F2).\n\n"
            "For each death, write y or n in sheet.csv's clear column for the moment of the kill: y if nothing solid\n"
            "stood between the killer's eyes and the victim's head or chest, n if a wall, box or door did (also one\n"
            "the bullet went through). Ignore smoke and players. Don't open key.csv until done. Then run:\n"
            "  python -I tools/death_check.py score <manifest> --check sight\n", encoding="utf-8", newline="\n")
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
    if args.check in ("state", "utility"):
        checked, ok = score_state(shot_report.read_csv(folder / "sheet.csv"))
        if not checked:
            print("No y/n answers in sheet.csv yet.")
            return 1
        print(f"{ok} of {checked} right ({100 * ok / checked:.0f}%)")
        return 0
    field, answer, labels = (("clear", "clear", ("awpy says clear", "awpy says blocked")) if args.check == "sight"
                             else ("contact", "saw", ("rule says contact", "rule says no contact")))
    checked, agreed, by = score(shot_report.read_csv(folder / "sheet.csv"), shot_report.read_csv(folder / "key.csv"),
                                field, answer)
    if not checked:
        print("No y/n answers in sheet.csv yet.")
        return 1
    print(f"{agreed} of {checked} agree ({100 * agreed / checked:.0f}%)")
    for flag, label in zip(("1", "0"), labels):
        n, a = by[flag]
        if n:
            print(f"  {label}: {a} of {n} agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
