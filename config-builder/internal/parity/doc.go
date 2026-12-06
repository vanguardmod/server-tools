// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package parity holds the byte-for-byte comparison of the Go port
// against the Python implementation. The golden files in
// testdata/golden/ are produced by tools/make_golden.py from the Python
// package; parity_test.go recomputes every case with the Go packages.
// CI regenerates the goldens with Python and fails on any difference,
// so the two implementations cannot drift apart while both exist.
package parity
