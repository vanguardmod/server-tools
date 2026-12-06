// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"fmt"
	"image/color"
	"strconv"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/canvas"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/theme"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// One category page = a vertical scroll area with one row per cvar of
// that category (Python gui/section_panels.build_category_tab). A row:
//
//	name [deprecated] [since]   (i)  <typed input>
//	    release-build note (orange, bold italic)
//	    needs X=V              (grey, orange while unmet)
//	    description            (wrapped, small)
//
// Page building strategy (the owner's complaint about the Tk tool was
// "loads very slowly when switching menus"): every page is built ONCE
// and kept. The first page is built before the window shows; the
// others are built one per main-loop turn right after the first frame
// (window.prebuildPages), so start-up stays instant and a click on a
// category later only swaps the already built page into view - no
// widget is created and no text is wrapped again on a switch. A page
// that the admin opens before the background pass reached it is simply
// built on the spot.

// Fixed visual constants of a row.
const (
	// descIndent: description lines start this far right of the name
	// (Python DESC_INDENT), so they read as part of the field above.
	descIndent = 16
	// nameGap: space between the name column and the input column.
	nameGap = 8
	// numberWidth / selectWidth: width of the narrow inputs; text
	// inputs and bitmask blocks take the whole column instead.
	// 88 px holds the widest range value (e.g. -100000, 0.0001) and
	// keeps the Fun Mode page inside the form pane (see formShare).
	numberWidth = 88
	// minNameColumn / maxNameColumn bound the name column width that is
	// otherwise computed from the widest cvar name of the page.
	minNameColumn = 150
	maxNameColumn = 300
	// floatStep is the -/+ step of float inputs (Tk spinbox increment).
	floatStep = 0.05
)

// catPage is one built category page.
type catPage struct {
	id     string
	scroll *container.Scroll
	box    *fyne.Container // the VBox with the rows; rows' Y positions are relative to it
	obj    fyne.CanvasObject
}

// cvarRow keeps the parts of a built row the window updates later.
type cvarRow struct {
	info *cvarInfo
	page *catPage
	// obj is the whole row (its Position() inside page.box is the jump
	// target of the search).
	obj fyne.CanvasObject
	// name is the bold cvar name; recoloured while a requirement is
	// unmet (greyed, never hidden: hidden rows are undiscoverable).
	name *canvas.Text
	// flash is the rectangle behind the name that blinks after a jump.
	flash *canvas.Rectangle
	// colorPreview is the ET colour strip of colour-code fields (nil
	// for every other cvar; 0.10.2, colorpreview.go).
	colorPreview *colorPreview
	// hint is the "needs X=V" line (nil when the cvar has no requires).
	hint *canvas.Text
	// set pushes a new widget text into the input without firing the
	// change callback (profile load, cfg import).
	set func(text string)
	// focus puts the keyboard focus on the input (after a jump), or nil.
	focus fyne.Focusable
	// boxes are the flag checkboxes of a bitmask row (nil otherwise).
	boxes []*widget.Check
}

// nameColumnWidth returns the width of the widest bold cvar name in
// cvars, clamped to [minNameColumn, maxNameColumn]; one width per page
// so all inputs of the page line up.
func nameColumnWidth(cvars []*cvarInfo) float32 {
	style := fyne.TextStyle{Bold: true}
	size := theme.TextSize()
	w := float32(minNameColumn)
	for _, c := range cvars {
		tw := fyne.MeasureText(c.Name, size, style).Width
		// Room for the small badges next to the name.
		if c.SinceVersion != "" {
			tw += fyne.MeasureText(c.SinceVersion, theme.CaptionTextSize(), fyne.TextStyle{}).Width + 6
		}
		if c.Deprecated {
			tw += fyne.MeasureText(i18n.T("deprecated"), theme.CaptionTextSize(), fyne.TextStyle{Bold: true}).Width + 6
		}
		w = max(w, tw+8)
	}
	return min(w, maxNameColumn)
}

// buildPage builds the page of category catID and registers its rows.
func (u *ui) buildPage(catID string) *catPage {
	var cvars []*cvarInfo
	for _, c := range u.be.cvars {
		if c.Category == catID {
			cvars = append(cvars, c)
		}
	}
	p := &catPage{id: catID}
	col := nameColumnWidth(cvars)
	rows := make([]fyne.CanvasObject, 0, len(cvars))
	values := u.collect()
	for _, c := range cvars {
		r := u.buildRow(c, col)
		r.page = p
		u.rows[c.Name] = r
		u.colourRow(r, values)
		rows = append(rows, r.obj)
	}
	p.box = container.NewVBox(rows...)
	// Scrolls both ways: a page with very long cvar names (Fun Mode)
	// needs more width than the form pane has at the default split. A
	// VScroll would pass that minimum width up and push the split
	// divider (and the preview) to the right on that page only; a
	// two-way Scroll keeps the split where it is and shows a horizontal
	// scrollbar only when the pane really is too narrow.
	p.scroll = container.NewScroll(container.NewPadded(p.box))
	p.obj = p.scroll
	return p
}

// baseNameColor is the normal colour of a cvar name: red for deprecated
// cvars, grey for cvars release builds lack/ignore, else the theme's
// foreground (Python section_panels.base_name_color).
func baseNameColor(c *cvarInfo) color.Color {
	switch {
	case c.Deprecated:
		return theme.Color(theme.ColorNameError)
	case c.ReleaseNote != "":
		return theme.Color(theme.ColorNamePlaceHolder)
	}
	return theme.Color(theme.ColorNameForeground)
}

// colourRow applies the requirement state to a row: the hint turns
// orange and the name grey while a prerequisite is unmet. Unlike the
// validator (which only warns when the dependent field was changed),
// this reflects the prerequisite alone - "editing this does nothing
// right now" (Python main_window._update_requirement_hints).
func (u *ui) colourRow(r *cvarRow, values valueSet) {
	if r.hint == nil {
		return
	}
	unmet := u.be.requirementUnmet(r.info, values)
	hintCol := theme.Color(theme.ColorNamePlaceHolder)
	nameCol := baseNameColor(r.info)
	if unmet {
		hintCol = theme.Color(theme.ColorNameWarning)
		nameCol = theme.Color(theme.ColorNameDisabled)
	}
	if r.hint.Color != hintCol {
		r.hint.Color = hintCol
		r.hint.Refresh()
	}
	if r.name.Color != nameCol {
		r.name.Color = nameCol
		r.name.Refresh()
	}
}

// buildRow builds the widgets of one cvar.
func (u *ui) buildRow(c *cvarInfo, nameCol float32) *cvarRow {
	r := &cvarRow{info: c}
	tip := func() string { return u.be.tooltip(c) }

	// --- name cell: bold name + badges, on a rectangle that can flash.
	r.name = canvas.NewText(c.Name, baseNameColor(c))
	r.name.TextStyle = fyne.TextStyle{Bold: true}
	nameParts := []fyne.CanvasObject{r.name}
	if c.Deprecated {
		b := canvas.NewText(i18n.T("deprecated"), theme.Color(theme.ColorNameError))
		b.TextSize = theme.CaptionTextSize()
		b.TextStyle = fyne.TextStyle{Bold: true}
		nameParts = append(nameParts, b)
	}
	if c.SinceVersion != "" {
		// Which mod release the server needs for this cvar.
		b := canvas.NewText(c.SinceVersion, theme.Color(theme.ColorNamePlaceHolder))
		b.TextSize = theme.CaptionTextSize()
		nameParts = append(nameParts, b)
	}
	r.flash = canvas.NewRectangle(color.Transparent)
	nameLine := container.NewHBox(nameParts...)
	nameCell := newTipArea(container.NewStack(r.flash, nameLine), tip)

	// --- input + info button
	input, wide := u.buildInput(r, c)
	info := widget.NewButtonWithIcon("", theme.InfoIcon(), nil)
	info.Importance = widget.LowImportance
	info.OnTapped = func() {
		cv := fyne.CurrentApp().Driver().CanvasForObject(info)
		if cv == nil {
			return
		}
		pos := fyne.CurrentApp().Driver().AbsolutePositionForObject(info)
		showTextPopUp(cv, tip(), pos.Add(fyne.NewPos(0, info.Size().Height)))
	}
	var inputCell fyne.CanvasObject
	if wide {
		inputCell = container.NewBorder(nil, nil, nil, info, input)
	} else {
		inputCell = container.NewHBox(input, info)
	}
	top := container.New(&labelColumn{w: nameCol, gap: nameGap}, nameCell, inputCell)

	// --- info lines under the field
	var lines []fyne.CanvasObject
	if c.ReleaseNote != "" {
		// First: when the server does not even know the cvar, that
		// matters more than any requirement or description.
		l := widget.NewLabel(c.ReleaseNote)
		l.Wrapping = fyne.TextWrapWord
		l.Importance = widget.WarningImportance
		l.TextStyle = fyne.TextStyle{Bold: true, Italic: true}
		l.SizeName = theme.SizeNameCaptionText
		lines = append(lines, l)
	}
	if c.RequiresText != "" {
		r.hint = canvas.NewText(fill(i18n.T("needs {requirements}"), "requirements", c.RequiresText),
			theme.Color(theme.ColorNamePlaceHolder))
		r.hint.TextStyle = fyne.TextStyle{Italic: true}
		r.hint.TextSize = theme.CaptionTextSize()
		lines = append(lines, r.hint)
	}
	// Rich text instead of a Label: a LowImportance label is almost
	// unreadable in the dark theme; the placeholder colour is the
	// theme's "secondary text" grey in both variants.
	desc := widget.NewRichText(&widget.TextSegment{Text: i18n.T(c.Description), Style: captionStyle(theme.ColorNamePlaceHolder)})
	desc.Wrapping = fyne.TextWrapWord
	lines = append(lines, newTipArea(desc, tip))
	infoBox := container.New(&indent{left: descIndent}, container.New(&tightVBox{}, lines...))

	r.obj = container.New(&tightVBox{gap: 0}, top, infoBox)
	return r
}

// buildInput creates the typed input of a cvar. It returns the widget
// and whether it should stretch over the input column (text entries,
// bitmask blocks) or keep its natural width (check, number, select).
func (u *ui) buildInput(r *cvarRow, c *cvarInfo) (fyne.CanvasObject, bool) {
	name := c.Name
	changed := func(text string) {
		if u.loading {
			return
		}
		u.vals[name] = text
		u.refresh.Schedule()
	}
	cur := u.vals[name]
	switch {
	case c.Type == "bool":
		chk := widget.NewCheck("", nil)
		chk.Checked = cur == "1" || (cur != "0" && bitmaskFromText(cur) != 0)
		chk.OnChanged = func(on bool) {
			if on {
				changed("1")
			} else {
				changed("0")
			}
		}
		r.set = func(text string) { chk.SetChecked(bitmaskFromText(text) != 0) }
		r.focus = chk
		return chk, false

	case c.Type == "bitmask":
		return u.buildBitmask(r, c, changed), true

	case c.Type == "enum":
		return u.buildEnum(r, c, changed), false

	case (c.Type == "int" || c.Type == "float") && c.HasRange && !c.AllowPercent:
		// Numeric field with -/+ buttons (Fyne has no spinbox). The
		// lower bound is 0 for allow_zero cvars (vg_fun_gravity: 0 =
		// off); values in the gap are left to the validator, as in Tk.
		e := widget.NewEntry()
		e.SetText(cur)
		e.OnChanged = changed
		lo, hi := c.Lo, c.Hi
		if c.AllowZero {
			lo = min(lo, 0)
		}
		step := 1.0
		if c.Type == "float" {
			step = floatStep
		}
		isFloat := c.Type == "float"
		minus := widget.NewButtonWithIcon("", theme.ContentRemoveIcon(), func() {
			e.SetText(stepNumber(e.Text, -step, lo, hi, isFloat))
		})
		plus := widget.NewButtonWithIcon("", theme.ContentAddIcon(), func() {
			e.SetText(stepNumber(e.Text, step, lo, hi, isFloat))
		})
		minus.Importance = widget.LowImportance
		plus.Importance = widget.LowImportance
		e.PlaceHolder = formatNumber(lo) + ".." + formatNumber(hi)
		r.set = func(text string) { e.SetText(text) }
		r.focus = e
		// wheelThrough (wheel.go): the wheel over the field scrolls the
		// page instead of being eaten by the entry's inner scroller.
		return container.NewHBox(wheelThrough(container.New(&fixedWidth{w: numberWidth}, e), r.pageScroll), minus, plus), false

	case c.Type == "int" || c.Type == "float":
		// Unbounded numbers and "25%" team limits: free text.
		e := widget.NewEntry()
		e.SetText(cur)
		e.OnChanged = changed
		r.set = func(text string) { e.SetText(text) }
		r.focus = e
		return wheelThrough(container.New(&fixedWidth{w: numberWidth}, e), r.pageScroll), false
	}
	// string (secret ones masked)
	var e *widget.Entry
	if c.Secret {
		e = widget.NewPasswordEntry()
	} else {
		e = widget.NewEntry()
	}
	e.SetText(cur)
	e.OnChanged = changed
	r.set = func(text string) { e.SetText(text) }
	r.focus = e
	field := wheelThrough(e, r.pageScroll)
	if !c.ColorCodes || c.Secret {
		return field, true
	}
	// 0.10.2: ET colour preview under the field, updated on every
	// keystroke and on programmatic sets (profile load, cfg import).
	pv := newColorPreview()
	pv.Set(cur)
	r.colorPreview = pv
	e.OnChanged = func(text string) {
		pv.Set(text)
		changed(text)
	}
	r.set = func(text string) {
		e.SetText(text)
		pv.Set(text)
	}
	return container.NewVBox(field, pv.obj), true
}

// pageScroll is the scroll container of the row's page, the target of
// the wheel pass-through (wheel.go); nil until the page is assembled.
func (r *cvarRow) pageScroll() *container.Scroll {
	if r.page == nil {
		return nil
	}
	return r.page.scroll
}

// formatNumber prints a range bound without a pointless ".0".
func formatNumber(f float64) string {
	return strconv.FormatFloat(f, 'f', -1, 64)
}

// buildEnum is a drop-down of the allowed values. Each entry shows the
// raw value plus its label ("2 = Strict"), so the admin sees both what
// goes into the cfg and what it means; an empty value is shown as "".
func (u *ui) buildEnum(r *cvarRow, c *cvarInfo, changed func(string)) fyne.CanvasObject {
	shown := make([]string, len(c.Options))
	byShown := map[string]string{}
	byValue := map[string]string{}
	for i, o := range c.Options {
		v := o.Value
		if v == "" {
			v = `""`
		}
		s := v
		if o.Label != "" {
			s = v + " = " + i18n.T(o.Label)
		}
		shown[i] = s
		byShown[s] = o.Value
		byValue[o.Value] = s
	}
	sel := widget.NewSelect(shown, nil)
	// A value the catalogue does not list (old cfg) is shown raw so it
	// is not silently replaced; the validator reports it.
	show := func(text string) {
		if s, ok := byValue[text]; ok {
			sel.SetSelected(s)
			return
		}
		sel.Selected = text
		sel.Refresh()
	}
	show(u.vals[c.Name])
	sel.OnChanged = func(s string) {
		if v, ok := byShown[s]; ok {
			changed(v)
		}
	}
	r.set = show
	r.focus = sel
	return sel
}

// buildBitmask is one checkbox per flag, kept in sync with the integer
// value in both directions (Python build_bitmask_widget): ticking boxes
// writes the sum of the ticked flags; a value set from outside (profile,
// import) re-ticks the boxes. Bits no flag declares are dropped as soon
// as the admin ticks a box (the validator reports them before).
func (u *ui) buildBitmask(r *cvarRow, c *cvarInfo, changed func(string)) fyne.CanvasObject {
	checks := make([]*widget.Check, len(c.Flags))
	syncing := false
	sum := func() {
		if syncing {
			return
		}
		var total int64
		for i, f := range c.Flags {
			if checks[i].Checked {
				total += f.Value
			}
		}
		changed(strconv.FormatInt(total, 10))
	}
	cur := bitmaskFromText(u.vals[c.Name])
	var rows []fyne.CanvasObject
	for i, f := range c.Flags {
		chk := widget.NewCheck("", func(bool) { sum() })
		chk.Checked = cur&f.Value != 0
		checks[i] = chk
		// The numeric value is part of the label so admins can map the
		// boxes to the number in the preview / an old cfg. The label is
		// separate from the box so it can wrap; tapping it toggles the
		// box like a normal checkbox caption.
		l := widget.NewLabel(fmt.Sprintf("%d: %s", f.Value, i18n.T(f.Label)))
		l.Wrapping = fyne.TextWrapWord
		lt := newTapArea(l, func() { chk.SetChecked(!chk.Checked) })
		rows = append(rows, container.NewBorder(nil, nil, chk, nil, lt))
	}
	if c.ZeroLabel != "" {
		// "0 = all classes": without it "no box ticked" reads as "nobody".
		z := canvas.NewText(fill(i18n.T("(none ticked = {label})"), "label", i18n.T(c.ZeroLabel)),
			theme.Color(theme.ColorNamePlaceHolder))
		z.TextStyle = fyne.TextStyle{Italic: true}
		z.TextSize = theme.CaptionTextSize()
		rows = append(rows, z)
	}
	r.set = func(text string) {
		v := bitmaskFromText(text)
		syncing = true
		for i, f := range c.Flags {
			checks[i].SetChecked(v&f.Value != 0)
		}
		syncing = false
	}
	r.boxes = checks
	if len(checks) > 0 {
		r.focus = checks[0]
	}
	return container.New(&tightVBox{}, rows...)
}
