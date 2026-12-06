// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import "fyne.io/fyne/v2"

// Small custom layouts. Fyne's stock layouts size everything from the
// children's MinSize, which does not give the form the look the Tk tool
// had: a name column of equal width on every row and narrow inputs of a
// fixed width. Two tiny layouts are simpler than nesting grids.

// fixedWidth gives its children a fixed minimum width (height from the
// tallest child) and stretches them over the space it gets. Used for
// numeric entries (a bare Entry asks for very little width) and the
// category list column.
type fixedWidth struct{ w float32 }

func (f *fixedWidth) MinSize(objs []fyne.CanvasObject) fyne.Size {
	h := float32(0)
	for _, o := range objs {
		if !o.Visible() {
			continue
		}
		h = max(h, o.MinSize().Height)
	}
	return fyne.NewSize(f.w, h)
}

func (f *fixedWidth) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	for _, o := range objs {
		o.Move(fyne.NewPos(0, 0))
		o.Resize(size)
	}
}

// labelColumn lays out exactly two children side by side: the first in
// a column of fixed width (the cvar name cell; the width is the widest
// name of the page, so all inputs line up), the second takes the rest.
// Both are top-aligned at their own minimum height, like the Tk grid
// with sticky=NW.
type labelColumn struct {
	w   float32 // width of the first column
	gap float32 // space between the columns
}

// firstLineHeight is the height of one input line (Entry, Check) in
// the default theme, used to centre the cvar name on it.
const firstLineHeight = 36

func (l *labelColumn) MinSize(objs []fyne.CanvasObject) fyne.Size {
	if len(objs) != 2 {
		return fyne.Size{}
	}
	a, b := objs[0].MinSize(), objs[1].MinSize()
	return fyne.NewSize(l.w+l.gap+b.Width, max(a.Height, b.Height))
}

func (l *labelColumn) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	if len(objs) != 2 {
		return
	}
	a, b := objs[0].MinSize(), objs[1].MinSize()
	// Centre the name on the FIRST line of the input (an entry or
	// checkbox is taller than one text line); for tall inputs (bitmask
	// blocks) that is the first checkbox row, not the whole block.
	line := min(b.Height, firstLineHeight)
	objs[0].Move(fyne.NewPos(0, max(0, (line-a.Height)/2)))
	objs[0].Resize(fyne.NewSize(l.w, a.Height))
	objs[1].Move(fyne.NewPos(l.w+l.gap, 0))
	objs[1].Resize(fyne.NewSize(max(b.Width, size.Width-l.w-l.gap), max(b.Height, size.Height)))
}

// indent shifts its single child right by a fixed amount (the
// description line under a field, so it reads as belonging to the
// field above; Python DESC_INDENT).
type indent struct{ left float32 }

func (i *indent) MinSize(objs []fyne.CanvasObject) fyne.Size {
	s := fyne.Size{}
	for _, o := range objs {
		if o.Visible() {
			m := o.MinSize()
			s = fyne.NewSize(max(s.Width, m.Width), max(s.Height, m.Height))
		}
	}
	return fyne.NewSize(s.Width+i.left, s.Height)
}

func (i *indent) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	for _, o := range objs {
		o.Move(fyne.NewPos(i.left, 0))
		o.Resize(fyne.NewSize(size.Width-i.left, size.Height))
	}
}

// tightVBox stacks its visible children vertically with a small gap
// (Fyne's VBox uses the theme padding, which made the 600-row form
// almost twice as long as the Tk one) and gives each the full width.
// A word-wrapping label gets its height from the width it is given, so
// MinSize asks each child after it was sized.
type tightVBox struct{ gap float32 }

func (t *tightVBox) MinSize(objs []fyne.CanvasObject) fyne.Size {
	var w, h float32
	n := 0
	for _, o := range objs {
		if !o.Visible() {
			continue
		}
		m := o.MinSize()
		w = max(w, m.Width)
		h += m.Height
		n++
	}
	if n > 1 {
		h += t.gap * float32(n-1)
	}
	return fyne.NewSize(w, h)
}

func (t *tightVBox) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	y := float32(0)
	for _, o := range objs {
		if !o.Visible() {
			continue
		}
		// Resize to the width first, then ask for the height: a
		// wrapping label's MinSize depends on its current width.
		o.Resize(fyne.NewSize(size.Width, o.Size().Height))
		h := o.MinSize().Height
		o.Move(fyne.NewPos(0, y))
		o.Resize(fyne.NewSize(size.Width, h))
		y += h + t.gap
	}
}

// pageStack is the layout of the page holder: like a Stack, but it only
// sizes the VISIBLE page. All built pages stay in the holder (hidden),
// and a stock Stack would re-layout every one of them on each window
// resize; the hidden ones are resized when they are shown instead
// (ui.showPage).
type pageStack struct{}

func (pageStack) MinSize(objs []fyne.CanvasObject) fyne.Size {
	s := fyne.Size{}
	for _, o := range objs {
		if o.Visible() {
			s = s.Max(o.MinSize())
		}
	}
	return s
}

func (pageStack) Layout(objs []fyne.CanvasObject, size fyne.Size) {
	for _, o := range objs {
		if o.Visible() {
			o.Move(fyne.NewPos(0, 0))
			o.Resize(size)
		}
	}
}
