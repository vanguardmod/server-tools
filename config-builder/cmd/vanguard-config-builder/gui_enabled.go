// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package main

// Links the Fyne GUI into the binary. In a cgo build without the "nogui"
// tag the CLI's no-subcommand path (plain double-click start) opens the
// window. A CLI-only build - CGO_ENABLED=0 (Go then drops the "cgo"
// build tag by itself) or an explicit `-tags nogui` - leaves this file
// out, cli.RunGUI stays nil and the CLI explains that this build has no
// GUI. That is how the platforms Fyne cannot be built for (linux-armv7,
// linux-x86, ...) are built, and why the core CI job (cgo off) never
// compiles the GUI. Every file of internal/gui carries the same
// constraint, so a CLI-only build never needs a C compiler or OpenGL
// headers.

import (
	"github.com/vanguardmod/server-tools/config-builder/internal/cli"
	"github.com/vanguardmod/server-tools/config-builder/internal/gui"
)

func init() {
	cli.RunGUI = gui.Run
}
