// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package adminlevels

import (
	"math/big"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// DurationMax is VG_ADMIN_DURATION_MAX (10 years) in seconds.
const DurationMax = 10 * 365 * 24 * 3600

var unitSeconds = map[rune]int64{'s': 1, 'm': 60, 'h': 3600, 'd': 86400, 'w': 604800}

// DurationSeconds mirrors vg_Admin_ParseDuration: "perm", "permanent"
// and "0" mean never (0); otherwise one or more digit+unit groups
// (s/m/h/d/w, any case), total in 1..10 years. ok=false = invalid.
func DurationSeconds(v string) (int64, bool) {
	v = pyfmt.Strip(v)
	lv := pyfmt.Lower(v)
	if lv == "perm" || lv == "permanent" || v == "0" {
		return 0, true
	}
	if v == "" {
		return 0, false
	}
	total := new(big.Int)
	rs := []rune(v)
	i := 0
	for i < len(rs) {
		j := i
		for j < len(rs) {
			if _, ok := pyfmt.DigitValue(rs[j]); !ok {
				break
			}
			j++
		}
		if j == i || j >= len(rs) {
			return 0, false
		}
		unit := rs[j]
		mult, ok := unitSeconds[[]rune(strings.ToLower(string(unit)))[0]]
		if !ok || unit > 0x7f {
			return 0, false
		}
		n, _ := pyfmt.ParseInt(string(rs[i:j]))
		total.Add(total, new(big.Int).Mul(n, big.NewInt(mult)))
		i = j + 1
	}
	if total.Sign() <= 0 || total.Cmp(big.NewInt(DurationMax)) > 0 {
		return 0, false
	}
	return total.Int64(), true
}

// HistoryDurationOK: the duration syntax plus "off" (case-insensitive,
// not trimmed — the mod compares the raw string), for
// vg_admin_historyexpire.
func HistoryDurationOK(v string) bool {
	if pyfmt.Lower(v) == "off" {
		return true
	}
	_, ok := DurationSeconds(v)
	return ok
}

// DBFileName mirrors G_DB_ValidFileName (mod v0.15.0, src/game/g_db.c)
// for vg_progressdb: 4..63 characters of [A-Za-z0-9_.-], not starting
// with ".", no "..", ending in ".db" (any case). No "/" at all: the mod
// keeps its SQLite file directly in fs_homepath/<fs_game>/ and refuses
// paths so the cvar cannot point at another file (e.g. etl.db). The
// empty value ("no database") is handled by the caller. Same rule as
// the Python db_file_name (parity goldens compare the messages).
func DBFileName(name string) bool {
	n := pyfmt.Len(name)
	if n < 4 || n > 63 {
		return false
	}
	if name[0] == '.' || strings.Contains(name, "..") {
		return false
	}
	for _, r := range name {
		ok := (r >= 'A' && r <= 'Z') || (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') ||
			r == '_' || r == '.' || r == '-'
		if !ok {
			return false
		}
	}
	return strings.HasSuffix(strings.ToLower(name), ".db")
}

var badExt = []string{".pk3", ".so", ".dll", ".dylib", ".exe"}

// SafeFileName mirrors vg_Admin_SafeFileName: 1..63 characters of
// [A-Za-z0-9_./-], relative, no "..", not starting with "." or "/", not
// ending with "/", no library/pk3 extension.
func SafeFileName(name string) bool {
	n := pyfmt.Len(name)
	if n < 1 || n > 63 {
		return false
	}
	if name[0] == '/' || name[0] == '.' || strings.Contains(name, "..") || strings.HasSuffix(name, "/") {
		return false
	}
	for _, r := range name {
		ok := (r >= 'A' && r <= 'Z') || (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') ||
			r == '_' || r == '.' || r == '/' || r == '-'
		if !ok {
			return false
		}
	}
	low := strings.ToLower(name)
	for _, e := range badExt {
		if strings.HasSuffix(low, e) {
			return false
		}
	}
	return true
}
