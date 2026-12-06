// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"fmt"
	"os"
	"time"
)

// Optional timing log, enabled with the environment variable
// VGCB_TIMING=1. It prints how long start-up and page switches took to
// stderr, so a slow machine report ("loads very slowly when switching
// menus" was the reason for this rewrite) can be checked with numbers.
// Off by default: no output at all for normal users.

// processStart is taken as early as possible (package init) and is the
// zero point of the start-up timings.
var processStart = time.Now()

func logTiming(format string, args ...any) {
	fmt.Fprintf(os.Stderr, "timing: "+format+"\n", args...)
}
