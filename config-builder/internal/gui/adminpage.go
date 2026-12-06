// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/dialog"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/adminlevels"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
)

// Editor page for the admin levels file (vg_adminlevels.cfg; Python
// gui/admin_levels_page.py): level list on the left, the selected
// level's number / name / greeting on the right, one checkbox per
// permission below, validation and import/export at the bottom.
//
// The levels live in levelsState on the ui, not in the widgets, so a
// rebuild (language switch) loses no edit. All parsing, checking and
// writing is internal/adminlevels, shared with the CLI's admin-levels
// subcommand. The admin DATABASE (vg_admin.db) is never touched: the
// server owns it.

const (
	// samplePlayer is the player name used in the greeting preview.
	samplePlayer = "Player"
	// permColumns: three short "name (letter)" boxes per row fit the
	// form pane; what a permission grants is in its tooltip.
	permColumns = 3
	// maxStatusIssues / maxImportIssues cap the listed issues.
	maxStatusIssues = 6
	maxImportIssues = 12
	maxErrorIssues  = 8
)

// levelsState is everything the page edits (Python AdminLevelsState).
type levelsState struct {
	levels   []adminlevels.Level
	selected int
	// writeWithCfg: "Export server.cfg" also writes the levels file
	// next to it (checkbox on the page).
	writeWithCfg bool
}

func newLevelsState() *levelsState {
	return &levelsState{levels: adminlevels.DefaultLevels(), writeWithCfg: true}
}

func (s *levelsState) current() *adminlevels.Level {
	if s.selected >= 0 && s.selected < len(s.levels) {
		// Pointer into the slice: edits go straight into the model.
		return &s.levels[s.selected]
	}
	return nil
}

// levelsFileName is the name to write the levels file under, from the
// vg_adminlevels field; the mod falls back to the default name for an
// unsafe value, so the export does the same.
func levelsFileName(v string) string {
	if adminlevels.SafeFileName(v) {
		return v
	}
	return adminlevels.DefaultFilename
}

func (u *ui) currentLevelsFileName() string {
	return levelsFileName(u.collectOne("vg_adminlevels"))
}

// collectOne returns the cfg-form text of one cvar ("" if unknown).
func (u *ui) collectOne(name string) string {
	c, ok := u.be.byName[name]
	if !ok {
		return ""
	}
	return widgetValue(c, u.vals[name]).String()
}

func (u *ui) buildAdminLevelsPage() fyne.CanvasObject {
	st := u.levels
	loading := false

	// One literal (no "+" concatenation): the translation scanner of
	// tests/test_i18n.py only sees single-literal i18n.T arguments.
	intro := widget.NewLabel(i18n.T("Levels of the admin system: number, name, greeting and the commands each level may use. Saved as the levels file (vg_adminlevels) in the mod's home directory; the admin database (vg_admin.db) is managed by the server and not edited here."))
	intro.Wrapping = fyne.TextWrapWord

	// The page's scroll container, assigned at the end; the wheel over
	// the three entries is forwarded to it (wheel.go, 0.10.1).
	var pageScroll *container.Scroll
	scrollTarget := func() *container.Scroll { return pageScroll }
	levelEntry := widget.NewEntry()
	nameEntry := widget.NewEntry()
	greetEntry := widget.NewEntry()
	// 0.10.2: the greeting preview is drawn in the game's colours
	// (colorpreview.go) instead of showing raw "^3...^7" codes; [n] is
	// filled with samplePlayer and [l] with the level name, like the mod.
	greetPreview := newColorPreview()
	// "(no greeting)" stays a normal label: it is a UI note, not game text.
	noGreeting := widget.NewLabel(i18n.T("(no greeting)"))
	greetBox := container.NewVBox(greetPreview.obj, noGreeting)
	showGreeting := func(text string, has bool) {
		greetPreview.Set(text)
		if has {
			greetPreview.obj.Show()
			noGreeting.Hide()
		} else {
			greetPreview.obj.Hide()
			noGreeting.Show()
		}
	}
	letters := widget.NewLabel("")
	letters.Wrapping = fyne.TextWrapWord
	status := widget.NewLabel("")
	status.Wrapping = fyne.TextWrapWord

	list := widget.NewList(
		func() int { return len(st.levels) },
		func() fyne.CanvasObject {
			return container.NewBorder(nil, nil, container.New(&fixedWidth{w: 64}, widget.NewLabel("999999")), nil, widget.NewLabel("Name"))
		},
		func(id widget.ListItemID, o fyne.CanvasObject) {
			box := o.(*fyne.Container)
			lv := st.levels[id]
			// Border puts the center object first, the left one second.
			box.Objects[0].(*widget.Label).SetText(lv.Name)
			box.Objects[1].(*fyne.Container).Objects[0].(*widget.Label).SetText(strconv.FormatInt(lv.Level, 10))
		},
	)

	permChecks := map[string]*widget.Check{}
	var permCells []fyne.CanvasObject
	perms := adminlevels.Permissions
	rows := (len(perms) + permColumns - 1) / permColumns
	// Column-major order, so the table reads top to bottom like the
	// mod's documentation.
	grid := make([]fyne.CanvasObject, rows*permColumns)
	for i, p := range perms {
		p := p
		chk := widget.NewCheck("", nil)
		permChecks[p.Name] = chk
		label := widget.NewLabel(p.Name + " (" + p.Letter + ")")
		cell := container.NewBorder(nil, nil, chk, nil,
			newTipArea(newTapArea(label, func() { chk.SetChecked(!chk.Checked) }),
				func() string { return i18n.T(adminlevels.PermissionLabels[p.Name]) }))
		grid[(i%rows)*permColumns+i/rows] = cell
	}
	for _, c := range grid {
		if c == nil {
			c = widget.NewLabel("")
		}
		permCells = append(permCells, c)
	}

	refreshStatus := func() {
		iss := adminlevels.ValidateLevels(st.levels)
		if len(iss) == 0 {
			status.Importance = widget.SuccessImportance
			status.SetText(fill(i18n.T("Levels file OK ({count} levels)"), "count", strconv.Itoa(len(st.levels))))
			return
		}
		lines := []string{issues.Summarize(iss)}
		for i, is := range issues.SortBySeverity(iss) {
			if i >= maxStatusIssues {
				break
			}
			lines = append(lines, "• "+is.String())
		}
		status.Importance = widget.WarningImportance
		if len(issues.ErrorsOnly(iss)) > 0 {
			status.Importance = widget.DangerImportance
		}
		status.SetText(strings.Join(lines, "\n"))
	}
	refreshDerived := func() {
		lv := st.current()
		if lv == nil {
			showGreeting("", true)
			letters.SetText("")
			return
		}
		if lv.Greeting != "" {
			showGreeting(adminlevels.FormatGreeting(lv.Greeting, samplePlayer, lv.Name), true)
		} else {
			showGreeting("", false)
		}
		l := adminlevels.LettersOf(lv.Permissions())
		if l == "" {
			l = "-"
		}
		letters.SetText(fill(i18n.T("Letters: {letters}"), "letters", l))
	}
	loadFields := func() {
		lv := st.current()
		loading = true
		if lv != nil {
			levelEntry.SetText(strconv.FormatInt(lv.Level, 10))
			nameEntry.SetText(lv.Name)
			greetEntry.SetText(lv.Greeting)
		} else {
			levelEntry.SetText("")
			nameEntry.SetText("")
			greetEntry.SetText("")
		}
		var have adminlevels.PermSet
		if lv != nil {
			have = lv.Permissions()
		}
		for name, chk := range permChecks {
			chk.SetChecked(have[name])
		}
		loading = false
		refreshDerived()
	}
	selectIndex := func(i int) {
		st.selected = max(0, min(i, len(st.levels)-1))
		list.Refresh()
		if st.current() != nil {
			list.Select(st.selected)
			list.ScrollTo(st.selected)
		}
		loadFields()
		refreshStatus()
	}
	list.OnSelected = func(id widget.ListItemID) {
		if id != st.selected {
			st.selected = id
			loadFields()
		}
	}
	onField := func(string) {
		lv := st.current()
		if loading || lv == nil {
			return
		}
		// Only a complete number is taken over; while the admin is
		// typing (empty field) the old number stays.
		if n, err := strconv.ParseInt(strings.TrimSpace(levelEntry.Text), 10, 64); err == nil && n >= 0 {
			lv.Level = n
		}
		lv.Name = nameEntry.Text
		lv.Greeting = greetEntry.Text
		list.RefreshItem(st.selected)
		refreshDerived()
		refreshStatus()
	}
	levelEntry.OnChanged = onField
	nameEntry.OnChanged = onField
	greetEntry.OnChanged = onField
	for _, chk := range permChecks {
		chk.OnChanged = func(bool) {
			lv := st.current()
			if loading || lv == nil {
				return
			}
			// Ticking a box rewrites the level as a canonical flags line;
			// an imported "letters" level keeps its notation until then.
			set := adminlevels.PermSet{}
			for name, c := range permChecks {
				if c.Checked {
					set[name] = true
				}
			}
			lv.SetPermissions(set)
			refreshDerived()
			refreshStatus()
		}
	}

	addLevel := func() {
		// Next free number above the highest, no permissions: a new
		// level must not grant anything by accident. English name like
		// the mod's defaults (players read it in game).
		n := int64(-1)
		for _, lv := range st.levels {
			n = max(n, lv.Level)
		}
		st.levels = append(st.levels, adminlevels.Level{Level: n + 1, Name: "New level"})
		selectIndex(len(st.levels) - 1)
	}
	duplicate := func() {
		lv := st.current()
		if lv == nil {
			return
		}
		n := int64(0)
		for _, l := range st.levels {
			n = max(n, l.Level)
		}
		cp := *lv
		cp.Level = n + 1
		cp.Line = 0 // a copy has no source line in an imported file
		st.levels = append(st.levels, cp)
		selectIndex(len(st.levels) - 1)
	}
	remove := func() {
		if st.current() == nil {
			return
		}
		st.levels = append(st.levels[:st.selected], st.levels[st.selected+1:]...)
		selectIndex(st.selected)
	}
	reset := func() {
		dialog.ShowConfirm(i18n.T("Default levels"), i18n.T("Replace all levels with the six default levels of the mod?"),
			func(ok bool) {
				if ok {
					st.levels = adminlevels.DefaultLevels()
					selectIndex(0)
				}
			}, u.win)
	}
	importFile := func() {
		u.openFile([]string{".cfg"}, func(path string) {
			data, err := os.ReadFile(path)
			if err != nil {
				u.showError(i18n.T("Import failed"), err)
				return
			}
			levels, iss := adminlevels.CheckFile(string(data))
			st.levels = levels
			selectIndex(0)
			// Parse problems (dropped sections, bad lines) are no longer
			// visible in the model, so report them once.
			if len(iss) > 0 {
				var lines []string
				for i, is := range issues.SortBySeverity(iss) {
					if i >= maxImportIssues {
						break
					}
					lines = append(lines, is.String())
				}
				u.showInfo(i18n.T("Import"), fill(i18n.T("Imported {count} levels from\n{path}\n\n{issues}"),
					"count", strconv.Itoa(len(levels)), "path", path, "issues", strings.Join(lines, "\n")))
			}
		})
	}
	exportFile := func() {
		u.saveFile(filepath.Base(u.currentLevelsFileName()), []string{".cfg"}, func(path string) {
			u.saveLevelsFile(path, false, func(ok bool) {
				if ok {
					u.showInfo(i18n.T("Export"), fill(i18n.T("Saved to\n{path}"), "path", path))
				}
			})
		})
	}
	withCfg := widget.NewCheck(i18n.T("Also write it next to server.cfg on export"), func(on bool) { st.writeWithCfg = on })
	withCfg.Checked = st.writeWithCfg

	// One label column for all three fields, so the inputs line up
	// (the label width fits "Level number" / "Level-Nummer").
	field := func(label string, input fyne.CanvasObject) fyne.CanvasObject {
		return container.New(&labelColumn{w: 122, gap: 8}, widget.NewLabel(label), input)
	}
	right := container.NewVBox(
		field(i18n.T("Level number"), wheelThrough(container.New(&fixedWidth{w: numberWidth}, levelEntry), scrollTarget)),
		field(i18n.T("Name"), wheelThrough(nameEntry, scrollTarget)),
		field(i18n.T("Greeting"), wheelThrough(greetEntry, scrollTarget)),
		greetBox, letters)

	// 2x2 grid instead of one row of three: the German labels
	// ("Hinzufügen", "Duplizieren", "Entfernen") do not fit three
	// abreast in the 220 px list column.
	listButtons := container.NewGridWithColumns(2,
		widget.NewButton(i18n.T("Add"), addLevel),
		widget.NewButton(i18n.T("Duplicate"), duplicate),
		widget.NewButton(i18n.T("Remove"), remove),
		widget.NewButton(i18n.T("Default levels"), reset))
	leftCol := container.NewBorder(nil, listButtons,
		nil, nil, container.New(&minHeight{h: 250}, list))
	topPart := container.New(&labelColumn{w: 220, gap: 12}, leftCol, right)

	permCard := widget.NewCard("", i18n.T("Permissions"), container.NewGridWithColumns(permColumns, permCells...))
	fileButtons := container.NewHBox(widget.NewButton(i18n.T("Import levels file..."), importFile),
		widget.NewButton(i18n.T("Export levels file..."), exportFile))

	content := container.NewVBox(intro, topPart, permCard, status, fileButtons, withCfg)
	selectIndex(st.selected)
	// Two-way scroll for the same reason as the cvar pages (page.go):
	// never let the page's minimum width move the split divider.
	pageScroll = container.NewScroll(container.NewPadded(content))
	return pageScroll
}

// saveLevelsFile writes the levels to path after validation and calls
// done with the outcome (Python save_levels_file). Refuses while the
// levels have errors (the server would drop or cut parts of them). With
// confirmOverwrite an existing, different file is only replaced after a
// question - used by the automatic write next to server.cfg, which the
// admin did not point at this particular file.
func (u *ui) saveLevelsFile(path string, confirmOverwrite bool, done func(bool)) {
	iss := adminlevels.ValidateLevels(u.levels.levels)
	if errs := issues.ErrorsOnly(iss); len(errs) > 0 {
		var lines []string
		for i, is := range errs {
			if i >= maxErrorIssues {
				break
			}
			lines = append(lines, is.String())
		}
		u.showInfo(i18n.T("Levels file not written"),
			fill(i18n.T("The admin levels have errors; fix them on the \"Admin levels file\" page:\n\n{issues}"),
				"issues", strings.Join(lines, "\n")))
		done(false)
		return
	}
	text := adminlevels.WriteLevels(u.levels.levels)
	write := func() {
		// The levels file name may contain a sub directory
		// (vg_adminlevels "admin/levels.cfg").
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			u.showError(i18n.T("Export failed"), err)
			done(false)
			return
		}
		if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
			u.showError(i18n.T("Export failed"), err)
			done(false)
			return
		}
		done(true)
	}
	old, err := os.ReadFile(path)
	if err == nil {
		if string(old) == text {
			done(true)
			return
		}
		if confirmOverwrite {
			dialog.ShowConfirm(i18n.T("Levels file exists"),
				fill(i18n.T("{path} already exists and differs from the levels in the editor. Replace it?"), "path", path),
				func(ok bool) {
					if ok {
						write()
					} else {
						done(false)
					}
				}, u.win)
			return
		}
	}
	write()
}

// exportLevelsNextTo writes the levels file next to an exported cfg
// (the mod reads it from fs_homepath/<fs_game>/, where a mod server.cfg
// usually lives too) and calls done with the written path or "".
// Skipped when the admin unticked the box or switched the admin system
// off (vg_admin 0).
func (u *ui) exportLevelsNextTo(cfgPath string, done func(string)) {
	if !u.levels.writeWithCfg || u.collectOne("vg_admin") == "0" {
		done("")
		return
	}
	target := filepath.Join(filepath.Dir(cfgPath), u.currentLevelsFileName())
	u.saveLevelsFile(target, true, func(ok bool) {
		if ok {
			done(target)
		} else {
			done("")
		}
	})
}
