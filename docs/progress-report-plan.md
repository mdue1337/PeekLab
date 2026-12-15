# Progress report: plan

Goal: every 10 to 20 FACEIT games, one page that says what got better and what got worse, for one player, in four
areas: movement, position, utility, aim. Focus areas are movement, position and utility.

## Approach

Reuse the shot report. `tools/shotreport` already reads each demo once and writes per-demo tables; the progress report
adds tables to that pass and a new Python script that compares blocks of games.

```
demos/*.dem ──> shotreport (Go) ──> tables/<demo>.*.csv ──> progress_report.py ──> progress/<date>.html
```

A block is the last N games of the player (default 15). The report compares the newest block with the one before, and
shows the trend over all blocks.

## Metrics

Per round or per duel, so a short match counts less. Each one needs a finding in `validation.md` before it reaches the
report.

| Area | Metric | Source |
| --- | --- | --- |
| Movement | first-shot accuracy, share fired `moving` / `in_air`, median `ms_too_early` | shots.csv (exists) |
| Movement | won duels when firing first `accurate` vs `moving` | duels.csv (exists) |
| Position | deaths per round, share of deaths untraded (no teammate kill on the killer within 5 s) | new deaths.csv |
| Position | first death of the round (opening deaths) rate, and as T vs CT | new deaths.csv |
| Position | deaths by place name (`m_szLastPlaceName`), top 3 places you die most and lose most | new deaths.csv |
| Position | trades given: kills on an enemy within 5 s of it killing a teammate | new deaths.csv |
| Utility | grenades thrown per round by kind, utility left unused at death (value in $) | new utility.csv |
| Utility | enemies flashed per flash, mean blind time, team-flash time | new utility.csv |
| Utility | HE and fire damage per grenade | new utility.csv |
| Aim | `on_target_ms` (crosshair placement), first-shot hit rate, headshot share | duels.csv, shots.csv |
| Result | ADR, K/D, round win share | players.csv, rounds |

## Contact instead of line of sight

Demos carry no map geometry, so "the enemy was visible" stands in as contact: in the 1 s before a death, the victim
shot at the killer (shot target, `shot-report.md`), hurt them, or had them within 2° of the crosshair (as
`on_target_ms`). Only the victim's side counts: the killer's side is the kill itself.

- Death with contact: a lost fight. Counts toward aim and movement.
- Death without contact: caught off guard (flank, unchecked angle, crossfire). Counts toward position.

Errors: a wallbang or spray into smoke counts as contact; an enemy you saw but never aimed at does not. The window
(1 s) and the angle (2°) are constants to tune. Before use, check 50 deaths by hand in the HUD and record the match rate
in `validation.md`.

## Better or worse

A metric changes only when the difference beats the noise: bootstrap the per-round values of both blocks (stdlib
`random`, 2000 draws) and call it better or worse when the 90% interval of the difference leaves zero. Otherwise
"same". With 15 games about 350 rounds per block, enough for rates; not for rare events (place names get counts only).

The page lists:

1. Better: metrics that improved, biggest first.
2. Worse: metrics that got worse, biggest first.
3. Practise next: the two worst metrics with the largest gap to a baseline block (optional: FACEIT level 10 demos in a
   second group), each with 5 example moments.
4. Watch: a watch list (`tools/watch_list.py`) of those moments, playable in the HUD.

## Steps

1. **Baseline run, no code.** Download 20 FACEIT demos by hand, run `tools/shot_report.py` with your Steam ID. Check the
   movement numbers make sense on your games.
2. **Deaths table** (built, hand check pending) in `tools/shotreport`: `<demo>.deaths.csv` (tick, round, victim, killer, weapon, place, victim and
   killer positions, traded, opening) and a rounds table (winner, side, economy). Go test, finding in `validation.md`.
3. **Utility table** (built): `<demo>.utility.csv` from grenade events (thrown, detonate, `player_blind`, `player_hurt` by
   grenade, team of each blinded player), plus utility in the inventory at death. Go test, finding.
4. **`tools/progress_report.py`** (stdlib only): reads tables for one Steam ID, sorts games by demo date, makes blocks,
   compares, writes `progress/<date>.html` and `progress/<date>.csv`. Test with fixed tables
   (`tools/test_progress_report.py`).
5. **FACEIT downloader** `tools/faceit_fetch.py` (stdlib only), below.
6. **One command**: `tools/progress.ps1` fetches new demos, reads only those (tables are cached per demo) and writes the
   report when a block is full.
7. **Later, only if wanted**: a Claude summary of the page in plain words.

## FACEIT downloader

Done: `tools/faceit_fetch.py`, see [faceit-demos.md](faceit-demos.md). One click per match (Watch demo) until FACEIT
grants the Downloads API scope.

## Open points

- Place names come from the map's nav areas; some spots share one name. Good enough for "where you die", not for
  exact angles.
- Positioning without line of sight relies on contact (above); its error rate comes from the hand check.
