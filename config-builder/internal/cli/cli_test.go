// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package cli

import (
	"bytes"
	"strings"
	"testing"
)

// Without a subcommand the CGO-free build (RunGUI == nil) explains that
// it has no GUI, in the resolved language, and exits non-zero.
func TestNoGUIMessage(t *testing.T) {
	saved := RunGUI
	RunGUI = nil
	defer func() { RunGUI = saved }()
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	for lang, want := range map[string]string{"en": "has no GUI", "de": "hat keine GUI"} {
		var out, errw bytes.Buffer
		if rc := Run([]string{"--lang", lang}, Options{Stdout: &out, Stderr: &errw}); rc != ExitIO {
			t.Errorf("%s: rc %d", lang, rc)
		}
		if !strings.Contains(errw.String(), want) {
			t.Errorf("%s: %q", lang, errw.String())
		}
	}
}

func TestRunGUIHook(t *testing.T) {
	saved := RunGUI
	defer func() { RunGUI = saved }()
	got := "unset"
	RunGUI = func(lang string) int { got = lang; return 7 }
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	var out, errw bytes.Buffer
	if rc := Run(nil, Options{Stdout: &out, Stderr: &errw}); rc != 7 || got != "" {
		t.Errorf("rc %d lang %q", rc, got)
	}
	if rc := Run([]string{"--lang", "de"}, Options{Stdout: &out, Stderr: &errw}); rc != 7 || got != "de" {
		t.Errorf("rc %d lang %q", rc, got)
	}
}

func TestPathHelpers(t *testing.T) {
	for in, want := range map[string]string{"x.DB": ".DB", ".db": "", "a/b.cfg": ".cfg", "noext": "", "x.": ""} {
		if got := pySuffix(in); got != want {
			t.Errorf("suffix %q = %q", in, got)
		}
	}
	for in, want := range map[string]string{"x.cfg": ".", "a/b.cfg": "a", "/x": "/"} {
		if got := pyParent(in); got != want {
			t.Errorf("parent %q = %q", in, got)
		}
	}
}
