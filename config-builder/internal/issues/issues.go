// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package issues is the Go port of core/issues.py: validation findings
// with a severity.
//
// error   — the config is broken (bad type/range/option, an ordering
//
//	rule fired); fails `validate` / `generate --strict`.
//
// warning — the config works but is probably unintended (unknown cvar,
//
//	unmet requires, deprecated or release-unavailable cvar,
//	conflict rules); printed, fails only with
//	--warnings-as-errors.
//
// Python makes Issue a str subclass for backwards compatibility; in Go
// it is a small struct whose String() is the message.
package issues

import (
	"fmt"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// Severity values.
const (
	Error   = "error"
	Warning = "warning"
)

// Issue is one validation finding.
type Issue struct {
	Message  string
	Severity string // Error or Warning
}

// New returns an issue; an empty severity means Error (fail loudly,
// like Python's default).
func New(message, severity string) Issue {
	if severity == "" {
		severity = Error
	}
	return Issue{Message: message, Severity: severity}
}

// String returns the message (Python: the issue *is* its message).
func (i Issue) String() string { return i.Message }

// IsError reports severity == "error".
func (i Issue) IsError() bool { return i.Severity == Error }

// ErrorsOnly returns the errors in their original order.
func ErrorsOnly(items []Issue) []Issue { return filter(items, Error) }

// WarningsOnly returns the warnings in their original order.
func WarningsOnly(items []Issue) []Issue { return filter(items, Warning) }

func filter(items []Issue, sev string) []Issue {
	var out []Issue
	for _, i := range items {
		if i.Severity == sev {
			out = append(out, i)
		}
	}
	return out
}

// SortBySeverity returns errors first, then warnings, stable within
// each group (so the order still follows the config).
func SortBySeverity(items []Issue) []Issue {
	return append(ErrorsOnly(items), WarningsOnly(items)...)
}

// IsFailure reports whether items fail a CLI run (exit 2): any error,
// or any issue at all with warningsAsErrors.
func IsFailure(items []Issue, warningsAsErrors bool) bool {
	if warningsAsErrors {
		return len(items) > 0
	}
	return len(ErrorsOnly(items)) > 0
}

// Summarize returns the count line ("1 error, 2 warnings"), translated,
// with whole-phrase singular/plural templates as in Python.
func Summarize(items []Issue) string {
	nErr := len(ErrorsOnly(items))
	nWarn := len(WarningsOnly(items))
	errT := i18n.T("{n} errors")
	if nErr == 1 {
		errT = i18n.T("{n} error")
	}
	warnT := i18n.T("{n} warnings")
	if nWarn == 1 {
		warnT = i18n.T("{n} warning")
	}
	e := pyfmt.MustFormat(errT, map[string]string{"n": fmt.Sprint(nErr)})
	w := pyfmt.MustFormat(warnT, map[string]string{"n": fmt.Sprint(nWarn)})
	return e + ", " + w
}
