// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build windows

package i18n

import "syscall"

// windowsUILanguage reads GetUserDefaultUILanguage like Python's
// _windows_ui_language: the low 10 bits of the LANGID are the primary
// language (0x07 German, 0x09 English). Plain syscall, no cgo, no
// golang.org/x/sys dependency.
func windowsUILanguage() string {
	dll, err := syscall.LoadDLL("kernel32.dll")
	if err != nil {
		return ""
	}
	defer dll.Release()
	proc, err := dll.FindProc("GetUserDefaultUILanguage")
	if err != nil {
		return ""
	}
	r, _, _ := proc.Call()
	switch r & 0x3ff {
	case 0x07:
		return "de"
	case 0x09:
		return "en"
	}
	return ""
}
