// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package rules is the Go port of core/rules.py: the cross-cvar checks
// driven by cvars.yaml — per-cvar `requires`, the top-level `rules:`
// list (conflict / increasing), deprecated cvars and release-build
// availability.
//
// Every comparison goes through Normalize, which coerces a value the
// way the Python code does (float() first, so "1.0" counts as 1;
// uncoercible values become "unknown" and are not judged twice).
package rules

import (
	"math"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Norm is the result of Normalize: a number (bool/int/bitmask/float
// types), a string (everything else) or "unknown" (Python's None).
type Norm struct {
	OK    bool
	IsNum bool
	Num   float64
	Str   string
}

// Normalize is rules.normalize(value, cvar_type).
//
// bool/int/bitmask: float(value) must be integral (Python returns
// int(as_float); a float64 holding that integer compares identically).
// float: float(value). Other types: str(value).
func Normalize(v value.Value, cvarType string) Norm {
	switch cvarType {
	case catalog.TypeBool, catalog.TypeInt, catalog.TypeBitmask:
		f, ok := v.ToFloat()
		if !ok || math.IsInf(f, 0) || math.IsNaN(f) || f != math.Trunc(f) {
			return Norm{}
		}
		return Norm{OK: true, IsNum: true, Num: f}
	case catalog.TypeFloat:
		f, ok := v.ToFloat()
		if !ok {
			return Norm{}
		}
		return Norm{OK: true, IsNum: true, Num: f}
	}
	return Norm{OK: true, Str: v.String()}
}

// Equal is Python == on two normalised values: None == None is True
// (requirement_met relies on that), numbers compare by value (NaN never
// equal), strings by text, number vs string never.
func (a Norm) Equal(b Norm) bool {
	if !a.OK || !b.OK {
		return a.OK == b.OK
	}
	if a.IsNum != b.IsNum {
		return false
	}
	if a.IsNum {
		return a.Num == b.Num
	}
	return a.Str == b.Str
}

func compare(op string, a, b Norm) bool {
	if op == "==" {
		return a.Equal(b)
	}
	if op == "!=" {
		return !a.Equal(b)
	}
	if a.IsNum != b.IsNum {
		// Python would raise TypeError; the loader forbids ordering
		// operators on non-numeric cvars, so this cannot happen with a
		// loaded database. Treat as "does not hold".
		return false
	}
	var c int
	if a.IsNum {
		switch {
		case a.Num < b.Num:
			c = -1
		case a.Num > b.Num:
			c = 1
		case a.Num == b.Num:
			c = 0
		default: // NaN: every ordering comparison is False in Python
			return false
		}
	} else {
		c = strings.Compare(a.Str, b.Str)
	}
	switch op {
	case "<":
		return c < 0
	case "<=":
		return c <= 0
	case ">":
		return c > 0
	case ">=":
		return c >= 0
	}
	return false
}

// typeOf is the cvar type, "string" for names missing from db.
func typeOf(db *catalog.DB, name string) string {
	if c, ok := db.Lookup(name); ok {
		return c.Type
	}
	return catalog.TypeString
}

// IsDefault reports whether v equals the cvar's default as the engine
// sees it (cfg_generator.is_default): "20", 20 and 20.0 are all the
// default 20; an uncoercible value is never the default.
func IsDefault(v value.Value, c *catalog.Cvar) bool {
	cur := Normalize(v, c.Type)
	if !cur.OK {
		return false
	}
	return cur.Equal(Normalize(c.Default, c.Type))
}

// IsActive is is_active(): whether the cvar set to v changes server
// behaviour. At its default -> inactive (0.6); at inactive_value ->
// inactive; uncoercible -> inactive (the type check reports it).
func IsActive(v value.Value, c *catalog.Cvar) bool {
	cur := Normalize(v, c.Type)
	if !cur.OK {
		return false
	}
	if cur.Equal(Normalize(c.Default, c.Type)) {
		return false
	}
	if c.InactiveValue.IsNone() {
		return true
	}
	return !cur.Equal(Normalize(c.InactiveValue, c.Type))
}

// RequirementMet evaluates one requires entry. known is false when the
// required cvar is absent from values (Python returns None: a config
// fragment that omits the switch is not necessarily wrong); otherwise
// met says whether it holds the required value.
func RequirementMet(req catalog.Requirement, values *value.Values, db *catalog.DB) (met, known bool) {
	actual, ok := values.Get(req.Cvar)
	if !ok {
		return false, false
	}
	t := typeOf(db, req.Cvar)
	return Normalize(actual, t).Equal(Normalize(req.Value, t)), true
}

// CheckRequirements returns one warning per active cvar whose
// requirement is unmet, in config order.
func CheckRequirements(values *value.Values, db *catalog.DB) []issues.Issue {
	var out []issues.Issue
	values.Each(func(name string, v value.Value) {
		c, ok := db.Lookup(name)
		if !ok || len(c.Requires) == 0 || !IsActive(v, c) {
			return
		}
		for _, req := range c.Requires {
			if met, known := RequirementMet(req, values, db); met || !known {
				continue
			}
			tmpl := req.Message
			if tmpl == "" {
				tmpl = catalog.DefaultRequirementMessage
			}
			actual, _ := values.Get(req.Cvar)
			out = append(out, issues.New(pyfmt.MustFormat(i18n.T(tmpl), map[string]string{
				"cvar":           name,
				"value":          v.String(),
				"required_cvar":  req.Cvar,
				"required_value": req.Value.String(),
				"actual":         actual.String(),
			}), issues.Warning))
		}
	})
	return out
}

// CheckDeprecated warns about deprecated cvars that are in use (active).
func CheckDeprecated(values *value.Values, db *catalog.DB) []issues.Issue {
	var out []issues.Issue
	values.Each(func(name string, v value.Value) {
		c, ok := db.Lookup(name)
		if !ok || !c.Deprecated || !IsActive(v, c) {
			return
		}
		out = append(out, issues.New(pyfmt.MustFormat(i18n.T(
			"{cvar} is deprecated and may be removed in a future VanguardMod release"),
			map[string]string{"cvar": name}), issues.Warning))
	})
	return out
}

// ReleaseNoteText is the short release-build availability line shared
// by the GUI hint, the tooltip and the docs, or "" (Python None).
func ReleaseNoteText(r *catalog.Release) string {
	if r == nil {
		return ""
	}
	switch r.Status {
	case catalog.ReleaseUnavailable:
		return i18n.T("Not available in VanguardMod release builds")
	case catalog.ReleaseNoEffect:
		return i18n.T("No effect in VanguardMod release builds")
	case catalog.ReleasePartial:
		return pyfmt.MustFormat(i18n.T("Not available in the VanguardMod release build for {platforms}"),
			map[string]string{"platforms": strings.Join(r.MissingOn, ", ")})
	}
	return ""
}

// CheckRelease warns about set (active) cvars that release builds lack
// or ignore.
func CheckRelease(values *value.Values, db *catalog.DB) []issues.Issue {
	var out []issues.Issue
	values.Each(func(name string, v value.Value) {
		c, ok := db.Lookup(name)
		if !ok || c.Release == nil || !IsActive(v, c) {
			return
		}
		var msg string
		switch c.Release.Status {
		case catalog.ReleaseUnavailable:
			msg = pyfmt.MustFormat(i18n.T("{cvar} is set, but VanguardMod release builds do not have it "+
				"(the server ignores it)"), map[string]string{"cvar": name})
		case catalog.ReleaseNoEffect:
			msg = pyfmt.MustFormat(i18n.T("{cvar} is set, but it has no effect in VanguardMod release builds"),
				map[string]string{"cvar": name})
		default:
			msg = pyfmt.MustFormat(i18n.T("{cvar} is set, but the VanguardMod release build for {platforms} "+
				"does not have it"), map[string]string{"cvar": name, "platforms": strings.Join(c.Release.MissingOn, ", ")})
		}
		out = append(out, issues.New(msg, issues.Warning))
	})
	return out
}

// FormatRequirement is the short form "vg_fun=1" used by the GUI hint,
// tooltip and CLI.
func FormatRequirement(req catalog.Requirement) string {
	return req.Cvar + "=" + req.Value.String()
}

// ConditionHolds evaluates one conflict condition; a missing or
// uncoercible value makes it not hold.
func ConditionHolds(cond catalog.Condition, values *value.Values, db *catalog.DB) bool {
	v, ok := values.Get(cond.Cvar)
	if !ok {
		return false
	}
	t := typeOf(db, cond.Cvar)
	actual := Normalize(v, t)
	expected := Normalize(cond.Value, t)
	if !actual.OK || !expected.OK {
		return false
	}
	return compare(cond.Op, actual, expected)
}

// RuleSeverity is the rule's severity or its kind's default.
func RuleSeverity(r catalog.Rule) string {
	if r.Severity != "" {
		return r.Severity
	}
	return catalog.DefaultRuleSeverity[r.Kind]
}

func checkConflict(r catalog.Rule, values *value.Values, db *catalog.DB) []issues.Issue {
	for _, c := range r.When {
		if !ConditionHolds(c, values, db) {
			return nil
		}
	}
	fields := map[string]string{}
	for _, c := range r.When {
		v, _ := values.Get(c.Cvar)
		fields[c.Cvar] = v.String()
	}
	return []issues.Issue{issues.New(pyfmt.MustFormat(i18n.T(r.Message), fields), RuleSeverity(r))}
}

func checkIncreasing(r catalog.Rule, values *value.Values, db *catalog.DB) []issues.Issue {
	type entry struct {
		name string
		raw  value.Value
		num  Norm
	}
	var present []entry
	for _, name := range r.Cvars {
		v, ok := values.Get(name)
		if !ok {
			continue
		}
		n := Normalize(v, typeOf(db, name))
		if !n.OK {
			continue
		}
		present = append(present, entry{name, v, n})
	}
	tmpl := r.Message
	if tmpl == "" {
		tmpl = catalog.DefaultIncreasingMessage
	}
	tmpl = i18n.T(tmpl)
	sev := RuleSeverity(r)
	var out []issues.Issue
	for i := 0; i+1 < len(present); i++ {
		lo, hi := present[i], present[i+1]
		if !compare("<", lo.num, hi.num) {
			out = append(out, issues.New(pyfmt.MustFormat(tmpl, map[string]string{
				"lower": lo.name, "lower_value": lo.raw.String(),
				"higher": hi.name, "higher_value": hi.raw.String(),
			}), sev))
		}
	}
	return out
}

// CheckRules evaluates the top-level rules in declaration order.
func CheckRules(values *value.Values, db *catalog.DB, rules []catalog.Rule) []issues.Issue {
	var out []issues.Issue
	for _, r := range rules {
		switch r.Kind {
		case catalog.KindConflict:
			out = append(out, checkConflict(r, values, db)...)
		case catalog.KindIncreasing:
			out = append(out, checkIncreasing(r, values, db)...)
		}
	}
	return out
}
