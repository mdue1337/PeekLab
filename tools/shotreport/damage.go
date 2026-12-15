package main

import (
	"strconv"

	demoinfocs "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs"
	events "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs/events"
)

// The damage table (docs/shot-report.md): every player_hurt in play, any weapon, for ADR and damage taken. Kept apart
// from data.hurts, which matchHits gives to shots and so holds gun damage only. CS2 demos only.
type damage struct {
	tick, round               int
	afterRoundEnd             bool
	attacker, victim          int // attacker -1: the world
	attackerTeam, victimTeam  int
	weapon                    string
	health, armor, healthLeft int
}

func (c *collector) registerDamage(parser *demoinfocs.Parser) {
	parser.RegisterEventHandler(func(e events.PlayerHurt) {
		if c.round == 0 || parser.GameState().IsWarmupPeriod() || e.Player == nil {
			return
		}
		victim := c.trackOf(e.Player)
		if victim < 0 {
			return
		}
		d := damage{tick: parser.GameState().IngameTick(), round: c.round, afterRoundEnd: c.afterRoundEnd,
			attacker: c.trackOf(e.Attacker), victim: victim, victimTeam: int(e.Player.Team),
			health: e.HealthDamageTaken, armor: e.ArmorDamageTaken, healthLeft: e.Health}
		if e.Attacker != nil {
			d.attackerTeam = int(e.Attacker.Team)
		}
		if e.Weapon != nil {
			d.weapon = e.Weapon.Type.String()
		}
		c.data.damages = append(c.data.damages, d)
	})
}

type damageRow struct {
	damage
	r *result
}

var damageColumns = []column[damageRow]{
	{"demo", func(d damageRow) string { return demoName(d.r.data.path) }},
	{"round", func(d damageRow) string { return strconv.Itoa(d.round) }},
	{"tick", func(d damageRow) string { return strconv.Itoa(d.tick) }},
	{"after_round_end", func(d damageRow) string { return flag01(d.afterRoundEnd) }},
	{"attacker_steamid", func(d damageRow) string { return deathSteamID(d.r, d.attacker) }},
	{"attacker_team", func(d damageRow) string { return when(d.attacker >= 0, teamName(d.attackerTeam)) }},
	{"victim_steamid", func(d damageRow) string { return deathSteamID(d.r, d.victim) }},
	{"victim_team", func(d damageRow) string { return teamName(d.victimTeam) }},
	{"weapon", func(d damageRow) string { return d.weapon }},
	{"health_damage", func(d damageRow) string { return strconv.Itoa(d.health) }},
	{"armor_damage", func(d damageRow) string { return strconv.Itoa(d.armor) }},
	{"health_left", func(d damageRow) string { return strconv.Itoa(d.healthLeft) }},
}

func writeDamage(path string, r *result) error {
	rows := make([]damageRow, len(r.data.damages))
	for i, d := range r.data.damages {
		rows[i] = damageRow{d, r}
	}
	return writeTable(path, damageColumns, rows)
}
