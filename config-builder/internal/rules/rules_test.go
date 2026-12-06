// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package rules

import (
	"strings"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func TestNormalize(t *testing.T) {
	cases := []struct {
		v   value.Value
		typ string
		ok  bool
		num float64
		str string
	}{
		{value.Str("1.0"), "int", true, 1, ""},
		{value.Str("1.5"), "int", false, 0, ""},
		{value.Str("abc"), "bool", false, 0, ""},
		{value.Bool(true), "int", true, 1, ""},
		{value.Str("38.75"), "float", true, 38.75, ""},
		{value.Int(20), "float", true, 20, ""},
		{value.Float(5), "string", true, 0, "5.0"},
		{value.Str("inf"), "int", false, 0, ""},
	}
	for _, c := range cases {
		n := Normalize(c.v, c.typ)
		if n.OK != c.ok || (n.OK && (n.Num != c.num || n.Str != c.str)) {
			t.Errorf("Normalize(%s, %s) = %+v", c.v.Repr(), c.typ, n)
		}
	}
}

func db(t *testing.T) *catalog.DB {
	t.Helper()
	d, err := catalog.Bundled()
	if err != nil {
		t.Fatal(err)
	}
	return d
}

func vals(kv ...any) *value.Values {
	m := value.NewValues()
	for i := 0; i < len(kv); i += 2 {
		m.Set(kv[i].(string), kv[i+1].(value.Value))
	}
	return m
}

func TestRequirementMetTristate(t *testing.T) {
	d := db(t)
	w, _ := d.Lookup("g_warmup")
	req := w.Requires[0]
	if _, known := RequirementMet(req, vals(), d); known {
		t.Error("absent switch must be unknown")
	}
	if met, _ := RequirementMet(req, vals("g_doWarmup", value.Str("1")), d); !met {
		t.Error(`"1" must meet g_doWarmup=1`)
	}
	if met, known := RequirementMet(req, vals("g_doWarmup", value.Int(0)), d); met || !known {
		t.Error("0 must not meet")
	}
}

func TestWarmupMessageUnchanged(t *testing.T) {
	d := db(t)
	got := CheckRequirements(vals("g_warmup", value.Int(45), "g_doWarmup", value.Int(0)), d)
	want := "g_warmup is set but g_doWarmup=0 — warmup will be ignored"
	if len(got) != 1 || got[0].Message != want || got[0].Severity != "warning" {
		t.Errorf("got %+v", got)
	}
	// at inactive_value 0 / at default: silent
	if got := CheckRequirements(vals("g_warmup", value.Int(0), "g_doWarmup", value.Int(0)), d); len(got) != 0 {
		t.Errorf("inactive value warned: %+v", got)
	}
}

func TestConflictOperators(t *testing.T) {
	d := db(t)
	for _, c := range []struct {
		op   string
		v    int64
		want bool
	}{{"==", 40, true}, {"!=", 40, false}, {"<", 50, true}, {"<=", 40, true}, {">", 40, false}, {">=", 40, true}} {
		cond := catalog.Condition{Cvar: "sv_fps", Op: c.op, Value: value.Int(c.v)}
		if got := ConditionHolds(cond, vals("sv_fps", value.Str("40")), d); got != c.want {
			t.Errorf("40 %s %d = %v", c.op, c.v, got)
		}
	}
	if ConditionHolds(catalog.Condition{Cvar: "sv_fps", Op: ">=", Value: value.Int(1)}, vals("sv_fps", value.Str("abc")), d) {
		t.Error("garbage must not hold")
	}
}

func TestIncreasingRule(t *testing.T) {
	d := db(t)
	r := catalog.Rule{Kind: catalog.KindIncreasing, Cvars: []string{"vg_fun_falldmg_delta_short", "vg_fun_falldmg_delta_10", "vg_fun_falldmg_delta_15"}}
	got := CheckRules(vals("vg_fun_falldmg_delta_short", value.Int(30), "vg_fun_falldmg_delta_15", value.Int(30)), d, []catalog.Rule{r})
	if len(got) != 1 || got[0].Severity != "error" ||
		got[0].Message != "vg_fun_falldmg_delta_15 (30) must be greater than vg_fun_falldmg_delta_short (30)" {
		t.Errorf("got %+v", got)
	}
}

func TestFormatRequirementAndReleaseNote(t *testing.T) {
	if s := FormatRequirement(catalog.Requirement{Cvar: "vg_fun", Value: value.Int(1)}); s != "vg_fun=1" {
		t.Error(s)
	}
	if s := ReleaseNoteText(&catalog.Release{Status: "partial", MissingOn: []string{"linux-armv7", "x"}}); s != "Not available in the VanguardMod release build for linux-armv7, x" {
		t.Error(s)
	}
	if ReleaseNoteText(nil) != "" {
		t.Error("nil release")
	}
}

// TestCustomConfig pins the 0.10.1 defaultpublic check (port of
// tests/test_custom_config.py): a missing g_customConfig line means the
// engine default "defaultpublic", the name is case-insensitive, other
// configs are not guessed at, and values equal to the catalogue default
// or to the file's own value are not reported.
func TestCustomConfig(t *testing.T) {
	d := db(t)
	got := CheckCustomConfig(vals("g_doWarmup", value.Int(1), "team_maxSoldiers", value.Int(1), "sv_hostname", value.Str("x")), d)
	if len(got) != 1 || !strings.Contains(got[0].Message, "overrides g_doWarmup, team_maxSoldiers from this cfg") ||
		got[0].Severity != issues.Warning {
		t.Fatalf("missing line: %v", got)
	}
	if len(CheckCustomConfig(vals("g_customConfig", value.Str("DefaultPublic"), "g_doWarmup", value.Int(1)), d)) != 1 {
		t.Error("name must be case-insensitive")
	}
	for _, name := range []string{"", "legacy6"} {
		if got := CheckCustomConfig(vals("g_customConfig", value.Str(name), "g_doWarmup", value.Int(1)), d); len(got) != 0 {
			t.Errorf("%q: %v", name, got)
		}
	}
	if got := CheckCustomConfig(vals("g_warmup", value.Int(60), "team_maxLandmines", value.Int(10), "sv_fps", value.Str("20")), d); len(got) != 0 {
		t.Errorf("default / same value reported: %v", got)
	}
	for _, kv := range DefaultPublicValues {
		if _, ok := d.Lookup(kv[0]); !ok {
			t.Errorf("%s is not a catalogue cvar", kv[0])
		}
	}
}
