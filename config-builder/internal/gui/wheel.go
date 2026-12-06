// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/widget"
)

// Mouse-wheel pass-through for input fields (0.10.1).
//
// Owner report: "when my mouse is over an input field I can't scroll
// anymore". A Fyne Entry renders its text inside its own internal
// widget.Scroll, and the desktop driver delivers a wheel event to the
// DEEPEST fyne.Scrollable under the pointer
// (internal/driver.FindObjectAtPositionMatching keeps the last match of
// a top-down walk). Over an entry that is the entry's private scroller,
// which swallows the event — on a single-line field it moves nothing,
// and the page under it does not scroll either.
//
// Turning the entry's own scrolling off (Entry.Scroll = ScrollNone) is
// not an option: with wrapping off that makes the entry as wide as its
// text, so a long URL or MOTD would push the form wider.
//
// Instead every single-line field is stacked under a transparent
// wheelCatcher. It is later in the walk than anything inside the entry,
// so it becomes the "deepest" Scrollable and receives the wheel, which
// it hands to the page's scroll container. It implements nothing else
// (not Tappable, Hoverable, Mouseable or Draggable), so clicks, text
// selection, the I-beam cursor and tooltips still reach the entry
// exactly as before. Selects and check boxes need no catcher: they are
// not Scrollable, so the wheel already reaches the page.

// wheelCatcher forwards Scrolled events to target(). target is looked
// up on every event because the page scroll container is created after
// its rows (and is rebuilt on a language switch).
type wheelCatcher struct {
	widget.BaseWidget
	target func() *container.Scroll
}

func newWheelCatcher(target func() *container.Scroll) *wheelCatcher {
	w := &wheelCatcher{target: target}
	w.ExtendBaseWidget(w)
	return w
}

// Scrolled hands the wheel to the page; without a page (not built yet)
// the event is dropped, which is what the entry did before.
func (w *wheelCatcher) Scrolled(ev *fyne.ScrollEvent) {
	if w.target == nil {
		return
	}
	if s := w.target(); s != nil {
		s.Scrolled(ev)
	}
}

// MinSize is zero: the catcher takes the size of the stack it sits in
// and must never make a field larger.
func (w *wheelCatcher) MinSize() fyne.Size { return fyne.Size{} }

// CreateRenderer draws nothing.
func (w *wheelCatcher) CreateRenderer() fyne.WidgetRenderer {
	return widget.NewSimpleRenderer(container.NewWithoutLayout())
}

// wheelThrough stacks a wheelCatcher on top of field (see above).
func wheelThrough(field fyne.CanvasObject, target func() *container.Scroll) fyne.CanvasObject {
	return container.NewStack(field, newWheelCatcher(target))
}
