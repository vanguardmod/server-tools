// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyfmt

import (
	"strings"
	"unicode"
	"unicode/utf8"
)

// IsSpace reports whether r is whitespace in the sense of Python's
// str.isspace() — which is what str.strip(), str.split() and the
// re module's \s (on str patterns) use. Unlike Go's unicode.IsSpace it
// includes the information separators U+001C..U+001F (Python treats
// them as whitespace because their bidi class is B/S).
func IsSpace(r rune) bool {
	switch r {
	case '\t', '\n', '\v', '\f', '\r', 0x1c, 0x1d, 0x1e, 0x1f, ' ',
		0x85, 0xa0, 0x1680, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000:
		return true
	}
	return r >= 0x2000 && r <= 0x200a
}

// Strip is Python's str.strip() without arguments.
func Strip(s string) string {
	return strings.TrimFunc(s, IsSpace)
}

// Split is Python's str.split() without arguments: runs of whitespace
// separate fields, leading/trailing whitespace yields no empty fields.
func Split(s string) []string {
	return strings.FieldsFunc(s, IsSpace)
}

// SplitN is Python's str.split(None, maxsplit): at most maxsplit splits;
// the last element keeps everything after the last split (leading
// whitespace removed, trailing whitespace kept — exactly like Python,
// which matters for the cfg parser's `set name "value"  ` lines).
func SplitN(s string, maxsplit int) []string {
	var out []string
	i := 0
	n := len(s)
	for {
		// skip whitespace
		for i < n {
			r, w := utf8.DecodeRuneInString(s[i:])
			if !IsSpace(r) {
				break
			}
			i += w
		}
		if i >= n {
			return out
		}
		if len(out) == maxsplit {
			out = append(out, s[i:])
			return out
		}
		j := i
		for j < n {
			r, w := utf8.DecodeRuneInString(s[j:])
			if IsSpace(r) {
				break
			}
			j += w
		}
		out = append(out, s[i:j])
		i = j
	}
}

// Splitlines is Python's str.splitlines() (keepends=False). Python
// breaks lines not only at \n and \r\n but also at \r, \v, \f,
// U+001C..U+001E, U+0085, U+2028 and U+2029; a cfg or levels file with
// stray \f or old Mac line ends must be split the same way or the line
// numbers in the admin-levels messages would differ.
func Splitlines(s string) []string {
	var out []string
	start := 0
	i := 0
	for i < len(s) {
		r, w := utf8.DecodeRuneInString(s[i:])
		switch r {
		case '\n', '\v', '\f', 0x1c, 0x1d, 0x1e, 0x85, 0x2028, 0x2029:
			out = append(out, s[start:i])
			i += w
			start = i
			continue
		case '\r':
			out = append(out, s[start:i])
			i += w
			if i < len(s) && s[i] == '\n' {
				i++
			}
			start = i
			continue
		}
		i += w
	}
	if start < len(s) {
		out = append(out, s[start:])
	}
	return out
}

// Lower is Python's str.lower(). Go's strings.ToLower uses the simple
// one-to-one mapping; Python applies the full mapping, whose only
// unconditional difference is U+0130 (capital I with dot) -> "i̇".
func Lower(s string) string {
	if !strings.ContainsRune(s, 0x130) {
		return strings.ToLower(s)
	}
	var b strings.Builder
	for _, r := range s {
		if r == 0x130 {
			b.WriteString("i̇")
			continue
		}
		b.WriteRune(unicode.ToLower(r))
	}
	return b.String()
}

// Len is Python's len() of a str: the number of code points.
func Len(s string) int { return utf8.RuneCountInString(s) }

// PadRight left-justifies s to width code points, like Python's
// f"{s:10s}" / "%-10s" (no truncation when s is longer).
func PadRight(s string, width int) string {
	if n := Len(s); n < width {
		return s + strings.Repeat(" ", width-n)
	}
	return s
}

// Casefold is Python's str.casefold() (full Unicode case folding). The
// search matches the German catalogue, where "Spaß" must match "spass"
// like it does in Python; strings.ToLower would keep the "ß". The table
// is generated from Python itself (tools/gen_casefold.py), so the two
// implementations fold identically for every code point Python knows.
func Casefold(s string) string {
	var b strings.Builder
	b.Grow(len(s))
	for _, r := range s {
		if f, ok := casefoldTable[r]; ok {
			b.WriteString(f)
		} else {
			b.WriteRune(r)
		}
	}
	return b.String()
}

// IsPrintable is Python's str.isprintable() for one code point, used by
// Repr to decide what to escape. Go's unicode.IsPrint has the same
// definition (letters, marks, numbers, punctuation, symbols and the
// ASCII space).
func IsPrintable(r rune) bool { return unicode.IsPrint(r) }
