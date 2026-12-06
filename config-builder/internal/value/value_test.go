// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package value

import (
	"math"
	"testing"
)

func TestStrAndEquality(t *testing.T) {
	for _, c := range []struct {
		v    Value
		s, r string
	}{
		{Int(5), "5", "5"}, {Float(5), "5.0", "5.0"}, {Float(0.05), "0.05", "0.05"}, {Bool(true), "True", "True"},
		{Str("it's"), "it's", `"it's"`}, {None(), "None", "None"}, {Float(1e16), "1e+16", "1e+16"},
	} {
		if c.v.String() != c.s || c.v.Repr() != c.r {
			t.Errorf("%v: str %q repr %q", c.v, c.v.String(), c.v.Repr())
		}
	}
	eq := [][2]Value{{Bool(true), Int(1)}, {Int(20), Float(20)}, {Str("a"), Str("a")}, {None(), None()}}
	for _, p := range eq {
		if !p[0].Equal(p[1]) {
			t.Errorf("%s != %s", p[0].Repr(), p[1].Repr())
		}
	}
	ne := [][2]Value{{Str("1"), Int(1)}, {Float(math.NaN()), Float(math.NaN())}, {None(), Int(0)}, {Float(math.Inf(1)), Int(1)}}
	for _, p := range ne {
		if p[0].Equal(p[1]) {
			t.Errorf("%s == %s", p[0].Repr(), p[1].Repr())
		}
	}
	if n, ok := Float(-5.9).ToInt(); !ok || n.Int64() != -5 {
		t.Error("int() truncates toward zero")
	}
}

func TestValuesOrder(t *testing.T) {
	m := NewValues()
	m.Set("b", Int(1))
	m.Set("a", Int(2))
	m.Set("b", Int(3))
	m.Delete("x")
	if k := m.Keys(); len(k) != 2 || k[0] != "b" {
		t.Errorf("keys %v", k)
	}
	if v, _ := m.Get("b"); v.String() != "3" {
		t.Error("overwrite keeps position, replaces value")
	}
	m.Delete("b")
	if m.Keys()[0] != "a" || m.Len() != 1 {
		t.Error("delete")
	}
}
