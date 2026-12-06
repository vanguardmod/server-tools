// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build darwin || freebsd || netbsd || openbsd

package argparse

// TIOCGWINSZ = _IOR('t', 104, struct winsize) on the BSD family.
const tiocgwinsz = 0x40087468
