// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package cli

// RunGUI launches the GUI. It is nil in the CGO-free CLI build (build
// tag nogui); the GUI build sets it from
// cmd/vanguard-config-builder/gui_enabled.go (//go:build !nogui), which
// keeps every GUI dependency (Fyne, cgo) out of the CLI binary and out
// of this package. lang is the raw --lang value ("" when not given);
// Main has already activated the resolved language with
// i18n.SetLanguage before calling it. The return value is the exit code.
var RunGUI func(lang string) int
