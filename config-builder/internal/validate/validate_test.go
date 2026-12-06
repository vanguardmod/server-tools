// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package validate

import (
	"strings"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func check(t *testing.T, name string, v value.Value) []string {
	t.Helper()
	db, err := catalog.Bundled()
	if err != nil {
		t.Fatal(err)
	}
	m := value.NewValues()
	m.Set(name, v)
	var out []string
	for _, i := range Validate(m, db) {
		out = append(out, i.Severity+": "+i.Message)
	}
	return out
}

func TestPerCvarChecks(t *testing.T) {
	cases := []struct {
		name string
		v    value.Value
		want string // "" = clean
	}{
		{"g_friendlyFire", value.Bool(true), ""}, // True == 1 in Python
		{"g_friendlyFire", value.Float(1), ""},
		{"g_friendlyFire", value.Str("2"), "error: g_friendlyFire: bool must be 0 or 1, got '2'"},
		{"sv_maxclients", value.Float(16.9), ""}, // int(16.9) == 16
		{"sv_maxclients", value.Str("16.9"), "error: sv_maxclients: value '16.9' is not an integer"},
		{"sv_maxclients", value.Str("999"), "error: sv_maxclients: value 999 out of range [1..64]"},
		{"team_maxSoldiers", value.Str("25%"), ""},
		{"team_maxSoldiers", value.Str(" 25 %- "), ""},
		{"team_maxSoldiers", value.Str("101%"), "error: team_maxSoldiers: percentage 101% is above 100%"},
		{"timelimit", value.Str("nan"), "error: timelimit: value nan out of range"},
		{"vg_fun_gravity", value.Int(0), ""},
		{"vg_fun_gravity", value.Int(50), "error: vg_fun_gravity: value 50 is neither 0 (off) nor in [100..1600]"},
		{"vanguard_netcode_profile", value.Str("x"), "error: vanguard_netcode_profile: value 'x' not in ['"},
		{"vg_admin_warnexpire", value.Str("7"), "error: vg_admin_warnexpire: '7' is not a duration"},
		{"vg_admin_historyexpire", value.Str("OFF"), ""},
		{"vg_adminlog", value.Str(""), ""},
		{"vg_admindb", value.Str("x.so"), "error: vg_admindb: 'x.so' is not a file name the server accepts"},
		// vg_progressdb (mod v0.15.0): empty = no DB is legal, a path is not.
		{"vg_progressdb", value.Str(""), ""},
		{"vg_progressdb", value.Str("srv2.db"), ""},
		{"vg_progressdb", value.Str("../etl.db"), "error: vg_progressdb: '../etl.db' is not a database file name the server accepts"},
		{"gamename", value.Str("x"), "warning: gamename cannot be set from a cfg: "},
		{"no_such_cvar", value.Str("x"), "warning: unknown cvar: no_such_cvar"},
	}
	for _, c := range cases {
		got := check(t, c.name, c.v)
		if c.want == "" {
			if len(got) != 0 {
				t.Errorf("%s=%s: unexpected %v", c.name, c.v.Repr(), got)
			}
			continue
		}
		if len(got) == 0 || !strings.HasPrefix(got[0], c.want) {
			t.Errorf("%s=%s: got %v, want prefix %q", c.name, c.v.Repr(), got, c.want)
		}
	}
}

func TestGermanMessages(t *testing.T) {
	i18n.SetLanguage("de")
	defer i18n.SetLanguage("en")
	got := check(t, "no_such_cvar", value.Str("x"))
	if len(got) != 1 || strings.Contains(got[0], "unknown cvar") {
		t.Errorf("not translated: %v", got)
	}
}
