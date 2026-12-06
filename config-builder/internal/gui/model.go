// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"math"
	"strconv"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// This file is the bridge between what an input widget shows (always
// text) and the typed values internal/cfg and internal/validate work
// with. It mirrors the Python GUI exactly, because the generated
// server.cfg must be byte-identical to what the Tk tool wrote:
//
//   - int (without allow_percent), bool and bitmask cvars were backed by
//     a Tk IntVar, so their value reaches the generator as an int;
//   - float, enum, string and "25%"-style int cvars were backed by a
//     StringVar, so the generator got the text as typed.
//
// Keeping the conversion in pure functions lets the unit tests pin it
// down without a window.

// noPassword is ETLegacy's "no password" value: g_password,
// refereePassword and shoutcastPassword default to it, and the game
// treats "none" and an empty string the same. The input shows such a
// field empty instead of four stars (Python section_panels.NO_PASSWORD).
const noPassword = "none"

// intBacked reports whether the Tk GUI held this cvar in an IntVar.
func (c *cvarInfo) intBacked() bool {
	switch c.Type {
	case "int", "bool", "bitmask":
		return !c.AllowPercent
	}
	return false
}

// passwordSentinel is true for secret string cvars whose default is
// "none" (see noPassword).
func (c *cvarInfo) passwordSentinel() bool {
	return c.Type == "string" && c.Secret &&
		strings.EqualFold(c.Default.String(), noPassword)
}

// displayText converts a cfg-form value (default, profile value, parsed
// cfg value) into the text the input widget shows. Python:
// section_panels.display_value plus the IntVar/StringVar coercion of
// main_window._build_vars / _apply_values.
func displayText(c *cvarInfo, v value.Value) string {
	if c.intBacked() {
		if v.Kind() == value.KindBool {
			if v.AsBool() {
				return "1"
			}
			return "0"
		}
		if n, ok := tclInt(v.String()); ok {
			return strconv.FormatInt(n, 10)
		}
		// Not a number (a broken import): show it as-is; widgetValue
		// falls back to the default, exactly like a Tk IntVar whose
		// get() raised TclError.
		return v.String()
	}
	s := v.String()
	if c.passwordSentinel() && strings.EqualFold(strings.TrimSpace(s), noPassword) {
		return ""
	}
	return s
}

// widgetValue converts the text of an input widget back into the value
// the generator / validator get. Python: main_window._collect_values
// with section_panels.stored_value.
func widgetValue(c *cvarInfo, text string) value.Value {
	if c.intBacked() {
		if n, ok := tclInt(text); ok {
			return value.Int(n)
		}
		// Empty field mid-edit or garbage: Python caught the TclError
		// and used the catalogue default.
		return c.Default
	}
	if c.passwordSentinel() && strings.TrimSpace(text) == "" {
		// Empty password field = "no password" = the default "none",
		// so an untouched field stays out of the "only changed" cfg.
		return c.Default
	}
	return value.Str(text)
}

// tclInt parses text like Tk's IntVar.get(): an integer (surrounding
// blanks allowed, 0x/0o/0b prefixes accepted as Tcl does), or failing
// that a float truncated towards zero ("12.7" -> 12).
func tclInt(text string) (int64, bool) {
	t := strings.TrimSpace(text)
	if t == "" {
		return 0, false
	}
	if n, err := strconv.ParseInt(t, 0, 64); err == nil {
		return n, true
	}
	f, err := strconv.ParseFloat(t, 64)
	if err != nil || math.IsNaN(f) || math.IsInf(f, 0) || math.Abs(f) > math.MaxInt64 {
		return 0, false
	}
	return int64(f), true
}

// bitmaskFromText returns the integer behind a bitmask field (0 when the
// text is not a number, like the Tk widget's current()).
func bitmaskFromText(text string) int64 {
	n, _ := tclInt(text)
	return n
}

// stepNumber adds delta to the number in text and clamps it to
// [lo, hi]; used by the -/+ buttons of the numeric inputs (Fyne has no
// spinbox). A text that is not a number starts from lo. Floats are
// rounded to the step's precision so 0.05 steps do not accumulate
// binary noise ("0.15000000000000002").
func stepNumber(text string, delta, lo, hi float64, isFloat bool) string {
	cur, err := strconv.ParseFloat(strings.TrimSpace(text), 64)
	if err != nil {
		cur = lo
	} else {
		cur += delta
	}
	cur = math.Max(lo, math.Min(hi, cur))
	if !isFloat {
		return strconv.FormatInt(int64(math.Round(cur)), 10)
	}
	cur = math.Round(cur*1000) / 1000
	return strconv.FormatFloat(cur, 'f', -1, 64)
}
