// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build linux

package argparse

import "syscall"

const tiocgwinsz = syscall.TIOCGWINSZ
