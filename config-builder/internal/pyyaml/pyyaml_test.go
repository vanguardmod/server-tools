// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyyaml

import "testing"

// YAML 1.1 typing as PyYAML's safe loader does it (repr of the result).
func TestPlainScalarTyping(t *testing.T) {
	for in, want := range map[string]string{
		"yes": "True", "Off": "False", "true": "True", "~": "None", "null": "None", "": "None",
		"010": "8", "0x1F": "31", "0b101": "5", "1_000": "1000", "1:30": "90", "-5": "-5",
		"1.5": "1.5", "1.": "1.0", ".5": "0.5", "1e3": "'1e3'", "1.0e+3": "1000.0", ".inf": "inf",
		"abc": "'abc'", "'010'": "'010'", `"yes"`: "'yes'", "0": "0", "+1": "1",
	} {
		n, err := Load([]byte("k: " + in + "\n"))
		if err != nil {
			t.Fatalf("%q: %v", in, err)
		}
		v, _ := n.Get("k")
		if got := v.Scalar.Repr(); got != want {
			t.Errorf("%q -> %s, want %s", in, got, want)
		}
	}
}

func TestDuplicateKeysAndMerge(t *testing.T) {
	n, err := Load([]byte("a: 1\nb: 2\na: 3\nbase: &b {x: 1, y: 2}\nm:\n  <<: *b\n  y: 5\n"))
	if err != nil {
		t.Fatal(err)
	}
	if len(n.Pairs) != 4 || n.Pairs[0].Value.Scalar.String() != "3" {
		t.Errorf("duplicate key handling: %+v", n.Pairs)
	}
	m, _ := n.Get("m")
	x, _ := m.Get("x")
	y, _ := m.Get("y")
	if x.Scalar.String() != "1" || y.Scalar.String() != "5" {
		t.Error("merge key")
	}
}
