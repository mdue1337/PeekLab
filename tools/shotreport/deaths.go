package main

import (
	"math"
	"slices"
	"strconv"
)

// The deaths table (docs/shot-report.md): opening deaths, trades, and contact, which stands in for line of sight
// (demos carry no map geometry).
const (
	tradeSeconds   = 5.0 // a teammate killing the killer this soon after the death trades it
	contactSeconds = 1.0 // the window before a death in which the victim's contact with the killer is looked for
)

type deathRow struct {
	death
	r          *result
	opening    bool
	tradedBy   int // the teammate who killed the killer within tradeSeconds, or -1
	tradeTicks int
	// Contact, the victim's side only: the killer's side is the kill itself. Aimed: the killer within the on-target
	// tolerance (2°, as on_target_ms) on some tick of the window.
	shotsAtKiller int
	damageKiller  int
	minAngle      float64 // the victim's crosshair to the killer, smallest over the window; -1 without samples
	aimed         bool
}

func (d deathRow) enemyKill() bool {
	return d.killer >= 0 && d.killer != d.victim && d.killerTeam != d.victimTeam
}

func (d deathRow) contact() bool {
	return d.shotsAtKiller > 0 || d.damageKiller > 0 || d.aimed
}

// analyzeDeaths needs data.deaths and data.shots sorted by tick, and the shots' targets picked (analyze does both).
func analyzeDeaths(r *result) []deathRow {
	data := r.data
	trade := int(math.Round(tradeSeconds * r.tm.tickRate))
	window := int(math.Round(contactSeconds * r.tm.tickRate))
	opened := map[int]bool{}
	rows := make([]deathRow, len(data.deaths))
	for i, d := range data.deaths {
		row := deathRow{death: d, r: r, tradedBy: -1, minAngle: -1}
		if !d.afterRoundEnd && !opened[d.round] {
			row.opening, opened[d.round] = true, true
		}
		if row.enemyKill() {
			for _, later := range data.deaths[i+1:] {
				if later.tick > d.tick+trade || later.round != d.round {
					break
				}
				// The victim's own grenade can still kill: that isn't a trade.
				if later.victim == d.killer && later.killer >= 0 && later.killer != d.victim &&
					later.killerTeam == d.victimTeam {
					row.tradedBy, row.tradeTicks = later.killer, later.tick-d.tick
					break
				}
			}
			contact(&row, data, window)
		}
		rows[i] = row
	}
	return rows
}

func contact(row *deathRow, data *demoData, window int) {
	from := row.tick - window
	for _, sh := range data.shots {
		if sh.tick > row.tick {
			break
		}
		if sh.tick >= from && sh.player == row.victim && sh.target == row.killer {
			row.shotsAtKiller++
		}
	}
	for _, h := range data.hurts {
		if h.tick >= from && h.tick <= row.tick && h.attacker == row.victim && h.victim == row.killer {
			row.damageKiller += h.damage
		}
	}
	victim, killer := data.tracks[row.victim], data.tracks[row.killer]
	for i := max(victim.at(from), 0); i < len(victim.samples) && victim.samples[i].tick <= row.tick; i++ {
		s := victim.samples[i]
		if s.tick < from {
			continue
		}
		j := killer.at(s.tick)
		if j < 0 || killer.samples[j].tick != s.tick {
			continue
		}
		angle, distance := aimAt(s.eyes(), s.view(), killer.samples[j])
		if row.minAngle < 0 || angle < row.minAngle {
			row.minAngle = angle
		}
		if angle <= onTargetTolerance(distance) {
			row.aimed = true
		}
	}
}

func deathPlayer(r *result, index int) *track {
	if index < 0 {
		return nil
	}
	return r.data.tracks[index]
}

func deathSteamID(r *result, index int) string {
	if t := deathPlayer(r, index); t != nil {
		return strconv.FormatUint(t.steamID, 10)
	}
	return ""
}

func deathName(r *result, index int) string {
	if t := deathPlayer(r, index); t != nil {
		return t.name
	}
	return ""
}

func deathSlot(r *result, index int) string {
	if t := deathPlayer(r, index); t != nil {
		return strconv.Itoa(t.slot)
	}
	return ""
}

func posColumns[T any](prefix string, pos func(T) ([3]float64, bool)) []column[T] {
	columns := make([]column[T], 3)
	for k, axis := range []string{"x", "y", "z"} {
		columns[k] = column[T]{prefix + axis, func(d T) string {
			p, ok := pos(d)
			return when(ok, num(p[k], 0))
		}}
	}
	return columns
}

var deathColumns = slices.Concat(
	[]column[deathRow]{
		{"demo", func(d deathRow) string { return demoName(d.r.data.path) }},
		{"map", func(d deathRow) string { return d.r.data.mapName }},
		{"round", func(d deathRow) string { return strconv.Itoa(d.round) }},
		{"tick", func(d deathRow) string { return strconv.Itoa(d.tick) }},
		{"round_time_s", func(d deathRow) string { return num(float64(d.roundTicks)/d.r.tm.tickRate, 2) }},
		{"after_round_end", func(d deathRow) string { return flag01(d.afterRoundEnd) }},
		{"victim_steamid", func(d deathRow) string { return deathSteamID(d.r, d.victim) }},
		{"victim_name", func(d deathRow) string { return deathName(d.r, d.victim) }},
		{"victim_slot", func(d deathRow) string { return deathSlot(d.r, d.victim) }},
		{"victim_team", func(d deathRow) string { return teamName(d.victimTeam) }},
		{"victim_place", func(d deathRow) string { return d.victimPlace }},
	},
	posColumns("victim_", func(d deathRow) ([3]float64, bool) { return d.victimPos, true }),
	[]column[deathRow]{
		{"killer_steamid", func(d deathRow) string { return deathSteamID(d.r, d.killer) }},
		{"killer_name", func(d deathRow) string { return deathName(d.r, d.killer) }},
		{"killer_slot", func(d deathRow) string { return deathSlot(d.r, d.killer) }},
		{"killer_team", func(d deathRow) string { return when(d.killer >= 0, teamName(d.killerTeam)) }},
		{"killer_place", func(d deathRow) string { return d.killerPlace }},
	},
	posColumns("killer_", func(d deathRow) ([3]float64, bool) { return d.killerPos, d.killer >= 0 }),
	[]column[deathRow]{
		{"distance_m", func(d deathRow) string {
			if d.killer < 0 {
				return ""
			}
			dx, dy, dz := d.killerPos[0]-d.victimPos[0], d.killerPos[1]-d.victimPos[1], d.killerPos[2]-d.victimPos[2]
			return num(math.Sqrt(dx*dx+dy*dy+dz*dz)*0.0254, 1)
		}},
		{"weapon", func(d deathRow) string { return d.weapon }},
		{"headshot", func(d deathRow) string { return flag01(d.headshot) }},
		{"enemy_kill", func(d deathRow) string { return flag01(d.enemyKill()) }},
		{"opening", func(d deathRow) string { return flag01(d.opening) }},
		{"traded", func(d deathRow) string { return when(d.enemyKill(), flag01(d.tradedBy >= 0)) }},
		{"traded_by_steamid", func(d deathRow) string { return deathSteamID(d.r, d.tradedBy) }},
		{"trade_ms", func(d deathRow) string { return when(d.tradedBy >= 0, num(d.r.tm.ms(d.tradeTicks), 0)) }},
		{"contact", func(d deathRow) string { return when(d.enemyKill(), flag01(d.contact())) }},
		{"victim_shots_at_killer", func(d deathRow) string { return when(d.enemyKill(), strconv.Itoa(d.shotsAtKiller)) }},
		{"victim_damage_to_killer", func(d deathRow) string { return when(d.enemyKill(), strconv.Itoa(d.damageKiller)) }},
		{"victim_min_angle_deg", func(d deathRow) string { return when(d.minAngle >= 0, num(d.minAngle, 1)) }},
		{"victim_unused_grenades", func(d deathRow) string { return strconv.Itoa(d.unusedGrenades) }},
		{"victim_unused_grenade_value", func(d deathRow) string { return strconv.Itoa(d.unusedValue) }},
	},
)

func writeDeaths(path string, r *result) error {
	return writeTable(path, deathColumns, analyzeDeaths(r))
}
