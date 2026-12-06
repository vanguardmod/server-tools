// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyfmt

import (
	"math"
	"math/big"
	"strconv"
	"strings"
	"unicode"
)

// asciiDigits replaces every Unicode decimal digit (category Nd) by its
// ASCII equivalent. Python's int() and float() accept any Nd digit
// ("٣" is 3), so a parser that only knows 0-9 would reject values
// Python accepts. Nd digits always come in contiguous runs of ten
// starting at zero, so the digit value is the distance to the start of
// the run modulo ten.
func asciiDigits(s string) string {
	ascii := true
	for _, r := range s {
		if r >= 0x80 && unicode.IsDigit(r) {
			ascii = false
			break
		}
	}
	if ascii {
		return s
	}
	var b strings.Builder
	for _, r := range s {
		if r >= 0x80 && unicode.IsDigit(r) {
			start := r
			for start > 0 && unicode.IsDigit(start-1) {
				start--
			}
			b.WriteRune('0' + (r-start)%10)
			continue
		}
		b.WriteRune(r)
	}
	return b.String()
}

// DigitValue returns the value 0-9 of a Unicode decimal digit (what
// Python's int() would make of it) and whether r is one.
func DigitValue(r rune) (int, bool) {
	if r >= '0' && r <= '9' {
		return int(r - '0'), true
	}
	if !unicode.IsDigit(r) {
		return 0, false
	}
	start := r
	for start > 0 && unicode.IsDigit(start-1) {
		start--
	}
	return int((r - start) % 10), true
}

// digitPart checks Python's "digit (['_'] digit)*" grammar on ASCII and
// returns the digits without underscores.
func digitPart(s string) (string, bool) {
	if s == "" || s[0] == '_' || s[len(s)-1] == '_' || strings.Contains(s, "__") {
		return "", false
	}
	for i := 0; i < len(s); i++ {
		if (s[i] < '0' || s[i] > '9') && s[i] != '_' {
			return "", false
		}
	}
	return strings.ReplaceAll(s, "_", ""), true
}

// ParseInt is Python's int(str) in base 10: surrounding whitespace is
// ignored, an optional sign, digits with single underscores between
// them, leading zeros allowed ("007" -> 7). The result is a big.Int
// because Python ints are unbounded: a cfg line `set sv_maxclients
// "99999999999999999999"` must produce the same "out of range" message
// with the same number as in Python, not a parse error.
func ParseInt(s string) (*big.Int, bool) {
	t := asciiDigits(Strip(s))
	neg := false
	if t != "" && (t[0] == '+' || t[0] == '-') {
		neg = t[0] == '-'
		t = t[1:]
	}
	d, ok := digitPart(t)
	if !ok {
		return nil, false
	}
	n, ok := new(big.Int).SetString(d, 10)
	if !ok {
		return nil, false
	}
	if neg {
		n.Neg(n)
	}
	return n, true
}

// ParseFloat is Python's float(str): whitespace-tolerant, accepts
// "inf"/"infinity"/"nan" in any case with optional sign, underscores
// between digits, and decimal forms like "1.", ".5", "1e5". Unlike Go's
// strconv.ParseFloat it rejects hex floats ("0x1p3") and accepts
// underscores without a base prefix, as Python does. Overflow gives
// ±inf (Python does the same for "1e999").
func ParseFloat(s string) (float64, bool) {
	t := asciiDigits(Strip(s))
	sign := ""
	body := t
	if body != "" && (body[0] == '+' || body[0] == '-') {
		sign = body[:1]
		body = body[1:]
	}
	switch strings.ToLower(body) {
	case "inf", "infinity":
		if sign == "-" {
			return math.Inf(-1), true
		}
		return math.Inf(1), true
	case "nan":
		return math.NaN(), true
	}
	mant, exp := body, ""
	if i := strings.IndexAny(body, "eE"); i >= 0 {
		mant, exp = body[:i], body[i+1:]
		if exp != "" && (exp[0] == '+' || exp[0] == '-') {
			e, ok := digitPart(exp[1:])
			if !ok {
				return 0, false
			}
			exp = exp[:1] + e
		} else {
			e, ok := digitPart(exp)
			if !ok {
				return 0, false
			}
			exp = e
		}
	}
	intPart, frac, hasPoint := strings.Cut(mant, ".")
	var clean string
	switch {
	case intPart == "" && frac == "":
		return 0, false
	case intPart == "":
		f, ok := digitPart(frac)
		if !ok {
			return 0, false
		}
		clean = "0." + f
	default:
		ip, ok := digitPart(intPart)
		if !ok {
			return 0, false
		}
		clean = ip
		if hasPoint {
			if frac != "" {
				f, ok := digitPart(frac)
				if !ok {
					return 0, false
				}
				clean += "." + f
			}
		}
	}
	if exp != "" {
		clean += "e" + exp
	}
	f, err := strconv.ParseFloat(sign+clean, 64)
	if err != nil {
		// ErrRange: strconv returns ±Inf or ±0 exactly like Python's
		// float() for out-of-range literals; anything else is a bug in
		// the grammar check above and is reported as "not a number".
		if ne, ok := err.(*strconv.NumError); ok && ne.Err == strconv.ErrRange {
			return f, true
		}
		return 0, false
	}
	return f, true
}
