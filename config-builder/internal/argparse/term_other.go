// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !(linux || darwin || freebsd || netbsd || openbsd)

package argparse

// terminalWidth is not queried on this platform (Windows console API
// would need golang.org/x/sys); help then wraps at COLUMNS or 80
// columns. Documented difference to Python, which asks the console.
func terminalWidth() int { return 0 }
