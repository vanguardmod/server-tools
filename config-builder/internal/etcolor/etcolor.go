// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package etcolor splits a text with Enemy Territory colour codes
// ("^3Moderator ^7Player") into coloured spans, exactly the way the
// ETLegacy engine draws it (0.10.2, colour preview in the GUI).
//
// Source of truth, VanguardMod tree (ETLegacy upstream code):
//   - palette: g_color_table[32] in src/qcommon/q_math.c;
//   - "is this a colour code": Q_IsColorString() in src/qcommon/q_shared.h;
//   - colour index: ColorIndex(c) = (c - '0') & 31 (q_shared.h);
//   - drawing: SCR_DrawStringExt() in src/client/cl_scrn.c — "^*"
//     (COLOR_NULL) goes back to the start colour, every other code
//     takes g_color_table[ColorIndex(c)].
//
// Rules that follow from that code (and that the tests pin):
//   - "^" + any printable non-space ASCII character except "^" is a
//     code; the "^" and that character are not drawn.
//   - ColorIndex masks with 31, so the 64 printable characters fold onto
//     32 colours: "^a" == "^A" == "^1"+16, "^q" == "^1" (q-'0' = 65,
//     65 & 31 = 1), "^$" (COLOR_BLUE in q_shared.h) == "^D" (light blue,
//     ('$'-'0') & 31 = 20), and so on.
//   - "^^" is not a code: the first "^" is drawn and the scan goes on at
//     the second one, so "^^1x" draws "^" and then a red "x".
//   - "^" followed by a space or at the end of the text is drawn as is.
//   - "^" followed by a non-ASCII byte IS a code in the engine
//     (Q_IsColorString returns true for p[1] < 0 as a signed char). The
//     engine then skips just that one byte and draws the rest of the
//     UTF-8 sequence as garbage; the preview takes the colour from that
//     first byte too but drops the whole character, since showing
//     mojibake helps nobody. Documented difference, cosmetic only.
package etcolor

import (
	"image/color"
	"unicode/utf8"
)

// Palette is g_color_table (q_math.c), float components * 255 rounded.
// Index = ColorIndex(code character).
var Palette = [32]color.NRGBA{
	rgb(0.0, 0.0, 0.0),    // 0 black
	rgb(1.0, 0.0, 0.0),    // 1 red
	rgb(0.0, 1.0, 0.0),    // 2 green
	rgb(1.0, 1.0, 0.0),    // 3 yellow
	rgb(0.0, 0.0, 1.0),    // 4 blue
	rgb(0.0, 1.0, 1.0),    // 5 cyan
	rgb(1.0, 0.0, 1.0),    // 6 purple
	rgb(1.0, 1.0, 1.0),    // 7 white
	rgb(1.0, 0.5, 0.0),    // 8 orange
	rgb(0.5, 0.5, 0.5),    // 9 md.grey
	rgb(0.75, 0.75, 0.75), // : lt.grey
	rgb(0.75, 0.75, 0.75), // ; lt.grey
	rgb(0.0, 0.5, 0.0),    // < md.green
	rgb(0.5, 0.5, 0.0),    // = md.yellow
	rgb(0.0, 0.0, 0.5),    // > md.blue
	rgb(0.5, 0.0, 0.0),    // ? md.red
	rgb(0.5, 0.25, 0.0),   // @ md.orange
	rgb(1.0, 0.6, 0.1),    // A lt.orange
	rgb(0.0, 0.5, 0.5),    // B md.cyan
	rgb(0.5, 0.0, 0.5),    // C md.purple
	rgb(0.0, 0.5, 1.0),    // D
	rgb(0.5, 0.0, 1.0),    // E
	rgb(0.2, 0.6, 0.8),    // F
	rgb(0.8, 1.0, 0.8),    // G
	rgb(0.0, 0.4, 0.2),    // H
	rgb(1.0, 0.0, 0.2),    // I
	rgb(0.7, 0.1, 0.1),    // J
	rgb(0.6, 0.2, 0.0),    // K
	rgb(0.8, 0.6, 0.2),    // L
	rgb(0.6, 0.6, 0.2),    // M
	rgb(1.0, 1.0, 0.75),   // N
	rgb(1.0, 1.0, 0.5),    // O
}

// Default is the colour text starts in (and "^*" returns to): white,
// the start colour of the console, chat and scoreboard names.
var Default = Palette[7]

func rgb(r, g, b float64) color.NRGBA {
	c := func(f float64) uint8 { return uint8(f*255 + 0.5) }
	return color.NRGBA{R: c(r), G: c(g), B: c(b), A: 0xff}
}

// Span is a run of text drawn in one colour.
type Span struct {
	Text  string
	Color color.NRGBA
}

// Index is ColorIndex(c) of the engine: (c - '0') & 31 on the byte.
// Byte arithmetic wraps like the C code's (a signed char differs from
// the unsigned byte by 256, a multiple of 32, so the result is equal).
func Index(c byte) int {
	return int((c - '0') & 31)
}

// isCode is Q_IsColorString(s[i:]).
func isCode(s string, i int) bool {
	if s[i] != '^' || i+1 >= len(s) {
		return false
	}
	c := s[i+1]
	if c == '^' {
		return false
	}
	if c >= 0x80 {
		return true // signed char < 0 in the engine
	}
	return c >= 0x21 && c <= 0x7e // isgraph in the C locale
}

// Parse splits text into coloured spans. Adjacent text in the same
// colour is merged; empty spans are dropped. Codes themselves never
// appear in the output.
func Parse(text string) []Span {
	var out []Span
	cur := Default
	var buf []byte
	flush := func() {
		if len(buf) == 0 {
			return
		}
		if n := len(out); n > 0 && out[n-1].Color == cur {
			out[n-1].Text += string(buf)
		} else {
			out = append(out, Span{Text: string(buf), Color: cur})
		}
		buf = buf[:0]
	}
	for i := 0; i < len(text); {
		if isCode(text, i) {
			c := text[i+1]
			next := Default
			if c != '*' {
				next = Palette[Index(c)]
			}
			if next != cur {
				flush()
				cur = next
			}
			if c >= 0x80 {
				// Drop the whole (multi-byte) character, see package doc.
				_, w := utf8.DecodeRuneInString(text[i+1:])
				i += 1 + w
			} else {
				i += 2
			}
			continue
		}
		buf = append(buf, text[i])
		i++
	}
	flush()
	return out
}

// Strip returns the text without colour codes (what Parse draws).
func Strip(text string) string {
	var b []byte
	for _, s := range Parse(text) {
		b = append(b, s.Text...)
	}
	return string(b)
}
