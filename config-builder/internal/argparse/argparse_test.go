// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package argparse

import (
	"bytes"
	"strings"
	"testing"
)

func parser(out, errw *bytes.Buffer) *Parser {
	p := NewParser("prog", "Some description that is long enough to need wrapping at a narrow width.", out, errw)
	p.Width = 40
	p.Add(&Action{Kind: StoreTrue, Options: []string{"--no-header"}, Dest: "no_header", Default: false, Help: "skip"})
	p.Add(&Action{Kind: BoolOpt, Options: []string{"--strict", "--no-strict"}, Dest: "strict", Default: true, Help: "check"})
	p.Add(&Action{Kind: Store, Options: []string{"-o", "--output"}, Dest: "output", Required: true, Metavar: "PATH"})
	return p
}

func TestAbbreviationsAndForms(t *testing.T) {
	var out, errw bytes.Buffer
	for _, args := range [][]string{{"--out", "x"}, {"-ox"}, {"--output=x"}, {"-o", "x", "--no-s"}} {
		ns, exit := parser(&out, &errw).Parse(args)
		if exit != nil || ns["output"] != "x" {
			t.Errorf("%v: %v %v %s", args, ns, exit, errw.String())
		}
	}
	ns, _ := parser(&out, &errw).Parse([]string{"-o", "x", "--no-s"})
	if ns["strict"] != false {
		t.Error("--no-s must clear strict")
	}
}

func TestErrors(t *testing.T) {
	for args, want := range map[string]string{
		"--no -o x": "prog: error: ambiguous option: --no could match --no-header, --no-strict\n",
		"":          "prog: error: the following arguments are required: -o/--output\n",
		"-o":        "prog: error: argument -o/--output: expected one argument\n",
		"-o x y":    "prog: error: unrecognized arguments: y\n",
	} {
		var out, errw bytes.Buffer
		_, exit := parser(&out, &errw).Parse(strings.Fields(args))
		if exit == nil || exit.Code != 2 || !strings.HasSuffix(errw.String(), want) || !strings.HasPrefix(errw.String(), "usage: prog") {
			t.Errorf("%q: exit %v stderr %q", args, exit, errw.String())
		}
	}
}

func TestHyphenWrapping(t *testing.T) {
	// textwrap breaks after hyphens inside compound words.
	got := wrap("aaaa --warnings-as-errors bbb", 18, "", "")
	if strings.Join(got, "|") != "aaaa --warnings-|as-errors bbb" {
		t.Errorf("%q", got)
	}
}

func TestParseKnownLang(t *testing.T) {
	if v, ok := ParseKnownLang([]string{"validate", "--lang=de", "x"}); !ok || v != "de" {
		t.Error("--lang=de")
	}
	if v, ok := ParseKnownLang([]string{"--la", "en"}); !ok || v != "en" {
		t.Error("abbreviation")
	}
	if _, ok := ParseKnownLang([]string{"--lang"}); ok {
		t.Error("missing value must not count")
	}
}
