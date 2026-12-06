// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"image/color"
	"os"
	"time"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// The main window: Python gui/main_window.ConfigBuilderApp.
//
//	+-----------------------------------------------------------+
//	| File  Profile  Language / Sprache  Help                   |
//	| Quick Profile: [Cup] [Public] [Scrim]                     |
//	| [search........] | form of the selected   | Live Preview  |
//	| Server Identity  | category (scrolls)     | (server.cfg)  |
//	| ...              |                        | Validation    |
//	| Server Admin     |                        | [x] write all |
//	|   Admin levels   |                        | Refresh Export|
//	+-----------------------------------------------------------+
//
// State that must survive a rebuild (language switch) lives on ui, not
// in widgets: the widget text of every cvar (vals), the profile name,
// the admin levels and the "write all" toggle.

// Window / layout constants.
const (
	windowW, windowH = 1320, 860 // same start size as the Tk tool
	// navWidth is the width of the category list / search column.
	navWidth = 230
	// formShare is the share of the window the form side gets at start
	// (the rest is the cfg preview). 0.63 instead of the Tk tool's 0.6:
	// it is the smallest share at which the widest page (Fun Mode, long
	// cvar names) fits without a horizontal scrollbar at the default
	// window size, and the preview still shows its 52-column header.
	formShare = 0.63
	// refreshDelay is the quiet time after the last edit before the
	// preview and validation are rebuilt (Python REFRESH_DELAY_MS).
	refreshDelay = 100 * time.Millisecond
	// adminCategory is followed by the admin levels page in the list.
	adminCategory = "admin"
	// adminLevelsPage is the nav id of that page; "__" cannot occur in a
	// cvars.yaml category id.
	adminLevelsPage = "__adminlevels"
	// languageMenuLabel is bilingual and never translated, so a user
	// stuck in a language they cannot read still finds the way back.
	languageMenuLabel = "Language / Sprache"
)

// flashColor is the background the cvar name blinks in after a jump.
var flashColor = color.NRGBA{R: 0xff, G: 0xe0, B: 0x66, A: 0xff}

// backgroundPrebuild switches the background page builder on. The unit
// tests turn it off: Fyne's test driver runs fyne.DoAndWait callbacks
// on the calling goroutine instead of a main loop, so the builder would
// race with the test; the tests build pages synchronously instead.
var backgroundPrebuild = true

// valueSet is what the core packages take: the ordered cvar values.
type valueSet = *value.Values

// navEntry is one line of the category list.
type navEntry struct {
	id    string
	label string
	sub   bool // indented sub entry (admin levels file)
}

type ui struct {
	app fyne.App
	win fyne.Window
	be  *backend

	// vals is the widget text of every cvar (display form, see model.go),
	// keyed by name. Source of truth for preview, export and rebuilds.
	vals map[string]string
	// loading suppresses the input change callbacks while values are
	// pushed into the widgets programmatically.
	loading bool
	// profileName is the English profile key shown in the cfg header.
	profileName string
	writeAll    bool
	levels      *levelsState

	refresh *Debouncer

	// Rebuilt on every language switch:
	rows map[string]*cvarRow
	// pages holds every built page, each wrapped in its own Container
	// (see showPage for why), keyed by nav id.
	pages   map[string]*fyne.Container
	catPgs  map[string]*catPage
	nav     []navEntry
	navList *widget.List
	holder  *fyne.Container // all built pages; only the selected one is visible
	current string
	preview *previewPanel
	search  *searchPanel
	split   *container.Split
	// gen invalidates the background page builder of a previous build.
	gen int

	timing bool
	t0     time.Time
}

// newUI loads the data and builds the window (not shown yet).
func newUI(a fyne.App, be *backend) *ui {
	u := &ui{
		app:         a,
		be:          be,
		vals:        map[string]string{},
		profileName: "custom",
		levels:      newLevelsState(),
		timing:      os.Getenv("VGCB_TIMING") != "",
		t0:          processStart,
	}
	u.refresh = NewDebouncer(refreshDelay, fyne.Do, u.refreshPreview)
	for _, c := range be.cvars {
		u.vals[c.Name] = displayText(c, c.Default)
	}
	u.win = a.NewWindow("VanguardMod Config Builder v" + be.version)
	u.win.Resize(fyne.NewSize(windowW, windowH))
	u.win.SetMaster()
	u.build(firstCategory(be))
	return u
}

func firstCategory(be *backend) string {
	if len(be.cats) > 0 {
		return be.cats[0].ID
	}
	return ""
}

// build (re)creates menu and content in the current language and shows
// page `selected`. Values and levels survive (they live on u).
func (u *ui) build(selected string) {
	u.gen++
	u.refresh.Cancel()
	u.rows = map[string]*cvarRow{}
	u.pages = map[string]*fyne.Container{}
	u.catPgs = map[string]*catPage{}
	u.preview = nil
	u.win.SetMainMenu(u.buildMenu())

	u.nav = nil
	for _, c := range u.be.cats {
		u.nav = append(u.nav, navEntry{id: c.ID, label: i18n.T(c.Label)})
		if c.ID == adminCategory {
			u.nav = append(u.nav, navEntry{id: adminLevelsPage, label: i18n.T("Admin levels file"), sub: true})
		}
	}
	u.holder = container.New(&pageStack{})
	u.navList = widget.NewList(
		func() int { return len(u.nav) },
		func() fyne.CanvasObject {
			return container.New(&indent{}, widget.NewLabel("Template category"))
		},
		func(id widget.ListItemID, o fyne.CanvasObject) {
			box := o.(*fyne.Container)
			lay := box.Layout.(*indent)
			lay.left = 0
			if u.nav[id].sub {
				lay.left = 18
			}
			box.Objects[0].(*widget.Label).SetText(u.nav[id].label)
			box.Refresh()
		},
	)
	u.navList.OnSelected = func(id widget.ListItemID) {
		if id >= 0 && id < len(u.nav) {
			u.showPage(u.nav[id].id)
		}
	}
	u.search = u.newSearchPanel()
	navCol := container.New(&fixedWidth{w: navWidth},
		container.NewBorder(u.search.entry, nil, nil, nil,
			container.NewStack(u.navList, u.search.results)))

	// Quick profile buttons (one per bundled profile).
	quick := []fyne.CanvasObject{widget.NewLabelWithStyle(i18n.T("Quick Profile"), fyne.TextAlignLeading, fyne.TextStyle{Bold: true})}
	for _, p := range u.be.profiles {
		p := p
		quick = append(quick, widget.NewButton(i18n.T(p.Label), func() { u.loadProfile(p.Key) }))
	}
	left := container.NewBorder(container.NewHBox(quick...), nil,
		container.NewHBox(navCol, widget.NewSeparator()), nil, u.holder)

	u.preview = u.newPreviewPanel()
	u.split = container.NewHSplit(left, u.preview.obj)
	u.split.Offset = formShare
	u.win.SetContent(u.split)

	if selected == "" {
		selected = firstCategory(u.be)
	}
	u.selectNav(selected)
	u.refreshPreview()
	u.startPrebuild()
}

// selectNav highlights id in the list (which shows its page via
// OnSelected).
func (u *ui) selectNav(id string) {
	for i, n := range u.nav {
		if n.id == id {
			u.navList.Select(i)
			u.navList.ScrollTo(i)
			return
		}
	}
}

// page returns the page id, building it if the background pass has
// not reached it yet. A new page is added to the holder hidden.
func (u *ui) page(id string) *fyne.Container {
	if p, ok := u.pages[id]; ok {
		return p
	}
	var obj fyne.CanvasObject
	if id == adminLevelsPage {
		obj = u.buildAdminLevelsPage()
	} else {
		cp := u.buildPage(id)
		u.catPgs[id] = cp
		obj = cp.obj
	}
	wrap := container.NewStack(obj)
	wrap.Hidden = true
	u.pages[id] = wrap
	// Appended without holder.Refresh(): Fyne walks the object tree
	// anew for every frame and event, and a Refresh would recurse into
	// every page (see showPage).
	u.holder.Objects = append(u.holder.Objects, wrap)
	return wrap
}

// showPage makes the (already built) page of id the visible one.
//
// How, and why not simply replace the holder's content and call
// Refresh: Container.Refresh recurses into every child and makes Fyne
// re-create the text textures of the whole page - for the 200-row Fun
// page that measured ~600 ms per switch. Instead every page sits in its
// own wrapper Container in the holder; a switch flips the Hidden flags
// of two wrappers (Container.Show/Hide do not refresh children) and
// marks the canvas dirty, so the next frame simply draws the other
// subtree with its cached textures. The page is resized to the holder
// first, which is a no-op when the background pass already laid it out.
func (u *ui) showPage(id string) {
	start := time.Now()
	p := u.page(id)
	built := time.Since(start)
	if old, ok := u.pages[u.current]; ok && old != p {
		old.Hidden = true
	}
	u.current = id
	p.Resize(u.holder.Size())
	p.Hidden = false
	if c, ok := u.win.Canvas().(interface{ SetDirty() }); ok {
		c.SetDirty()
	}
	if u.timing {
		logTiming("page %s shown in %s (get/build %s)", id, time.Since(start), built)
	}
}

// startPrebuild builds every page that does not exist yet, one per
// main-loop turn, from a goroutine that hands each build to the UI
// thread with fyne.DoAndWait. Between two pages the main loop paints and
// handles input, so the window stays responsive while the remaining
// pages are prepared; by the time the admin clicks a category its page
// is usually ready, and switching is then only a container swap.
func (u *ui) startPrebuild() {
	if !backgroundPrebuild {
		return
	}
	gen := u.gen
	ids := make([]string, 0, len(u.nav))
	for _, n := range u.nav {
		ids = append(ids, n.id)
	}
	go func() {
		start := time.Now()
		for _, id := range ids {
			stale := false
			fyne.DoAndWait(func() {
				if gen != u.gen {
					stale = true
					return
				}
				p := u.page(id)
				// Lay the page out now, at the size it will be shown
				// in: the first layout of a 200-row page (text
				// measuring, wrapping) is the expensive part of
				// showing it, and doing it here means the later swap
				// into view finds the size unchanged and has nothing
				// left to do.
				if sz := u.holder.Size(); sz.Width > 0 {
					p.Resize(sz)
				}
			})
			if stale {
				return
			}
		}
		if u.timing {
			logTiming("all %d pages built in background in %s", len(ids), time.Since(start))
		}
	}()
}

// collect snapshots the GUI state into the values the core packages
// take (catalogue order; Python _collect_values).
func (u *ui) collect() valueSet {
	out := value.NewValues()
	for _, c := range u.be.cvars {
		out.Set(c.Name, widgetValue(c, u.vals[c.Name]))
	}
	return out
}

// apply pushes cfg-form values into the GUI (profile load, cfg import).
func (u *ui) apply(values valueSet) {
	u.loading = true
	defer func() { u.loading = false }()
	values.Each(func(name string, v value.Value) {
		c, ok := u.be.byName[name]
		if !ok {
			return
		}
		text := displayText(c, v)
		u.vals[name] = text
		if r, ok := u.rows[name]; ok && r.set != nil {
			r.set(text)
		}
	})
}

// refreshPreview regenerates cfg + validation now and recolours the
// requirement hints of all built rows.
func (u *ui) refreshPreview() {
	u.refresh.Cancel()
	if u.preview == nil {
		return
	}
	start := time.Now()
	values := u.collect()
	u.preview.render(u.be.generate(values, u.profileName, !u.writeAll), u.be.validate(values))
	for _, r := range u.rows {
		u.colourRow(r, values)
	}
	if u.timing {
		logTiming("preview refresh (write all=%v) in %s", u.writeAll, time.Since(start))
	}
}

// loadProfile applies a bundled profile.
func (u *ui) loadProfile(key string) {
	for _, p := range u.be.profiles {
		if p.Key == key {
			u.apply(p.Values)
			u.profileName = key
			u.refreshPreview()
			return
		}
	}
}

// switchLanguage activates lang, saves it and rebuilds the window in
// it; values and the selected page survive (they live on u).
func (u *ui) switchLanguage(lang string) {
	if lang == i18n.Language() {
		return
	}
	i18n.SetLanguage(lang)
	// "" = the default settings.json path (shared with the Tk tool).
	saved := i18n.SaveLanguage(lang, "")
	u.be.languageChanged()
	u.build(u.current)
	if !saved {
		u.showWarning(i18n.T("Language"), fill(i18n.T("The language was switched, but the choice could not be saved:\n{path}"),
			"path", i18n.SettingsPath()))
	}
}

// gotoCvar shows name's page, scrolls its row into view (with a little
// context above it), flashes the name and focuses the input.
func (u *ui) gotoCvar(name string) {
	c, ok := u.be.byName[name]
	if !ok {
		return
	}
	u.selectNav(c.Category)
	u.showPage(c.Category)
	r := u.rows[name]
	cp := u.catPgs[c.Category]
	if r == nil || cp == nil {
		return
	}
	// The row's Y inside the page box is valid once the page was laid
	// out at the current width; force that layout now (a page shown for
	// the first time has not been through a frame yet).
	cp.scroll.Refresh()
	y := r.obj.Position().Y + cp.box.Position().Y
	cp.scroll.ScrollToOffset(fyne.NewPos(0, max(0, y-24)))
	u.flash(r)
	if r.focus != nil {
		u.win.Canvas().Focus(r.focus)
	}
}

// flash blinks the row's name background so the eye finds it.
func (u *ui) flash(r *cvarRow) {
	const times = 6
	gen := u.gen
	go func() {
		for i := 0; i < times; i++ {
			on := i%2 == 0
			fyne.DoAndWait(func() {
				if gen != u.gen {
					return
				}
				if on {
					r.flash.FillColor = flashColor
				} else {
					r.flash.FillColor = color.Transparent
				}
				r.flash.Refresh()
			})
			time.Sleep(250 * time.Millisecond)
		}
		fyne.Do(func() {
			r.flash.FillColor = color.Transparent
			r.flash.Refresh()
		})
	}()
}

// showWarning shows a warning message box (same look as showInfo).
func (u *ui) showWarning(title, msg string) { u.showInfo(title, msg) }

// boldLabel is a label in bold.
func boldLabel(text string) *widget.Label {
	return widget.NewLabelWithStyle(text, fyne.TextAlignLeading, fyne.TextStyle{Bold: true})
}
