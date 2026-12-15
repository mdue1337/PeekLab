package main

import (
	"slices"
	"strconv"
	"strings"

	common "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs/common"
)

// The rounds table (docs/shot-report.md): per round the winner, and per side the players and their equipment value
// at the end of the freeze time. CS2 demos only.
type roundRow struct {
	round, startTick, endTick int // endTick 0: no round end seen
	winner                    int // 2 T, 3 CT, 0 none seen
	value                     [4]int
	players                   [4][]int // track indexes, by side
}

// The victim's state on their last tick alive: a dead player's inventory can be empty.
type aliveState struct {
	tick           int
	item, class    string
	reloading      bool
	grenades, cost int
}

func itemClass(e *common.Equipment) string {
	switch {
	case e == nil:
		return ""
	case isGunEquipment(e):
		return "gun"
	case e.Type == common.EqKnife:
		return "knife"
	case e.Type == common.EqBomb:
		return "c4"
	case e.Class() == common.EqClassGrenade:
		return "grenade"
	}
	return "other"
}

func (c *collector) noteAlive(index, tick int, p *common.Player) {
	active := p.ActiveWeapon()
	s := aliveState{tick: tick, class: itemClass(active)}
	if active != nil {
		s.item = active.Type.String()
		// The weapon's own flag: the parser's IsReloading clears after about a third of the reload (finding 76).
		v, _ := intProperty(active.Entity, "m_bInReload")
		s.reloading = v == 1
	}
	s.grenades, s.cost = unusedUtility(p)
	c.lastAlive[index] = s
	if team := int(p.Team); team == 2 || team == 3 {
		c.roundTeam[index] = team
		c.roundValue[index] = p.EquipmentValueFreezeTimeEnd()
	}
}

func (c *collector) openRound(round, tick int) {
	c.closeRound(0, 0)
	c.roundOpen, c.roundTeam, c.roundValue = true, map[int]int{}, map[int]int{}
	// A round number seen again was restarted: FACEIT's knife round shares round 1 with the pistol round. The newer
	// start wins; Python drops rows before it.
	if slices.ContainsFunc(c.data.roundRows, func(r roundRow) bool { return r.round == round }) {
		c.data.diag.restartedRounds++
	}
	c.data.roundRows = slices.DeleteFunc(c.data.roundRows, func(r roundRow) bool { return r.round == round })
	c.data.roundRows = append(c.data.roundRows, roundRow{round: round, startTick: tick})
}

func (c *collector) closeRound(endTick, winner int) {
	if !c.roundOpen {
		return
	}
	c.roundOpen = false
	row := &c.data.roundRows[len(c.data.roundRows)-1]
	row.endTick, row.winner = endTick, winner
	for index, team := range c.roundTeam {
		row.value[team] += c.roundValue[index]
		row.players[team] = append(row.players[team], index)
	}
}

func roundPlayers(r *result, players []int) string {
	ids := make([]string, len(players))
	for k, index := range players {
		ids[k] = strconv.FormatUint(r.data.tracks[index].steamID, 10)
	}
	slices.Sort(ids)
	return strings.Join(ids, " ")
}

type roundOut struct {
	roundRow
	r *result
}

var roundColumns = []column[roundOut]{
	{"demo", func(o roundOut) string { return demoName(o.r.data.path) }},
	{"map", func(o roundOut) string { return o.r.data.mapName }},
	{"round", func(o roundOut) string { return strconv.Itoa(o.round) }},
	{"start_tick", func(o roundOut) string { return strconv.Itoa(o.startTick) }},
	{"end_tick", func(o roundOut) string { return when(o.endTick > 0, strconv.Itoa(o.endTick)) }},
	{"winner", func(o roundOut) string { return when(o.winner > 0, teamName(o.winner)) }},
	{"t_equipment_value", func(o roundOut) string { return strconv.Itoa(o.value[2]) }},
	{"ct_equipment_value", func(o roundOut) string { return strconv.Itoa(o.value[3]) }},
	{"t_steamids", func(o roundOut) string { return roundPlayers(o.r, o.players[2]) }},
	{"ct_steamids", func(o roundOut) string { return roundPlayers(o.r, o.players[3]) }},
}

func writeRounds(path string, r *result) error {
	rows := make([]roundOut, len(r.data.roundRows))
	for k, row := range r.data.roundRows {
		rows[k] = roundOut{row, r}
	}
	return writeTable(path, roundColumns, rows)
}
