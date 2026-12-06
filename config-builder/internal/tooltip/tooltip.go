// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package tooltip holds the display-free helpers of the cvar editor:
// the tooltip text (gui/tooltip.py format_cvar_tooltip) and the
// password-sentinel display/stored value pair (gui/section_panels.py).
// They are pure so the headless tests pin them down and the Go GUI
// shows exactly what the Tk GUI shows.
package tooltip

import (
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/rules"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

func tr(t string, f map[string]string) string { return pyfmt.MustFormat(i18n.T(t), f) }

// fmtValue renders a default / range bound for humans: floats with :g
// ("1000" not "1000.0"), the empty string as an explicit marker.
func fmtValue(v value.Value) string {
	if v.Kind() == value.KindFloat {
		return pyfmt.FormatG(v.AsFloat())
	}
	if v.Kind() == value.KindStr && v.AsStr() == "" {
		return i18n.T("(empty)")
	}
	return v.String()
}

// Format builds the multi-line tooltip text for one cvar (one fact per
// line: header, description, deprecation/release notes, default,
// range/options/flags, requires, since).
func Format(c *catalog.Cvar) string {
	lines := []string{c.Name + "  (" + c.Type + ")", i18n.T(c.Description), ""}
	var insert []string
	if c.Deprecated {
		insert = append(insert, i18n.T("DEPRECATED — scheduled for removal; avoid in new configs."))
	}
	if note := rules.ReleaseNoteText(c.Release); note != "" {
		// Python inserts the release lines at index 2 *after* the
		// deprecation line, so they end up before it.
		extra := []string{note}
		if c.Release.Reason != "" {
			extra = append(extra, tr("Build detail: {reason}", map[string]string{"reason": c.Release.Reason}))
		}
		insert = append(extra, insert...)
	}
	lines = append(lines[:2], append(insert, lines[2:]...)...)

	if c.Secret {
		lines = append(lines, i18n.T("Default: (secret — not shown)"))
	} else {
		lines = append(lines, tr("Default: {value}", map[string]string{"value": fmtValue(c.Default)}))
	}
	switch c.Type {
	case catalog.TypeBool:
		lines = append(lines, i18n.T("Values:  0 = off, 1 = on"))
	case catalog.TypeInt, catalog.TypeFloat:
		switch {
		case c.Range != nil && c.AllowZero:
			lines = append(lines, tr("Range:   0 (off) or {low} .. {high}", map[string]string{"low": fmtValue(c.Range.Lo), "high": fmtValue(c.Range.Hi)}))
		case c.Range != nil:
			lines = append(lines, tr("Range:   {low} .. {high}", map[string]string{"low": fmtValue(c.Range.Lo), "high": fmtValue(c.Range.Hi)}))
		default:
			lines = append(lines, i18n.T("Range:   unbounded"))
		}
		if c.AllowPercent {
			lines = append(lines, i18n.T("Also:    N% of the team (rounded up), N%- (rounded down)"))
		}
	case catalog.TypeBitmask:
		lines = append(lines, i18n.T("Flags (add up the values):"))
		for _, f := range c.Flags {
			lines = append(lines, "  "+value.Int(f.Value).String()+" = "+i18n.T(f.Label))
		}
		if c.ZeroLabel != "" {
			lines = append(lines, "  0 = "+i18n.T(c.ZeroLabel))
		}
	case catalog.TypeEnum:
		if len(c.Options) > 0 {
			lines = append(lines, i18n.T("Options:"))
			for _, o := range c.Options {
				shown := o.Value
				if shown == "" {
					shown = `""`
				}
				lines = append(lines, "  "+shown+" = "+i18n.T(o.Label))
			}
		} else {
			lines = append(lines, tr("Options: {values}", map[string]string{"values": strings.Join(c.EnumValues(), ", ")}))
		}
	}
	if len(c.Requires) > 0 {
		var needs []string
		for _, r := range c.Requires {
			needs = append(needs, rules.FormatRequirement(r))
		}
		lines = append(lines, tr("Requires: {requirements} (ignored otherwise)", map[string]string{"requirements": strings.Join(needs, ", ")}))
	}
	if c.HasSinceVersion && c.SinceVersion != "" {
		lines = append(lines, tr("Since:   VanguardMod {version}", map[string]string{"version": c.SinceVersion}))
	}
	return strings.Join(lines, "\n")
}

// NoPassword is the source default of secret string cvars meaning "no
// password set".
const NoPassword = "none"

// UsesPasswordSentinel: secret string cvars whose default is "none".
func UsesPasswordSentinel(c *catalog.Cvar) bool {
	return c.Type == catalog.TypeString && c.Secret && pyfmt.Lower(c.Default.String()) == NoPassword
}

// DisplayValue is the value as the input widget shows it ("none" ->
// empty field, so a fresh start does not show "****").
func DisplayValue(c *catalog.Cvar, v value.Value) value.Value {
	if UsesPasswordSentinel(c) && pyfmt.Lower(pyfmt.Strip(v.String())) == NoPassword {
		return value.Str("")
	}
	return v
}

// StoredValue is the inverse: an empty password field becomes the
// default ("none"), so an untouched cvar stays at its default and out
// of the only-changed cfg.
func StoredValue(c *catalog.Cvar, v value.Value) value.Value {
	if UsesPasswordSentinel(c) && pyfmt.Strip(v.String()) == "" {
		return c.Default
	}
	return v
}
