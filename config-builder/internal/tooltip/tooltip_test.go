// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package tooltip

import (
	"strings"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func TestTooltip(t *testing.T) {
	db, _ := catalog.Bundled()
	g, _ := db.Lookup("vg_fun_gravity")
	tip := Format(g)
	for _, want := range []string{"vg_fun_gravity  (int)\n", "Range:   0 (off) or 100 .. 1600", "Requires: vg_fun=1 (ignored otherwise)"} {
		if !strings.Contains(tip, want) {
			t.Errorf("missing %q in\n%s", want, tip)
		}
	}
	r, _ := db.Lookup("rconpassword")
	if !strings.Contains(Format(r), "Default: (secret — not shown)") {
		t.Error("secret default shown")
	}
}

func TestPasswordSentinel(t *testing.T) {
	c := &catalog.Cvar{Type: catalog.TypeString, Secret: true, Default: value.Str("none")}
	if DisplayValue(c, value.Str(" NONE ")).AsStr() != "" {
		t.Error("display none")
	}
	if StoredValue(c, value.Str("  ")).AsStr() != "none" {
		t.Error("stored empty")
	}
	plain := &catalog.Cvar{Type: catalog.TypeString, Default: value.Str("none")}
	if DisplayValue(plain, value.Str("none")).AsStr() != "none" {
		t.Error("non-secret changed")
	}
}
