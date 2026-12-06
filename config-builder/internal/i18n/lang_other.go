// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !windows

package i18n

// windowsUILanguage only exists on Windows.
func windowsUILanguage() string { return "" }
