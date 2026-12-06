// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package etcolor

import (
	"image/color"
	"testing"
)

// spans is a compact form for the table: text + palette index (-1 =
// Default, which is index 7 anyway).
type sp struct {
	text string
	idx  int
}

func want(in ...sp) []Span {
	out := []Span{}
	for _, s := range in {
		c := Default
		if s.idx >= 0 {
			c = Palette[s.idx]
		}
		out = append(out, Span{s.text, c})
	}
	return out
}

func TestParse(t *testing.T) {
	cases := []struct {
		in   string
		want []Span
	}{
		{"", want()},
		{"plain", want(sp{"plain", 7})},
		// The owner's example: admin greeting after [n]/[l] substitution.
		{"^3Moderator ^7Player ^3has connected",
			want(sp{"Moderator ", 3}, sp{"Player ", 7}, sp{"has connected", 3})},
		// Extended ETL codes; lower case folds onto upper case (& 31).
		{"^Aa^ab^Nc", want(sp{"ab", 17}, sp{"c", 30})},
		// ^q == ^1; ^$ is COLOR_BLUE in q_shared.h but ('$'-'0')&31 =
		// 20, the light blue of slot D — the engine draws exactly that.
		{"^qx^$y", want(sp{"x", 1}, sp{"y", 20})},
		// ^^ is not a code: "^" drawn, then ^1 colours the rest.
		{"^^1x", want(sp{"^", 7}, sp{"x", 1})},
		// ^ before a space / at the end is drawn as is.
		{"a^ b^", want(sp{"a^ b^", 7})},
		// ^* goes back to the start colour.
		{"^1red^*white", want(sp{"red", 1}, sp{"white", 7})},
		// Same colour twice: one span; a leading ^7 changes nothing.
		{"^7a^7b", want(sp{"ab", 7})},
		// MOTD default of the catalogue.
		{" ^NEnemy Territory ^7MOTD ", want(sp{" ", 7}, sp{"Enemy Territory ", 30}, sp{"MOTD ", 7})},
		// Non-ASCII after ^ is a code in the engine; the whole character
		// is dropped (package doc), ordinary UTF-8 text is kept.
		{"^ä x ü", want(sp{" x ü", Index(0xc3)})},
	}
	for _, c := range cases {
		got := Parse(c.in)
		if len(got) != len(c.want) {
			t.Errorf("%q: got %v, want %v", c.in, got, c.want)
			continue
		}
		for i := range got {
			if got[i] != c.want[i] {
				t.Errorf("%q span %d: got %v, want %v", c.in, i, got[i], c.want[i])
			}
		}
	}
}

func TestPaletteAndIndex(t *testing.T) {
	if Index('0') != 0 || Index('9') != 9 || Index('A') != 17 || Index('a') != 17 || Index('O') != 31 || Index('$') != 20 {
		t.Errorf("Index: 0=%d 9=%d A=%d a=%d O=%d $=%d", Index('0'), Index('9'), Index('A'), Index('a'), Index('O'), Index('$'))
	}
	if Palette[8] != (color.NRGBA{255, 128, 0, 255}) || Palette[17] != (color.NRGBA{255, 153, 26, 255}) {
		t.Errorf("palette: 8=%v A=%v", Palette[8], Palette[17])
	}
	// "^^ok": the first ^ is drawn, then "^o" IS a code, so "o" vanishes.
	if Strip("^1Vanguard^7Mod ^^ok") != "VanguardMod ^k" {
		t.Errorf("Strip = %q", Strip("^1Vanguard^7Mod ^^ok"))
	}
}
