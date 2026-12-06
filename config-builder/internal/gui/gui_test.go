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
	"fyne.io/fyne/v2/canvas"
	"fyne.io/fyne/v2/test"

	"github.com/vanguardmod/server-tools/config-builder/internal/etcolor"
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

// TestWheelOverEntryScrollsPage pins the 0.10.1 fix for "when my mouse
// is over an input field I can't scroll anymore": a wheel event over a
// number field, a text field and an admin-levels entry must move the
// page's scroll container (wheel.go). test.Scroll picks the target the
// same way the desktop driver does (deepest Scrollable under the
// pointer), so before the fix it hit the entry's inner scroller and the
// page offset stayed put.
func TestWheelOverEntryScrollsPage(t *testing.T) {
	u := newTestUI(t)
	buildAll(u)
	c := u.win.Canvas()
	drv := fyne.CurrentApp().Driver()
	for _, name := range []string{"vg_fun_tyranny_cooldown", "sv_hostname"} {
		// Jump there first: selects the page and scrolls the row into
		// view, away from the top, so both wheel directions can move.
		u.search.entry.SetText(name)
		u.search.list.Select(0)
		r := u.rows[name]
		obj, ok := r.focus.(fyne.CanvasObject)
		if !ok {
			t.Fatalf("%s: focus target is not a canvas object", name)
		}
		pos := drv.AbsolutePositionForObject(obj).Add(fyne.NewPos(5, 5))
		before := r.page.scroll.Offset.Y
		test.Scroll(c, pos, 0, -60) // wheel down
		after := r.page.scroll.Offset.Y
		if after == before {
			test.Scroll(c, pos, 0, 60) // already at the bottom: wheel up
			after = r.page.scroll.Offset.Y
		}
		if after == before {
			t.Errorf("%s: wheel over the field did not scroll the page (offset %v)", name, before)
		}
		u.search.entry.SetText("")
	}
}

// TestColorPreview (0.10.2): colour-code fields get the ET preview,
// which follows every set; other string fields and secrets get none.
func TestColorPreview(t *testing.T) {
	u := newTestUI(t)
	buildAll(u)
	r := u.rows["sv_hostname"]
	if r == nil || r.colorPreview == nil {
		t.Fatal("sv_hostname has no colour preview")
	}
	r.set("^1Vanguard^7Mod")
	objs := r.colorPreview.spans.Objects
	if len(objs) != 2 {
		t.Fatalf("want 2 spans, got %d", len(objs))
	}
	a, b := objs[0].(*canvas.Text), objs[1].(*canvas.Text)
	if a.Text != "Vanguard" || a.Color != etcolor.Palette[1] || b.Text != "Mod" || b.Color != etcolor.Palette[7] {
		t.Errorf("spans: %q %v / %q %v", a.Text, a.Color, b.Text, b.Color)
	}
	// A very long value must not widen the page: the strip claims no
	// width and cuts the text with "…" at its own width.
	long := strings.Repeat("^1red^2green", 60)
	r.set(long)
	if w := r.colorPreview.obj.MinSize().Width; w > 400 {
		t.Errorf("preview MinSize width %v grows with the text", w)
	}
	r.colorPreview.spans.Resize(fyne.NewSize(120, 30))
	var drawn float32
	for _, o := range r.colorPreview.spans.Objects {
		if o.Visible() {
			drawn += o.Size().Width
		}
	}
	if drawn > 120 {
		t.Errorf("spans draw %v px in a 120 px strip", drawn)
	}
	for _, name := range []string{"g_log", "g_password"} {
		if r := u.rows[name]; r != nil && r.colorPreview != nil {
			t.Errorf("%s must not have a colour preview", name)
		}
	}
}
