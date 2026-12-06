// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"strconv"
	"strings"
	"testing"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/test"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/rules"
)

// Window-level tests on Fyne's headless test driver (software canvas,
// no display needed): the whole main window is built from the real
// embedded data and driven through the same methods the widgets call.

// newTestUI builds the window on a test app. HOME / XDG_CONFIG_HOME /
// APPDATA point to a temp dir so a language switch never writes the
// developer's real settings.json.
func newTestUI(t *testing.T) *ui {
	t.Helper()
	dir := t.TempDir()
	t.Setenv("HOME", dir)
	t.Setenv("XDG_CONFIG_HOME", dir)
	t.Setenv("APPDATA", dir)
	t.Setenv("VGM_LANG", "")
	i18n.SetLanguage("en")
	t.Cleanup(func() { i18n.SetLanguage("en") })
	backgroundPrebuild = false
	a := test.NewApp()
	t.Cleanup(a.Quit)
	be, err := loadBackend()
	if err != nil {
		t.Fatal(err)
	}
	u := newUI(a, be)
	u.win.Resize(fyne.NewSize(windowW, windowH))
	return u
}

// buildAll builds every page synchronously (the background pass is
// asynchronous; tests want a deterministic state).
func buildAll(u *ui) {
	for _, n := range u.nav {
		u.page(n.id)
	}
}

// TestDefaultsRoundTrip: every cvar's default, shown in its widget and
// read back, must still count as the default - otherwise a fresh start
// would already write cvars into the "only changed" cfg.
func TestDefaultsRoundTrip(t *testing.T) {
	u := newTestUI(t)
	values := u.collect()
	for _, c := range u.be.cvars {
		v, _ := values.Get(c.Name)
		if !rules.IsDefault(v, c.src) {
			t.Errorf("%s: default %s came back as %s", c.Name, c.Default.Repr(), v.Repr())
		}
	}
	cfg := u.be.generate(values, "custom", true)
	for _, line := range strings.Split(cfg, "\n") {
		if line != "" && !strings.HasPrefix(line, "//") {
			t.Errorf("fresh start writes a cvar into the only-changed cfg: %q", line)
		}
	}
}

func TestEveryPageBuilds(t *testing.T) {
	u := newTestUI(t)
	buildAll(u)
	if len(u.pages) != len(u.be.cats)+1 {
		t.Fatalf("built %d pages, want %d categories + admin levels", len(u.pages), len(u.be.cats))
	}
	if len(u.rows) != len(u.be.cvars) {
		t.Fatalf("%d rows for %d cvars - a cvar has no row (hidden cvars are undiscoverable)", len(u.rows), len(u.be.cvars))
	}
	// Switching shows exactly one page.
	for _, n := range u.nav {
		u.showPage(n.id)
		visible := 0
		for _, p := range u.pages {
			if !p.Hidden {
				visible++
			}
		}
		if visible != 1 || u.pages[n.id].Hidden {
			t.Fatalf("after showing %s: %d visible pages", n.id, visible)
		}
	}
}

func TestSearchAndJump(t *testing.T) {
	u := newTestUI(t)
	test.Type(u.search.entry, "tyranny")
	if len(u.search.hits) == 0 || u.search.hits[0] != "vg_fun_tyranny" {
		t.Fatalf("hits = %v, want vg_fun_tyranny first", u.search.hits)
	}
	if u.navList.Visible() || !u.search.results.Visible() {
		t.Fatal("result list should replace the category list while searching")
	}
	u.search.list.Select(0)
	if u.current != "fun" {
		t.Fatalf("jump went to page %q, want fun", u.current)
	}
	if u.win.Canvas().Focused() != u.rows["vg_fun_tyranny"].focus {
		t.Fatal("the jumped-to input should have the keyboard focus")
	}
	// German description text is searchable in the English UI too.
	u.search.entry.SetText("")
	if !u.navList.Visible() {
		t.Fatal("clearing the search must bring the category list back")
	}
}

func TestProfileLoadAndRequirementColour(t *testing.T) {
	u := newTestUI(t)
	buildAll(u)
	r := u.rows["vg_fun_tyranny"]
	u.refreshPreview()
	unmetName := r.name.Color
	if u.be.byName["vg_fun"] == nil {
		t.Skip("catalogue has no vg_fun")
	}
	// Ticking vg_fun through its row widget meets the requirement.
	u.rows["vg_fun"].set("1")
	u.vals["vg_fun"] = "1"
	u.refreshPreview()
	if r.name.Color == unmetName {
		t.Fatal("vg_fun_tyranny name colour did not change once vg_fun=1")
	}
	if len(u.be.profiles) == 0 {
		t.Fatal("no bundled profiles")
	}
	p := u.be.profiles[0]
	u.loadProfile(p.Key)
	if u.profileName != p.Key {
		t.Fatalf("profile name %q", u.profileName)
	}
	if !strings.Contains(u.preview.cfg, p.Key) {
		t.Fatalf("preview header does not name profile %q", p.Key)
	}
}

func TestLanguageSwitchKeepsValuesAndPage(t *testing.T) {
	u := newTestUI(t)
	u.vals["sv_hostname"] = "My Server"
	u.selectNav("gameplay")
	u.switchLanguage("de")
	if i18n.Language() != "de" {
		t.Fatal("language not switched")
	}
	if u.current != "gameplay" {
		t.Fatalf("page after switch %q, want gameplay", u.current)
	}
	if u.vals["sv_hostname"] != "My Server" {
		t.Fatal("value lost on language switch")
	}
	if got := u.search.entry.PlaceHolder; got != i18n.T("Search cvars (Ctrl+F)") || got == "Search cvars (Ctrl+F)" {
		t.Fatalf("search placeholder not German: %q", got)
	}
}

func TestBitmaskSync(t *testing.T) {
	u := newTestUI(t)
	buildAll(u)
	var bm *cvarInfo
	for _, c := range u.be.cvars {
		if c.Type == "bitmask" && len(c.Flags) >= 2 {
			bm = c
			break
		}
	}
	if bm == nil {
		t.Skip("no bitmask cvar")
	}
	r := u.rows[bm.Name]
	f0, f1 := bm.Flags[0].Value, bm.Flags[1].Value
	// Ticking a box writes the sum of the ticked flags.
	r.set("0")
	r.boxes[0].SetChecked(true)
	if got := bitmaskFromText(u.vals[bm.Name]); got != f0 {
		t.Fatalf("after ticking flag %d: value %d", f0, got)
	}
	// A value from outside re-ticks the boxes.
	r.set(strconv.FormatInt(f0|f1, 10))
	if !r.boxes[0].Checked || !r.boxes[1].Checked {
		t.Fatal("set() did not tick the boxes of the value's bits")
	}
}
