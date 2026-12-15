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
