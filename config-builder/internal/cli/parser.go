// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package cli

import (
	"io"

	"github.com/vanguardmod/server-tools/config-builder/internal/argparse"
	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
)

// buildParser mirrors build_parser() in cli.py: the same options in the
// same order with the same (translated) help texts. The English
// literals must stay identical to the Python ones — they are the keys
// of the shared German catalogue.
func buildParser(out, errw io.Writer, width int, version string) *argparse.Parser {
	// --lang lives on the top-level parser and on every subparser
	// (Python: a parent parser with default=SUPPRESS), so it works
	// before and after the subcommand.
	lang := &argparse.Action{
		Kind: argparse.Store, Options: []string{"--lang"}, Dest: "lang",
		Choices: []string{"en", "de"}, Default: argparse.Suppress,
		Help: i18n.T("Language of messages and help: en or de (default: VGM_LANG, " +
			"the saved GUI choice, then the OS locale)"),
	}
	p := argparse.NewParser("vanguard-config-builder", i18n.T(
		"Generate and validate VanguardMod server.cfg files. "+
			"Run without a subcommand to launch the GUI."), out, errw)
	p.Width = width
	p.Add(lang)
	p.Add(&argparse.Action{Kind: argparse.Version, Options: []string{"--version"}, Dest: "version",
		Default: argparse.Suppress, Help: "show program's version number and exit",
		VersionText: "%(prog)s " + version})
	sub := p.Add(&argparse.Action{Kind: argparse.SubParsers, Dest: "command", Metavar: "COMMAND"})

	textJSON := []string{"text", "json"}
	formatHelp := i18n.T("Output format (default: text)")
	waeHelp := i18n.T("Exit 2 on warnings too, not only on errors")

	g := p.AddSubParser(sub, "generate", i18n.T("Render a profile to a server.cfg file"), i18n.T(
		"Resolve PROFILE through its inheritance chain, validate "+
			"against the cvar schema (unless --no-strict), and write "+
			"the result to OUTPUT."))
	g.Add(lang)
	g.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--profile"}, Dest: "profile", Required: true,
		Metavar: "NAME", Help: i18n.T("Profile filename stem (e.g. cup, public, scrim)")})
	g.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"-o", "--output"}, Dest: "output", Required: true,
		IsPath: true, Metavar: "PATH", Help: i18n.T("Where to write the rendered server.cfg")})
	g.Add(&argparse.Action{Kind: argparse.StoreTrue, Options: []string{"--no-header"}, Dest: "no_header", Default: false,
		Help: i18n.T("Skip the metadata header block")})
	g.Add(&argparse.Action{Kind: argparse.BoolOpt, Options: []string{"--strict", "--no-strict"}, Dest: "strict", Default: true,
		Help: i18n.T("Validate before writing and fail with exit 2 on errors " +
			"(default: enabled; pass --no-strict to write anyway). " +
			"Warnings are printed but don't block the write unless " +
			"--warnings-as-errors is given")})
	g.Add(&argparse.Action{Kind: argparse.StoreTrue, Options: []string{"--warnings-as-errors"}, Dest: "warnings_as_errors",
		Default: false, Help: i18n.T("With --strict: treat warnings like errors (exit 2, " +
			"nothing written)")})

	v := p.AddSubParser(sub, "validate", i18n.T("Validate an existing server.cfg file"), i18n.T(
		"Parse FILE, check every cvar against the schema (type, "+
			"range, enum membership) and the cross-cvar sanity rules, "+
			"and report issues as errors or warnings. Exits 2 when "+
			"errors are found; warnings are printed but exit 0 unless "+
			"--warnings-as-errors is given."))
	v.Add(lang)
	v.Add(&argparse.Action{Kind: argparse.Store, Dest: "file", Metavar: "FILE", IsPath: true,
		Help: i18n.T("Path to a server.cfg file")})
	v.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--format"}, Dest: "format", Choices: textJSON,
		Default: "text", Help: formatHelp})
	v.Add(&argparse.Action{Kind: argparse.StoreTrue, Options: []string{"--warnings-as-errors"}, Dest: "warnings_as_errors",
		Default: false, Help: waeHelp})

	lp := p.AddSubParser(sub, "list-profiles", i18n.T("List bundled profiles"),
		i18n.T("Print the user-visible profiles bundled with the tool."))
	lp.Add(lang)

	lc := p.AddSubParser(sub, "list-cvars", i18n.T("List known cvars"), i18n.T(
		"Print every cvar known to the tool, with optional "+
			"filtering by category."))
	lc.Add(lang)
	lc.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--category"}, Dest: "category", Metavar: "ID",
		Help: i18n.T("Restrict to one category (e.g. network)")})
	lc.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--format"}, Dest: "format", Choices: textJSON,
		Default: "text", Help: formatHelp})

	d := p.AddSubParser(sub, "diff", i18n.T("Diff two cfg files cvar-by-cvar"), i18n.T(
		"Parse two server.cfg files and report cvar-level "+
			"additions, removals, and value changes."))
	d.Add(lang)
	d.Add(&argparse.Action{Kind: argparse.Store, Dest: "a", Metavar: "A", IsPath: true, Help: i18n.T("First cfg file")})
	d.Add(&argparse.Action{Kind: argparse.Store, Dest: "b", Metavar: "B", IsPath: true, Help: i18n.T("Second cfg file")})

	al := p.AddSubParser(sub, "admin-levels",
		i18n.T("Generate or validate the admin levels file (vg_adminlevels.cfg)"), i18n.T(
			"Work with the levels file of the VanguardMod admin system. The admin "+
				"database (vg_admin.db) is written by the server and never by this tool."))
	al.Add(lang)
	alSub := al.Add(&argparse.Action{Kind: argparse.SubParsers, Dest: "action", Metavar: "ACTION", Required: true})
	alg := al.AddSubParser(alSub, "generate",
		i18n.T("Write the default levels, or a checked copy of a levels file"), i18n.T(
			"Write the six default levels of the mod to OUTPUT, or with --from "+
				"read, check and rewrite an existing levels file."))
	alg.Add(lang)
	alg.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"-o", "--output"}, Dest: "output", Required: true,
		IsPath: true, Metavar: "PATH", Help: i18n.T("Where to write the levels file")})
	alg.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--from"}, Dest: "source", IsPath: true,
		Metavar: "FILE", Help: i18n.T("Levels file to check and rewrite instead of the defaults")})
	alg.Add(&argparse.Action{Kind: argparse.StoreTrue, Options: []string{"--warnings-as-errors"}, Dest: "warnings_as_errors",
		Default: false, Help: waeHelp})
	alv := al.AddSubParser(alSub, "validate", i18n.T("Validate a levels file"), i18n.T(
		"Check FILE like the server reads it: sections, level numbers, "+
			"unknown permissions, lengths. Exits 2 when errors are found."))
	alv.Add(lang)
	alv.Add(&argparse.Action{Kind: argparse.Store, Dest: "file", Metavar: "FILE", IsPath: true,
		Help: i18n.T("Path to a levels file")})
	alv.Add(&argparse.Action{Kind: argparse.Store, Options: []string{"--format"}, Dest: "format", Choices: textJSON,
		Default: "text", Help: formatHelp})
	alv.Add(&argparse.Action{Kind: argparse.StoreTrue, Options: []string{"--warnings-as-errors"}, Dest: "warnings_as_errors",
		Default: false, Help: waeHelp})
	return p
}
