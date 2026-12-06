// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

// Package gui is the desktop GUI of the VanguardMod Config Builder,
// written with Fyne (fyne.io/fyne/v2). It replaces the Python/tkinter
// GUI (src/vanguard_config_builder/gui/) with the same features plus an
// always-visible search, and is linked into the binary only in builds
// without the "nogui" tag (cmd/vanguard-config-builder/gui_enabled.go
// sets cli.RunGUI = gui.Run). Fyne needs cgo and the platform's OpenGL
// headers at build time.
package gui

import (
	"fmt"
	"io/fs"
	"os"
	"time"

	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/app"

	"github.com/vanguardmod/server-tools/config-builder/src/vanguard_config_builder/assets"
)

// appID identifies the app to Fyne (preferences directory, macOS bundle
// id, Windows notification id). Fyne needs one to store anything; the
// tool's own settings.json (language) is written by internal/i18n.
const appID = "com.vanguardmod.configbuilder"

// Run starts the GUI and blocks until the window is closed. lang is the
// raw --lang value; the CLI has already activated the resolved language
// (i18n.SetLanguage(i18n.Resolve(lang))) before calling Run. Returns
// the process exit code.
func Run(lang string) int {
	_ = lang
	be, err := loadBackend()
	if err != nil {
		// The data is embedded, so this means a broken build.
		fmt.Fprintln(os.Stderr, "vanguard-config-builder: cannot load the bundled data:", err)
		return 1
	}
	a := app.NewWithID(appID)
	// Window / taskbar / dock icon: the VanguardMod emblem. The Windows
	// .exe file icon comes from the .syso resource linked at build time
	// (see cmd/vanguard-config-builder/winres).
	if icon := assetResource("emblem-64.png"); icon != nil {
		a.SetIcon(icon)
	}
	u := newUI(a, be)
	if u.timing {
		logTiming("window built %s after process start", time.Since(u.t0))
		a.Lifecycle().SetOnStarted(func() {
			logTiming("app started (window shown) %s after process start", time.Since(u.t0))
		})
	}
	u.win.ShowAndRun()
	return 0
}

// assetResource loads a file of the embedded assets/ directory as a
// Fyne resource, or nil (a missing logo must never stop the editor).
func assetResource(name string) fyne.Resource {
	data, err := fs.ReadFile(assets.FS, name)
	if err != nil {
		return nil
	}
	return fyne.NewStaticResource(name, data)
}
