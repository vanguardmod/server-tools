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

func TestFormatGreeting(t *testing.T) {
	if got := FormatGreeting("^3[l] [n] [x]", "Bob", "Admin"); got != "^3Admin Bob [x]" {
		t.Error(got)
	}
}
