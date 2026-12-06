// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyjson

import (
	"math"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func TestDumpsLikePython(t *testing.T) {
	obj := NewObject().Set("s", "café \"q\" \U0001F600 <&>").Set("f", 5.0).Set("n", math.NaN()).
		Set("e", []any{}).Set("o", NewObject()).Set("v", value.Float(0.1)).Set("nil", nil).Set("l", []any{1, true})
	want := "{\n  \"s\": \"caf\\u00e9 \\\"q\\\" \\ud83d\\ude00 <&>\",\n  \"f\": 5.0,\n  \"n\": NaN,\n  \"e\": [],\n  \"o\": {},\n" +
		"  \"v\": 0.1,\n  \"nil\": null,\n  \"l\": [\n    1,\n    true\n  ]\n}"
	if got := Dumps(obj); got != want {
		t.Errorf("got\n%s\nwant\n%s", got, want)
	}
}

func TestLoadsKeepsOrder(t *testing.T) {
	v, err := Loads([]byte(`{"b": 1, "a": {"y": 2.50, "x": [1, "s"]}, "b": 3}`))
	if err != nil {
		t.Fatal(err)
	}
	if got := Dumps(v); got != "{\n  \"b\": 3,\n  \"a\": {\n    \"y\": 2.5,\n    \"x\": [\n      1,\n      \"s\"\n    ]\n  }\n}" {
		t.Error(got)
	}
	if _, err := Loads([]byte(`{} x`)); err == nil {
		t.Error("trailing data accepted")
	}
}
