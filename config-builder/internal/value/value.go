// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package value models a cvar value the way the Python implementation
// sees it: a Python object of type None, bool, int, float or str.
//
// Why not just strings: the Python code writes `set name "{value}"`
// with str(value), compares values with ==, and coerces with int() /
// float(). Where a value comes from decides its Python type — the cfg
// parser turns int/bool/bitmask cvars into ints and float cvars into
// floats, profile YAMLs give ints/floats/bools/strings, the Tk GUI holds
// ints (IntVar) or strings (StringVar). The type changes the output:
// float 800.0 is written "800.0", the string "800" is written "800",
// YAML true is written "True". To stay byte-identical every value keeps
// its Python type, and this package reproduces str(), repr(), ==, int()
// and float() for it.
package value

import (
	"math"
	"math/big"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// Kind is the Python type of a Value.
type Kind int

// The five Python types a cvar value can have.
const (
	KindNone Kind = iota
	KindBool
	KindInt
	KindFloat
	KindStr
)

// Value is one immutable Python scalar. The zero Value is None.
type Value struct {
	kind Kind
	b    bool
	i    *big.Int // Python ints are unbounded (see pyfmt.ParseInt)
	f    float64
	s    string
}

// None returns Python's None.
func None() Value { return Value{} }

// Bool returns a Python bool.
func Bool(b bool) Value { return Value{kind: KindBool, b: b} }

// Int returns a Python int.
func Int(n int64) Value { return Value{kind: KindInt, i: big.NewInt(n)} }

// BigInt returns a Python int of any size (the argument is copied).
func BigInt(n *big.Int) Value { return Value{kind: KindInt, i: new(big.Int).Set(n)} }

// Float returns a Python float.
func Float(f float64) Value { return Value{kind: KindFloat, f: f} }

// Str returns a Python str.
func Str(s string) Value { return Value{kind: KindStr, s: s} }

// Kind reports the Python type.
func (v Value) Kind() Kind { return v.kind }

// IsNone reports whether v is None.
func (v Value) IsNone() bool { return v.kind == KindNone }

// AsBool returns the bool payload (false for other kinds).
func (v Value) AsBool() bool { return v.kind == KindBool && v.b }

// AsStr returns the str payload ("" for other kinds); use String() for
// Python's str() of any kind.
func (v Value) AsStr() string {
	if v.kind == KindStr {
		return v.s
	}
	return ""
}

// AsFloat returns the float payload (0 for other kinds).
func (v Value) AsFloat() float64 {
	if v.kind == KindFloat {
		return v.f
	}
	return 0
}

// AsBigInt returns a copy of the int payload (nil for other kinds).
func (v Value) AsBigInt() *big.Int {
	if v.kind != KindInt {
		return nil
	}
	return new(big.Int).Set(v.i)
}

// AsInt64 returns the int payload and whether it is an int that fits.
func (v Value) AsInt64() (int64, bool) {
	if v.kind != KindInt || !v.i.IsInt64() {
		return 0, false
	}
	return v.i.Int64(), true
}

// String is Python's str(v): "None", "True"/"False", the decimal int,
// float repr ("5.0", "1e-05") or the text itself.
func (v Value) String() string {
	switch v.kind {
	case KindBool:
		if v.b {
			return "True"
		}
		return "False"
	case KindInt:
		return v.i.String()
	case KindFloat:
		return pyfmt.FloatRepr(v.f)
	case KindStr:
		return v.s
	}
	return "None"
}

// Repr is Python's repr(v); differs from String only for str (quoted).
func (v Value) Repr() string {
	if v.kind == KindStr {
		return pyfmt.Repr(v.s)
	}
	return v.String()
}

// numeric returns v as a number for Python's cross-type numeric
// equality (bool, int and float compare by value: True == 1 == 1.0).
func (v Value) numeric() (*big.Float, bool, bool) {
	switch v.kind {
	case KindBool:
		if v.b {
			return big.NewFloat(1), false, true
		}
		return big.NewFloat(0), false, true
	case KindInt:
		return new(big.Float).SetInt(v.i), false, true
	case KindFloat:
		if math.IsNaN(v.f) {
			return nil, true, true
		}
		if math.IsInf(v.f, 0) {
			return nil, false, true
		}
		return big.NewFloat(v.f), false, true
	}
	return nil, false, false
}

// Equal is Python's ==. Numbers compare by value across bool/int/float
// (so a profile's YAML `true` equals the int 1 and 20.0 equals 20),
// str equals only str, None equals only None, NaN equals nothing.
func (v Value) Equal(o Value) bool {
	if v.kind == KindStr || o.kind == KindStr {
		return v.kind == o.kind && v.s == o.s
	}
	if v.kind == KindNone || o.kind == KindNone {
		return v.kind == o.kind
	}
	if v.kind == KindFloat && o.kind == KindFloat {
		return v.f == o.f
	}
	if (v.kind == KindFloat && math.IsInf(v.f, 0)) || (o.kind == KindFloat && math.IsInf(o.f, 0)) {
		return v.kind == o.kind && v.f == o.f
	}
	a, an, _ := v.numeric()
	b, bn, _ := o.numeric()
	if an || bn {
		return false
	}
	return a.Cmp(b) == 0
}

// ToInt is Python's int(v): str is parsed (pyfmt.ParseInt), float is
// truncated toward zero (int(5.9) == 5), bool is 0/1. None, NaN and
// infinities fail (Python raises TypeError/ValueError/OverflowError).
func (v Value) ToInt() (*big.Int, bool) {
	switch v.kind {
	case KindBool:
		if v.b {
			return big.NewInt(1), true
		}
		return big.NewInt(0), true
	case KindInt:
		return new(big.Int).Set(v.i), true
	case KindFloat:
		if math.IsNaN(v.f) || math.IsInf(v.f, 0) {
			return nil, false
		}
		n, _ := big.NewFloat(math.Trunc(v.f)).Int(nil)
		return n, true
	case KindStr:
		return pyfmt.ParseInt(v.s)
	}
	return nil, false
}

// ToFloat is Python's float(v): str is parsed (pyfmt.ParseFloat), ints
// and bools convert. None fails (TypeError in Python).
func (v Value) ToFloat() (float64, bool) {
	switch v.kind {
	case KindBool:
		if v.b {
			return 1, true
		}
		return 0, true
	case KindInt:
		f, _ := new(big.Float).SetInt(v.i).Float64()
		return f, true
	case KindFloat:
		return v.f, true
	case KindStr:
		return pyfmt.ParseFloat(v.s)
	}
	return 0, false
}
