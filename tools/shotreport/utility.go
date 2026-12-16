package main

import (
	"slices"
	"strconv"
	"time"

	demoinfocs "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs"
	common "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs/common"
	events "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs/events"
)

// The utility table (docs/shot-report.md): every grenade thrown, where it went off and what it did.
const (
	heHurtTicks     = 2   // an HE's damage arrives on its detonation tick; a little slack
	fireHurtSeconds = 8.0 // a molotov or incendiary burns about 7 s
	// Counted as flashed from this long: a glance at a flash blinds for a fraction of a second. The blind seconds
	// columns sum every flash.
	flashedSeconds = 1.0
)

type grenade struct {
	tick, round, roundTicks int
	afterRoundEnd           bool
	thrower, team           int
	kind                    string
	throwPlace              string
	throwPos                [3]float64
	detonateTick            int // 0 when it never went off (thrown as the round ended, or the record was lost)
	landPos                 [3]float64

	enemiesFlashed, teammatesFlashed int
	enemyBlind, teamBlind, selfBlind time.Duration
	enemyDamage, teamDamage          int
	enemyKills, teamKills            int
	blindKills                       int // enemies killed by the thrower's team while still blind from it
}

func grenadeKind(t common.EquipmentType) string {
	switch t {
	case common.EqFlash:
		return "flash"
	case common.EqHE:
		return "he"
	case common.EqSmoke:
		return "smoke"
	case common.EqMolotov:
		return "molotov"
	case common.EqIncendiary:
		return "incendiary"
	case common.EqDecoy:
		return "decoy"
	}
	return ""
}

// Prices for unused utility at death.
var grenadePrice = map[common.EquipmentType]int{
	common.EqFlash: 200, common.EqHE: 300, common.EqSmoke: 300, common.EqMolotov: 400, common.EqIncendiary: 500,
	common.EqDecoy: 50,
}

// unusedUtility counts the grenades a player holds and their price.
func unusedUtility(p *common.Player) (count, value int) {
	return countUtility(p.Weapons(), int(p.FlashbangCount()))
}

// countUtility counts grenades from inventory entities. Two flashes share one entity: flashes is the pawn's flash
// ammo, which counts them both.
func countUtility(weapons []*common.Equipment, flashes int) (count, value int) {
	for _, w := range weapons {
		if w != nil && w.Class() == common.EqClassGrenade {
			n := 1
			if w.Type == common.EqFlash && flashes > 1 {
				n = flashes
			}
			count += n
			value += n * grenadePrice[w.Type]
		}
	}
	return count, value
}

func (c *collector) registerUtility(parser *demoinfocs.Parser) {
	byProjectile := map[common.UniqueID]int{}
	// The thrower's latest grenade of each kind ("he" or "fire") that went off, for its damage.
	type offKey struct {
		thrower int
		kind    string
	}
	lastOff := map[offKey]int{}
	inPlay := func() bool { return c.round > 0 && !parser.GameState().IsWarmupPeriod() }
	find := func(p *common.GrenadeProjectile) int {
		if p == nil {
			return -1
		}
		if i, ok := byProjectile[p.UniqueID()]; ok {
			return i
		}
		return -1
	}
	fire := func(kind string) bool { return kind == "molotov" || kind == "incendiary" }
	// Each enemy's latest flash from a thrower: the grenade and the tick its blindness ends.
	type blindness struct{ grenade, until int }
	blinded := map[int]blindness{}

	parser.RegisterEventHandler(func(e events.GrenadeProjectileThrow) {
		p := e.Projectile
		if !inPlay() || p == nil || p.WeaponInstance == nil || grenadeKind(p.WeaponInstance.Type) == "" {
			return
		}
		thrower := c.trackOf(p.Thrower)
		if thrower < 0 {
			return
		}
		tick := parser.GameState().IngameTick()
		byProjectile[p.UniqueID()] = len(c.data.grenades)
		c.data.grenades = append(c.data.grenades, grenade{
			tick: tick, round: c.round, roundTicks: tick - c.roundStartTick, afterRoundEnd: c.afterRoundEnd,
			thrower: thrower, team: int(p.Thrower.Team), kind: grenadeKind(p.WeaponInstance.Type),
			throwPlace: p.Thrower.LastPlaceName(), throwPos: vec(p.Thrower.Position()),
		})
	})

	wentOff := func(p *common.GrenadeProjectile, pos [3]float64) {
		i := find(p)
		if i < 0 || c.data.grenades[i].detonateTick != 0 {
			return
		}
		g := &c.data.grenades[i]
		g.detonateTick, g.landPos = parser.GameState().IngameTick(), pos
		kind := g.kind
		if fire(kind) {
			kind = "fire"
		}
		lastOff[offKey{g.thrower, kind}] = i
	}
	parser.RegisterEventHandler(func(e events.GrenadeEventIf) {
		switch e.(type) {
		case events.HeExplode, events.FlashExplode, events.SmokeStart, events.DecoyStart:
			b := e.Base()
			wentOff(b.Projectile, vec(b.Position))
		}
	})
	parser.RegisterEventHandler(func(e events.InfernoStart) {
		if e.Projectile != nil {
			wentOff(e.Projectile, vec(e.Projectile.Position()))
		}
	})

	parser.RegisterEventHandler(func(e events.PlayerFlashed) {
		i := find(e.Projectile)
		if !inPlay() || i < 0 || e.Player == nil {
			return
		}
		g := &c.data.grenades[i]
		blind := e.FlashDuration()
		long := btoi(blind.Seconds() >= flashedSeconds)
		switch {
		case c.trackOf(e.Player) == g.thrower:
			g.selfBlind += blind
		case int(e.Player.Team) == g.team:
			g.teammatesFlashed += long
			g.teamBlind += blind
		default:
			g.enemiesFlashed += long
			g.enemyBlind += blind
			until := parser.GameState().IngameTick() + int(blind.Seconds()*parser.TickRate())
			if b, ok := blinded[c.trackOf(e.Player)]; !ok || until > b.until {
				blinded[c.trackOf(e.Player)] = blindness{i, until}
			}
		}
	})

	parser.RegisterEventHandler(func(e events.Kill) {
		b, ok := blinded[c.trackOf(e.Victim)]
		if !inPlay() || !ok || e.Killer == nil || parser.GameState().IngameTick() > b.until {
			return
		}
		if g := &c.data.grenades[b.grenade]; int(e.Killer.Team) == g.team && int(e.Victim.Team) != g.team {
			g.blindKills++
		}
	})

	parser.RegisterEventHandler(func(e events.PlayerHurt) {
		if !inPlay() || e.Weapon == nil || e.Player == nil {
			return
		}
		kind := grenadeKind(e.Weapon.Type)
		window := heHurtTicks
		switch {
		case kind == "he":
		case fire(kind):
			kind, window = "fire", int(fireHurtSeconds*parser.TickRate())
		default:
			return
		}
		c.data.diag.grenadeDamage += e.HealthDamageTaken
		attacker := c.trackOf(e.Attacker)
		i, ok := lastOff[offKey{attacker, kind}]
		if attacker < 0 || !ok || parser.GameState().IngameTick()-c.data.grenades[i].detonateTick > window {
			c.data.diag.grenadeDamageUnmatched += e.HealthDamageTaken
			return
		}
		g := &c.data.grenades[i]
		killed := e.Health == 0
		if int(e.Player.Team) == g.team {
			g.teamDamage += e.HealthDamageTaken
			g.teamKills += btoi(killed && e.Player != e.Attacker)
		} else {
			g.enemyDamage += e.HealthDamageTaken
			g.enemyKills += btoi(killed)
		}
	})
}

func btoi(b bool) int {
	if b {
		return 1
	}
	return 0
}

type grenadeRow struct {
	*grenade
	r *result
}

var grenadeColumns = slices.Concat(
	[]column[grenadeRow]{
		{"demo", func(g grenadeRow) string { return demoName(g.r.data.path) }},
		{"map", func(g grenadeRow) string { return g.r.data.mapName }},
		{"round", func(g grenadeRow) string { return strconv.Itoa(g.round) }},
		{"tick", func(g grenadeRow) string { return strconv.Itoa(g.tick) }},
		{"round_time_s", func(g grenadeRow) string { return num(float64(g.roundTicks)/g.r.tm.tickRate, 2) }},
		{"after_round_end", func(g grenadeRow) string { return flag01(g.afterRoundEnd) }},
		{"thrower_steamid", func(g grenadeRow) string { return deathSteamID(g.r, g.thrower) }},
		{"thrower_name", func(g grenadeRow) string { return deathName(g.r, g.thrower) }},
		{"thrower_team", func(g grenadeRow) string { return teamName(g.team) }},
		{"kind", func(g grenadeRow) string { return g.kind }},
		{"throw_place", func(g grenadeRow) string { return g.throwPlace }},
	},
	posColumns("throw_", func(g grenadeRow) ([3]float64, bool) { return g.throwPos, true }),
	[]column[grenadeRow]{
		{"went_off", func(g grenadeRow) string { return flag01(g.detonateTick != 0) }},
		{"air_ms", func(g grenadeRow) string {
			return when(g.detonateTick != 0, num(g.r.tm.ms(g.detonateTick-g.tick), 0))
		}},
	},
	posColumns("land_", func(g grenadeRow) ([3]float64, bool) { return g.landPos, g.detonateTick != 0 }),
	[]column[grenadeRow]{
		{"enemies_flashed", func(g grenadeRow) string { return strconv.Itoa(g.enemiesFlashed) }},
		{"enemy_blind_s", func(g grenadeRow) string { return num(g.enemyBlind.Seconds(), 2) }},
		{"teammates_flashed", func(g grenadeRow) string { return strconv.Itoa(g.teammatesFlashed) }},
		{"team_blind_s", func(g grenadeRow) string { return num(g.teamBlind.Seconds(), 2) }},
		{"self_blind_s", func(g grenadeRow) string { return num(g.selfBlind.Seconds(), 2) }},
		{"enemy_damage", func(g grenadeRow) string { return strconv.Itoa(g.enemyDamage) }},
		{"team_damage", func(g grenadeRow) string { return strconv.Itoa(g.teamDamage) }},
		{"enemy_kills", func(g grenadeRow) string { return strconv.Itoa(g.enemyKills) }},
		{"team_kills", func(g grenadeRow) string { return strconv.Itoa(g.teamKills) }},
		{"blind_kills", func(g grenadeRow) string { return strconv.Itoa(g.blindKills) }},
	},
)

func writeUtility(path string, r *result) error {
	rows := make([]grenadeRow, len(r.data.grenades))
	for i := range r.data.grenades {
		rows[i] = grenadeRow{&r.data.grenades[i], r}
	}
	return writeTable(path, grenadeColumns, rows)
}
