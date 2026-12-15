package main

import "testing"

// Players 0 and 2 are T, 1 and 3 CT. Player 1 looks at player 0 (yaw 180 from x=1000) from tick 50; player 3 never
// looks at anyone.
func deathsResult() *result {
	tracks := make([]*track, 4)
	for p := range tracks {
		tracks[p] = &track{steamID: uint64(p + 1)}
		for tick := 0; tick <= 700; tick++ {
			s := sample{tick: tick, team: 2 + p%2, eye: [3]float32{float32(1000 * (p % 2)), float32(300 * (p / 2)), 64}}
			if p == 1 && tick >= 50 {
				s.yaw = 180
			}
			if p == 3 {
				s.yaw = 90
			}
			tracks[p].samples = append(tracks[p].samples, s)
		}
	}
	deaths := []death{
		{tick: 100, round: 1, killer: 0, victim: 1, killerTeam: 2, victimTeam: 3}, // looked at the killer: contact
		{tick: 300, round: 1, killer: 0, victim: 3, killerTeam: 2, victimTeam: 3}, // never looked: no contact
		{tick: 400, round: 1, killer: 1, victim: 0, killerTeam: 3, victimTeam: 2}, // killer 0 dies 100 ticks later
		{tick: 500, round: 2, killer: 2, victim: 2, killerTeam: 2, victimTeam: 2}, // suicide opens round 2
		{tick: 600, round: 2, killer: 0, victim: 3, killerTeam: 2, victimTeam: 3, afterRoundEnd: true},
	}
	shots := []*shot{{tick: 290, player: 3, target: 2}}
	data := &demoData{tickRate: 64, tracks: tracks, deaths: deaths, shots: shots}
	return &result{data: data, tm: tm64}
}

func TestDeaths(t *testing.T) {
	rows := analyzeDeaths(deathsResult())
	if !rows[0].opening || rows[1].opening || !rows[3].opening || rows[4].opening {
		t.Errorf("opening: %v %v %v %v %v", rows[0].opening, rows[1].opening, rows[2].opening, rows[3].opening,
			rows[4].opening)
	}
	if !rows[0].aimed || !rows[0].contact() || rows[0].minAngle > 1 {
		t.Errorf("looked at the killer: aimed %v, %.1f°", rows[0].aimed, rows[0].minAngle)
	}
	if rows[1].contact() || rows[1].shotsAtKiller != 0 {
		t.Errorf("shot at someone else, never looked at the killer: contact %v", rows[1].contact())
	}
	if rows[1].tradedBy != 1 || rows[1].tradeTicks != 100 {
		t.Errorf("player 1 killed the killer 100 ticks later: traded by %d after %d", rows[1].tradedBy,
			rows[1].tradeTicks)
	}
	if rows[0].tradedBy != -1 {
		t.Errorf("the victim killing their own killer (a grenade after death) isn't a trade: %d", rows[0].tradedBy)
	}
	if rows[2].tradedBy != -1 || rows[3].enemyKill() || rows[3].contact() {
		t.Errorf("no trade or contact: %+v / %+v", rows[2], rows[3])
	}
}

func TestDeathsAlive(t *testing.T) {
	r := deathsResult()
	r.data.deaths[0].lastAlive = aliveState{tick: 99}
	rows := analyzeDeaths(r)
	if d := rows[0]; d.teammatesAlive != 1 || d.enemiesAlive != 2 || d.nearestTeammate != 300 {
		t.Errorf("victim 1: teammates %d, enemies %d, nearest %.0f; want 1, 2, 300", d.teammatesAlive, d.enemiesAlive,
			d.nearestTeammate)
	}
	if d := rows[1]; d.teammatesAlive != 0 || d.nearestTeammate != -1 {
		t.Errorf("no last tick alive: teammates %d, nearest %.0f", d.teammatesAlive, d.nearestTeammate)
	}
}

// FACEIT's knife round shares round 1 with the pistol round: its deaths can't open round 1.
func TestOpeningAfterRestart(t *testing.T) {
	r := deathsResult()
	r.data.roundRows = []roundRow{{round: 1, startTick: 200}}
	rows := analyzeDeaths(r)
	if rows[0].opening || !rows[1].opening || rows[2].opening {
		t.Errorf("opening: %v %v %v, want the first death from tick 200", rows[0].opening, rows[1].opening,
			rows[2].opening)
	}
}
