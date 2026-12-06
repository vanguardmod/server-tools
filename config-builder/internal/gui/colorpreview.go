// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"image/color"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/canvas"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/theme"

	"github.com/vanguardmod/server-tools/config-builder/internal/etcolor"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// Colour-code preview (0.10.2, owner request): fields whose value the
// game shows with ET colour codes (catalogue `color_codes: true`:
// sv_hostname, g_motd, server_motd0-5, server messages) and the admin
// level greeting get a strip under the input that draws the text the
// way the game does — "^3Moderator ^7Player" as yellow "Moderator " and
// white "Player" — instead of the raw codes. Parsing and palette live
// in internal/etcolor (engine rules, unit-tested).
//
// The strip is dark like the console and the scoreboard: the ET
// palette is made for that (white, yellow and light grey are unreadable
// on the light theme's background), and it is what players will see.

// previewBackground is close to the ET console / scoreboard backdrop.
var previewBackground = color.NRGBA{R: 0x14, G: 0x16, B: 0x1a, A: 0xff}

// previewLabelColor is the colour of the small "In game:" caption on the
// dark strip (light grey, readable, clearly not part of the text).
var previewLabelColor = color.NRGBA{R: 0x9a, G: 0xa0, B: 0xa8, A: 0xff}

// colorPreview is the dark strip with the coloured spans.
type colorPreview struct {
	obj   fyne.CanvasObject
	spans *fyne.Container // canvas.Text spans back to back, rebuilt by Set
	size  float32
}

// newColorPreview builds an empty strip; Set fills it.
func newColorPreview() *colorPreview {
	p := &colorPreview{size: theme.TextSize()}
	caption := canvas.NewText(i18n.T("In game:"), previewLabelColor)
	caption.TextSize = p.size * 0.85
	// backToBack, not an HBox: the game draws the spans with no gap,
	// an HBox would put theme padding wherever the colour changes.
	p.spans = container.New(backToBack{})
	bg := canvas.NewRectangle(previewBackground)
	bg.CornerRadius = theme.InputRadiusSize()
	// Border: the spans take all the width right of the caption (they
	// claim none themselves, see backToBack).
	row := container.NewBorder(nil, nil, caption, nil, p.spans)
	p.obj = container.NewStack(bg, container.NewPadded(row))
	return p
}

// Set redraws the strip for text (raw value with ^ codes). An empty
// value leaves the strip empty but visible, so the layout does not jump
// while the admin types.
func (p *colorPreview) Set(text string) {
	for _, o := range p.spans.Objects {
		delete(spanFull, o.(*canvas.Text))
	}
	p.spans.RemoveAll()
	for _, s := range etcolor.Parse(text) {
		t := canvas.NewText(s.Text, s.Color)
		t.TextSize = p.size
		spanFull[t] = s.Text
		p.spans.Add(t)
	}
	p.spans.Refresh()
}

// backToBack places its children (canvas.Text spans) left to right
// without any gap, vertically centred. Its MinSize claims no width:
// a long server name must not widen the whole page (the strip simply
// gets the width of the field above it). Text that does not fit is cut
// with "…" in Layout, so nothing draws over the neighbouring widgets.
type backToBack struct{}

func (backToBack) MinSize(objs []fyne.CanvasObject) fyne.Size {
	var h float32
	for _, o := range objs {
		h = max(h, o.MinSize().Height)
	}
	return fyne.NewSize(0, h)
}

func (backToBack) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	x := float32(0)
	for _, o := range objs {
		t := o.(*canvas.Text)
		// Restore the full text first: a previous, narrower layout may
		// have cut it (spanFull keeps the original).
		if full, ok := spanFull[t]; ok && t.Text != full {
			t.Text = full
		}
		m := t.MinSize()
		if x >= size.Width {
			t.Hide()
			continue
		}
		t.Show()
		if x+m.Width > size.Width {
			t.Text = cutToWidth(spanFull[t], size.Width-x, t.TextSize, t.TextStyle)
			m = t.MinSize()
		}
		t.Move(fyne.NewPos(x, (size.Height-m.Height)/2))
		t.Resize(m)
		x += m.Width
	}
}

// spanFull remembers each span's uncut text (canvas.Text has no spare
// field for it). Entries are dropped in colorPreview.Set.
var spanFull = map[*canvas.Text]string{}

// cutToWidth shortens text (by runes) until text+"…" fits into w.
func cutToWidth(text string, w, size float32, style fyne.TextStyle) string {
	r := []rune(text)
	for n := len(r); n > 0; n-- {
		s := string(r[:n]) + "…"
		if fyne.MeasureText(s, size, style).Width <= w {
			return s
		}
	}
	return ""
}
