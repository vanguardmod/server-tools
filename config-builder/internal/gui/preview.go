// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"strings"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/canvas"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/theme"
	"fyne.io/fyne/v2/widget"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// Right-hand pane: live cfg preview, validation list, "write all"
// toggle, Refresh / Copy / Export (Python gui/cfg_preview.py).
//
// The preview is a virtualised list of monospace lines: with "write all"
// the cfg has ~650 lines. Measured alternatives: a multi-line Label /
// Entry re-shapes all lines on every refresh (85-180 ms per edit with
// "write all"), and a TextGrid draws every character as its own text
// object, which made each frame of the whole window slow. A List only
// creates and draws the ~45 visible rows. It is read-only, so a Copy
// button puts the cfg on the clipboard instead of select-and-copy.

// statusLine is one rendered validation line.
type statusLine struct {
	text     string
	severity string // "error", "warning" or "ok"
}

type previewPanel struct {
	obj   fyne.CanvasObject
	list  *widget.List
	lines []string
	title *widget.Label
	box   *fyne.Container
	cfg   string
}

// formatStatus turns validator output into the panel title and the
// coloured lines, errors first (Python cfg_preview.format_status). Pure,
// so the unit tests cover the exact texts.
func formatStatus(issues []issue) (string, []statusLine) {
	title := i18n.T("Validation")
	if len(issues) == 0 {
		return title, []statusLine{{text: i18n.T("✓ No issues found"), severity: "ok"}}
	}
	title += " — " + summarizeIssues(issues)
	lines := make([]statusLine, 0, len(issues))
	for _, is := range sortIssues(issues) {
		// The severity word is spelled out as well as coloured, so the
		// list stays readable for colour-blind admins.
		lines = append(lines, statusLine{
			text:     "• " + i18n.T(severityName(is.Severity)) + ": " + is.Text,
			severity: is.Severity,
		})
	}
	return title, lines
}

// severityName is the English name of a severity, marked for the
// catalogue (the scanner sees the i18n.N literals) and translated by
// the caller.
func severityName(sev string) string {
	if sev == "warning" {
		return i18n.N("warning")
	}
	return i18n.N("error")
}

func (u *ui) newPreviewPanel() *previewPanel {
	p := &previewPanel{}
	p.list = widget.NewList(
		func() int { return len(p.lines) },
		func() fyne.CanvasObject {
			// canvas.Text, not a Label: no inner padding, so the rows
			// are as dense as a text editor's. Lines longer than the
			// pane are cut at its edge, like the Tk preview (wrap=none).
			t := canvas.NewText("", theme.Color(theme.ColorNameForeground))
			t.TextStyle = fyne.TextStyle{Monospace: true}
			return t
		},
		func(id widget.ListItemID, o fyne.CanvasObject) {
			t := o.(*canvas.Text)
			t.Text = p.lines[id]
			t.Color = theme.Color(theme.ColorNameForeground)
			t.Refresh()
		},
	)
	// Dense rows: a cfg line is one line of monospace text.
	p.list.HideSeparators = true
	p.title = boldLabel(i18n.T("Validation"))
	// A plain VBox of wrapping labels in a scroll area: the list is
	// short (usually 0-10 issues), and unlike widget.List the rows get
	// the height their wrapped text needs.
	p.box = container.NewVBox()
	writeAll := widget.NewCheck(i18n.T("Write all cvars (incl. defaults)"), func(on bool) {
		u.writeAll = on
		u.refreshPreview()
	})
	writeAll.Checked = u.writeAll
	copyBtn := widget.NewButtonWithIcon(i18n.T("Copy"), theme.ContentCopyIcon(), func() {
		u.app.Clipboard().SetContent(p.cfg)
	})
	buttons := container.NewBorder(nil, nil,
		container.NewHBox(widget.NewButton(i18n.T("Refresh"), u.refreshPreview), copyBtn), widget.NewButton(i18n.T("Export..."), u.exportCfg))
	statusBox := container.NewBorder(p.title, nil, nil, nil, container.NewVScroll(p.box))
	// The validation list gets a fixed share of the pane height.
	statusArea := container.New(&minHeight{h: 170}, statusBox)
	bottom := container.NewVBox(statusArea, writeAll, buttons)
	p.obj = container.NewBorder(boldLabel(i18n.T("Live Preview (server.cfg)")), bottom, nil, nil,
		container.New(&indent{left: 4}, p.list))
	return p
}

// render shows a new cfg text and validation result.
func (p *previewPanel) render(cfg string, issues []issue) {
	if cfg != p.cfg {
		p.cfg = cfg
		p.lines = strings.Split(strings.TrimRight(cfg, "\n"), "\n")
		p.list.Refresh()
	}
	title, lines := formatStatus(issues)
	p.title.SetText(title)
	objs := make([]fyne.CanvasObject, 0, len(lines))
	for _, line := range lines {
		l := widget.NewLabel(line.text)
		l.Wrapping = fyne.TextWrapWord
		switch line.severity {
		case "error":
			l.Importance = widget.DangerImportance
		case "warning":
			l.Importance = widget.WarningImportance
		default:
			l.Importance = widget.SuccessImportance
		}
		objs = append(objs, l)
	}
	p.box.Objects = objs
	p.box.Refresh()
}

// minHeight gives its child at least h pixels of height.
type minHeight struct{ h float32 }

func (m *minHeight) MinSize(objs []fyne.CanvasObject) fyne.Size {
	s := fyne.Size{Height: m.h}
	for _, o := range objs {
		ms := o.MinSize()
		s.Width = max(s.Width, ms.Width)
		s.Height = max(s.Height, ms.Height)
	}
	return s
}

func (m *minHeight) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	for _, o := range objs {
		o.Move(fyne.NewPos(0, 0))
		o.Resize(size)
	}
}
