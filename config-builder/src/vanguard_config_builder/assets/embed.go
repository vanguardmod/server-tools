// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package assets embeds the brand images (window icon, About logo) for
// the Go GUI. Same reasoning as package data: go:embed cannot use "..",
// so the package lives next to the files. The PyInstaller spec filters
// this file out of its assets/ copy (see packaging/), setuptools only
// ships *.png / *.ico.
package assets

import "embed"

// FS holds emblem-128.png, emblem-64.png, favicon-32.png and favicon.ico.
//
//go:embed *.png favicon.ico
var FS embed.FS
