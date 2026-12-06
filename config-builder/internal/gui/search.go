// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"strconv"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/theme"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// Always-visible search (replaces the Tk tool's separate "Find cvar"
// window, 0.9.1). The field sits above the category list; while it
// holds text, the category list is replaced by the ranked hits of
// internal/search (name, English AND German description, option / flag
// labels, category label - the rules of core/search.py). Every hit
// shows the cvar name and its description with the query terms
// highlighted, plus the category it lives on. Clicking a hit (or Enter
// for the first one) jumps to the row: category selected, row scrolled
// into view, name flashed, input focused. The hit list stays, so the
// admin can try several hits like in a browser's find bar; Escape or
// the clear button brings the category list back.

// maxResults caps the hit list. A one-letter query matches hundreds of
// cvars; listing them all is useless, the admin types one more letter.
const maxResults = 200

type searchPanel struct {
	entry   *searchEntry
	results fyne.CanvasObject
	list    *widget.List
	status  *widget.Label
	hits    []string
	terms   []string
}

// searchEntry is an Entry that clears itself on Escape.
type searchEntry struct {
	widget.Entry
	onEscape func()
}

func newSearchEntry() *searchEntry {
	e := &searchEntry{}
	e.ExtendBaseWidget(e)
	return e
}

// TypedKey handles Escape (clear the search) and passes everything else
// to the normal Entry handling.
func (e *searchEntry) TypedKey(ev *fyne.KeyEvent) {
	if ev.Name == fyne.KeyEscape && e.onEscape != nil {
		e.onEscape()
		return
	}
	e.Entry.TypedKey(ev)
}

func (u *ui) newSearchPanel() *searchPanel {
	s := &searchPanel{}
	s.entry = newSearchEntry()
	s.entry.SetPlaceHolder(i18n.T("Search cvars (Ctrl+F)"))
	s.status = widget.NewLabel("")
	s.status.SizeName = theme.SizeNameCaptionText
	s.list = widget.NewList(
		func() int { return len(s.hits) },
		func() fyne.CanvasObject {
			name := widget.NewRichText()
			name.Truncation = fyne.TextTruncateEllipsis
			desc := widget.NewRichText()
			desc.Truncation = fyne.TextTruncateEllipsis
			return container.New(&tightVBox{}, name, desc)
		},
		func(id widget.ListItemID, o fyne.CanvasObject) {
			box := o.(*fyne.Container)
			name := s.hits[id]
			c := u.be.byName[name]
			nameRT := box.Objects[0].(*widget.RichText)
			descRT := box.Objects[1].(*widget.RichText)
			// Line 1: name + the category it lives on; line 2: the
			// description in the UI language. Both with the query terms
			// highlighted, so the admin sees WHY a row matched and on
			// which page.
			nameRT.Segments = append(highlightSegments(name, s.terms, true, ""),
				&widget.TextSegment{Text: "  [" + u.be.catLabel(c.Category) + "]", Style: captionStyle(theme.ColorNamePlaceHolder)})
			descRT.Segments = highlightSegments(i18n.T(c.Description), s.terms, false, theme.SizeNameCaptionText)
			nameRT.Refresh()
			descRT.Refresh()
		},
	)
	s.list.OnSelected = func(id widget.ListItemID) {
		if id >= 0 && id < len(s.hits) {
			u.gotoCvar(s.hits[id])
		}
		// Unselect right away, so clicking the same hit again (after
		// scrolling away) jumps again.
		s.list.Unselect(id)
	}
	s.results = container.NewBorder(s.status, nil, nil, nil, s.list)
	s.results.Hide()

	s.entry.OnChanged = func(q string) { u.runSearch(q) }
	s.entry.OnSubmitted = func(string) {
		if len(s.hits) > 0 {
			u.gotoCvar(s.hits[0])
		}
	}
	s.entry.onEscape = func() { s.entry.SetText("") }
	s.entry.ActionItem = widget.NewButtonWithIcon("", theme.ContentClearIcon(), func() { s.entry.SetText("") })
	return s
}

// runSearch updates the hit list for query q (on every keystroke; the
// matcher takes well under 10 ms for ~650 cvars, no debounce needed).
func (u *ui) runSearch(q string) {
	s := u.search
	s.terms = queryTerms(q)
	if len(s.terms) == 0 {
		s.hits = nil
		s.results.Hide()
		u.navList.Show()
		return
	}
	hits := u.be.search(q)
	total := len(hits)
	if total > maxResults {
		hits = hits[:maxResults]
	}
	s.hits = hits
	switch {
	case total > maxResults:
		s.status.SetText(fill(i18n.T("{count} matches, showing the first {shown}"),
			"count", strconv.Itoa(total), "shown", strconv.Itoa(maxResults)))
	default:
		s.status.SetText(fill(i18n.T("{count} matches"), "count", strconv.Itoa(total)))
	}
	u.navList.Hide()
	s.results.Show()
	s.list.Refresh()
	s.list.ScrollToTop()
}

// focusSearch puts the cursor into the search field (Ctrl+F).
func (u *ui) focusSearch() {
	if u.search != nil {
		u.win.Canvas().Focus(u.search.entry)
	}
}

// captionStyle is a small rich-text style in the given colour.
func captionStyle(col fyne.ThemeColorName) widget.RichTextStyle {
	st := widget.RichTextStyleInline
	st.ColorName = col
	st.SizeName = theme.SizeNameCaptionText
	return st
}

// highlightSegments renders text with the query terms highlighted
// (primary colour, bold). bold makes the whole text bold (the cvar
// name line); size overrides the text size ("" = normal).
func highlightSegments(text string, terms []string, bold bool, size fyne.ThemeSizeName) []widget.RichTextSegment {
	var segs []widget.RichTextSegment
	for _, part := range highlightParts(text, terms) {
		st := widget.RichTextStyleInline
		st.TextStyle = fyne.TextStyle{Bold: bold}
		if size != "" {
			st.SizeName = size
		}
		if part.Match {
			st.ColorName = theme.ColorNamePrimary
			st.TextStyle.Bold = true
		} else if !bold {
			st.ColorName = theme.ColorNamePlaceHolder
		}
		segs = append(segs, &widget.TextSegment{Text: part.Text, Style: st})
	}
	return segs
}
