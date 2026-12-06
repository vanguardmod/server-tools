// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build linux || darwin || freebsd || netbsd || openbsd

package argparse

import (
	"os"
	"syscall"
	"unsafe"
)

// terminalWidth asks the terminal behind stdout for its width
// (TIOCGWINSZ), like os.get_terminal_size(sys.__stdout__.fileno()).
// 0 when stdout is not a terminal (pipe, file) — Python then falls back
// to 80 columns too.
func terminalWidth() int {
	var ws struct{ Row, Col, X, Y uint16 }
	_, _, errno := syscall.Syscall(syscall.SYS_IOCTL, os.Stdout.Fd(), uintptr(tiocgwinsz), uintptr(unsafe.Pointer(&ws)))
	if errno != 0 {
		return 0
	}
	return int(ws.Col)
}
