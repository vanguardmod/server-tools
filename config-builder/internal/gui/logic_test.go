// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"reflect"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Headless tests of the GUI's pure logic (no window, no Fyne app).

func TestHighlightParts(t *testing.T) {
	got := highlightParts("vg_fun_tyranny", []string{"TYR"})
	want := []textPart{{Text: "vg_fun_"}, {Text: "tyr", Match: true}, {Text: "anny"}}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %#v", got)
	}
	// Overlapping terms merge; umlauts keep their offsets (rune-wise
	// folding, see highlightParts).
	got = highlightParts("Spaßmodus Überblick", []string{"spaß", "aßmo", "über"})
	want = []textPart{{Text: "Spaßmo", Match: true}, {Text: "dus "}, {Text: "Über", Match: true}, {Text: "blick"}}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %#v", got)
	}
	if got := highlightParts("abc", nil); !reflect.DeepEqual(got, []textPart{{Text: "abc"}}) {
		t.Fatalf("no terms: %#v", got)
	}
}

func TestDisplayAndWidgetValue(t *testing.T) {
	intC := &cvarInfo{Name: "g_speed", Type: "int", Default: value.Int(320)}
	if s := displayText(intC, value.Int(400)); s != "400" {
		t.Fatalf("int display %q", s)
	}
	// IntVar semantics: floats truncate, garbage falls back to default.
	if v := widgetValue(intC, " 12.7 "); !v.Equal(value.Int(12)) {
		t.Fatalf("int widget value %v", v)
	}
	if v := widgetValue(intC, "abc"); !v.Equal(value.Int(320)) {
		t.Fatalf("garbage should give default, got %v", v)
	}
	boolC := &cvarInfo{Name: "b", Type: "bool", Default: value.Int(0)}
	if s := displayText(boolC, value.Bool(true)); s != "1" {
		t.Fatalf("bool display %q", s)
	}
	// "25%" team limits are StringVar-backed: text passes through.
	pct := &cvarInfo{Name: "team_maxSoldiers", Type: "int", AllowPercent: true, Default: value.Int(-1)}
	if v := widgetValue(pct, "25%"); v.Kind() != value.KindStr || v.String() != "25%" {
		t.Fatalf("percent %v", v)
	}
	// Password sentinel: "none" shows empty, empty stores the default.
	pw := &cvarInfo{Name: "g_password", Type: "string", Secret: true, Default: value.Str("none")}
	if s := displayText(pw, value.Str("NONE")); s != "" {
		t.Fatalf("sentinel display %q", s)
	}
	if v := widgetValue(pw, "  "); v.String() != "none" {
		t.Fatalf("sentinel stored %v", v)
	}
	if v := widgetValue(pw, "secret"); v.String() != "secret" {
		t.Fatalf("password stored %v", v)
	}
	// Float cvars stay text (StringVar).
	fl := &cvarInfo{Name: "f", Type: "float", Default: value.Float(1)}
	if v := widgetValue(fl, "1.50"); v.Kind() != value.KindStr || v.String() != "1.50" {
		t.Fatalf("float %v", v)
	}
}

func TestStepNumber(t *testing.T) {
	cases := []struct {
		text          string
		delta, lo, hi float64
		isFloat       bool
		want          string
	}{
		{"5", 1, 0, 10, false, "6"},
		{"10", 1, 0, 10, false, "10"},     // clamped
		{"x", 1, 3, 10, false, "3"},       // not a number: start at lo
		{"0.1", 0.05, 0, 1, true, "0.15"}, // no binary noise
		{"0", -0.05, 0, 1, true, "0"},
	}
	for _, c := range cases {
		if got := stepNumber(c.text, c.delta, c.lo, c.hi, c.isFloat); got != c.want {
			t.Errorf("stepNumber(%q,%v) = %q, want %q", c.text, c.delta, got, c.want)
		}
	}
}

func TestWrapText(t *testing.T) {
	got := wrapText("aaa bbb ccc\n  4 = x", 7)
	want := "aaa bbb\n  ccc\n  4 = x"
	if got != want {
		t.Fatalf("got %q", got)
	}
}

func TestProfileFileName(t *testing.T) {
	for in, want := range map[string]string{
		"Cup / Tournament": "cup-tournament.yaml",
		"_base":            "base.yaml",
		"  ":               "profile.yaml",
		"My Server 2":      "my-server-2.yaml",
	} {
		if got := profileFileName(in); got != want {
			t.Errorf("profileFileName(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestFill(t *testing.T) {
	if got := fill("{count} matches, showing the first {shown}", "count", "300", "shown", "200"); got != "300 matches, showing the first 200" {
		t.Fatal(got)
	}
}

// TestDebouncer: a burst of Schedule calls runs the callback once;
// Cancel drops a pending run.
func TestDebouncer(t *testing.T) {
	var runs atomic.Int32
	var wg sync.WaitGroup
	post := func(f func()) { f(); wg.Done() }
	d := NewDebouncer(20*time.Millisecond, post, func() { runs.Add(1) })
	wg.Add(1)
	for i := 0; i < 10; i++ {
		d.Schedule()
	}
	wg.Wait()
	if n := runs.Load(); n != 1 {
		t.Fatalf("burst ran %d times, want 1", n)
	}
	d.Schedule()
	d.Cancel()
	time.Sleep(60 * time.Millisecond)
	if n := runs.Load(); n != 1 {
		t.Fatalf("cancelled run executed (runs=%d)", n)
	}
}
