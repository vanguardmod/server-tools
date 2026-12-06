// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package profiles

import (
	"strings"
	"testing"
	"testing/fstest"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
)

func set(t *testing.T, files map[string]string) (*Set, error) {
	t.Helper()
	fsys := fstest.MapFS{}
	for name, body := range files {
		fsys["p/"+name] = &fstest.MapFile{Data: []byte(body)}
	}
	return LoadFS(fsys, "p")
}

func TestBundled(t *testing.T) {
	ps, err := Bundled()
	if err != nil {
		t.Fatal(err)
	}
	db, _ := catalog.Bundled()
	if got := strings.Join(ps.ListNames(), ","); got != "cup,public,scrim" {
		t.Fatalf("ListNames = %s", got)
	}
	r, err := ps.Resolve("cup", db)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Join(r.Chain, ",") != "cup,_base" || r.ProfileName != "Cup / Tournament" {
		t.Errorf("chain %v name %q", r.Chain, r.ProfileName)
	}
	if v, _ := r.Values.Get("sv_fps"); v.String() != "40" {
		t.Errorf("cup sv_fps = %s", v)
	}
}

func TestResolveErrors(t *testing.T) {
	base := "profile_name: B\nvalues:\n  a: 1\n"
	cases := []struct {
		files   map[string]string
		resolve string
		want    string
	}{
		{map[string]string{"_base.yaml": base}, "nope", "unknown profile: 'nope'"},
		{map[string]string{"x.yaml": "profile_name: X\nextends: ghost\noverrides:\n  a: 2\n"}, "x", "profile 'x' extends unknown profile 'ghost'"},
		{map[string]string{"x.yaml": "profile_name: X\nextends: x\noverrides: {}\n"}, "x", "circular inheritance: x -> x"},
		{map[string]string{"x.yaml": "profile_name: X\nextends: y\n", "y.yaml": "profile_name: Y\nextends: x\n"}, "x", "circular inheritance: x -> y -> x"},
		{map[string]string{
			"a.yaml": "profile_name: A\nextends: b\n", "b.yaml": "profile_name: B\nextends: c\n",
			"c.yaml": "profile_name: C\nextends: d\n", "d.yaml": "profile_name: D\nextends: e\n",
			"e.yaml": "profile_name: E\n"}, "a", "inheritance depth exceeds 4: a -> b -> c -> d -> e"},
	}
	for _, c := range cases {
		ps, err := set(t, c.files)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := ps.Resolve(c.resolve, nil); err == nil || err.Error() != c.want {
			t.Errorf("got %v, want %q", err, c.want)
		}
	}
}

func TestUnknownCvarWithValidation(t *testing.T) {
	db, _ := catalog.Bundled()
	ps, _ := set(t, map[string]string{"x.yaml": "profile_name: X\nvalues:\n  zzz: 1\n  aaa: 2\n"})
	_, err := ps.Resolve("x", db)
	if err == nil || err.Error() != "profile 'x' references unknown cvar(s): ['aaa', 'zzz']" {
		t.Errorf("got %v", err)
	}
	if _, err := ps.Resolve("x", nil); err != nil {
		t.Errorf("without validation: %v", err)
	}
}

func TestChildZeroOverridesParent(t *testing.T) {
	ps, _ := set(t, map[string]string{
		"_b.yaml": "profile_name: B\nvalues:\n  g_warmup: 30\n  sv_fps: 20\n",
		"c.yaml":  "profile_name: C\nextends: _b\noverrides:\n  g_warmup: 0\n"})
	r, _ := ps.Resolve("c", nil)
	if v, _ := r.Values.Get("g_warmup"); v.String() != "0" {
		t.Errorf("g_warmup = %s", v)
	}
	if strings.Join(r.Values.Keys(), ",") != "g_warmup,sv_fps" {
		t.Errorf("order %v", r.Values.Keys())
	}
}

func TestSchemaErrors(t *testing.T) {
	for _, c := range []struct{ body, want string }{
		{"profile_name: X\nextends: b\nvalues:\n  a: 1\n", "must use `overrides:`, not `values:`"},
		{"profile_name: X\noverrides:\n  a: 1\n", "must use `values:`, not `overrides:`"},
		{"profile_name: X\nbogus: 1\n", "Extra inputs are not permitted"},
		{"description: no name\n", "profile_name: Field required"},
		{"- 1\n", "root must be a mapping, got list"},
		{"a: [\n", "is not valid YAML"},
	} {
		_, err := set(t, map[string]string{"x.yaml": c.body})
		if err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%q: got %v, want %q", c.body, err, c.want)
		}
	}
}
