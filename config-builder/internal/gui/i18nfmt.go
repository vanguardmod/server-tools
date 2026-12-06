// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import "strings"

// fill replaces the {placeholders} of an already translated template
// with key/value pairs, the Go form of Python's
// _("needs {requirements}").format(requirements=...).
//
// Callers always write fill(i18n.T("literal {x}"), "x", v): the template
// is translated BEFORE it is filled (the catalogue key is the template),
// and the i18n.T("...") literal stays visible to the translation
// scanner in tests/test_i18n.py, which checks every literal has a
// German entry.
func fill(translated string, kv ...string) string {
	out := translated
	for i := 0; i+1 < len(kv); i += 2 {
		out = strings.ReplaceAll(out, "{"+kv[i]+"}", kv[i+1])
	}
	return out
}
