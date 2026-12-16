package main

import (
	"testing"

	common "github.com/markus-wa/demoinfocs-golang/v6/pkg/demoinfocs/common"
)

func TestUnusedUtility(t *testing.T) {
	p := &common.Player{Inventory: map[int]*common.Equipment{
		1: {Type: common.EqAK47}, 2: {Type: common.EqFlash}, 3: {Type: common.EqSmoke}, 4: {Type: common.EqMolotov},
		5: {Type: common.EqKnife},
	}}
	if count, value := unusedUtility(p); count != 3 || value != 900 {
		t.Errorf("flash, smoke and molotov: %d grenades worth %d", count, value)
	}
	if count, value := unusedUtility(&common.Player{}); count != 0 || value != 0 {
		t.Errorf("empty: %d, %d", count, value)
	}
	two := []*common.Equipment{{Type: common.EqFlash}, {Type: common.EqHE}}
	if count, value := countUtility(two, 2); count != 3 || value != 700 {
		t.Errorf("two flashes on one entity and an HE: %d grenades worth %d", count, value)
	}
}

func TestGrenadeKind(t *testing.T) {
	for typ, want := range map[common.EquipmentType]string{
		common.EqFlash: "flash", common.EqHE: "he", common.EqSmoke: "smoke", common.EqMolotov: "molotov",
		common.EqIncendiary: "incendiary", common.EqDecoy: "decoy", common.EqAK47: "",
	} {
		if got := grenadeKind(typ); got != want {
			t.Errorf("%v: %q, want %q", typ, got, want)
		}
	}
}

// A round number started again (FACEIT's knife round, then round 1 for real) keeps only the newer start.
func TestRoundRestart(t *testing.T) {
	c := &collector{data: &demoData{}}
	c.openRound(1, 100)
	c.roundTeam[0], c.roundValue[0] = 2, 200
	c.closeRound(150, 3)
	c.openRound(1, 200)
	c.roundTeam[0], c.roundTeam[1], c.roundValue[0], c.roundValue[1] = 2, 3, 800, 1000
	c.closeRound(300, 2)
	c.openRound(2, 400)
	c.closeRound(0, 0) // the demo ended in round 2
	rows := c.data.roundRows
	if len(rows) != 2 || rows[0].startTick != 200 || rows[0].winner != 2 || rows[0].value != [4]int{0, 0, 800, 1000} ||
		rows[1].endTick != 0 || c.data.diag.restartedRounds != 1 {
		t.Errorf("rounds %+v, restarted %d", rows, c.data.diag.restartedRounds)
	}
}

func TestItemClass(t *testing.T) {
	for typ, want := range map[common.EquipmentType]string{
		common.EqAK47: "gun", common.EqKnife: "knife", common.EqBomb: "c4", common.EqFlash: "grenade",
		common.EqZeus: "other",
	} {
		if got := itemClass(&common.Equipment{Type: typ}); got != want {
			t.Errorf("%v: %q, want %q", typ, got, want)
		}
	}
}
