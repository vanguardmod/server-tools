// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"strings"
	"time"

	configbuilder "github.com/vanguardmod/server-tools/config-builder"
	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/cfg"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/profiles"
	"github.com/vanguardmod/server-tools/config-builder/internal/rules"
	"github.com/vanguardmod/server-tools/config-builder/internal/search"
	"github.com/vanguardmod/server-tools/config-builder/internal/tooltip"
	"github.com/vanguardmod/server-tools/config-builder/internal/validate"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// backend is the ONE place where the GUI talks to the core packages
// (catalog, cfg, validate, rules, profiles, search, tooltip). The rest
// of the GUI works with the small cvarInfo / profileInfo / issue types
// below, so a change in a core API touches only this file.

// cvarInfo is what a form row needs to know about a cvar, flattened
// from catalog.Cvar.
type cvarInfo struct {
	Name, Category, Type, Description string
	Default                           value.Value
	HasRange                          bool
	Lo, Hi                            float64
	AllowZero, AllowPercent           bool
	Secret, Deprecated                bool
	ColorCodes                        bool // 0.10.2: show the ET colour preview (colorpreview.go)
	Options                           []catalog.Option
	Flags                             []catalog.Flag
	ZeroLabel, SinceVersion           string
	// ReleaseNote / RequiresText are display texts in the current
	// language (rebuilt on a language switch, see languageChanged).
	ReleaseNote  string
	RequiresText string

	src *catalog.Cvar
}

// profileInfo is a bundled profile with its resolved values.
type profileInfo struct {
	Key    string // file stem, e.g. "cup" (English, used in the cfg header)
	Label  string // English display name; translate for display
	Values valueSet
}

// issue is one validation message.
type issue struct {
	Text     string
	Severity string // "error" / "warning"
}

type backend struct {
	db       *catalog.DB
	cvars    []*cvarInfo
	byName   map[string]*cvarInfo
	cats     []catalog.Category
	catByID  map[string]catalog.Category
	profSet  *profiles.Set
	profiles []profileInfo
	// de is the German catalogue: the search always covers English AND
	// German, whatever the UI language (core/search.py).
	de      map[string]string
	version string
}

// loadBackend loads the embedded catalogue, profiles and German
// catalogue. Any error here means a broken build (the data is
// embedded), so the caller reports it and exits.
func loadBackend() (*backend, error) {
	db, err := catalog.Bundled()
	if err != nil {
		return nil, err
	}
	b := &backend{db: db, byName: map[string]*cvarInfo{}, catByID: map[string]catalog.Category{},
		version: configbuilder.Version}
	for _, c := range db.Cvars() {
		ci := &cvarInfo{
			Name: c.Name, Category: c.Category, Type: c.Type, Description: c.Description,
			Default: c.Default, AllowZero: c.AllowZero, AllowPercent: c.AllowPercent,
			Secret: c.Secret, Deprecated: c.Deprecated, ColorCodes: c.ColorCodes, Options: c.Options, Flags: c.Flags,
			ZeroLabel: c.ZeroLabel, SinceVersion: c.SinceVersion, src: c,
		}
		if c.Range != nil && (c.Type == "int" || c.Type == "float") {
			ci.HasRange = true
			ci.Lo, ci.Hi = c.Range.LoFloat(), c.Range.HiFloat()
		}
		b.cvars = append(b.cvars, ci)
		b.byName[c.Name] = ci
	}
	b.cats = db.Categories()
	for _, c := range b.cats {
		b.catByID[c.ID] = c
	}
	set, err := profiles.Bundled()
	if err != nil {
		return nil, err
	}
	b.profSet = set
	for _, key := range set.ListNames() {
		r, err := set.Resolve(key, db)
		if err != nil {
			return nil, err
		}
		b.profiles = append(b.profiles, profileInfo{Key: key, Label: r.ProfileName, Values: r.Values})
	}
	if de, err := i18n.Catalogue("de"); err == nil {
		b.de = de
	} // a broken catalogue degrades the search to English only
	b.languageChanged()
	return b, nil
}

// languageChanged recomputes the per-language display texts.
func (b *backend) languageChanged() {
	for _, c := range b.cvars {
		c.ReleaseNote = rules.ReleaseNoteText(c.src.Release)
		var reqs []string
		for _, r := range c.src.Requires {
			reqs = append(reqs, rules.FormatRequirement(r))
		}
		c.RequiresText = strings.Join(reqs, ", ")
	}
}

// catLabel is the translated label of category id.
func (b *backend) catLabel(id string) string {
	return i18n.T(b.catByID[id].Label)
}

func (b *backend) generate(values valueSet, profile string, onlyChanged bool) string {
	return cfg.Generate(values, b.db, cfg.Options{
		Version: b.version, ProfileName: profile, WithHeader: true, OnlyChanged: onlyChanged, Now: time.Now,
	})
}

func (b *backend) parse(text string) valueSet { return cfg.Parse(text, b.db) }

func (b *backend) validate(values valueSet) []issue {
	var out []issue
	for _, is := range validate.Validate(values, b.db) {
		out = append(out, issue{Text: is.String(), Severity: is.Severity})
	}
	return out
}

// requirementUnmet: any requires entry known to be false. "Unknown"
// (the required cvar is not in the catalogue) does not grey the row,
// like Python's `requirement_met(...) is False`.
func (b *backend) requirementUnmet(c *cvarInfo, values valueSet) bool {
	for _, r := range c.src.Requires {
		if met, known := rules.RequirementMet(r, values, b.db); known && !met {
			return true
		}
	}
	return false
}

func (b *backend) search(q string) []string { return search.Search(q, b.db, b.de, b.cats) }

func (b *backend) tooltip(c *cvarInfo) string { return tooltip.Format(c.src) }

// loadProfileFile reads a profile YAML (PROFILE_FORMAT.md); "extends"
// resolves against the bundled profiles, unknown cvars are an error.
func (b *backend) loadProfileFile(path string) (valueSet, string, error) {
	r, err := profiles.LoadProfileFile(path, b.profSet, b.db)
	if err != nil {
		return nil, "", err
	}
	return r.Values, r.ProfileName, nil
}

// writeProfile serialises the values as a base profile (only the
// non-default cvars, no "extends").
func (b *backend) writeProfile(name, desc string, values valueSet) ([]byte, error) {
	return profiles.WriteProfile(name, desc, values, b.db), nil
}

// Issue list helpers, on the GUI's issue type.
func toCore(in []issue) []issues.Issue {
	out := make([]issues.Issue, len(in))
	for i, is := range in {
		out[i] = issues.New(is.Text, is.Severity)
	}
	return out
}

func summarizeIssues(in []issue) string { return issues.Summarize(toCore(in)) }

func sortIssues(in []issue) []issue {
	var out []issue
	for _, is := range issues.SortBySeverity(toCore(in)) {
		out = append(out, issue{Text: is.Message, Severity: is.Severity})
	}
	return out
}
