// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package cli is the Go port of cli.py: the same subcommands, options,
// messages and exit codes.
//
// Exit codes:
//
//	0  success — possibly with warnings printed
//	2  validation errors (validate, generate with --strict, admin-levels);
//	   with --warnings-as-errors warnings count too; also argparse errors
//	3  IO / configuration error (file not found, unknown profile, …)
//
// Language: --lang en|de (before or after the subcommand) > VGM_LANG >
// the GUI's saved choice > OS locale. Machine-oriented output stays
// English on purpose, as in Python: the [error]/[warning] tags, JSON,
// and the generated server.cfg.
package cli

import (
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"sort"
	"strings"
	"time"

	configbuilder "github.com/vanguardmod/server-tools/config-builder"
	"github.com/vanguardmod/server-tools/config-builder/internal/adminlevels"
	"github.com/vanguardmod/server-tools/config-builder/internal/argparse"
	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/cfg"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/profiles"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyjson"
	"github.com/vanguardmod/server-tools/config-builder/internal/validate"
)

// Exit codes.
const (
	ExitSuccess    = 0
	ExitValidation = 2
	ExitIO         = 3
)

// Options injects the environment for tests.
type Options struct {
	Stdout, Stderr io.Writer
	// Width overrides the help width (terminal columns - 2); 0 = COLUMNS
	// / terminal / 80 like Python.
	Width int
	// Version overrides configbuilder.Version (tests).
	Version string
	// Now is the clock for the cfg header (nil = time.Now); the golden
	// tests inject the fixed instant tools/make_golden.py uses.
	Now func() time.Time
}

func tr(t string, f map[string]string) string { return pyfmt.MustFormat(i18n.T(t), f) }

// Main runs the CLI with args (without program name) and returns the
// exit code.
func Main(args []string, stdout, stderr io.Writer) int {
	return Run(args, Options{Stdout: stdout, Stderr: stderr})
}

// Run is Main with options.
func Run(args []string, o Options) int {
	version := o.Version
	if version == "" {
		version = configbuilder.Version
	}
	// Language first, so the parser's help texts and every message
	// come out in it (Python: _pre_parse_lang + resolve_language).
	cliLang := ""
	if v, ok := argparse.ParseKnownLang(args); ok && (v == "en" || v == "de") {
		cliLang = v
	}
	i18n.SetLanguage(i18n.Resolve(cliLang))

	p := buildParser(o.Stdout, o.Stderr, o.Width, version)
	ns, exit := p.Parse(args)
	if exit != nil {
		return exit.Code
	}
	out, errw := o.Stdout, o.Stderr

	cmd, _ := ns["command"].(string)
	if cmd == "" {
		if RunGUI != nil {
			return RunGUI(cliLang)
		}
		fmt.Fprintln(errw, i18n.T("This build of the config builder has no GUI. Use a subcommand (see --help)."))
		return ExitIO
	}
	if cmd == "admin-levels" {
		return cmdAdminLevels(ns, out, errw)
	}

	db, err := catalog.Bundled()
	if err != nil {
		fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": err.Error()}))
		return ExitIO
	}
	ps, err := profiles.Bundled()
	if err != nil {
		fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": err.Error()}))
		return ExitIO
	}
	switch cmd {
	case "generate":
		return cmdGenerate(ns, db, ps, version, o.Now, errw)
	case "validate":
		return cmdValidate(ns, db, out, errw)
	case "list-profiles":
		return cmdListProfiles(ps, out, errw)
	case "list-cvars":
		return cmdListCvars(ns, db, out, errw)
	case "diff":
		return cmdDiff(ns, db, out, errw)
	}
	p.PrintHelp()
	return ExitSuccess
}

func str(ns argparse.Namespace, key string) string { s, _ := ns[key].(string); return s }
func flag(ns argparse.Namespace, key string) bool  { b, _ := ns[key].(bool); return b }

// printIssues prints "  - [severity] message", errors first.
func printIssues(items []issues.Issue, w io.Writer) {
	for _, i := range issues.SortBySeverity(items) {
		fmt.Fprintf(w, "  - [%s] %s\n", i.Severity, i.Message)
	}
}

func cmdGenerate(ns argparse.Namespace, db *catalog.DB, ps *profiles.Set, version string, now func() time.Time, errw io.Writer) int {
	profile := str(ns, "profile")
	output := str(ns, "output")
	res, err := ps.Resolve(profile, db)
	if err != nil {
		fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": err.Error()}))
		return ExitIO
	}
	wae := flag(ns, "warnings_as_errors")
	if flag(ns, "strict") {
		found := validate.Validate(res.Values, db)
		if issues.IsFailure(found, wae) {
			fmt.Fprintln(errw, tr("error: profile {profile} has validation issues ({summary}):",
				map[string]string{"profile": pyfmt.Repr(profile), "summary": issues.Summarize(found)}))
			printIssues(found, errw)
			fmt.Fprintln(errw, i18n.T("hint: re-run with --no-strict to write anyway"))
			return ExitValidation
		}
		if len(found) > 0 {
			fmt.Fprintln(errw, tr("warning: profile {profile}: {summary}:",
				map[string]string{"profile": pyfmt.Repr(profile), "summary": issues.Summarize(found)}))
			printIssues(found, errw)
		}
	}
	text := cfg.Generate(res.Values, db, cfg.Options{
		Version: version, ProfileName: res.ProfileName, WithHeader: !flag(ns, "no_header"), Now: now,
	})
	if err := writeText(output, text); err != nil {
		fmt.Fprintln(errw, tr("error: cannot write to {path}: {message}",
			map[string]string{"path": output, "message": pyOSError(err, output)}))
		return ExitIO
	}
	fmt.Fprintln(errw, tr("wrote {path} ({lines} lines)",
		map[string]string{"path": output, "lines": fmt.Sprint(len(pyfmt.Splitlines(text)))}))
	return ExitSuccess
}

func issueList(items []issues.Issue) []any {
	out := []any{}
	for _, i := range items {
		out = append(out, pyjson.NewObject().Set("severity", i.Severity).Set("message", i.Message))
	}
	return out
}

func cmdValidate(ns argparse.Namespace, db *catalog.DB, out, errw io.Writer) int {
	file := str(ns, "file")
	text, err := readText(file)
	if err != nil {
		fmt.Fprintln(errw, tr("error: cannot read {path}: {message}",
			map[string]string{"path": file, "message": pyOSError(err, file)}))
		return ExitIO
	}
	values := cfg.Parse(text, db)
	found := validate.Validate(values, db)
	wae := flag(ns, "warnings_as_errors")
	failed := issues.IsFailure(found, wae)
	if str(ns, "format") == "json" {
		obj := pyjson.NewObject().
			Set("file", file).
			Set("valid", !failed).
			Set("warnings_as_errors", wae).
			Set("error_count", len(issues.ErrorsOnly(found))).
			Set("warning_count", len(issues.WarningsOnly(found))).
			Set("issues", issueList(found)).
			Set("cvar_count", values.Len())
		fmt.Fprint(out, pyjson.Dumps(obj)+"\n")
	} else {
		switch {
		case failed:
			fmt.Fprintln(out, tr("{path}: FAILED ({summary}):", map[string]string{"path": file, "summary": issues.Summarize(found)}))
			printIssues(found, out)
		case len(found) > 0:
			fmt.Fprintln(out, tr("{path}: OK with warnings ({count} cvars, {summary}):",
				map[string]string{"path": file, "count": fmt.Sprint(values.Len()), "summary": issues.Summarize(found)}))
			printIssues(found, out)
		default:
			fmt.Fprintln(out, tr("{path}: OK ({count} cvars)", map[string]string{"path": file, "count": fmt.Sprint(values.Len())}))
		}
	}
	if failed {
		return ExitValidation
	}
	return ExitSuccess
}

func cmdListProfiles(ps *profiles.Set, out, errw io.Writer) int {
	for _, stem := range ps.ListNames() {
		res, err := ps.Resolve(stem, nil)
		if err != nil {
			fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": err.Error()}))
			return ExitIO
		}
		fmt.Fprintf(out, "%s  %s\n", pyfmt.PadRight(stem, 10), i18n.T(res.ProfileName))
		if res.Description != "" {
			fmt.Fprintf(out, "            %s\n", i18n.T(res.Description))
		}
		fmt.Fprintln(out, "            "+tr("(chain: {chain}, {count} cvars)",
			map[string]string{"chain": strings.Join(res.Chain, " <- "), "count": fmt.Sprint(res.Values.Len())}))
	}
	return ExitSuccess
}

func cmdListCvars(ns argparse.Namespace, db *catalog.DB, out, errw io.Writer) int {
	category, hasCat := ns["category"].(string)
	var rows []*catalog.Cvar
	for _, c := range db.Cvars() {
		// Python: `if not args.category or ...` — an empty --category ""
		// lists everything, like no option.
		if !hasCat || category == "" || c.Category == category {
			rows = append(rows, c)
		}
	}
	if str(ns, "format") == "json" {
		list := []any{}
		for _, c := range rows {
			list = append(list, CvarJSON(c))
		}
		fmt.Fprint(out, pyjson.Dumps(list)+"\n")
		return ExitSuccess
	}
	if len(rows) == 0 {
		fmt.Fprintln(errw, tr("(no cvars matched category {category})", map[string]string{"category": pyfmt.Repr(category)}))
		return ExitSuccess
	}
	for _, c := range rows {
		markers := ""
		if c.HasSinceVersion && c.SinceVersion != "" {
			markers += "  since=" + c.SinceVersion
		}
		if c.Deprecated {
			markers += " [DEPRECATED]"
		}
		if c.Release != nil {
			tag := strings.ToUpper(c.Release.Status)
			if len(c.Release.MissingOn) > 0 {
				tag += ":" + strings.Join(c.Release.MissingOn, ",")
			}
			markers += " [RELEASE:" + tag + "]"
		}
		secret := ""
		if c.Secret {
			secret = " [SECRET]"
		}
		fmt.Fprintf(out, "%s  %s  %s  default=%s%s%s\n", pyfmt.PadRight(c.Name, 30), pyfmt.PadRight(c.Type, 8),
			pyfmt.PadRight(c.Category, 10), c.Default.Repr(), secret, markers)
	}
	return ExitSuccess
}

// CvarJSON is one entry of `list-cvars --format json` (exported for
// the GUI/docs tooling).
func CvarJSON(c *catalog.Cvar) *pyjson.Object {
	var since any
	if c.HasSinceVersion {
		since = c.SinceVersion
	}
	var release any
	if c.Release != nil {
		release = pyjson.NewObject().
			Set("status", c.Release.Status).
			Set("missing_on", append([]string{}, c.Release.MissingOn...)).
			Set("reason", c.Release.Reason)
	}
	reqs := []any{}
	for _, r := range c.Requires {
		reqs = append(reqs, pyjson.NewObject().Set("cvar", r.Cvar).Set("value", r.Value))
	}
	var flags any
	if c.Type == catalog.TypeBitmask {
		fl := []any{}
		for _, f := range c.Flags {
			fl = append(fl, pyjson.NewObject().Set("value", f.Value).Set("label", f.Label))
		}
		flags = fl
	}
	return pyjson.NewObject().
		Set("name", c.Name).
		Set("type", c.Type).
		Set("default", c.Default).
		Set("category", c.Category).
		Set("description", c.Description).
		Set("archive", c.Archive).
		Set("secret", c.Secret).
		Set("since_version", since).
		Set("deprecated", c.Deprecated).
		Set("release", release).
		Set("requires", reqs).
		Set("flags", flags)
}

func cmdDiff(ns argparse.Namespace, db *catalog.DB, out, errw io.Writer) int {
	a, b := str(ns, "a"), str(ns, "b")
	ta, err := readText(a)
	if err != nil {
		fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": pyOSError(err, a)}))
		return ExitIO
	}
	av := cfg.Parse(ta, db)
	tb, err := readText(b)
	if err != nil {
		fmt.Fprintln(errw, tr("error: {message}", map[string]string{"message": pyOSError(err, b)}))
		return ExitIO
	}
	bv := cfg.Parse(tb, db)
	keySet := map[string]bool{}
	for _, k := range av.Keys() {
		keySet[k] = true
	}
	for _, k := range bv.Keys() {
		keySet[k] = true
	}
	var keys []string
	for k := range keySet {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var diffs []string
	for _, k := range keys {
		x, inA := av.Get(k)
		y, inB := bv.Get(k)
		switch {
		case !inA:
			diffs = append(diffs, "+ "+k+" = "+y.Repr())
		case !inB:
			diffs = append(diffs, "- "+k+" = "+x.Repr())
		case !x.Equal(y):
			diffs = append(diffs, "~ "+k+": "+x.Repr()+" -> "+y.Repr())
		}
	}
	if len(diffs) == 0 {
		fmt.Fprintln(out, i18n.T("(no differences)"))
	} else {
		fmt.Fprintln(out, tr("# {a} vs {b} ({count} change(s))", map[string]string{"a": a, "b": b, "count": fmt.Sprint(len(diffs))}))
		for _, d := range diffs {
			fmt.Fprintln(out, d)
		}
	}
	return ExitSuccess
}

// pySuffix is pathlib's Path.suffix of the last component.
func pySuffix(p string) string {
	name := path.Base(filepath.ToSlash(p))
	i := strings.LastIndex(name, ".")
	if i > 0 && i < len(name)-1 {
		return name[i:]
	}
	return ""
}

// pyParent is str(Path(p).parent) for the "parent != Path()" check.
func pyParent(p string) string {
	slash := filepath.ToSlash(p)
	i := strings.LastIndex(slash, "/")
	if i < 0 {
		return "."
	}
	if i == 0 {
		return "/"
	}
	return p[:i]
}

func cmdAdminLevels(ns argparse.Namespace, out, errw io.Writer) int {
	wae := flag(ns, "warnings_as_errors")
	if str(ns, "action") == "generate" {
		output := str(ns, "output")
		if strings.ToLower(pySuffix(output)) == ".db" {
			fmt.Fprintln(errw, tr("error: {path} looks like the admin database; it is written by the server only",
				map[string]string{"path": output}))
			return ExitIO
		}
		var levels []adminlevels.Level
		if src, ok := ns["source"].(string); ok {
			text, err := readText(src)
			if err != nil {
				fmt.Fprintln(errw, tr("error: cannot read {path}: {message}",
					map[string]string{"path": src, "message": pyOSError(err, src)}))
				return ExitIO
			}
			var found []issues.Issue
			levels, found = adminlevels.CheckFile(text)
			if issues.IsFailure(found, wae) {
				fmt.Fprintln(errw, tr("error: {path} has validation issues ({summary}):",
					map[string]string{"path": src, "summary": issues.Summarize(found)}))
				printIssues(found, errw)
				return ExitValidation
			}
			if len(found) > 0 {
				printIssues(found, errw)
			}
		} else {
			levels = adminlevels.DefaultLevels()
		}
		text := adminlevels.WriteLevels(levels)
		if parent := pyParent(output); parent != "." {
			if err := os.MkdirAll(parent, 0o777); err != nil {
				fmt.Fprintln(errw, tr("error: cannot write to {path}: {message}",
					map[string]string{"path": output, "message": pyOSError(err, parent)}))
				return ExitIO
			}
		}
		if err := writeText(output, text); err != nil {
			fmt.Fprintln(errw, tr("error: cannot write to {path}: {message}",
				map[string]string{"path": output, "message": pyOSError(err, output)}))
			return ExitIO
		}
		fmt.Fprintln(errw, tr("wrote {path} ({count} levels)", map[string]string{"path": output, "count": fmt.Sprint(len(levels))}))
		return ExitSuccess
	}
	file := str(ns, "file")
	text, err := readText(file)
	if err != nil {
		fmt.Fprintln(errw, tr("error: cannot read {path}: {message}",
			map[string]string{"path": file, "message": pyOSError(err, file)}))
		return ExitIO
	}
	levels, found := adminlevels.CheckFile(text)
	failed := issues.IsFailure(found, wae)
	switch {
	case str(ns, "format") == "json":
		obj := pyjson.NewObject().
			Set("file", file).
			Set("valid", !failed).
			Set("warnings_as_errors", wae).
			Set("error_count", len(issues.ErrorsOnly(found))).
			Set("warning_count", len(issues.WarningsOnly(found))).
			Set("issues", issueList(found)).
			Set("level_count", len(levels))
		fmt.Fprint(out, pyjson.Dumps(obj)+"\n")
	case failed:
		fmt.Fprintln(out, tr("{path}: FAILED ({summary}):", map[string]string{"path": file, "summary": issues.Summarize(found)}))
		printIssues(found, out)
	case len(found) > 0:
		fmt.Fprintln(out, tr("{path}: OK with warnings ({count} levels, {summary}):",
			map[string]string{"path": file, "count": fmt.Sprint(len(levels)), "summary": issues.Summarize(found)}))
		printIssues(found, out)
	default:
		fmt.Fprintln(out, tr("{path}: OK ({count} levels)", map[string]string{"path": file, "count": fmt.Sprint(len(levels))}))
	}
	if failed {
		return ExitValidation
	}
	return ExitSuccess
}
