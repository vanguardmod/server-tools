// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Command vanguard-config-builder is the Go build of the VanguardMod
// Config Builder: CLI subcommands, and the GUI when started without one
// (only in builds that link the GUI, see internal/cli.RunGUI).
package main

import (
	"os"

	"github.com/vanguardmod/server-tools/config-builder/internal/cli"
)

func main() {
	os.Exit(cli.Main(os.Args[1:], os.Stdout, os.Stderr))
}
