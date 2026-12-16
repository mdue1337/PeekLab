# PeekLab progress report: plan

Goal: every 10 to 20 FACEIT games, one page that says what got better and what got worse, for one player, in four
areas: position, movement, utility, aim. It measures what the player controls and can practise.

## Approach

Reuse the shot report. `tools/shotreport` already reads each demo once and writes per-demo tables; the progress report
adds tables to that pass and a new Python script that compares blocks of games.

```
demos/*.dem ──> shotreport (Go) ──> tables/<demo>.*.csv ──> progress_report.py ──> progress/<date>.html
```

A block is the last N games of the player (default 15). The report compares the newest block with the one before, and
shows the trend over all blocks.

Go writes raw values (distance in units, blind time in ms, counts). Python holds the thresholds, so a tuned threshold
needs no new read of every demo. The new tables are for CS2 demos only.

## Criteria

Six main criteria get a verdict; the rest are shown without one. At a 90% interval, 20 verdicts would give about 2
false changes per report. Numbers marked *start* are first guesses to tune.

| # | Area | Criterion | Definition | Main |
| --- | --- | --- | --- | --- |
| 1 | Position | Deaths out of trade range | Share of deaths with no living teammate within 600 units (*start*). Leave out deaths as the last player alive. | Yes |
| 2 | Position | Deaths exposed to 2+ enemies | Share of deaths where 2 or more living enemies had a clear line to the player. | Yes |
| 3 | Position | Deaths with a player advantage | Deaths per round while the player's team had more players alive, counted just before the death. | Yes |
| 4 | Position | Opening duels | The player is the killer or victim in the round's first kill. Attempts per round and win rate, by T and CT. | No |
| 5 | Movement | First-shot accuracy | As [shot-report.md](shot-report.md) defines it, with median `ms_too_early` next to it. | Yes |
| 6 | Movement | Deaths not ready to shoot | Share of deaths with a knife, grenade or C4 in hand, or during a reload. | No |
| 7 | Utility | Unused utility | Value in $ of grenades held at death, per death. | Yes |
| 8 | Utility | Flash quality | Per flash: enemies blinded 1 s or more (*start*), teammates blinded 1 s or more, and team kills on an enemy still blind from it. | No |
| 9 | Aim | Crosshair placement | Median angle in degrees between the crosshair and the enemy's head at first sight. | Yes |
| 10 | Aim | Time to damage | Median ms from first sight to the player's first damage on that enemy. | No |

**First sight:** the first tick of the sight period that leads to the player's first damage on that enemy. The line must
be clear and the enemy on the player's screen. Short gaps in the line are bridged (250 ms, *start*).

Also shown, without a verdict: deaths by place name (counts only), trades given, HE and fire damage per grenade,
grenades thrown by kind. ADR, KAST and round wins are context. The user asked for as many stats as possible (15 Dec
2026), so the context also has K/D, kills and deaths per round, headshot kills, assists, flash assists, rounds with 2+
kills, clutches won, duels won, own deaths traded and enemy blind time per flash: none gets a verdict, since they
show that something changed, not what to practise. `on_target_ms` stays in the shot report but is not crosshair placement here:
it also counts time with the enemy behind a wall.

Not "share of deaths untraded": a missed trade can be the teammate's mistake, the distance is the player's choice.

## Better or worse

- Compare the newest block (15 games) with the block before.
- Bootstrap over whole games, not rounds: rounds in one game share the map, team and opponents. Resample games with
  replacement, 2000 draws, stdlib `random`. Per draw, divide the summed numerator by the summed denominator; for
  medians, pool the values of the drawn games.
- A main criterion is better or worse only when the 90% interval of the difference leaves zero. The number of samples
  and the interval stand next to each verdict.
- Show the map mix, T/CT mix and buy mix of both blocks: a change in the mix can look like a change in skill.
- Criteria 4, 5, 9 and 10 also split by buy (equal, player's team ahead, behind). Splits get no verdict.

The page lists:

1. Better and worse: main criteria that changed, biggest first.
2. The other criteria and the context, without verdicts.
4. Practise next: from the main criteria only, each with 5 example moments.
4. Watch: a watch list (`tools/watch_list.py`) of those moments, playable in the HUD.

**Why games, not rounds.** A simulation, 2 blocks of 15 games, 23 rounds each, no real change:

| Spread between games (SD) | False changes, resampling rounds | False changes, resampling games |
| --- | --- | --- |
| 0 points | 10% | 12% |
| 10 points | 21% | 12% |
| 15 points | 34% | 10% |

**What 15 games can show.** Smallest change that leaves the interval, with the player's own rates from the baseline
(finding 75), not counting spread between games:

| Metric | Rate and samples per block | Change needed |
| --- | --- | --- |
| Opening deaths per round | 7.9%, 352 rounds | 3 points |
| Share of deaths untraded | 82%, 229 deaths | 6 points |
| First-shot accuracy | 52%, 602 first shots | 5 points |
| Opening duel win rate | 55%, 62 duels | 15 points |

Spread between games makes these larger: first-shot accuracy varies 11 points between the player's games, which alone
needs about 6.5 points.

## Line of sight

Real line of sight from map collision meshes replaces "contact" (the victim shot at, hurt or aimed near the killer),
which misses enemies the player never aimed at. [awpy](https://awpy.readthedocs.io/en/stable/visibility.html) publishes
meshes per map and game version and a `VisibilityChecker` (`is_visible(a, b)`), in Hammer units like the demo.

- Static geometry only: no smokes, moving doors or penetration. Lines go from eye positions (the samples hold them).
- A first sight with an active smoke near the line is left out.
- Line to the head and to the chest: either clear counts.
- Preferably in Go, inside the shot report, where the per-tick samples are. The Python tools stay stdlib only: awpy
  only with the user's OK.
- No mesh for a map or version: columns empty, not 0.

It also splits deaths: *caught off guard* (the killer never visible on the player's screen in the 1 s before the death)
and *lost fight* (all other deaths to an enemy). The `contact` columns of `deaths.csv` stay but the report stops using
them.

## Next

Status 17 Dec 2026: steps 1 to 4 built and checked (findings 75 to 78); step 5 done (finding 79); tables at format 15. Tables in `../reports/faceit`.

To check (by hand in the HUD, then score):

1. Step 2: done by screenshots, 19 of 20 (finding 76). Confirm death 15 (C4 to AK-47 switch) by eye.
2. Step 4: done by screenshots, 18 of 19 (finding 78); the miss fixed in format 15.
3. Look at the report (`python -I tools/progress_report.py ../reports/faceit.json --player Me --block 10`): is the
   600-unit trade range right (58 to 61% of deaths are out of it), and does the buy mix (ahead 37%, behind 21%) look
   right?

To develop:

1. Step 5, check 2 done (finding 79): all 50 clear by hand; awpy's 18 blocked calls are all wrong.
2. Watch lists from the console: the plugin now loads `<demo>.dem.json` for a demo started with `playdemo` in CS2's
   console (`main.cpp`, playback start). Built, not yet checked in game; then add it to the watch READMEs.
3. Step 6 after step 5: criteria 2, 9 and 10 and the off-guard split.
4. Practise next's watch list: the page lists the moments but writes no file for the HUD.
5. Step 7: `tools/progress.ps1`, one command from fetching to the report.
6. 10 more FACEIT demos: 30 games give two blocks of 15, the default.
7. Step 8, the training plan: start with focus points, the drill table, focus-only verdicts and the all-games
   baseline; then practice demos; then reference levels and like-with-like.

## Steps

Each step needs Go or Python tests and a numbered finding with its numbers in `validation.md`. Stop after each step.

1. **Baseline.** The current shot report on about 20 of the player's FACEIT demos. Done when the user agrees the
   movement numbers look right.
2. **`<demo>.deaths.csv` and `<demo>.rounds.csv`**: criteria 1, 3, 4 and the item part of 6. Built (format 11, finding
   76): deaths with tick, round, both players, weapon, place, positions, opening, traded, and from the victim's last
   tick alive the players alive on each side, the nearest living teammate, the item in hand and reloading; rounds with
   winner, each side's players and equipment value. Checked: 19 of 20.
3. **`tools/progress_report.py`** (stdlib only) with criteria 1, 3, 4, 5 and the item part of 6: reads tables for one
   Steam ID, sorts games by demo date, makes blocks, compares, writes `<out>/progress/<date>.html` and `.csv`.
   Built (finding 77); bootstrap tested in `tools/test_progress_report.py`. Not yet: the practise-next watch list.
4. **`<demo>.utility.csv`**: criteria 7 and 8. Built (format 13, finding 78) with kills on an enemy still blind from
   the flash, plus `<demo>.damage.csv` and the deaths' assists for ADR and KAST. Checked: 18 of 19, a pair of
   flashes counted once, fixed in format 15.
5. **Line of sight, test first.** Mesh format, licence, and how to match the mesh version to the demo; show the user
   before building more. Then: gun kills with `PenetratedObjects` 0 and `ThroughSmoke` false should almost all have a
   clear line (report the share), and 50 deaths checked by hand in the HUD (`tools/death_check.py`; report the match
   rate).
6. **Criteria 2, 9 and 10** and the off-guard split, only after step 5 passes.
7. **One command**: `tools/progress.ps1` fetches new demos, reads only those (tables are cached per demo) and writes the
   report when a block is full.
8. **Training plan.** The page suggests what to practise and sees change sooner. In this order:
   1. **Focus points:** 1 or 2 main criteria per block, ranked by the gap to a reference level (item 6). Each gets its
      number and the gap, 5 moments from the player's games (a watch list), a drill, a cue for matches and a target
      with the game count to check it. Drills and cues come from a hand-written table, one row per criterion (e.g.
      counter-strafe deathmatch with the HUD panel, 15 min a day; "after the first kill, check where the nearest
      teammate is"); nothing is generated per report.
   2. **Verdicts on the focus points only:** one-sided (did it improve), at 80%. Fewer tests allow the looser interval.
   3. **Baseline from all older games** (40 or more) instead of the block before: only the new block is noisy.
   4. **Leading measures** next to each focus point: per-shot values that move before the rate does (speed at the
      shot, `ms_too_early` before first-shot accuracy). After each game: how likely the focus point has improved.
   5. **Practice demos:** the shot report on the player's own deathmatch or practice demos, for movement. One 15
      minute session holds more first shots than 5 matches, so a drill shows in days; matches confirm it carries
      over. Not for position.
   6. **Reference levels:** the same pipeline on better players' demos (FACEIT level 10, pro games) gives each
      criterion a target. Without one, a rate can't say if it's weak.
   7. **Like with like:** compare within map, side and buy (later lobby level), which takes out much of the 11-point
      spread between games.

   Done when the page shows a plan with focus points, drills and targets, and a focus point's verdict in fewer games
   than now (measured with the simulation of "Why games, not rounds").
9. **Later, only if wanted**: a Claude summary of the page in plain words.

## Not verified

- **awpy (read 16 Dec 2026, awpy 3.7.0 and awpy-data):**
  - Format: `.mesh` is awpy's AWMH, little-endian: `"AWMH"`, u32 version 1, u32 vertex count, u32 triangle count,
    vertices as 3 f32 (Hammer units, Z up, demo axes), triangles as 3 u32 indices. Built from each map's
    `world_physics` collision; drops player clip, grenade clip, sky, `passbullets`, glass and window groups; vertices
    snapped to an 8-unit grid (awpy-data says under 0.1% of answers change on Inferno). We use awpy itself
    (`tools/los_check.py`), the user's choice.
  - Licence: awpy and awpy-data's scripts are MIT. The meshes are Valve's map data: use them locally, don't ship them.
  - Version: releases on github.com/pnxenopoulos/awpy-data are tagged by `steam.inf` ClientVersion, with
    `patch_version` and `version_date` in `manifest.json`. Demos don't carry ClientVersion: their header has
    `network_protocol` (14191 in October, 14201 in December) and `build_num` (10924, 10955). Match by date: the
    newest release dated on or before the demo's date that has the map. A release can lack a map (2000948 has no
    Inferno).
  - Change rate: of the six maps in our demos, Cache, Ancient, Nuke and Anubis meshes are byte-identical from 28 Sep
    to 7 Dec; Inferno and Overpass changed in 2000950 (1.42.0.1, 23 Nov). Overpass lost 10k of 244k triangles. The
    Inferno diff touches 87k triangles across the whole map, likely the grid snapping moving, so only a ray test can
    tell how much line of sight changed.
- **Knife rounds:** settled (finding 76): rows of round 1 before `rounds.csv`'s `start_tick` are the knife round's;
  the report drops them.

## FACEIT downloader

Done: `tools/faceit_fetch.py`, see [faceit-demos.md](faceit-demos.md). One click per match (Watch demo) until FACEIT
grants the Downloads API scope.

## Open points

- Place names come from the map's nav areas; some spots share one name. Good enough for "where you die", not for
  exact angles.
