# Shot report

Reads many demos and counts how often players shoot over the accuracy line, how early, and whether it costs them the
duel. Each shot is judged by the game's own record of it, by the HUD panel's rules
([measurement-spec.md](measurement-spec.md), 11 and 12): a shot the report calls `moving` is MOVING on the panel.

- [`tools/shotreport`](../tools/shotreport) (Go; demoinfocs-golang `v6.0.0-rc.1.0.20261112142142-3818448a5324` as
  `tools/reference`, and v4.5.1 for CS:GO demos, pinned in `go.mod`): reads one demo, writes its tables. Alone:
  `shotreport -out DIR [-jobs N] [-speed-only] a.dem b.dem`.
- [`tools/shot_report.py`](../tools/shot_report.py) (Python, standard library only): runs it over every demo a manifest
  lists, then writes the combined tables, the summaries and `report.html`, a page of charts built from
  [`tools/shot_report_template.html`](../tools/shot_report_template.html).

## Running it

Manifest (relative paths resolve against its folder):

```json
{
  "title": "Can you run & gun in CS2?",
  "out": "video1",
  "groups": [
    {"label": "FACEIT 2700", "demos": ["../demos/faceit/*.dem"]},
    {"label": "Premier 15k", "demos": ["../demos/premier15k/*.dem"]},
    {"label": "Pro", "demos": ["../demos/hltv/*.dem"]}
  ],
  "players": [
    {"label": "Me", "steamids": ["76561197997372351"]},
    {"label": "donk", "steamids": ["<his steamid64>"]}
  ]
}
```

- `out`: the output folder (default `shot-report`).
- `groups`: what the charts compare (skill levels). Every player in a group's demos counts for it. `"speed_only":
  true` on a group judges its CS2 shots by speed alone, the way CS:GO demos are judged (they hold no shot records).
- `players` (optional): rows for named people across all demos they're in, highlighted in the player table. Steam IDs
  are in each demo's `players.csv`; a player in every demo of a set is usually its owner.

```bash
python -I tools/shot_report.py ../reports/video1.json
```

It builds the Go tool when needed (`out/shotreport/shotreport.exe` in the repo) and reads each demo once (about 7 s
each, three at a time; `--jobs N` to change, `--rebuild` to read everything again). Per-demo tables stay in
`<out>/tables/`, so adding a demo reads only that one; a rebuilt Go tool reads them all again. Open
`<out>/report.html` in a browser.

## Watching the duels in game

[`tools/watch_list.py`](../tools/watch_list.py) turns a player's duels into a playlist the HUD plugin plays:

```bash
python -I tools/watch_list.py ../reports/video1.json --player Me --first over --result lost
```

- **Player:** `--player`, a name from the manifest's players or a Steam ID.
- **Filters** (that player's duels, default `any`): `--first accurate|recovering|at_limit|borderline|over|any` (their
  first shot; over includes in the air), `--result won|lost|any`, `--opened yes|no|any` (whether they fired first),
  `--weapons rifle|pistol|smg|sniper|shotgun|machinegun|any`, `--demo NAME` (repeatable).
- **Playback:** `--before`/`--after` seconds around each duel (3 and 2), `--slowmo` speed around the first shot (0.25;
  1 for none), `--pause` after it, `--pov opponent` to watch from the other side.
- **Output:** `<out>/watch/<name>/`, `<name>` from the filters or `--name`:
  - each demo with a chosen duel, as a hard link to the original (a copy where a link can't be made)
  - `<demo>.dem.json`, the playback file, next to it
  - `list.csv`: the duels in playing order, with opponent, weapon, how early and the result (an edit list)
  - `README.txt`

Drag a demo from that folder onto `hud-launcher.exe`. The plugin reads `<demo>.dem.json` when the demo loads (CS Demo
Manager's sequence format, [`sequences.cpp`](../plugin/cs2-server-plugin/sequences.cpp)): `demo_gototick` to each duel,
`spec_mode 1` and `spec_player <slot>`, `demo_timescale` around the shot, `demo_pause` at the end. Original demos never
get a `.json`, so normal playback is unaffected.

The slot is the player's controller entity index at the shot (`slot` in the tables), which CS2's `spec_player` takes.
The ticks are the server's, a few behind the demo's own count; the lead-in covers that. Neither is tried in game yet.

## What it counts

- **Shots:** the game's FireBullets records ([measurement-spec.md](measurement-spec.md), 10), one per trigger pull
  (shotguns: one per pull), the weapon from the record's item definition. Warmup and rounds before the first are left
  out. A demo without any record (none in the corpus) falls back on `weapon_fire` / `m_fLastShotTime`, less clicks on
  an empty magazine (empty before and after), and says so (`shot_source` in `meta.json`).
- **Verdict** (Rule V): `in_air`, `moving` or `accurate` from the record; `at_limit` only by the speed rule, for a shot
  without a record or a landing tick without Extra ([measurement-spec.md](measurement-spec.md), 5 and 11).
- **Recovering** (Rule F): `recovering`, with the cause `landing`, `drew` or `scoped`
  ([measurement-spec.md](measurement-spec.md), 11). It counts against accuracy like `moving`. CS:GO: GOTV demos leave
  a gun picked up from the ground without an owner and its penalty frozen, so a shot with one has no penalty to judge
  by (`shots_frozen_weapon` in `meta.json`, finding 63).
- **Punched** (Rule P, [measurement-spec.md](measurement-spec.md), 12). It doesn't change the verdict.
- **Speed:** the server's horizontal `m_vecVelocity` at the end of the shot's tick (the speed rule, the timing, the
  bands). A shooter who died on the shot's tick: the tick before's state (the dead pawn's flags are cleared).
- **Borderline** (speed rule only): the shooter was on the other side of the line on the tick before. CS2 fires
  between ticks (sub-tick), so speed can't tell the shot's own side; the record settles it, so the charts count a shot
  it judged by its verdict.
- **Snapshot step:** a GOTV demo can hold every other tick (FACEIT's CS:GO demos; `snapshot_ticks` in `meta.json`).
  The report takes "the tick before" as the snapshot before, and timing comes in steps of two ticks (finding 64).
- **Mode:** the limit is the record's mode's, else the tick before's (snipers drop the scope on the tick they fire,
  finding 17); the inaccuracy rows are the record's mode's (0 for the Dual Berettas, whose record mode is the hand).
- **Timing:** accurate or recovering shot: `ms_stopped_before`, how long the player had been under the line. Moving shot:
  `ms_too_early`, how long until under it; `kept_moving` when not within 0.5 s; empty when they died first. No timing
  for `at_limit`, and an at-limit tick doesn't count as under the line. Every tick is judged against one line, the tick
  before the shot's; only the verdict takes the record's mode (finding 49). The HUD takes each tick's own line while
  the gun is in hand and this one after a switch (finding 73); they differ only around a scope change.
- **Speed bands** for shots over the line: `to_walk` (up to 52% of max speed: shift-walking peaks there in every demo,
  as in CS:GO), `fast` (to 95%), `full` (95% and over, where movement inaccuracy peaks), `in_air`. Others:
  `under_line`, `at_limit`.
- **Bursts:** the HUD's rule ([measurement-spec.md](measurement-spec.md), 13). Charts count each burst's first shot
  inside a duel: later shots miss from recoil whatever the speed. First-shot accuracy: `accurate` / (first shots -
  `at_limit` - `borderline` - unknown).
- **Hits:** each gun's `player_hurt` goes to the attacker's latest shot on its tick or up to 2 ticks before, else to one
  the tick after. One that took no health isn't a hit.
- **Targets:** the enemy a shot hurt, else the living enemy nearest the crosshair: within 5°, or the angle 40 units take
  up at close range.
- **Duels:** shots between the same two enemies at most 2 s apart, ended by a kill between them, a death of either, the
  round's end or a 2 s pause. Kept only if one hurt or killed the other (drops smoke spam and shots at walls with
  someone behind). Player `a` fired first. On the first FACEIT demo 100 of 113 kills end a duel; the rest are grenades,
  the knife and the world.
- **On target** (`on_target_ms`): how long the enemy had been within 2° of the crosshair (or the angle 16 units take
  up), unbroken, before the player's first shot of the duel, up to 3 s. 0 is a flick.
- **Response** (`b_response_ms`): how long after `a`'s first shot `b` fired back.

## Tables

Per demo, in `<out>/tables/<group>/` (the group's label in lower case, other characters as `-`):

| File | Rows |
| --- | --- |
| `<demo>.shots.csv` | every gun shot |
| `<demo>.duels.csv` | every duel |
| `<demo>.players.csv` | every player |
| `<demo>.deaths.csv` | every death |
| `<demo>.utility.csv` | every grenade thrown |
| `<demo>.rounds.csv` | every round |
| `<demo>.damage.csv` | every hurt |
| `<demo>.meta.json` | the demo and its checks |

`shots.csv`, in column order:

| Group | Columns |
| --- | --- |
| Shot | `demo`, `map`, `round`, `tick`, `round_time_s` (since the freeze time ended), `after_round_end` |
| Shooter | `steamid`, `name`, `slot`, `team` |
| Gun | `weapon`, `category`, `scoped`, `max_speed`, `threshold` (the line) |
| Movement | `speed`, `speed_ratio` (speed / max speed), `band`, `on_ground`, `ducking`, `walking` |
| Verdict | `verdict`, `borderline`, `ms_stopped_before`, `ms_too_early`, `kept_moving` |
| Burst | `burst`, `burst_shot` (1 for a burst's first), `ms_since_previous_shot`, `accuracy_penalty` (the weapon's `m_fAccuracyPenalty` after the shot) |
| Target | `target_steamid`, `target_name`, `target_spotted`, `target_angle_deg`, `target_distance_units`, `target_distance_m` (an inch per unit) |
| Hit | `hit`, `hit_steamid`, `damage`, `hitgroup`, `kill`, `headshot`, `duel` |
| Record (Rule V) | `verdict_source` (`fb`: the record; `speed`: the speed rule), `game_inaccuracy` and `game_spread` (the record's, exact float), `game_extra` (1 with matchmaking's Extra), `game_move_term` (Extra's, or worked out; can be a few 1e-9 negative), `penalty_before` (`m_fAccuracyPenalty` of the tick before), `penalty_used` (what the shot was fired with) |
| Rule F | `recovered` (accurate burst first shots: 1 when the penalty was down to a tenth of a shot's, 0 not), `cause` and `ms_since_cause` (recovering shots) |
| Rule P | `hit_punch_deg`, `cone_deg`, `punched` (empty without punch fields: demos before July 2025) |
| | `died`: the shooter died on the shot's tick |
| Punch times | punched shots, ms after the hit: `punch_shot_ms` (the shot), `punch_too_early_ms` (how much sooner it was fired than the punch came within the cone: the panel's "clean in 60 ms"), `punch_gone_ms` (when the punch read 0: the end of the panel's strip) |

`duels.csv`:

| Group | Columns |
| --- | --- |
| Duel | `demo`, `map`, `round`, `duel`, `start_tick`, `end_tick`, `duration_ms`, `same_tick` (both fired first on one tick) |
| Each side, `a_` then `b_` | `steamid`, `name`, `slot`, `first_shot_tick`, `first_weapon`, `first_category`, `first_verdict`, `first_borderline`, `first_band`, `first_speed_ratio`, `first_ms_too_early`, `first_kept_moving`, `first_hit`, `on_target_ms`, `response_ms` (`b_` only), `shots`, `hits`, `damage`, `first_verdict_source`, `first_punched` |
| End | `winner` (`a`, `b` or empty), `ended` (`kill`, `other_death`, `round_end`, `timeout`), `kill_weapon`, `kill_headshot`, `distance_m` |

`players.csv`: `demo`, `steamid`, `name`, `last_team`, `slot`, `ticks_alive`, `kills`, `deaths`, `shots`, `shots_hit`.

`deaths.csv` (CS2 demos; [`deaths.go`](../tools/shotreport/deaths.go)), every death in the match, the killer's
columns empty for the world:

| Group | Columns |
| --- | --- |
| Death | `demo`, `map`, `round`, `tick`, `round_time_s`, `after_round_end` |
| Each side, `victim_` then `killer_` | `steamid`, `name`, `slot`, `team`, `place` (the map's place name, `m_szLastPlaceName`), `x`, `y`, `z` |
| Kill | `distance_m`, `weapon`, `headshot`, `enemy_kill` (not a suicide, the world or a teammate) |
| Trade | `opening` (the round's first death, from its newest start), `traded` (a teammate of the victim killed the killer within 5 s; not by the victim's own grenade), `traded_by_steamid`, `trade_ms` |
| Contact | in the 1 s before the death, the victim's side only: `victim_shots_at_killer` (shot target), `victim_damage_to_killer`, `victim_min_angle_deg` (crosshair to the killer, smallest), `contact` (any shot or damage, or the killer within the on-target tolerance) |
| Assist | `assister_steamid`, `assisted_flash` (the game's own) |
| Utility | `victim_unused_grenades` and `victim_unused_grenade_value` (price): grenades the victim still held on their last tick alive, both flashes of a pair counted (format 15) |
| State | on the victim's last tick alive: `victim_teammates_alive`, `victim_enemies_alive` (the victim not counted), `nearest_teammate_units` (feet to feet; empty with none alive), `victim_item` and `victim_item_class` (`gun`, `knife`, `grenade`, `c4`, `other`), `victim_reloading` (the weapon's `m_bInReload`) |
| Sight | at the kill: `penetrated` (objects the bullet went through), `through_smoke`, `victim_eye_x/y/z` and `killer_eye_x/y/z` (for `tools/los_check.py`) |

Contact stands in for line of sight. Not checked by hand yet: a wallbang or a spray into smoke counts as contact, an
enemy seen but never aimed at does not. [`tools/death_check.py`](../tools/death_check.py) makes the check: `make
<manifest> --player NAME` writes a watch list of 50 deaths (half each way) and a sheet to fill in (could the victim see
the killer?), `score <manifest>` gives the match rate.

`utility.csv` (CS2 demos; [`utility.go`](../tools/shotreport/utility.go)), every grenade thrown in play:

| Group | Columns |
| --- | --- |
| Throw | `demo`, `map`, `round`, `tick`, `round_time_s`, `after_round_end`, `thrower_steamid`, `thrower_name`, `thrower_team`, `kind` (`flash`, `he`, `smoke`, `molotov`, `incendiary`, `decoy`), `throw_place`, `throw_x`, `throw_y`, `throw_z` |
| Detonation | `went_off` (0: thrown as the round ended, or never linked), `air_ms`, `land_x`, `land_y`, `land_z` |
| Flash | `enemies_flashed` and `teammates_flashed` (blinded 1 s or more; the thrower not a teammate), `enemy_blind_s`, `team_blind_s`, `self_blind_s` (every flash summed) |
| Damage | `enemy_damage`, `team_damage` (health taken), `enemy_kills`, `team_kills`: an HE's within 2 ticks of it going off, a fire's within 8 s, each going to the thrower's latest of that kind |
| Blind | `blind_kills` (flashes): enemies killed by the thrower's team while still blind from it (each enemy's flash that blinds longest) |

`rounds.csv` (CS2 demos; [`rounds.go`](../tools/shotreport/rounds.go)), every round: `demo`, `map`, `round`,
`start_tick` (freeze time end), `end_tick` and `winner` (`T`, `CT`; empty without a round end), `t_equipment_value`
and `ct_equipment_value` (each side's `m_unFreezetimeEndEquipmentValue` summed), `t_steamids` and `ct_steamids`
(space-separated). A round number started again keeps only its newer start: FACEIT's knife round shares round 1 with
the pistol round, so rows of other tables with that round and a tick before `start_tick` are from the knife round.
`meta.json`'s `death_checks`: `restarted_rounds`, and `death_grenades_lost` (deaths whose inventory at the kill held
fewer grenades than on the last tick alive).

`damage.csv` (CS2 demos; [`damage.go`](../tools/shotreport/damage.go)), every `player_hurt` in play, any weapon:
`demo`, `round`, `tick`, `after_round_end`, `attacker_steamid` and `attacker_team` (empty for the world),
`victim_steamid`, `victim_team`, `weapon`, `health_damage` (health taken, so at most what was left), `armor_damage`,
`health_left`. Apart from the shots' hits, which hold gun damage only.

`meta.json`'s `grenade_checks`: HE and fire damage in play, and how much of it no grenade took (`damage_unmatched`;
1 to 9 points of 680 to 1500 per demo on the 7 FACEIT demos of the first run).

`meta.json`:

- The demo: `format_version`, `weapon_data`, `game`, `demo`, `map`, `server`, `tick_rate`, `snapshot_ticks`,
  `last_tick`, `truncated`, `rounds`, `players`, `shots`, `shot_source`, `duels`.
- `diagnostics`, among them `hurt_minus_shot_ticks` (hurts by their tick less their shot's, −1 to 2; all 0 on the
  report's 15 demos), `hurts_without_shot`, `shots_without_sample`, `sniper_scope_flips`, `walk_speed_peak_percent`
  (most common speed while shift-walking, as a share of max speed) and `hits_on_spotted_enemy`.
- `shot_checks`: the records (`fire_bullets`, outside the match, without a shooter or gun, fired on the tick the
  shooter died, `fire_bullets_mode_changed`: scoped in on the shot's own tick) against the `weapon_fire` source
  (`weapon_fire_dry`: empty-magazine clicks, left out; `both_sources`, `weapon_fire_only`, `fire_bullets_only`:
  death-tick shots and Glock burst bullets), the verdicts by source, the recovering causes and the punched shots.

Combined, in `<out>`: `first_shots.csv` (first shots of bursts inside duels) and `duels.csv`, with a `group` column;
`summary_rows.csv` and `summary_players.csv`, the numbers behind every chart for each weapon filter.

## Checks

- **Tests:** `go test` in `tools/shotreport` (Go analysis), [`tools/test_shot_report.py`](../tools/test_shot_report.py)
  (counting), [`tools/test_watch_list.py`](../tools/test_watch_list.py) (watch lists).
- **Same rules as the HUD:** written twice, C++ for the HUD and Go for the report.
  [`tools/test_rules_in_sync.py`](../tools/test_rules_in_sync.py) fails in CI when the line, the slack, the burst gap,
  the 0.5 s wait, the record rules' constants or any row of the two weapon tables differ.
- **Against the game's records and the HUD:** findings 40 to 42.

## Known gaps

- **No line of sight:** demos carry no map geometry. Hence duels need damage, and on-target time counts holding an
  angle on someone walking up behind cover.
- **The radar's spotted flag is unreliable:** a third of the hits in the first test demo landed on enemies it never
  marked as spotted by the shooter. In the tables (`target_spotted`), not used.
- **Sub-tick:** speeds are per 15.6 ms tick. The record settles the side for every shot it judges; only shots without
  one (19 landing ticks in the corpus) still have a borderline or at-limit bucket.
- **The HUD's rule limits:** a hit inside the shot's own tick (Rule P) and a crouched shot just above the standing floor
  (Rule F), [measurement-spec.md](measurement-spec.md), 11 and 12.
- **Old demos** (protocol before 14089, before 28 July 2025) have no networked velocity; demoinfocs derives it from
  positions. Untested here.
