// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package data embeds the config builder's data files for the Go port.
//
// Why this Go file sits inside the Python package: cvars.yaml, the
// profile YAMLs and the German catalogue are the single source of truth
// for both implementations while they coexist, and go:embed cannot
// reach files outside the package directory (no ".." patterns). A tiny
// package right next to the files is the only way to embed them without
// a copy that could drift.
//
// It does not disturb the Python side: setuptools only ships the
// "data/*.yaml" globs from pyproject.toml, the PyInstaller spec adds
// cvars.yaml, profiles/ and locale/ explicitly (never this directory as
// a whole), and ruff only looks at *.py files.
package data

import "embed"

// FS holds cvars.yaml, locale/*.yaml and profiles/*.yaml with the same
// relative paths as on disk, so loaders can take an fs.FS and the GUI
// can swap in os.DirFS for a "reload from disk" feature.
//
//go:embed cvars.yaml locale/*.yaml profiles/*.yaml
var FS embed.FS
