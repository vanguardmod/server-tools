// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package catalog

import (
	"errors"
	"strings"
	"testing"
)

// The bundled catalogue must load: a broken cvars.yaml fails the Go
// tests just like it fails the Python ones (tests/test_cvar_database.py).
func TestBundledLoads(t *testing.T) {
	db, err := Bundled()
	if err != nil {
		t.Fatal(err)
	}
	if db.Len() < 400 {
		t.Fatalf("only %d cvars", db.Len())
	}
	for _, name := range []string{"sv_hostname", "g_warmup", "vg_fun_tyranny", "team_maxSoldiers"} {
		if _, ok := db.Lookup(name); !ok {
			t.Errorf("missing %s", name)
		}
	}
	cats := db.Categories()
	for i := 1; i < len(cats); i++ {
		if cats[i-1].Order > cats[i].Order {
			t.Fatal("categories not sorted by order")
		}
	}
	w, _ := db.Lookup("g_warmup")
	if len(w.Requires) != 1 || w.Requires[0].Cvar != "g_doWarmup" || w.InactiveValue.String() != "0" {
		t.Errorf("g_warmup requires/inactive_value: %+v", w)
	}
}

const header = `schema_version: 1
categories:
  - { id: a, label: "A", order: 1 }
cvars:
`

func TestRejections(t *testing.T) {
	cases := []struct{ yaml, want string }{
		{`  x: { type: bool, default: 2, category: a, description: d }`, "bool default must be 0 or 1"},
		{`  x: { type: int, default: 50, range: [0, 10], category: a, description: d }`, "default 50 outside range [0..10]"},
		{`  x: { type: int, default: 5, range: [10, 0], category: a, description: d }`, "range[0]=10 is greater than range[1]=0"},
		{`  x: { type: float, default: 5, range: [0, 1], category: a, description: d }`, "default 5.0 outside range [0.0..1.0]"},
		{`  x: { type: enum, default: z, options: [{value: a, label: A}], category: a, description: d }`, "default 'z' is not in options ['a']"},
		{`  x: { type: enum, default: z, options: [], category: a, description: d }`, "at least one option"},
		{`  x: { type: bitmask, default: 0, flags: [{value: 3, label: x}], category: a, description: d }`, "flag value 3 is not a power of two"},
		{`  x: { type: bitmask, default: 4, flags: [{value: 1, label: x}], category: a, description: d }`, "uses bits outside the declared flags (mask 1)"},
		{`  x: { type: int, default: 1, category: b, description: d }`, "references unknown category 'b'"},
		{`  x: { type: int, default: 1, category: a, description: d, bogus: 1 }`, "Extra inputs are not permitted"},
		{`  x: { type: wat, default: 1, category: a, description: d }`, "does not match any of the expected tags"},
		{`  x: { type: string, default: 5, category: a, description: d }`, "valid string"},
		{`  x: { type: int, default: 1, category: a, description: d, requires: [{cvar: x, value: 1}] }`, "cvar 'x' requires itself"},
		{`  x: { type: int, default: 1, category: a, description: d, requires: [{cvar: y, value: 1}] }`, "requires unknown cvar 'y'"},
		{"  x: { type: int, default: 1, category: a, description: d, requires: [{cvar: y, value: 1}] }\n" +
			"  y: { type: int, default: 1, category: a, description: d, requires: [{cvar: x, value: 1}] }", "circular requires chain: x -> y -> x"},
		{"  x: { type: int, default: 1, category: a, description: d, requires: [{cvar: y, value: true}] }\n" +
			"  y: { type: bool, default: 1, category: a, description: d }", "bool value must be 0 or 1, got True"},
		{"  x: { type: int, default: 1, category: a, description: d, requires: [{cvar: y, value: 1, message: '{nope}'}] }\n" +
			"  y: { type: bool, default: 1, category: a, description: d }", "bad message template"},
		{`  x: { type: int, default: 1, category: a, description: d, inactive_value: x }`, "inactive_value int value expected, got 'x'"},
		{`  x: { type: int, default: 1, category: a, description: d, release: { status: partial } }`, "needs missing_on"},
		{`  x: { type: int, default: 1, category: a, description: d, release: { status: unavailable, missing_on: [a] } }`, "missing_on only makes sense"},
		{"  x: { type: int, default: 1, category: a, description: d }\nnot_configurable:\n  x: why", "listed in both"},
		{"  x: { type: string, default: s, category: a, description: d }\nrules:\n  - { id: r, kind: conflict, when: [{cvar: x, op: '<', value: s}], message: m }", "needs a numeric cvar"},
		{"  x: { type: int, default: 1, category: a, description: d }\nrules:\n  - { id: r, kind: increasing, cvars: [x, x] }", "contains duplicates"},
		{"  x: { type: int, default: 1, category: a, description: d }\nrules:\n  - { id: r, kind: conflict, when: [{cvar: y, op: '==', value: 1}], message: m }", "references unknown cvar 'y'"},
		{"  x: { type: int, default: 1, category: a, description: d }\nrules:\n  - { id: r, kind: conflict, when: [{cvar: x, op: '==', value: 1}], message: '{y}' }", "bad message template"},
	}
	for _, c := range cases {
		_, err := Parse([]byte(header + c.yaml + "\n"))
		if err == nil {
			t.Errorf("accepted:\n%s", c.yaml)
			continue
		}
		if !errors.Is(err, ErrDatabase) || !strings.Contains(err.Error(), c.want) {
			t.Errorf("error %q does not contain %q", err, c.want)
		}
	}
}

func TestTopLevelErrors(t *testing.T) {
	for _, c := range []struct{ yaml, want string }{
		{"- a\n- b\n", "root must be a mapping, got list"},
		{"a: [\n", "is not valid YAML"},
		{"schema_version: 2\ncategories: []\ncvars: {}\n", "schema_version: Input should be 1"},
		{"schema_version: 1\ncategories:\n  - { id: a, label: A, order: 1 }\n  - { id: a, label: B, order: 2 }\ncvars: {}\n", "duplicate category id"},
	} {
		_, err := Parse([]byte(c.yaml))
		if err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%q: got %v, want %q", c.yaml, err, c.want)
		}
	}
}

func TestFloatDefaultsArePythonFloats(t *testing.T) {
	db, err := Parse([]byte(header + "  x: { type: float, default: 2, range: [0, 10], category: a, description: d }\n"))
	if err != nil {
		t.Fatal(err)
	}
	x, _ := db.Lookup("x")
	// pydantic coerces to float: str() is "2.0", like the Python side.
	if x.Default.String() != "2.0" || x.Range.Hi.String() != "10.0" {
		t.Errorf("default %s range %s", x.Default, x.Range.Hi)
	}
}
