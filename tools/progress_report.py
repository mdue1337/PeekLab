#!/usr/bin/env python3
"""Progress report (docs/progress-report-plan.md): what got better and what got worse between one player's last two
blocks of games.

  python -I tools/progress_report.py ../reports/faceit.json --player Me [--block 15]

Reads the shot report's tables (built when missing), sorts the player's games by demo name (FACEIT names start with
the date), and compares the newest block with the one before: a main criterion is better or worse when the 90%
interval of the difference, from resampling whole games, leaves zero. Writes <out>/progress/<date>.html and .csv.
"""

import argparse
import datetime
import html
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_report  # noqa: E402

BLOCK = 15
DRAWS = 2000
LEVEL = 0.90
# Starting values to tune (docs/progress-report-plan.md).
TRADE_RANGE_UNITS = 600  # a teammate further than this can't trade
BUY_EQUAL_GAP = 5000  # sides' equipment values within this are an equal buy
NOT_READY = {"knife", "grenade", "c4"}
GUNS = next(c for k, _, c in shot_report.FILTERS if k == "all")
BUYS = ("equal", "ahead", "behind")


class Game:
    """One demo seen from one player: their rounds, deaths and first shots in duels, knife round left out."""

    def __init__(self, name, map_name, rounds, deaths, shots, grenades=(), damage=(), duels=()):
        self.name, self.map, self.rounds, self.deaths, self.shots = name, map_name, rounds, deaths, shots
        self.grenades, self.damage, self.duels = list(grenades), list(damage), list(duels)


def load_game(folder, stem, steamids):
    """The player's game in one demo's tables, or None when they didn't play it."""
    rounds, starts = {}, {}
    for r in shot_report.read_csv(folder / (stem + ".rounds.csv")):
        starts[r["round"]] = int(r["start_tick"])
        sides = [s for s in ("T", "CT") if steamids & set(r[s.lower() + "_steamids"].split())]
        if not sides:
            continue
        side = sides[0]
        own, other = (r["t_equipment_value"], r["ct_equipment_value"])[:: 1 if side == "T" else -1]
        gap = int(own) - int(other)
        buy = "equal" if abs(gap) < BUY_EQUAL_GAP else "ahead" if gap > 0 else "behind"
        rounds[r["round"]] = {"round": r["round"], "side": side, "won": r["winner"] == side, "buy": buy}
    if not rounds:
        return None

    def in_play(row):
        return row["round"] in rounds and int(row["tick"]) >= starts[row["round"]] and row["after_round_end"] == "0"

    deaths = [d for d in shot_report.read_csv(folder / (stem + ".deaths.csv")) if in_play(d)]
    shots = [s for s in shot_report.read_csv(folder / (stem + ".shots.csv"))
             if s["steamid"] in steamids and s["burst_shot"] == "1" and s["duel"] and s["category"] in GUNS
             and in_play(s)]
    grenades = [r for r in shot_report.read_csv(folder / (stem + ".utility.csv"))
                if r["thrower_steamid"] in steamids and in_play(r)]
    damage = [r for r in shot_report.read_csv(folder / (stem + ".damage.csv")) if in_play(r)]
    duels = [r for r in shot_report.read_csv(folder / (stem + ".duels.csv"))
             if r["round"] in rounds and int(r["start_tick"]) >= starts[r["round"]]
             and steamids & {r["a_steamid"], r["b_steamid"]}]
    map_name = deaths[0]["map"] if deaths else shots[0]["map"] if shots else ""
    return Game(stem, map_name, rounds, deaths, shots, grenades, damage, duels)


# Each criterion of a game gives (rows counted, denominator) for a rate, (numbers, denominator) for a sum per
# denominator, or (values, None) for a median. A rate's rows counted are its example moments.
def my_deaths(g, ids):
    return [d for d in g.deaths
            if d["victim_steamid"] in ids and d["enemy_kill"] == "1" and d["victim_teammates_alive"]]


def kills(g, ids):
    return [d for d in g.deaths if d["killer_steamid"] in ids and d["enemy_kill"] == "1"]


def all_my_deaths(g, ids):
    return [d for d in g.deaths if d["victim_steamid"] in ids]


def nades(g, *kinds):
    return [r for r in g.grenades if r["kind"] in kinds]


def enemy_damage(g, ids):
    return [int(d["health_damage"]) for d in g.damage
            if d["attacker_steamid"] in ids and d["attacker_team"] and d["attacker_team"] != d["victim_team"]]


def kast_rounds(g, ids):
    """Rounds with a kill, an assist, survival or a traded death."""
    good = set()
    for d in g.deaths:
        if d["enemy_kill"] == "1" and (d["killer_steamid"] in ids or d["assister_steamid"] in ids):
            good.add(d["round"])
    died = {d["round"]: d for d in all_my_deaths(g, ids)}
    good |= {r for r in g.rounds if r not in died or died[r]["traded"] == "1"}
    return [g.rounds[r] for r in sorted(good)]


def multi_kill_rounds(g, ids, at_least=2):
    per = {}
    for d in kills(g, ids):
        per[d["round"]] = per.get(d["round"], 0) + 1
    return [g.rounds[r] for r, n in per.items() if n >= at_least]


def clutches(g, ids):
    """Rounds where a teammate's death left the player alone against at least one enemy: (round, won)."""
    died = {d["round"]: int(d["tick"]) for d in all_my_deaths(g, ids)}
    rounds = {}
    for d in g.deaths:
        r = d["round"]
        if (d["victim_steamid"] not in ids and d["victim_team"] == g.rounds[r]["side"]
                and d["victim_teammates_alive"] == "1" and d["victim_enemies_alive"] not in ("", "0")
                and int(d["tick"]) < died.get(r, 1 << 62)):
            rounds.setdefault(r, d)
    return list(rounds.values())


def duels_mine(g, ids):
    return [(d, "a" if d["a_steamid"] in ids else "b") for d in g.duels]


def openings(g, ids, side=None):
    return [d for d in g.deaths if d["opening"] == "1" and d["enemy_kill"] == "1"
            and ids & {d["victim_steamid"], d["killer_steamid"]}
            and (side is None or g.rounds[d["round"]]["side"] == side)]


def side_rounds(g, side):
    return sum(r["side"] == side for r in g.rounds.values())


def called(g, buy=None):
    return [s for s in g.shots if shot_report.row_state(s) not in shot_report.UNCALLED | {None}
            and (buy is None or g.rounds[s["round"]]["buy"] == buy)]


def over_line(g, buy=None):
    return [s for s in called(g, buy) if shot_report.row_state(s) != "accurate"]


def accurate(g, buy=None):
    return [s for s in called(g, buy) if shot_report.row_state(s) == "accurate"]


# key, label, area, main, kind, lower is better, unit, of(game, ids) -> (rows or values, denominator)
CRITERIA = [
    ("out_of_range", "Deaths out of trade range", "Position", True, "rate", True, "%",
     lambda g, ids: ([d for d in my_deaths(g, ids) if d["victim_teammates_alive"] != "0"
                      and float(d["nearest_teammate_units"]) > TRADE_RANGE_UNITS],
                     sum(d["victim_teammates_alive"] != "0" for d in my_deaths(g, ids)))),
    ("advantage_deaths", "Deaths with a player advantage, per round", "Position", True, "rate", True, "",
     lambda g, ids: ([d for d in my_deaths(g, ids)
                      if int(d["victim_teammates_alive"]) + 1 > int(d["victim_enemies_alive"])], len(g.rounds))),
    ("first_shot_accuracy", "First-shot accuracy", "Movement", True, "rate", False, "%",
     lambda g, ids: (accurate(g), len(called(g)))),
    ("ms_too_early", "Median ms too early", "Movement", False, "median", True, " ms",
     lambda g, ids: ([float(s["ms_too_early"]) for s in over_line(g) if s["ms_too_early"]], None)),
    ("not_ready", "Deaths not ready to shoot", "Movement", False, "rate", True, "%",
     lambda g, ids: ([d for d in my_deaths(g, ids)
                      if d["victim_item_class"] in NOT_READY or d["victim_reloading"] == "1"], len(my_deaths(g, ids)))),
]
for _side in ("T", "CT"):
    CRITERIA += [
        (f"opening_attempts_{_side}", f"Opening duels per round, {_side}", "Position", False, "rate", None, "",
         lambda g, ids, s=_side: (openings(g, ids, s), side_rounds(g, s))),
        (f"opening_wins_{_side}", f"Opening duels won, {_side}", "Position", False, "rate", False, "%",
         lambda g, ids, s=_side: ([d for d in openings(g, ids, s) if d["killer_steamid"] in ids],
                                  len(openings(g, ids, s)))),
    ]
CRITERIA += [
    ("unused_utility", "Unused utility at death, $ per death", "Utility", True, "sum", True, " $",
     lambda g, ids: ([int(d["victim_unused_grenade_value"]) for d in my_deaths(g, ids)], len(my_deaths(g, ids)))),
    ("enemies_flashed", "Enemies flashed per flash (1 s or more)", "Utility", False, "sum", False, "",
     lambda g, ids: ([int(r["enemies_flashed"]) for r in nades(g, "flash")], len(nades(g, "flash")))),
    ("teammates_flashed", "Teammates flashed per flash", "Utility", False, "sum", True, "",
     lambda g, ids: ([int(r["teammates_flashed"]) for r in nades(g, "flash")], len(nades(g, "flash")))),
    ("blind_kills", "Kills on an enemy blind from it, per flash", "Utility", False, "sum", False, "",
     lambda g, ids: ([int(r["blind_kills"]) for r in nades(g, "flash")], len(nades(g, "flash")))),
    ("enemy_blind_s", "Enemy blind time per flash, s", "Utility", False, "sum", False, "",
     lambda g, ids: ([float(r["enemy_blind_s"]) for r in nades(g, "flash")], len(nades(g, "flash")))),
    ("he_damage", "Damage per HE", "Utility", False, "sum", False, "",
     lambda g, ids: ([int(r["enemy_damage"]) for r in nades(g, "he")], len(nades(g, "he")))),
    ("fire_damage", "Damage per molotov or incendiary", "Utility", False, "sum", False, "",
     lambda g, ids: ([int(r["enemy_damage"]) for r in nades(g, "molotov", "incendiary")],
                     len(nades(g, "molotov", "incendiary")))),
    ("trades_given", "Trades given per round", "Position", False, "rate", False, "",
     lambda g, ids: ([d for d in g.deaths if d["traded_by_steamid"] in ids], len(g.rounds))),
    ("deaths_traded", "Own deaths traded", "Position", False, "rate", False, "%",
     lambda g, ids: ([d for d in my_deaths(g, ids) if d["traded"] == "1"], len(my_deaths(g, ids)))),
]
for _kind, _label in (("flash", "Flashes"), ("smoke", "Smokes"), ("he", "HEs"), ("fire", "Molotovs and incendiaries")):
    CRITERIA.append((f"thrown_{_kind}", f"{_label} thrown per round", "Utility", False, "rate", None, "",
                     lambda g, ids, k=_kind: (nades(g, *(("molotov", "incendiary") if k == "fire" else (k,))),
                                              len(g.rounds))))
CRITERIA += [
    ("round_wins", "Rounds won", "Context", False, "rate", False, "%",
     lambda g, ids: ([r for r in g.rounds.values() if r["won"]], len(g.rounds))),
    ("adr", "ADR (damage per round)", "Context", False, "sum", False, "",
     lambda g, ids: (enemy_damage(g, ids), len(g.rounds))),
    ("kast", "KAST", "Context", False, "rate", False, "%", lambda g, ids: (kast_rounds(g, ids), len(g.rounds))),
    ("kills_per_round", "Kills per round", "Context", False, "rate", False, "",
     lambda g, ids: (kills(g, ids), len(g.rounds))),
    ("deaths_per_round", "Deaths per round", "Context", False, "rate", True, "",
     lambda g, ids: (all_my_deaths(g, ids), len(g.rounds))),
    ("kd", "Kills per death", "Context", False, "rate", False, "",
     lambda g, ids: (kills(g, ids), len(all_my_deaths(g, ids)))),
    ("headshots", "Headshot kills", "Context", False, "rate", False, "%",
     lambda g, ids: ([d for d in kills(g, ids) if d["headshot"] == "1"], len(kills(g, ids)))),
    ("assists", "Assists per round", "Context", False, "rate", False, "",
     lambda g, ids: ([d for d in g.deaths if d["assister_steamid"] in ids and d["enemy_kill"] == "1"],
                     len(g.rounds))),
    ("flash_assists", "Flash assists per round", "Context", False, "rate", False, "",
     lambda g, ids: ([d for d in g.deaths if d["assister_steamid"] in ids and d["assisted_flash"] == "1"],
                     len(g.rounds))),
    ("multi_kills", "Rounds with 2 or more kills", "Context", False, "rate", False, "%",
     lambda g, ids: (multi_kill_rounds(g, ids), len(g.rounds))),
    ("clutches", "Clutches (alone, 1 v 1 or more) won", "Context", False, "rate", False, "%",
     lambda g, ids: ([d for d in clutches(g, ids) if g.rounds[d["round"]]["won"]], len(clutches(g, ids)))),
    ("duels_won", "Duels won", "Context", False, "rate", False, "%",
     lambda g, ids: ([d for d, side in duels_mine(g, ids) if d["winner"] == side],
                     sum(d["winner"] in ("a", "b") for d, _ in duels_mine(g, ids)))),
]
for _buy in BUYS:
    CRITERIA += [
        (f"first_shot_accuracy_{_buy}", f"First-shot accuracy, buy {_buy}", "Split", False, "rate", False, "%",
         lambda g, ids, b=_buy: (accurate(g, b), len(called(g, b)))),
        (f"opening_attempts_{_buy}", f"Opening duels per round, buy {_buy}", "Split", False, "rate", None, "",
         lambda g, ids, b=_buy: ([d for d in openings(g, ids) if g.rounds[d["round"]]["buy"] == b],
                                 sum(r["buy"] == b for r in g.rounds.values()))),
    ]


# Practise next's example moments: what a criterion counts when lower is better, else these.
EXAMPLES = {
    "first_shot_accuracy": lambda g, ids: over_line(g),
    "unused_utility": lambda g, ids: [d for d in my_deaths(g, ids) if d["victim_unused_grenade_value"] != "0"],
}


def examples(key, lower, g, ids, counted):
    if key in EXAMPLES:
        return EXAMPLES[key](g, ids)
    return counted if lower else []


def estimate(kind, per_game):
    """A block's value from its games' (rows or values, denominator)."""
    if kind == "median":
        pooled = [v for values, _ in per_game for v in values]
        return statistics.median(pooled) if pooled else None
    den = sum(d for _, d in per_game)
    if not den:
        return None
    return sum(sum(v) if kind == "sum" else len(v) for v, _ in per_game) / den


def samples(kind, per_game):
    return sum(len(v) for v, _ in per_game) if kind == "median" else sum(d for _, d in per_game)


def compare(kind, old, new, rng, draws=DRAWS):
    """(difference new - old, low, high) with the interval from resampling whole games; None when not computable."""
    point_old, point_new = estimate(kind, old), estimate(kind, new)
    if point_old is None or point_new is None:
        return None
    diffs = []
    for _ in range(draws):
        a = estimate(kind, [rng.choice(old) for _ in old])
        b = estimate(kind, [rng.choice(new) for _ in new])
        if a is not None and b is not None:
            diffs.append(b - a)
    diffs.sort()
    tail = (1 - LEVEL) / 2
    return point_new - point_old, diffs[int(tail * (len(diffs) - 1))], diffs[int((1 - tail) * (len(diffs) - 1))]


def verdict(lower_better, change):
    if change is None or lower_better is None:
        return ""
    _, low, high = change
    if low <= 0 <= high:
        return "same"
    return "better" if (high < 0) == lower_better else "worse"


def fmt(value, unit):
    if value is None:
        return ""
    if unit == "%":
        return f"{100 * value:.1f}%"
    if unit == " $":
        return f"${value:.0f}"
    return f"{value:.0f}{unit}" if unit else f"{value:.2f}"


def fmt_diff(value, unit):
    if unit == "%":
        return f"{100 * value:+.1f} pts"
    if unit == " $":
        return f"{value:+.0f} $"
    return f"{value:+.0f}{unit}" if unit else f"{value:+.2f}"


def mix(games, ids):
    rounds = [r for g in games for r in g.rounds.values()]
    places = {}
    for g in games:
        for d in all_my_deaths(g, ids):
            places[d["victim_place"]] = places.get(d["victim_place"], 0) + 1
    maps = {}
    for g in games:
        maps[g.map] = maps.get(g.map, 0) + 1
    return {
        "maps": ", ".join(f"{m.removeprefix('de_')} {n}" for m, n in sorted(maps.items(), key=lambda x: -x[1])),
        "sides": " / ".join(f"{s} {100 * sum(r['side'] == s for r in rounds) / len(rounds):.0f}%" for s in ("T", "CT")),
        "places": ", ".join(f"{p or '?'} {n}" for p, n in sorted(places.items(), key=lambda x: -x[1])[:5]),
        "buys": " / ".join(f"{b} {100 * sum(r['buy'] == b for r in rounds) / len(rounds):.0f}%" for b in BUYS),
    }


def analyse(games, ids, block, seed=1):
    """Rows per criterion: the value per full block (oldest first) and, with two blocks, the change and verdict."""
    blocks = [games[len(games) - (k + 1) * block:len(games) - k * block] for k in range(len(games) // block)][::-1]
    if not blocks:
        blocks = [games]
    rng = random.Random(seed)
    rows = []
    for key, label, area, main, kind, lower, unit, of in CRITERIA:
        per_block = [[of(g, ids) for g in b] for b in blocks]
        change = compare(kind, per_block[-2], per_block[-1], rng) if len(blocks) > 1 else None
        rows.append({
            "key": key, "label": label, "area": area, "main": main, "unit": unit,
            "values": [estimate(kind, p) for p in per_block], "n": [samples(kind, p) for p in per_block],
            "change": change, "verdict": verdict(lower, change) if main else "",
            "moments": [m for g, (counted, _) in zip(blocks[-1], per_block[-1])
                        for m in examples(key, lower, g, ids, counted if kind == "rate" else [])],
        })
    return blocks, rows


def page(player, blocks, rows, block, ids):
    e = html.escape
    out = [f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Progress: {e(player)}</title>
<style>
body {{ background: #101214; color: #d8dadc; font: 14px/1.5 system-ui, sans-serif; margin: 32px auto; max-width: 980px;
  padding: 0 16px; }}
h1 {{ font-weight: 500; font-size: 20px; }} h2 {{ font-weight: 500; font-size: 15px; margin-top: 32px;
  border-bottom: 1px solid #3a3e42; padding-bottom: 4px; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ text-align: left; padding: 4px 10px 4px 0; border-bottom: 1px solid #24272a; font-weight: 400; }}
th {{ color: #8a9096; }} td.n {{ text-align: right; font-variant-numeric: tabular-nums; }}
.better {{ color: #8fc97a; }} .worse {{ color: #e07a6a; }} .same, .note {{ color: #8a9096; }}
</style></head><body>
<h1>Progress: {e(player)}</h1>"""]
    names = [f"{b[0].name[:10]} to {b[-1].name[:10]}" for b in blocks]
    if len(blocks) < 2:
        out.append(f'<p class="note">{len(blocks[0])} games: a comparison needs two blocks of {block}. '
                   f"Values below are for these games, without verdicts.</p>")
    else:
        out.append(f'<p class="note">Newest {block} games against the {block} before. A main criterion is better or '
                   f"worse only when the {LEVEL:.0%} interval of the difference, from resampling whole games, "
                   "leaves zero.</p>")

    worse = [r for r in rows if r["verdict"] == "worse"]
    if len(blocks) > 1:
        out.append("<h2>Practise next</h2>")
        if not worse:
            out.append('<p class="note">No main criterion got worse.</p>')
        for r in sorted(worse, key=lambda r: -abs(r["change"][0])):
            out.append(f"<p>{e(r['label'])}: {fmt_diff(r['change'][0], r['unit'])}. Examples:</p><table>"
                       "<tr><th>Demo</th><th>Round</th><th>Tick</th></tr>")
            for m in r["moments"][:5]:
                out.append(f"<tr><td>{e(m['demo'])}</td><td>{e(m['round'])}</td><td>{e(m['tick'])}</td></tr>")
            out.append("</table>")

    head = "".join(f'<th class="n">{e(n)}</th>' for n in names)
    for title, keep in (("Main criteria", lambda r: r["main"]),
                        ("Other criteria", lambda r: not r["main"] and r["area"] not in ("Split", "Context")),
                        ("Context", lambda r: r["area"] == "Context"),
                        ("By buy (no verdict)", lambda r: r["area"] == "Split")):
        out.append(f"<h2>{title}</h2><table><tr><th>Criterion</th>{head}"
                   + ('<th class="n">Change</th><th class="n">90% interval</th><th>Verdict</th>'
                      if len(blocks) > 1 and title == "Main criteria" else "") + '<th class="n">Samples</th></tr>')
        for r in filter(keep, rows):
            cells = "".join(f'<td class="n">{fmt(v, r["unit"])}</td>' for v in r["values"])
            if len(blocks) > 1 and title == "Main criteria":
                c = r["change"]
                cells += (f'<td class="n">{fmt_diff(c[0], r["unit"])}</td><td class="n">{fmt_diff(c[1], r["unit"])} '
                          f'to {fmt_diff(c[2], r["unit"])}</td><td class="{r["verdict"]}">{r["verdict"]}</td>'
                          if c else "<td></td><td></td><td></td>")
            out.append(f"<tr><td>{e(r['label'])}</td>{cells}"
                       f'<td class="n">{" / ".join(str(n) for n in r["n"])}</td></tr>')
        out.append("</table>")

    out.append(f"<h2>Mix and places</h2><table><tr><th></th>{head}</tr>")
    mixes = [mix(b, ids) for b in blocks]
    for key, label in (("maps", "Maps"), ("sides", "Rounds by side"), ("buys", "Rounds by buy"),
                       ("places", "Where you die most")):
        out.append(f"<tr><td>{label}</td>" + "".join(f"<td>{e(m[key])}</td>" for m in mixes) + "</tr>")
    out.append(f'</table><p class="note">Buy: equal when the sides\' equipment values at freeze time end are within '
               f"${BUY_EQUAL_GAP:,}. Trade range {TRADE_RANGE_UNITS} units.</p></body></html>\n")
    return "\n".join(out)


def csv_rows(blocks, rows):
    out = []
    for r in rows:
        row = {"criterion": r["key"], "main": int(r["main"])}
        for k, v in enumerate(r["values"]):
            row[f"block_{k + 1}"] = "" if v is None else round(v, 4)
            row[f"block_{k + 1}_n"] = r["n"][k]
        c = r["change"]
        row.update(change=round(c[0], 4) if c else "", low=round(c[1], 4) if c else "",
                   high=round(c[2], 4) if c else "", verdict=r["verdict"])
        out.append(row)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest")
    parser.add_argument("--player", required=True, help="a name from the manifest's players, or a Steam ID")
    parser.add_argument("--block", type=int, default=BLOCK, help=f"games per block (default {BLOCK})")
    args = parser.parse_args(argv)
    manifest = shot_report.load_manifest(args.manifest)
    named = {p["label"].lower(): p["steamids"] for p in manifest["players"]}
    ids = set(named.get(args.player.lower(), [args.player]))

    shot_report.build_tool()
    shot_report.ensure_tables(manifest["groups"], manifest["out"], 3, False)
    games = []
    for g in manifest["groups"]:
        folder = manifest["out"] / "tables" / g["slug"]
        games += [x for x in (load_game(folder, d.stem, ids) for d in g["demos"]) if x]
    games.sort(key=lambda g: g.name)  # ponytail: names carry the date only; same-day order is the match id's
    if not games:
        print("The player is in none of the demos.")
        return 1

    blocks, rows = analyse(games, ids, args.block)
    folder = manifest["out"] / "progress"
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / datetime.date.today().isoformat()
    text = page(args.player, blocks, rows, args.block, ids)
    stem.with_suffix(".html").write_text(text, encoding="utf-8", newline="\n")
    shot_report.write_rows(stem.with_suffix(".csv"), csv_rows(blocks, rows))
    print(f"{len(games)} games, {len(blocks)} block(s) -> {stem.with_suffix('.html')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
