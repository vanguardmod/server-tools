// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package profiles

import (
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// WriteProfile -> ParseProfile must give back the same typed values
// (the file format contract; there is no Python writer to compare with).
func TestWriteProfileRoundTrip(t *testing.T) {
	db, _ := catalog.Bundled()
	v := value.NewValues()
	v.Set("sv_hostname", value.Str("^1My \"quoted\" \\ server\n\tč 😀 \u2028 \x01 \u0085"))
	v.Set("sv_maxclients", value.Int(32))
	v.Set("g_friendlyFire", value.Int(1)) // default 1 -> dropped
	v.Set("timelimit", value.Float(1e16))
	v.Set("g_gravity", value.Float(math.Inf(1)))
	v.Set("g_motd", value.Str("yes"))
	v.Set("on", value.Str("0x10"))
	v.Set("custom-thing", value.Bool(true))
	raw := WriteProfile("Mine: \"x\"", "", v, db)
	p, err := ParseProfile("mine.yaml", raw)
	if err != nil {
		t.Fatalf("%v\n%s", err, raw)
	}
	if p.ProfileName != "Mine: \"x\"" || p.HasExtends {
		t.Errorf("header: %+v", p)
	}
	want := []string{"sv_hostname", "sv_maxclients", "timelimit", "g_gravity", "g_motd", "on", "custom-thing"}
	if strings.Join(p.Values.Keys(), ",") != strings.Join(want, ",") {
		t.Fatalf("keys %v\n%s", p.Values.Keys(), raw)
	}
	for _, k := range want {
		a, _ := v.Get(k)
		b, _ := p.Values.Get(k)
		if a.Kind() != b.Kind() || a.Repr() != b.Repr() {
			t.Errorf("%s: wrote %s, read %s", k, a.Repr(), b.Repr())
		}
	}
	// All defaults: still a valid profile.
	empty := WriteProfile("E", "d", value.NewValues(), db)
	if _, err := ParseProfile("e.yaml", empty); err != nil {
		t.Errorf("empty profile: %v\n%s", err, empty)
	}
}

func TestLoadProfileFileExtendsBundled(t *testing.T) {
	db, _ := catalog.Bundled()
	ps, _ := Bundled()
	dir := t.TempDir()
	path := filepath.Join(dir, "mycup.yaml")
	if err := os.WriteFile(path, []byte("profile_name: My cup\nextends: cup\noverrides:\n  sv_hostname: \"x\"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	r, err := LoadProfileFile(path, ps, db)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Join(r.Chain, ",") != "mycup,cup,_base" {
		t.Errorf("chain %v", r.Chain)
	}
	if h, _ := r.Values.Get("sv_hostname"); h.AsStr() != "x" {
		t.Errorf("override lost")
	}
	if fps, _ := r.Values.Get("sv_fps"); fps.String() != "40" {
		t.Errorf("cup value not inherited")
	}
	if _, err := LoadProfileFile(filepath.Join(dir, "missing.yaml"), ps, db); err == nil {
		t.Error("missing file accepted")
	}
}
