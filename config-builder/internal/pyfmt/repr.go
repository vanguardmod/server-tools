// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyfmt

import (
	"fmt"
	"math"
	"strconv"
	"strings"
)

// Repr is Python's repr() of a str. The CLI shows values with !r
// (`list-cvars` default='...', `diff`, "unknown profile: 'x'"), and the
// enum validator message prints the option list as a Python list, so
// the quoting rules must match: single quotes unless the text contains
// a single quote and no double quote; backslash, the chosen quote,
// \t \n \r and non-printable characters escaped.
func Repr(s string) string {
	quote := '\''
	if strings.ContainsRune(s, '\'') && !strings.ContainsRune(s, '"') {
		quote = '"'
	}
	var b strings.Builder
	b.WriteRune(quote)
	for _, r := range s {
		switch {
		case r == quote || r == '\\':
			b.WriteByte('\\')
			b.WriteRune(r)
		case r == '\t':
			b.WriteString(`\t`)
		case r == '\n':
			b.WriteString(`\n`)
		case r == '\r':
			b.WriteString(`\r`)
		case r < 0x20 || r == 0x7f:
			fmt.Fprintf(&b, `\x%02x`, r)
		case r < 0x7f:
			b.WriteRune(r)
		case IsPrintable(r):
			b.WriteRune(r)
		case r <= 0xff:
			fmt.Fprintf(&b, `\x%02x`, r)
		case r <= 0xffff:
			fmt.Fprintf(&b, `\u%04x`, r)
		default:
			fmt.Fprintf(&b, `\U%08x`, r)
		}
	}
	b.WriteRune(quote)
	return b.String()
}

// ReprList renders a list of strings like Python's str(list) / repr(list):
// "['a', 'b']". Used for the enum option list in validator messages and
// for the sorted name lists in ProfileError messages.
func ReprList(items []string) string {
	parts := make([]string, len(items))
	for i, s := range items {
		parts[i] = Repr(s)
	}
	return "[" + strings.Join(parts, ", ") + "]"
}

// FloatRepr is Python's repr()/str() of a float (they are identical
// since Python 3.2): the shortest digits that round-trip, written in
// fixed notation when the decimal exponent is in [-4, 16) — always with
// at least one fractional digit ("5.0") — and in scientific notation
// otherwise ("1e+16", "1.5e-05"). This is what Python writes into the
// cfg for a float value (`set timescale "1.0"`), so it has to match
// exactly; strconv's 'g' would give "1" and "1e+06" instead.
func FloatRepr(f float64) string {
	switch {
	case math.IsInf(f, 1):
		return "inf"
	case math.IsInf(f, -1):
		return "-inf"
	case math.IsNaN(f):
		return "nan"
	}
	// 'e' with precision -1 gives the shortest round-trip digits as
	// d.ddddde±XX; split that into sign, digits and exponent.
	s := strconv.FormatFloat(f, 'e', -1, 64)
	sign := ""
	if s[0] == '-' {
		sign = "-"
		s = s[1:]
	}
	mant, expStr, _ := strings.Cut(s, "e")
	exp, _ := strconv.Atoi(expStr)
	digits := strings.Replace(mant, ".", "", 1)
	if exp >= -4 && exp < 16 {
		// fixed notation; position of the decimal point after digit exp
		point := exp + 1
		var intPart, frac string
		switch {
		case point <= 0:
			intPart = "0"
			frac = strings.Repeat("0", -point) + digits
		case point >= len(digits):
			intPart = digits + strings.Repeat("0", point-len(digits))
			frac = "0"
		default:
			intPart = digits[:point]
			frac = digits[point:]
		}
		return sign + intPart + "." + frac
	}
	m := digits[:1]
	if len(digits) > 1 {
		m += "." + digits[1:]
	}
	esign := "+"
	if exp < 0 {
		esign = "-"
		exp = -exp
	}
	return fmt.Sprintf("%s%se%s%02d", sign, m, esign, exp)
}

// FormatG is Python's format(f, "g") / f"{f:g}": 6 significant digits,
// trailing zeros removed, scientific notation for exponents < -4 or
// >= 6. Used for float ranges in validator messages and tooltips
// ("[0..1000]" instead of "[0.0..1000.0]"). strconv's 'g' with
// precision 6 follows the same rules; only inf/nan are spelled
// differently ("+Inf" in Go), so those are special-cased.
func FormatG(f float64) string {
	switch {
	case math.IsInf(f, 1):
		return "inf"
	case math.IsInf(f, -1):
		return "-inf"
	case math.IsNaN(f):
		return "nan"
	}
	return strconv.FormatFloat(f, 'g', 6, 64)
}
