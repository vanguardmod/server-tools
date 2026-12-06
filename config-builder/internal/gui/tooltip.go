// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"strings"
	"time"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/driver/desktop"
	"fyne.io/fyne/v2/widget"
)

// Fyne has no tooltip widget (the community fyne-x package has one,
// but it would be an extra dependency for ~80 lines). This file gives
// the cvar rows the same hover help the Tk GUI had (gui/tooltip.py):
//
//   - tipArea wraps a non-interactive object (cvar name, description)
//     and shows the text in a small pop-up after tipDelay of hovering;
//   - every row additionally has an info button that opens the same
//     text on click, so keyboard / touch users (and inputs, which
//     handle hover themselves) get it too.
//
// Interactive widgets (Entry, Check, ...) are not wrapped: Fyne sends
// hover events to the innermost hoverable object, so a wrapper around
// an Entry would never see them.

// tipDelay is the hover time before the pop-up appears; same 450 ms as
// the Tk GUI, long enough that sweeping the mouse over the form does
// not flash a dozen pop-ups.
const tipDelay = 450 * time.Millisecond

// tipWrapCols is the line width (characters) the tooltip text is
// wrapped to. Wrapped by hand instead of with Label.Wrapping, because a
// word-wrapping label in a pop-up reports a tiny minimum width and the
// pop-up would open as a narrow column.
const tipWrapCols = 72

// tipArea shows a tooltip pop-up while the mouse rests on its child.
type tipArea struct {
	widget.BaseWidget
	child fyne.CanvasObject
	text  func() string

	timer *time.Timer
	pop   *widget.PopUp
	// seq invalidates a pending timer when the mouse already left.
	seq int
}

var _ desktop.Hoverable = (*tipArea)(nil)

// newTipArea wraps child; text is evaluated when the pop-up opens, so
// it always reflects the current language.
func newTipArea(child fyne.CanvasObject, text func() string) *tipArea {
	t := &tipArea{child: child, text: text}
	t.ExtendBaseWidget(t)
	return t
}

// CreateRenderer draws only the child: the wrapper is invisible.
func (t *tipArea) CreateRenderer() fyne.WidgetRenderer {
	return widget.NewSimpleRenderer(t.child)
}

// MouseIn starts the show delay.
func (t *tipArea) MouseIn(*desktop.MouseEvent) {
	t.seq++
	seq := t.seq
	if t.timer != nil {
		t.timer.Stop()
	}
	t.timer = time.AfterFunc(tipDelay, func() {
		fyne.Do(func() {
			if seq == t.seq {
				t.show()
			}
		})
	})
}

// MouseMoved is required by desktop.Hoverable; nothing to do.
func (t *tipArea) MouseMoved(*desktop.MouseEvent) {}

// MouseOut cancels a pending show and hides a visible pop-up.
func (t *tipArea) MouseOut() {
	t.seq++
	if t.timer != nil {
		t.timer.Stop()
		t.timer = nil
	}
	if t.pop != nil {
		t.pop.Hide()
		t.pop = nil
	}
}

func (t *tipArea) show() {
	c := fyne.CurrentApp().Driver().CanvasForObject(t)
	if c == nil {
		return // not on screen any more (page switched meanwhile)
	}
	pos := fyne.CurrentApp().Driver().AbsolutePositionForObject(t)
	t.pop = showTextPopUp(c, t.text(), pos.Add(fyne.NewPos(16, t.Size().Height+4)))
}

// showTextPopUp opens a non-modal pop-up with text at pos (absolute
// canvas coordinates), moved left/up so it stays inside the window.
// Clicking outside closes it (Fyne pop-up behaviour).
func showTextPopUp(c fyne.Canvas, text string, pos fyne.Position) *widget.PopUp {
	label := widget.NewLabel(wrapText(text, tipWrapCols))
	pop := widget.NewPopUp(container.NewPadded(label), c)
	size := pop.MinSize()
	cs := c.Size()
	if pos.X+size.Width > cs.Width {
		pos.X = max(0, cs.Width-size.Width)
	}
	if pos.Y+size.Height > cs.Height {
		// Not enough room below the row: open above it instead.
		pos.Y = max(0, pos.Y-size.Height-40)
	}
	pop.ShowAtPosition(pos)
	return pop
}

// wrapText word-wraps every line of text to at most cols characters
// (runes); longer words stay whole. Existing line breaks are kept, so
// the tooltip's one-fact-per-line layout survives.
func wrapText(text string, cols int) string {
	var out []string
	for _, line := range strings.Split(text, "\n") {
		// Keep the indentation of "  4 = flag" lines.
		indent := line[:len(line)-len(strings.TrimLeft(line, " "))]
		words := strings.Fields(line)
		if len(words) == 0 {
			out = append(out, "")
			continue
		}
		cur := indent + words[0]
		for _, w := range words[1:] {
			if len([]rune(cur))+1+len([]rune(w)) > cols {
				out = append(out, cur)
				cur = indent + "  " + w
				continue
			}
			cur += " " + w
		}
		out = append(out, cur)
	}
	return strings.Join(out, "\n")
}

// tapArea makes a non-interactive object (a wrapped label next to a
// text-less checkbox) clickable, so the label toggles its box like a
// normal checkbox caption would. Checkbox captions cannot wrap in Fyne,
// hence the separate label.
type tapArea struct {
	widget.BaseWidget
	child fyne.CanvasObject
	onTap func()
}

var _ fyne.Tappable = (*tapArea)(nil)

func newTapArea(child fyne.CanvasObject, onTap func()) *tapArea {
	t := &tapArea{child: child, onTap: onTap}
	t.ExtendBaseWidget(t)
	return t
}

// CreateRenderer draws only the child.
func (t *tapArea) CreateRenderer() fyne.WidgetRenderer {
	return widget.NewSimpleRenderer(t.child)
}

// Tapped runs the callback.
func (t *tapArea) Tapped(*fyne.PointEvent) {
	if t.onTap != nil {
		t.onTap()
	}
}
