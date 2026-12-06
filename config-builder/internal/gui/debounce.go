// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"sync"
	"time"
)

// Debouncer runs a callback once, a fixed delay after the LAST call to
// Schedule. It is the Go counterpart of the Python GUI's
// gui/lazy.Debouncer and exists for the same reason: one preview refresh
// regenerates the whole server.cfg and re-validates every cvar, so doing
// it on every keystroke (or once per value of a 600-cvar profile load)
// would make typing lag. A burst of edits collapses into one refresh
// once the burst is over.
//
// The callback is not run on the timer goroutine directly but handed to
// post (fyne.Do in the GUI), because Fyne widgets may only be touched on
// the main/UI goroutine since Fyne 2.6. Keeping post injectable lets the
// unit tests run the debouncer without a Fyne app.
type Debouncer struct {
	delay time.Duration
	post  func(func())
	fn    func()

	mu    sync.Mutex
	timer *time.Timer
	// gen counts schedules; a timer whose generation is no longer the
	// current one was superseded (Cancel or a newer Schedule raced with
	// it firing) and must not run the callback.
	gen uint64
}

// NewDebouncer returns a debouncer that calls fn via post, delay after
// the last Schedule.
func NewDebouncer(delay time.Duration, post func(func()), fn func()) *Debouncer {
	return &Debouncer{delay: delay, post: post, fn: fn}
}

// Schedule (re)arms the timer. Cheap enough to call from every widget
// OnChanged callback.
func (d *Debouncer) Schedule() {
	d.mu.Lock()
	defer d.mu.Unlock()
	d.gen++
	gen := d.gen
	if d.timer != nil {
		d.timer.Stop()
	}
	d.timer = time.AfterFunc(d.delay, func() {
		d.post(func() {
			// Checked on the UI goroutine, right before running: a
			// direct refresh (Cancel) or a newer edit in between makes
			// this run redundant.
			d.mu.Lock()
			current := gen == d.gen
			d.mu.Unlock()
			if current {
				d.fn()
			}
		})
	})
}

// Cancel drops a pending run. Called by a direct (non-debounced) refresh,
// which makes the pending one redundant, and before a window rebuild.
func (d *Debouncer) Cancel() {
	d.mu.Lock()
	defer d.mu.Unlock()
	d.gen++
	if d.timer != nil {
		d.timer.Stop()
		d.timer = nil
	}
}
