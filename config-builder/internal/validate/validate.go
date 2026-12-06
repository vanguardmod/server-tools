// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package validate is the Go port of core/validator.py: per-cvar type
// and range checks, then the cross-cvar checks of package rules.
//
// Order of the returned issues (part of the CLI output): per-cvar
// checks in config order, then requires, deprecated, release, rules.
package validate

import (
	"math/big"

	"github.com/vanguardmod/server-tools/config-builder/internal/adminlevels"
	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/rules"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func tr(template string, fields map[string]string) string {
	return pyfmt.MustFormat(i18n.T(template), fields)
}

// percent matches ETLegacy percentage limits "25%" / "25%-" like
// Python's `^\s*(\d+)\s*%-?\s*$` (Unicode \s and \d). Returns the
// digits and whether the text matches.
func percent(s string) (string, bool) {
	rs := []rune(s)
	i := 0
	for i < len(rs) && pyfmt.IsSpace(rs[i]) {
		i++
	}
	j := i
	for j < len(rs) {
		if _, ok := pyfmt.DigitValue(rs[j]); !ok {
			break
		}
		j++
	}
	if j == i {
		return "", false
	}
	digits := string(rs[i:j])
	k := j
	for k < len(rs) && pyfmt.IsSpace(rs[k]) {
		k++
	}
	if k >= len(rs) || rs[k] != '%' {
		return "", false
	}
	k++
	if k < len(rs) && rs[k] == '-' {
		k++
	}
	for k < len(rs) && pyfmt.IsSpace(rs[k]) {
		k++
	}
	// Python's `$` also matches before a single trailing "\n".
	if k == len(rs) || (k == len(rs)-1 && rs[k] == '\n') {
		return digits, true
	}
	return "", false
}

// Validate checks values against db (its rules and not_configurable
// list included) and returns the issues.
func Validate(values *value.Values, db *catalog.DB) []issues.Issue {
	var out []issues.Issue
	errorf := func(msg string) { out = append(out, issues.New(msg, issues.Error)) }

	names, reasons := db.NotConfigurable()
	ncLower := map[string]string{}
	for _, n := range names {
		ncLower[pyfmt.Lower(n)] = reasons[n]
	}

	values.Each(func(name string, v value.Value) {
		c, known := db.Lookup(name)
		if !known {
			if reason, ok := ncLower[pyfmt.Lower(name)]; ok {
				out = append(out, issues.New(tr("{cvar} cannot be set from a cfg: {reason}",
					map[string]string{"cvar": name, "reason": i18n.T(reason)}), issues.Warning))
				return
			}
			out = append(out, issues.New(tr("unknown cvar: {cvar}", map[string]string{"cvar": name}), issues.Warning))
			return
		}
		switch c.Type {
		case catalog.TypeInt:
			if c.AllowPercent && v.Kind() == value.KindStr {
				if digits, ok := percent(v.AsStr()); ok {
					pct, _ := pyfmt.ParseInt(digits)
					if pct.Cmp(big.NewInt(100)) > 0 {
						errorf(tr("{cvar}: percentage {pct}% is above 100%", map[string]string{"cvar": name, "pct": pct.String()}))
					}
					return
				}
			}
			iv, ok := v.ToInt()
			if !ok {
				t := "{cvar}: value '{value}' is not an integer"
				if c.AllowPercent {
					t = "{cvar}: value '{value}' is not an integer or a percentage like 25%"
				}
				errorf(tr(t, map[string]string{"cvar": name, "value": v.String()}))
				return
			}
			if c.AllowZero && iv.Sign() == 0 {
				return
			}
			if c.Range != nil {
				lo, _ := c.Range.Lo.ToInt()
				hi, _ := c.Range.Hi.ToInt()
				if iv.Cmp(lo) < 0 || iv.Cmp(hi) > 0 {
					t := "{cvar}: value {value} out of range [{low}..{high}]"
					if c.AllowZero {
						t = "{cvar}: value {value} is neither 0 (off) nor in [{low}..{high}]"
					}
					errorf(tr(t, map[string]string{"cvar": name, "value": iv.String(), "low": lo.String(), "high": hi.String()}))
				}
			}
		case catalog.TypeFloat:
			f, ok := v.ToFloat()
			if !ok {
				errorf(tr("{cvar}: value '{value}' is not a number", map[string]string{"cvar": name, "value": v.String()}))
				return
			}
			if c.Range != nil {
				lo, hi := c.Range.LoFloat(), c.Range.HiFloat()
				if !(lo <= f && f <= hi) {
					errorf(tr("{cvar}: value {value} out of range [{low}..{high}]", map[string]string{
						"cvar": name, "value": pyfmt.FormatG(f), "low": pyfmt.FormatG(lo), "high": pyfmt.FormatG(hi)}))
				}
			}
		case catalog.TypeBool:
			ok := v.Equal(value.Int(0)) || v.Equal(value.Int(1)) || v.Equal(value.Str("0")) || v.Equal(value.Str("1"))
			if !ok {
				errorf(tr("{cvar}: bool must be 0 or 1, got '{value}'", map[string]string{"cvar": name, "value": v.String()}))
			}
		case catalog.TypeBitmask:
			iv, ok := v.ToInt()
			if !ok {
				errorf(tr("{cvar}: value '{value}' is not an integer bitmask", map[string]string{"cvar": name, "value": v.String()}))
				return
			}
			if p := catalog.BitmaskProblemBig(iv, c.Mask()); p != "" {
				errorf(name + ": " + p)
			}
		case catalog.TypeString:
			if c.Format == "" {
				return
			}
			text := v.String()
			switch {
			case c.Format == "duration":
				if _, ok := adminlevels.DurationSeconds(text); !ok {
					errorf(tr("{cvar}: '{value}' is not a duration like 30m, 1h30m, 1d or perm", map[string]string{"cvar": name, "value": text}))
				}
			case c.Format == "duration_or_off":
				if !adminlevels.HistoryDurationOK(text) {
					errorf(tr("{cvar}: '{value}' is not a duration like 30m, 12h, 90d, perm or off", map[string]string{"cvar": name, "value": text}))
				}
			case c.Format == "db_file_or_empty":
				// vg_progressdb (mod v0.15.0): empty = no DB (legal, the
				// mod logs that XP save/prestige/rating are off); any
				// other value must pass the mod's own name check, else
				// the mod disables the DB just the same. Mirrors Python.
				if text != "" && !adminlevels.DBFileName(text) {
					errorf(tr("{cvar}: '{value}' is not a database file name the server accepts "+
						"(4-63 characters A-Z a-z 0-9 _ . -, no '/', no leading '.', "+
						"no '..', must end in .db)", map[string]string{"cvar": name, "value": text}))
				}
			case c.Format == "mod_file_or_empty" && text == "":
				// empty = feature off (vg_adminlog)
			case !adminlevels.SafeFileName(text):
				errorf(tr("{cvar}: '{value}' is not a file name the server accepts "+
					"(1-63 characters A-Z a-z 0-9 _ . / -, relative, no '..', "+
					"no .pk3/.so/.dll/.dylib/.exe)", map[string]string{"cvar": name, "value": text}))
			}
		case catalog.TypeEnum:
			found := false
			if v.Kind() == value.KindStr {
				for _, o := range c.Options {
					if o.Value == v.AsStr() {
						found = true
						break
					}
				}
			}
			if !found {
				errorf(tr("{cvar}: value '{value}' not in {options}", map[string]string{
					"cvar": name, "value": v.String(), "options": pyfmt.ReprList(c.EnumValues())}))
			}
		}
	})

	out = append(out, rules.CheckRequirements(values, db)...)
	out = append(out, rules.CheckDeprecated(values, db)...)
	out = append(out, rules.CheckRelease(values, db)...)
	// 0.10.1: defaultpublic.config (g_customConfig) silently overriding
	// values of this cfg at every map start; same place as in Python.
	out = append(out, rules.CheckCustomConfig(values, db)...)
	out = append(out, rules.CheckRules(values, db, db.Rules())...)
	return out
}
