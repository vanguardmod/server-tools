// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package cli is the Go port of cli.py (work in progress).
package cli

import "io"

// Main runs the CLI with args (without the program name) and returns
// the exit code.
func Main(args []string, stdout, stderr io.Writer) int {
	_ = args
	_, _ = io.WriteString(stderr, "not implemented yet\n")
	return 3
}
