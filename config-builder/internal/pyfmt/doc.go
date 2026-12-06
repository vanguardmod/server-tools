// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package pyfmt reproduces the small set of Python string and number
// behaviours the config builder's output depends on.
//
// Why this package exists: the Go port must produce byte-identical
// output to the Python implementation (server.cfg, validator messages,
// CLI text, JSON). Python renders values with str()/repr(), splits
// lines with str.splitlines(), strips with Unicode whitespace, parses
// numbers with int()/float(), folds case with str.casefold() and
// decodes files with errors="replace". Go's standard library differs in
// each of these in small ways (e.g. strconv prints 1e+06 where Python
// prints 1000000.0, strings.Fields ignores U+001C..U+001F, ToLower is
// not casefold: "ß" stays "ß" instead of becoming "ss"). Keeping every
// such quirk in one package makes the parity rules explicit and
// testable instead of scattering them over the core packages.
//
// Everything here works on code points (runes), never bytes, because
// Python's len(), slicing and padding count code points.
package pyfmt
