// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package parity

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
	"time"

	configbuilder "github.com/vanguardmod/server-tools/config-builder"
	"github.com/vanguardmod/server-tools/config-builder/internal/adminlevels"
	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/cfg"
	"github.com/vanguardmod/server-tools/config-builder/internal/cli"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/profiles"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/search"
	"github.com/vanguardmod/server-tools/config-builder/internal/tooltip"
	"github.com/vanguardmod/server-tools/config-builder/internal/validate"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// fixedNow is FIXED_NOW of tools/make_golden.py.
func fixedNow() time.Time { return time.Date(2026, 1, 2, 3, 4, 5, 0, time.Local) }

func load(t *testing.T, name string, v any) {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("testdata", "golden", name))
	if err != nil {
		t.Fatalf("read golden %s: %v (run tools/make_golden.py)", name, err)
	}
	if err := json.Unmarshal(raw, v); err != nil {
		t.Fatalf("decode golden %s: %v", name, err)
	}
}

func bundled(t *testing.T) (*catalog.DB, *profiles.Set) {
	t.Helper()
	db, err := catalog.Bundled()
	if err != nil {
		t.Fatal(err)
	}
	ps, err := profiles.Bundled()
	if err != nil {
		t.Fatal(err)
	}
	return db, ps
}

func withLang(t *testing.T, lang string) {
	t.Helper()
	old := i18n.Language()
	i18n.SetLanguage(lang)
	t.Cleanup(func() { i18n.SetLanguage(old) })
}

// --- typed dumps (mirror tagged() in tools/make_golden.py) ----------------

func tagged(v value.Value) any {
	switch v.Kind() {
	case value.KindBool:
		return map[string]any{"bool": v.AsBool()}
	case value.KindInt:
		return map[string]any{"int": v.String()}
	case value.KindFloat:
		return map[string]any{"float": v.String()}
	case value.KindStr:
		return map[string]any{"str": v.AsStr()}
	}
	return nil
}

func tstr(s string) any { return map[string]any{"str": s} }
func tbool(b bool) any  { return map[string]any{"bool": b} }
func tdict(m map[string]any) any {
	return map[string]any{"dict": m}
}
func optStr(s string, has bool) any {
	if !has {
		return nil
	}
	return tstr(s)
}

func taggedValues(vs *value.Values) []any {
	out := []any{}
	vs.Each(func(k string, v value.Value) { out = append(out, []any{k, tagged(v)}) })
	return out
}

// legacyMeta is CvarDatabase.as_legacy_dict()[name], tagged.
func legacyMeta(c *catalog.Cvar) any {
	m := map[string]any{
		"type":           tstr(c.Type),
		"default":        tagged(c.Default),
		"category":       tstr(c.Category),
		"description":    tstr(c.Description),
		"archive":        tbool(c.Archive),
		"secret":         tbool(c.Secret),
		"since_version":  optStr(c.SinceVersion, c.HasSinceVersion),
		"deprecated":     tbool(c.Deprecated),
		"release":        nil,
		"options":        nil,
		"inactive_value": tagged(c.InactiveValue),
		"flags":          nil,
		"zero_label":     nil,
		"allow_percent":  tbool(c.AllowPercent),
		"allow_zero":     tbool(c.AllowZero),
		"format":         optStr(c.Format, c.Format != ""),
		"color_codes":    tbool(c.ColorCodes),
		"range":          nil,
	}
	if c.Release != nil {
		mo := []any{}
		for _, p := range c.Release.MissingOn {
			mo = append(mo, tstr(p))
		}
		m["release"] = tdict(map[string]any{"status": tstr(c.Release.Status), "missing_on": mo, "reason": tstr(c.Release.Reason)})
	}
	reqs := []any{}
	for _, r := range c.Requires {
		reqs = append(reqs, tdict(map[string]any{"cvar": tstr(r.Cvar), "value": tagged(r.Value), "message": optStr(r.Message, r.HasMessage)}))
	}
	m["requires"] = reqs
	switch c.Type {
	case catalog.TypeInt, catalog.TypeFloat, catalog.TypeBitmask:
		if c.Range != nil {
			m["range"] = []any{tagged(c.Range.Lo), tagged(c.Range.Hi)}
		}
	case catalog.TypeEnum:
		vals := []any{}
		opts := []any{}
		for _, o := range c.Options {
			vals = append(vals, tstr(o.Value))
			opts = append(opts, tdict(map[string]any{"value": tstr(o.Value), "label": tstr(o.Label)}))
		}
		m["range"] = vals
		m["options"] = opts
	}
	if c.Type == catalog.TypeBitmask {
		fl := []any{}
		for _, f := range c.Flags {
			fl = append(fl, tdict(map[string]any{"value": tagged(value.Int(f.Value)), "label": tstr(f.Label)}))
		}
		m["flags"] = fl
		m["zero_label"] = optStr(c.ZeroLabel, c.ZeroLabel != "")
	}
	return tdict(m)
}

func ruleDump(r catalog.Rule) any {
	m := map[string]any{
		"id": tstr(r.ID), "description": optStr(r.Description, r.HasDesc), "kind": tstr(r.Kind),
		"severity": tstr(r.Severity), "message": optStr(r.Message, r.HasMessage),
	}
	if r.Kind == catalog.KindConflict {
		when := []any{}
		for _, c := range r.When {
			when = append(when, tdict(map[string]any{"cvar": tstr(c.Cvar), "op": tstr(c.Op), "value": tagged(c.Value)}))
		}
		m["when"] = when
	} else {
		cv := []any{}
		for _, n := range r.Cvars {
			cv = append(cv, tstr(n))
		}
		m["cvars"] = cv
	}
	return tdict(m)
}

// norm round-trips through encoding/json so Go-built and decoded values
// compare with reflect.DeepEqual (numbers become float64, etc.).
func norm(t *testing.T, v any) any {
	t.Helper()
	raw, err := json.Marshal(v)
	if err != nil {
		t.Fatal(err)
	}
	var out any
	if err := json.Unmarshal(raw, &out); err != nil {
		t.Fatal(err)
	}
	return out
}

func assertSame(t *testing.T, what string, want, got any) {
	t.Helper()
	w, g := norm(t, want), norm(t, got)
	if !reflect.DeepEqual(w, g) {
		wj, _ := json.MarshalIndent(w, "", " ")
		gj, _ := json.MarshalIndent(g, "", " ")
		t.Errorf("%s differs:\n--- python\n%s\n--- go\n%s", what, clip(string(wj)), clip(string(gj)))
	}
}

func clip(s string) string {
	if len(s) > 3000 {
		return s[:3000] + "\n..."
	}
	return s
}

func assertText(t *testing.T, what, want, got string) {
	t.Helper()
	if want != got {
		t.Errorf("%s differs:\n%s", what, firstDiff(want, got))
	}
}

func firstDiff(want, got string) string {
	wl, gl := strings.Split(want, "\n"), strings.Split(got, "\n")
	for i := 0; i < len(wl) || i < len(gl); i++ {
		var w, g string
		if i < len(wl) {
			w = wl[i]
		}
		if i < len(gl) {
			g = gl[i]
		}
		if w != g || i >= len(wl) || i >= len(gl) {
			return "line " + itoa(i+1) + ":\n  python: " + pyfmt.Repr(w) + "\n  go:     " + pyfmt.Repr(g)
		}
	}
	return "(same lines, different bytes)"
}

func itoa(n int) string { return value.Int(int64(n)).String() }

// --- tests -------------------------------------------------------------------

func TestVersionMatchesPython(t *testing.T) {
	var cases []struct {
		Output     string `json:"output"`
		WithHeader bool   `json:"with_header"`
	}
	load(t, "generate.json", &cases)
	for _, c := range cases {
		if c.WithHeader && !strings.Contains(c.Output, "Generated by Config Builder v"+configbuilder.Version+"\n") {
			t.Fatalf("VERSION file (%s) and Python __version__ disagree", configbuilder.Version)
		}
	}
}

func TestCatalogue(t *testing.T) {
	db, ps := bundled(t)
	var g struct {
		Cvars           [][]any           `json:"cvars"`
		Rules           any               `json:"rules"`
		Categories      [][]any           `json:"categories"`
		NotConfigurable [][]string        `json:"not_configurable"`
		Profiles        map[string]any    `json:"profiles"`
		ListNames       []string          `json:"list_names"`
		CatalogueDE     map[string]string `json:"catalogue_de"`
	}
	load(t, "catalogue.json", &g)

	if len(g.Cvars) != db.Len() {
		t.Fatalf("cvar count: python %d, go %d", len(g.Cvars), db.Len())
	}
	for i, c := range db.Cvars() {
		if g.Cvars[i][0] != c.Name {
			t.Fatalf("cvar order differs at %d: python %v, go %s", i, g.Cvars[i][0], c.Name)
		}
		assertSame(t, "cvar "+c.Name, g.Cvars[i][1], legacyMeta(c))
	}
	var rules []any
	for _, r := range db.Rules() {
		rules = append(rules, ruleDump(r))
	}
	assertSame(t, "rules", g.Rules, rules)
	var cats [][]any
	for _, c := range db.Categories() {
		cats = append(cats, []any{c.ID, c.Label, c.Order})
	}
	assertSame(t, "categories", g.Categories, cats)
	names, reasons := db.NotConfigurable()
	var nc [][]string
	for _, n := range names {
		nc = append(nc, []string{n, reasons[n]})
	}
	assertSame(t, "not_configurable", g.NotConfigurable, nc)

	assertSame(t, "list_names", g.ListNames, ps.ListNames())
	prof := map[string]any{}
	for stem := range g.Profiles {
		r, err := ps.Resolve(stem, db)
		if err != nil {
			t.Fatal(err)
		}
		prof[stem] = map[string]any{"profile_name": r.ProfileName, "description": r.Description,
			"chain": r.Chain, "values": taggedValues(r.Values)}
	}
	assertSame(t, "profiles", g.Profiles, prof)

	de, err := i18n.Catalogue("de")
	if err != nil {
		t.Fatal(err)
	}
	assertSame(t, "German catalogue", g.CatalogueDE, de)
}

func TestGenerate(t *testing.T) {
	db, ps := bundled(t)
	var cases []struct {
		Profile     string `json:"profile"`
		WithHeader  bool   `json:"with_header"`
		OnlyChanged bool   `json:"only_changed"`
		Output      string `json:"output"`
	}
	load(t, "generate.json", &cases)
	for _, c := range cases {
		var vals *value.Values
		name := ""
		if c.Profile == "@defaults" {
			vals = value.NewValues()
			for _, cv := range db.Cvars() {
				vals.Set(cv.Name, cv.Default)
			}
		} else {
			r, err := ps.Resolve(c.Profile, db)
			if err != nil {
				t.Fatal(err)
			}
			vals, name = r.Values, r.ProfileName
		}
		got := cfg.Generate(vals, db, cfg.Options{Version: configbuilder.Version, ProfileName: name,
			WithHeader: c.WithHeader, OnlyChanged: c.OnlyChanged, Now: fixedNow})
		assertText(t, "generate "+c.Profile, c.Output, got)
	}
	if len(cases) < 10 {
		t.Fatalf("only %d generate cases", len(cases))
	}
}

func readInput(t *testing.T, name string) string {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("testdata", "inputs", name))
	if err != nil {
		t.Fatal(err)
	}
	return pyfmt.UniversalNewlines(pyfmt.DecodeUTF8Replace(raw))
}

func issueDump(items []issues.Issue) [][]string {
	out := [][]string{}
	for _, i := range items {
		out = append(out, []string{i.Severity, i.Message})
	}
	return out
}

func TestParseValidate(t *testing.T) {
	db, ps := bundled(t)
	var cases []map[string]any
	load(t, "parse.json", &cases)
	for _, c := range cases {
		input := c["input"].(string)
		var vals *value.Values
		if strings.HasPrefix(input, "@profile:") {
			r, err := ps.Resolve(strings.TrimPrefix(input, "@profile:"), nil)
			if err != nil {
				t.Fatal(err)
			}
			vals = r.Values
		} else {
			text := readInput(t, input)
			vals = cfg.Parse(text, db)
			assertSame(t, input+" values", c["values"], taggedValues(vals))
			assertSame(t, input+" raw values", c["raw_values"], taggedValues(cfg.Parse(text, nil)))
			assertText(t, input+" regenerated", c["regenerated"].(string),
				cfg.Generate(vals, db, cfg.Options{Version: configbuilder.Version}))
			assertText(t, input+" regenerated only-changed", c["regenerated_changed"].(string),
				cfg.Generate(vals, db, cfg.Options{Version: configbuilder.Version, OnlyChanged: true}))
		}
		for _, lang := range []string{"en", "de"} {
			withLang(t, lang)
			assertSame(t, input+" issues "+lang, c["issues_"+lang], issueDump(validate.Validate(vals, db)))
		}
	}
}

func TestAdminLevels(t *testing.T) {
	var cases []map[string]any
	load(t, "levels.json", &cases)
	for _, c := range cases {
		input := c["input"].(string)
		if input == "@defaults" {
			assertText(t, "default levels", c["written"].(string), adminlevels.WriteLevels(adminlevels.DefaultLevels()))
			continue
		}
		text := readInput(t, input)
		var levels []adminlevels.Level
		for _, lang := range []string{"en", "de"} {
			withLang(t, lang)
			var found []issues.Issue
			levels, found = adminlevels.CheckFile(text)
			assertSame(t, input+" issues "+lang, c["issues_"+lang], issueDump(found))
		}
		assertText(t, input+" written", c["written"].(string), adminlevels.WriteLevels(levels))
		var dump []any
		for _, l := range levels {
			perms := l.Permissions()
			var names []string
			for n := range perms {
				names = append(names, n)
			}
			sort.Strings(names)
			if names == nil {
				names = []string{}
			}
			dump = append(dump, []any{l.Level, l.Name, l.Greeting, l.Letters, l.Flags, l.Line, names,
				adminlevels.LettersOf(perms), adminlevels.CanonicalFlags(perms)})
		}
		assertSame(t, input+" levels", c["levels"], dump)
	}
}

func TestSearch(t *testing.T) {
	db, _ := bundled(t)
	de, _ := i18n.Catalogue("de")
	var cases []struct {
		Query  string   `json:"query"`
		Result []string `json:"result"`
	}
	load(t, "search.json", &cases)
	for _, c := range cases {
		got := search.Search(c.Query, db, de, db.Categories())
		if got == nil {
			got = []string{}
		}
		assertSame(t, "search "+pyfmt.Repr(c.Query), c.Result, got)
	}
}

func TestTooltips(t *testing.T) {
	db, _ := bundled(t)
	var g map[string]map[string]string
	load(t, "tooltips.json", &g)
	for _, lang := range []string{"en", "de"} {
		withLang(t, lang)
		for _, c := range db.Cvars() {
			assertText(t, "tooltip "+lang+" "+c.Name, g[lang][c.Name], tooltip.Format(c))
		}
	}
}

func copyDir(t *testing.T, src, dst string) {
	t.Helper()
	if err := os.CopyFS(dst, os.DirFS(src)); err != nil {
		t.Fatal(err)
	}
}

func TestCLI(t *testing.T) {
	var cases []struct {
		Args   []string          `json:"args"`
		Lang   string            `json:"lang"`
		RC     int               `json:"rc"`
		Stdout string            `json:"stdout"`
		Stderr string            `json:"stderr"`
		Files  map[string]string `json:"files"`
	}
	load(t, "cli.json", &cases)
	inputs, err := filepath.Abs(filepath.Join("testdata", "inputs"))
	if err != nil {
		t.Fatal(err)
	}
	cwd, _ := os.Getwd()
	t.Cleanup(func() { _ = os.Chdir(cwd) })
	for _, v := range []string{"LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"} {
		t.Setenv(v, "")
	}
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	t.Setenv("HOME", t.TempDir())
	for _, c := range cases {
		work := t.TempDir()
		copyDir(t, inputs, filepath.Join(work, "inputs"))
		// The copy keeps the read-only bits of no file here; nothing to fix.
		if err := os.Chdir(work); err != nil {
			t.Fatal(err)
		}
		t.Setenv("VGM_LANG", c.Lang)
		var out, errb bytes.Buffer
		rc := cli.Run(c.Args, cli.Options{Stdout: &out, Stderr: &errb, Width: 78, Now: fixedNow})
		what := "cli [" + c.Lang + "] " + strings.Join(c.Args, " ")
		if rc != c.RC {
			t.Errorf("%s: exit code python %d, go %d", what, c.RC, rc)
		}
		assertText(t, what+" stdout", c.Stdout, out.String())
		assertText(t, what+" stderr", c.Stderr, errb.String())
		for _, name := range []string{"out.cfg", "lv.cfg", "levels/out.cfg"} {
			raw, err := os.ReadFile(filepath.Join(work, name))
			want, expected := c.Files[name]
			switch {
			case err != nil && expected:
				t.Errorf("%s: go did not write %s", what, name)
			case err == nil && !expected:
				t.Errorf("%s: go wrote %s, python did not", what, name)
			case err == nil:
				assertText(t, what+" file "+name, want, string(raw))
			}
		}
		i18n.SetLanguage("en")
	}
	if len(cases) < 100 {
		t.Fatalf("only %d CLI cases", len(cases))
	}
}

func TestPyfmt(t *testing.T) {
	var g struct {
		FloatRepr  [][]string `json:"float_repr"`
		FloatHex   []string   `json:"float_hex"`
		Repr       [][]string `json:"repr"`
		Casefold   [][]string `json:"casefold"`
		Numbers    [][]any    `json:"numbers"`
		Splitlines []struct {
			In  string
			Out []string
		} `json:"-"`
		SplitRaw [][]any    `json:"splitlines"`
		Paths    [][]string `json:"paths"`
		Decode   [][]string `json:"decode"`
	}
	load(t, "pyfmt.json", &g)
	for i, h := range g.FloatHex {
		f := parseHexFloat(t, h)
		if got := pyfmt.FloatRepr(f); got != g.FloatRepr[i][0] {
			t.Errorf("FloatRepr(%s) = %s, python %s", h, got, g.FloatRepr[i][0])
		}
		if got := pyfmt.FormatG(f); got != g.FloatRepr[i][1] {
			t.Errorf("FormatG(%s) = %s, python %s", h, got, g.FloatRepr[i][1])
		}
	}
	for _, r := range g.Repr {
		if got := pyfmt.Repr(r[0]); got != r[1] {
			t.Errorf("Repr(%q) = %s, python %s", r[0], got, r[1])
		}
	}
	for _, r := range g.Casefold {
		if got := pyfmt.Casefold(r[0]); got != r[1] {
			t.Errorf("Casefold(%q) = %q, python %q", r[0], got, r[1])
		}
	}
	for _, n := range g.Numbers {
		in := n[0].(string)
		i, ok := pyfmt.ParseInt(in)
		switch {
		case n[1] == nil && ok:
			t.Errorf("ParseInt(%q) accepted, python rejects", in)
		case n[1] != nil && (!ok || i.String() != n[1].(string)):
			t.Errorf("ParseInt(%q) = %v %v, python %v", in, i, ok, n[1])
		}
		f, ok := pyfmt.ParseFloat(in)
		switch {
		case n[2] == nil && ok:
			t.Errorf("ParseFloat(%q) accepted, python rejects", in)
		case n[2] != nil && (!ok || pyfmt.FloatRepr(f) != n[2].(string)):
			t.Errorf("ParseFloat(%q) = %v %v, python %v", in, f, ok, n[2])
		}
	}
	for _, s := range g.SplitRaw {
		in := s[0].(string)
		want := []string{}
		for _, x := range s[1].([]any) {
			want = append(want, x.(string))
		}
		got := pyfmt.Splitlines(in)
		if got == nil {
			got = []string{}
		}
		if !reflect.DeepEqual(want, got) {
			t.Errorf("Splitlines(%q) = %q, python %q", in, got, want)
		}
	}
	for _, p := range g.Paths {
		if got := pyfmt.PathStr(p[0]); got != p[1] {
			t.Errorf("PathStr(%q) = %q, python %q", p[0], got, p[1])
		}
	}
	for _, d := range g.Decode {
		raw := decodeHex(t, d[0])
		if got := pyfmt.DecodeUTF8Replace(raw); got != d[1] {
			t.Errorf("DecodeUTF8Replace(%s) = %q, python %q", d[0], got, d[1])
		}
	}
}
