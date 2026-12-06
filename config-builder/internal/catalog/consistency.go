// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package catalog

import (
	"fmt"
	"math/big"
	"sort"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Severities (core/issues.py) — kept here because rules carry one and
// the issues package imports nothing from the catalogue.
const (
	SeverityError   = "error"
	SeverityWarning = "warning"
)

// DefaultRuleSeverity is the severity a rule gets without `severity:`
// (conflict rules describe unusual combinations -> warning; increasing
// rules guard consecutive bands the mod evaluates -> error).
var DefaultRuleSeverity = map[string]string{
	KindConflict:   SeverityWarning,
	KindIncreasing: SeverityError,
}

// RequirementMessageFields are the placeholders a requires message may use.
var RequirementMessageFields = []string{"cvar", "value", "required_cvar", "required_value", "actual"}

// IncreasingMessageFields are the placeholders of an increasing rule message.
var IncreasingMessageFields = []string{"lower", "lower_value", "higher", "higher_value"}

// DefaultRequirementMessage is the fallback requires warning (English
// source; the same literal as Python's DEFAULT_REQUIREMENT_MESSAGE so
// the German catalogue entry is shared).
var DefaultRequirementMessage = i18n.N("{cvar} is set but {required_cvar}={actual} — {cvar} will be ignored " +
	"(requires {required_cvar}={required_value})")

// DefaultIncreasingMessage is the fallback increasing-rule message.
var DefaultIncreasingMessage = i18n.N("{higher} ({higher_value}) must be greater than {lower} ({lower_value})")

// BitmaskProblem describes why value is not a legal bitmask for mask,
// or "" (translated: the validator shows it to the admin).
func BitmaskProblem(v int64, mask int64) string {
	if v < 0 {
		return pyfmt.MustFormat(i18n.T("bitmask value must not be negative, got {value}"),
			map[string]string{"value": fmt.Sprint(v)})
	}
	if unknown := v &^ mask; unknown != 0 {
		return pyfmt.MustFormat(i18n.T("value {value} sets unknown bit(s) {unknown} (known bits: mask {mask})"),
			map[string]string{"value": fmt.Sprint(v), "unknown": fmt.Sprint(unknown), "mask": fmt.Sprint(mask)})
	}
	return ""
}

// BitmaskProblemBig is BitmaskProblem for Python's unbounded ints (a
// cfg can hold any number of digits; the message must show it whole).
func BitmaskProblemBig(v *big.Int, mask int64) string {
	if v.IsInt64() {
		return BitmaskProblem(v.Int64(), mask)
	}
	if v.Sign() < 0 {
		return pyfmt.MustFormat(i18n.T("bitmask value must not be negative, got {value}"),
			map[string]string{"value": v.String()})
	}
	unknown := new(big.Int).AndNot(v, big.NewInt(mask))
	return pyfmt.MustFormat(i18n.T("value {value} sets unknown bit(s) {unknown} (known bits: mask {mask})"),
		map[string]string{"value": v.String(), "unknown": unknown.String(), "mask": fmt.Sprint(mask)})
}

// ValueProblem is value_problem(): why v is not a legal value for c
// (used for requires values, inactive_value and rule conditions), or "".
// Messages are English (aimed at whoever edits cvars.yaml), like Python.
func ValueProblem(c *Cvar, v value.Value) string {
	switch c.Type {
	case TypeBool:
		if v.Kind() == value.KindBool || v.Kind() == value.KindFloat ||
			!(v.Equal(value.Int(0)) || v.Equal(value.Int(1))) {
			return fmt.Sprintf("bool value must be 0 or 1, got %s", v.Repr())
		}
	case TypeInt, TypeFloat:
		okKind := v.Kind() == value.KindInt || (c.Type == TypeFloat && v.Kind() == value.KindFloat)
		if !okKind {
			return fmt.Sprintf("%s value expected, got %s", c.Type, v.Repr())
		}
		if c.Type == TypeInt && c.AllowZero && v.Equal(value.Int(0)) {
			return ""
		}
		if c.Range != nil {
			f, _ := v.ToFloat()
			if !(c.Range.LoFloat() <= f && f <= c.Range.HiFloat()) {
				return fmt.Sprintf("value %s outside range [%s..%s]", v, c.Range.Lo, c.Range.Hi)
			}
		}
	case TypeEnum:
		valid := c.EnumValues()
		if v.Kind() == value.KindStr {
			for _, o := range valid {
				if o == v.AsStr() {
					return ""
				}
			}
		}
		return fmt.Sprintf("value %s is not in options %s", v.Repr(), pyfmt.ReprList(valid))
	case TypeBitmask:
		if v.Kind() != value.KindInt {
			return fmt.Sprintf("bitmask value expected, got %s", v.Repr())
		}
		return BitmaskProblemBig(v.AsBigInt(), c.Mask())
	case TypeString:
		if v.Kind() != value.KindStr {
			return fmt.Sprintf("string value expected, got %s", v.Repr())
		}
	}
	return ""
}

// checkTemplate test-renders a message template with every allowed
// field set to "x", so a placeholder typo fails at load time.
func checkTemplate(where, template string, fields []string) error {
	m := map[string]string{}
	for _, f := range fields {
		m[f] = "x"
	}
	if _, err := pyfmt.Format(template, m); err != nil {
		return fmt.Errorf("%s: bad message template %s (allowed placeholders: %s)",
			where, pyfmt.Repr(template), strings.Join(fields, ", "))
	}
	return nil
}

// checkConsistency is CvarsFileV1._check_consistency: category
// references, unique category ids, cvars vs not_configurable, requires
// and rules. Messages keep Python's wording ("Value error, ..." is
// pydantic's prefix for a model validator's ValueError).
func checkConsistency(db *DB, cats []Category) error {
	ids := map[string]bool{}
	for _, c := range cats {
		ids[c.ID] = true
	}
	var sortedIDs []string
	for id := range ids {
		sortedIDs = append(sortedIDs, id)
	}
	sort.Strings(sortedIDs)
	for _, c := range db.cvars {
		if !ids[c.Category] {
			return valueError("cvar '%s' references unknown category '%s' (declared categories: %s)",
				c.Name, c.Category, pyfmt.ReprList(sortedIDs))
		}
	}
	if len(ids) != len(cats) {
		return valueError("duplicate category id in `categories` list")
	}
	var both []string
	for _, n := range db.notConfigurable {
		if _, ok := db.byName[n]; ok {
			both = append(both, n)
		}
	}
	if len(both) > 0 {
		sort.Strings(both)
		return valueError("cvar(s) listed in both `cvars` and `not_configurable`: %s", pyfmt.ReprList(both))
	}
	if err := checkRequirements(db); err != nil {
		return valueError("%w", err)
	}
	if err := checkRules(db); err != nil {
		return valueError("%w", err)
	}
	return nil
}

// valueError prefixes a consistency failure the way pydantic reports a
// model validator's ValueError ("Value error, ..."), so the loader
// message reads exactly like the Python one. A helper (not a literal
// "Value error, ..." format) because the capitalised text is pydantic's
// wording, not a Go error-string style choice.
func valueError(format string, args ...any) error {
	return fmt.Errorf("Value error, "+format, args...)
}

func checkRequirements(db *DB) error {
	for _, c := range db.cvars {
		if !c.InactiveValue.IsNone() {
			if p := ValueProblem(c, c.InactiveValue); p != "" {
				return fmt.Errorf("cvar '%s': inactive_value %s", c.Name, p)
			}
		}
		for _, r := range c.Requires {
			if r.Cvar == c.Name {
				return fmt.Errorf("cvar '%s' requires itself", c.Name)
			}
			t, ok := db.byName[r.Cvar]
			if !ok {
				return fmt.Errorf("cvar '%s' requires unknown cvar '%s'", c.Name, r.Cvar)
			}
			if p := ValueProblem(t, r.Value); p != "" {
				return fmt.Errorf("cvar '%s' requires %s=%s: %s", c.Name, r.Cvar, r.Value.Repr(), p)
			}
			if r.HasMessage {
				if err := checkTemplate(fmt.Sprintf("cvar '%s' requires", c.Name), r.Message, RequirementMessageFields); err != nil {
					return err
				}
			}
		}
	}
	return checkRequirementCycles(db)
}

// checkRequirementCycles: three-colour DFS over the requires graph in
// catalogue order, reporting the first cycle with the same path text
// as Python ("circular requires chain: a -> b -> a").
func checkRequirementCycles(db *DB) error {
	state := map[string]int{}
	var visit func(node string, path []string) error
	visit = func(node string, path []string) error {
		state[node] = 1
		var next []string
		if c, ok := db.byName[node]; ok {
			for _, r := range c.Requires {
				next = append(next, r.Cvar)
			}
		}
		for _, nxt := range next {
			if state[nxt] == 1 {
				cycle := append(append(append([]string{}, path...), node), nxt)
				return fmt.Errorf("circular requires chain: %s", strings.Join(cycle, " -> "))
			}
			if state[nxt] == 0 {
				if err := visit(nxt, append(append([]string{}, path...), node)); err != nil {
					return err
				}
			}
		}
		state[node] = 2
		return nil
	}
	for _, c := range db.cvars {
		if state[c.Name] == 0 {
			if err := visit(c.Name, nil); err != nil {
				return err
			}
		}
	}
	return nil
}

func checkRules(db *DB) error {
	seen := map[string]bool{}
	for _, r := range db.rules {
		where := fmt.Sprintf("rule '%s'", r.ID)
		if seen[r.ID] {
			return fmt.Errorf("duplicate rule id '%s'", r.ID)
		}
		seen[r.ID] = true
		if r.Kind == KindConflict {
			var fields []string
			for _, cond := range r.When {
				t, ok := db.byName[cond.Cvar]
				if !ok {
					return fmt.Errorf("%s references unknown cvar '%s'", where, cond.Cvar)
				}
				switch cond.Op {
				case "<", "<=", ">", ">=":
					if t.Type != TypeBool && t.Type != TypeInt && t.Type != TypeFloat {
						return fmt.Errorf("%s: operator '%s' needs a numeric cvar, '%s' is %s", where, cond.Op, cond.Cvar, t.Type)
					}
				}
				if p := ValueProblem(t, cond.Value); p != "" {
					return fmt.Errorf("%s: %s %s %s: %s", where, cond.Cvar, cond.Op, cond.Value.Repr(), p)
				}
				fields = append(fields, cond.Cvar)
			}
			if err := checkTemplate(where, r.Message, fields); err != nil {
				return err
			}
		} else {
			dup := map[string]bool{}
			for _, n := range r.Cvars {
				if dup[n] {
					return fmt.Errorf("%s: cvars list contains duplicates", where)
				}
				dup[n] = true
			}
			for _, n := range r.Cvars {
				t, ok := db.byName[n]
				if !ok {
					return fmt.Errorf("%s references unknown cvar '%s'", where, n)
				}
				if t.Type != TypeInt && t.Type != TypeFloat {
					return fmt.Errorf("%s: '%s' is %s, increasing rules need int or float cvars", where, n, t.Type)
				}
			}
			if r.HasMessage {
				if err := checkTemplate(where, r.Message, IncreasingMessageFields); err != nil {
					return err
				}
			}
		}
	}
	return nil
}
