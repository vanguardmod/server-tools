// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package search

import (
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

func TestSearch(t *testing.T) {
	db, _ := catalog.Bundled()
	de, _ := i18n.Catalogue("de")
	if got := Search("tyranny", db, de, db.Categories()); len(got) == 0 || got[0] != "vg_fun_tyranny" {
		t.Errorf("tyranny -> %v", got)
	}
	if got := Search("   ", db, de, nil); got != nil {
		t.Error("blank query must return nothing")
	}
	// German text, casefolded: "Spaß" matches "spass".
	if len(Search("spass", db, de, db.Categories())) == 0 {
		t.Error("casefold of German category label")
	}
	for _, name := range Search("fun slap", db, de, nil) {
		c, _ := db.Lookup(name)
		if c == nil {
			t.Fatal(name)
		}
	}
}
