// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package pyjson writes JSON exactly like Python's
// json.dump(obj, fp, indent=2) and reads JSON into an order-preserving
// tree.
//
// Why not encoding/json: the CLI's `validate --format json`,
// `admin-levels validate --format json` and `list-cvars --format json`
// outputs are consumed by scripts and documentation generators, and the
// golden tests require them byte-identical to Python. Python's encoder
// escapes every non-ASCII character as \uXXXX (ensure_ascii=True), uses
// ", " / ": " separators with indent, prints floats with repr() ("5.0",
// "NaN", "Infinity") and keeps dict insertion order. encoding/json
// differs in all four (and escapes <, >, & as HTML). settings.json is
// read back with key order preserved so save_language keeps unrelated
// keys where they were, like the Python dict round trip does.
package pyjson

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"math/big"
	"strings"
	"unicode/utf16"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Object is an insertion-ordered JSON object (a Python dict).
type Object struct {
	keys []string
	vals map[string]any
}

// NewObject returns an empty object.
func NewObject() *Object { return &Object{vals: map[string]any{}} }

// Set adds or replaces key; a replaced key keeps its position.
func (o *Object) Set(key string, v any) *Object {
	if _, ok := o.vals[key]; !ok {
		o.keys = append(o.keys, key)
	}
	o.vals[key] = v
	return o
}

// Get returns the value for key.
func (o *Object) Get(key string) (any, bool) {
	v, ok := o.vals[key]
	return v, ok
}

// Keys returns the keys in order.
func (o *Object) Keys() []string { return append([]string(nil), o.keys...) }

// Dumps renders v like json.dumps(v, indent=2) (no trailing newline).
// Supported Go types: nil, bool, string, int, int64, *big.Int, float64,
// value.Value, []any, []string, *Object.
func Dumps(v any) string {
	var b strings.Builder
	encode(&b, v, 0)
	return b.String()
}

func encode(b *strings.Builder, v any, level int) {
	switch x := v.(type) {
	case nil:
		b.WriteString("null")
	case bool:
		if x {
			b.WriteString("true")
		} else {
			b.WriteString("false")
		}
	case string:
		writeString(b, x)
	case int:
		fmt.Fprintf(b, "%d", x)
	case int64:
		fmt.Fprintf(b, "%d", x)
	case *big.Int:
		b.WriteString(x.String())
	case float64:
		writeFloat(b, x)
	case value.Value:
		switch x.Kind() {
		case value.KindNone:
			b.WriteString("null")
		case value.KindBool:
			encode(b, x.AsBool(), level)
		case value.KindInt:
			b.WriteString(x.String())
		case value.KindFloat:
			writeFloat(b, x.AsFloat())
		default:
			writeString(b, x.AsStr())
		}
	case []string:
		items := make([]any, len(x))
		for i, s := range x {
			items[i] = s
		}
		encode(b, items, level)
	case []any:
		if len(x) == 0 {
			b.WriteString("[]")
			return
		}
		b.WriteString("[")
		for i, item := range x {
			if i > 0 {
				b.WriteString(",")
			}
			b.WriteString("\n")
			b.WriteString(strings.Repeat("  ", level+1))
			encode(b, item, level+1)
		}
		b.WriteString("\n")
		b.WriteString(strings.Repeat("  ", level))
		b.WriteString("]")
	case *Object:
		if x == nil || len(x.keys) == 0 {
			b.WriteString("{}")
			return
		}
		b.WriteString("{")
		for i, k := range x.keys {
			if i > 0 {
				b.WriteString(",")
			}
			b.WriteString("\n")
			b.WriteString(strings.Repeat("  ", level+1))
			writeString(b, k)
			b.WriteString(": ")
			encode(b, x.vals[k], level+1)
		}
		b.WriteString("\n")
		b.WriteString(strings.Repeat("  ", level))
		b.WriteString("}")
	default:
		panic(fmt.Sprintf("pyjson: unsupported type %T", v))
	}
}

// writeFloat follows float.__repr__ plus Python's JSON spellings of the
// non-finite values (which are not valid JSON, but are what Python
// writes with the default allow_nan=True).
func writeFloat(b *strings.Builder, f float64) {
	switch {
	case math.IsNaN(f):
		b.WriteString("NaN")
	case math.IsInf(f, 1):
		b.WriteString("Infinity")
	case math.IsInf(f, -1):
		b.WriteString("-Infinity")
	default:
		b.WriteString(pyfmt.FloatRepr(f))
	}
}

// writeString is json.encoder.py_encode_basestring_ascii.
func writeString(b *strings.Builder, s string) {
	b.WriteByte('"')
	for _, r := range s {
		switch r {
		case '"':
			b.WriteString(`\"`)
		case '\\':
			b.WriteString(`\\`)
		case '\n':
			b.WriteString(`\n`)
		case '\r':
			b.WriteString(`\r`)
		case '\t':
			b.WriteString(`\t`)
		case '\b':
			b.WriteString(`\b`)
		case '\f':
			b.WriteString(`\f`)
		default:
			switch {
			case r < 0x20:
				fmt.Fprintf(b, `\u%04x`, r)
			case r < 0x80:
				b.WriteRune(r)
			case r > 0xffff:
				r1, r2 := utf16.EncodeRune(r)
				fmt.Fprintf(b, `\u%04x\u%04x`, r1, r2)
			default:
				fmt.Fprintf(b, `\u%04x`, r)
			}
		}
	}
	b.WriteByte('"')
}

// Loads parses JSON text into nil/bool/string/*big.Int/float64/[]any/
// *Object (Python's json.loads types; objects keep key order, a
// duplicated key keeps its first position with the last value).
func Loads(data []byte) (any, error) {
	dec := json.NewDecoder(bytes.NewReader(data))
	dec.UseNumber()
	v, err := decode(dec)
	if err != nil {
		return nil, err
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, fmt.Errorf("extra data after JSON value")
	}
	return v, nil
}

func decode(dec *json.Decoder) (any, error) {
	tok, err := dec.Token()
	if err != nil {
		return nil, err
	}
	switch t := tok.(type) {
	case json.Delim:
		switch t {
		case '{':
			obj := NewObject()
			for dec.More() {
				kt, err := dec.Token()
				if err != nil {
					return nil, err
				}
				key, _ := kt.(string)
				v, err := decode(dec)
				if err != nil {
					return nil, err
				}
				obj.Set(key, v)
			}
			if _, err := dec.Token(); err != nil {
				return nil, err
			}
			return obj, nil
		case '[':
			var items []any
			for dec.More() {
				v, err := decode(dec)
				if err != nil {
					return nil, err
				}
				items = append(items, v)
			}
			if _, err := dec.Token(); err != nil {
				return nil, err
			}
			if items == nil {
				items = []any{}
			}
			return items, nil
		}
	case json.Number:
		s := t.String()
		if !strings.ContainsAny(s, ".eE") {
			n, ok := new(big.Int).SetString(s, 10)
			if ok {
				return n, nil
			}
		}
		f, err := t.Float64()
		if err != nil {
			return nil, err
		}
		return f, nil
	default:
		return t, nil
	}
	return nil, fmt.Errorf("unexpected JSON token %v", tok)
}
