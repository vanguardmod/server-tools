// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package adminlevels

import (
	"strings"
	"testing"
)

func TestResolvePermissions(t *testing.T) {
	p, unknown := ResolvePermissions("hb-b", "*, -kick immune")
	if !p["help"] || p["kick"] || !p["immune"] || !p["ban"] || len(unknown) != 0 {
		t.Errorf("perms %v unknown %v", p, unknown)
	}
	_, unknown = ResolvePermissions("hz", "bogus -nope -")
	if strings.Join(unknown, " ") != "z bogus -nope -" {
		t.Errorf("unknown %v", unknown)
	}
	if CanonicalFlags(PermSet{"help": true, "kick": true}) != "help kick" {
		t.Error("canonical order")
	}
}

func TestDefaultsRoundTrip(t *testing.T) {
	text := WriteLevels(DefaultLevels())
	levels, found := CheckFile(text)
	if len(found) != 0 || len(levels) != 6 {
		t.Fatalf("defaults not clean: %v", found)
	}
	if levels[5].Permissions()["immune"] != true || levels[4].Permissions()["immune"] {
		t.Error("immune handling")
	}
	// mod v0.16.0: only the owner level has the level editor.
	if !levels[5].Permissions()[LevelEdit] || levels[4].Permissions()[LevelEdit] {
		t.Error("leveledit handling")
	}
}

func TestDurations(t *testing.T) {
	for in, want := range map[string]int64{"perm": 0, "0": 0, "1h30m": 5400, "1D": 86400, "2w": 1209600} {
		if got, ok := DurationSeconds(in); !ok || got != want {
			t.Errorf("%s = %d %v", in, got, ok)
		}
	}
	for _, bad := range []string{"7", "", "1x", "h", "3651d", "0m"} {
		if _, ok := DurationSeconds(bad); ok {
			t.Errorf("%q accepted", bad)
		}
	}
	if !HistoryDurationOK("Off") || HistoryDurationOK(" off") {
		t.Error("off handling")
	}
}

func TestSafeFileName(t *testing.T) {
	for _, ok := range []string{"vg_adminlevels.cfg", "sub/dir.cfg", "a-b_c.txt"} {
		if !SafeFileName(ok) {
			t.Errorf("%q refused", ok)
		}
	}
	for _, bad := range []string{"", "/abs", ".hidden", "a/../b", "dir/", "x.PK3", "lib.so", "spa ce", strings.Repeat("a", 64)} {
		if SafeFileName(bad) {
			t.Errorf("%q accepted", bad)
		}
	}
}

// TestDBFileName: vg_progressdb rule of mod v0.15.0 (G_DB_ValidFileName),
// same cases as the Python test_db_file_name.
func TestDBFileName(t *testing.T) {
	for _, ok := range []string{"vg_progress.db", "server-2.db", "X.DB", "a.db", strings.Repeat("a", 60) + ".db"} {
		if !DBFileName(ok) {
			t.Errorf("%q refused", ok)
		}
	}
	for _, bad := range []string{"", ".db", "sub/x.db", "../etl.db", ".hidden.db", "x.sqlite", "my file.db", "a..b.db", strings.Repeat("a", 61) + ".db"} {
		if DBFileName(bad) {
			t.Errorf("%q accepted", bad)
		}
	}
}

func TestFormatGreeting(t *testing.T) {
	if got := FormatGreeting("^3[l] [n] [x]", "Bob", "Admin"); got != "^3Admin Bob [x]" {
		t.Error(got)
	}
}

// TestBotPermissionV014 pins vanguard#90 (mod v0.14.0): "bot" / letter
// I is a known permission — before this the builder warned "unknown
// token bot" — it sits right before immune like in the mod's table, and
// of the default levels only the "*" levels (4 and 5) grant it.
func TestBotPermissionV014(t *testing.T) {
	for _, in := range [][2]string{{"I", ""}, {"", "bot"}, {"", "BOT"}} {
		p, unknown := ResolvePermissions(in[0], in[1])
		if !p["bot"] || len(p) != 1 || len(unknown) != 0 {
			t.Errorf("%q: perms %v unknown %v", in, p, unknown)
		}
	}
	// Since mod v0.16.0 banner and leveledit sit between bot and immune.
	n := len(Permissions)
	if Permissions[n-4] != (Permission{"bot", "I"}) || Permissions[n-1].Name != "immune" {
		t.Errorf("bot must come before banner, leveledit, immune: %v", Permissions[n-4:])
	}
	if PermissionLabels["bot"] == "" {
		t.Error("bot has no label")
	}
	for _, lvl := range DefaultLevels() {
		star := strings.Contains(lvl.Letters, "*") || strings.Contains(lvl.Flags, "*")
		if got := lvl.Permissions()["bot"]; got != star {
			t.Errorf("level %d: bot=%v, want %v", lvl.Level, got, star)
		}
	}
}

// vanguard#92: war (X) and insanity (N), placed like in the mod's table
// (war, insanity, bot, immune), "*" only by default.
func TestWarInsanityPermissionsV014(t *testing.T) {
	for name, letter := range map[string]string{"war": "X", "insanity": "N"} {
		for _, in := range [][2]string{{letter, ""}, {"", name}} {
			p, unknown := ResolvePermissions(in[0], in[1])
			if !p[name] || len(p) != 1 || len(unknown) != 0 {
				t.Errorf("%q: perms %v unknown %v", in, p, unknown)
			}
		}
		if PermissionLabels[name] == "" {
			t.Errorf("%s has no label", name)
		}
		if star, _ := ResolvePermissions("*", ""); !star[name] {
			t.Errorf("* does not grant %s", name)
		}
	}
	n := len(Permissions)
	if Permissions[n-6] != (Permission{"war", "X"}) || Permissions[n-5] != (Permission{"insanity", "N"}) {
		t.Errorf("order must be war, insanity, bot, banner, leveledit, immune: %v", Permissions[n-6:])
	}
	for _, lvl := range DefaultLevels() {
		if strings.Contains(lvl.Letters, "*") || strings.Contains(lvl.Flags, "*") {
			continue
		}
		if p, _ := ResolvePermissions(lvl.Letters, lvl.Flags); p["war"] || p["insanity"] {
			t.Errorf("level %d grants war/insanity without *", lvl.Level)
		}
	}
}

// Mod v0.16.0: banner (d) is part of "*", leveledit (C) is not (like
// immune), both placed before immune like in the mod's table, and the
// flags writer spells "everything" as "* leveledit immune".
func TestBannerLevelEditPermissionsV016(t *testing.T) {
	for name, letter := range map[string]string{"banner": "d", "leveledit": "C"} {
		for _, in := range [][2]string{{letter, ""}, {"", name}} {
			p, unknown := ResolvePermissions(in[0], in[1])
			if !p[name] || len(p) != 1 || len(unknown) != 0 {
				t.Errorf("%q: perms %v unknown %v", in, p, unknown)
			}
		}
		if PermissionLabels[name] == "" {
			t.Errorf("%s has no label", name)
		}
	}
	star, _ := ResolvePermissions("", "*")
	if !star["banner"] || star["leveledit"] || star["immune"] {
		t.Errorf("* must grant banner but not leveledit/immune: %v", star)
	}
	all := PermSet{}
	for _, n := range PermissionNames {
		all[n] = true
	}
	if got := CanonicalFlags(all); got != "* leveledit immune" {
		t.Errorf("canonical all = %q", got)
	}
	delete(all, "leveledit")
	if got := CanonicalFlags(all); got != "* immune" {
		t.Errorf("canonical all but leveledit = %q", got)
	}
}
