// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package i18n

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyjson"
)

func env(m map[string]string) Getenv { return func(k string) string { return m[k] } }

func TestNormalize(t *testing.T) {
	for in, want := range map[string]string{"de": "de", "de_DE.UTF-8": "de", "German_Germany": "de", "EN": "en",
		"en-US": "en", "fr_FR": "", "C": "", "": ""} {
		if got := NormalizeLanguage(in); got != want {
			t.Errorf("%q -> %q, want %q", in, got, want)
		}
	}
}

func TestResolveOrder(t *testing.T) {
	saved := pyjson.NewObject().Set("language", "de")
	if ResolveWith("en", env(map[string]string{EnvVar: "de"}), saved) != "en" {
		t.Error("--lang must win")
	}
	if ResolveWith("", env(map[string]string{EnvVar: "de"}), pyjson.NewObject()) != "de" {
		t.Error("VGM_LANG second")
	}
	if ResolveWith("", env(map[string]string{"LANG": "en_US"}), saved) != "de" {
		t.Error("saved choice third")
	}
	if ResolveWith("", env(map[string]string{"LANG": "de_AT.UTF-8"}), pyjson.NewObject()) != "de" {
		t.Error("OS locale last")
	}
	if DetectOSLanguage(env(map[string]string{"LANGUAGE": "C", "LANG": "de_DE"})) != "de" {
		t.Error("C is skipped")
	}
	if DetectOSLanguage(env(map[string]string{"LC_ALL": "fr_FR", "LANG": "de_DE"})) != "en" {
		t.Error("first set variable decides")
	}
}

func TestT(t *testing.T) {
	defer SetLanguage("en")
	if SetLanguage("xx") != "en" {
		t.Error("unknown -> en")
	}
	if T("(no differences)") != "(no differences)" {
		t.Error("english passthrough")
	}
	SetLanguage("de")
	if T("(no differences)") != "(keine Unterschiede)" {
		t.Error("german lookup")
	}
	if T("never in the catalogue") != "never in the catalogue" {
		t.Error("fallback")
	}
}

func TestSaveLanguageKeepsOtherKeys(t *testing.T) {
	path := filepath.Join(t.TempDir(), "sub", "settings.json")
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(`{"zeta": 1, "language": "en", "alpha": [true, 1.5]}`), 0o644); err != nil {
		t.Fatal(err)
	}
	if !SaveLanguage("de", path) {
		t.Fatal("save failed")
	}
	raw, _ := os.ReadFile(path)
	want := "{\n  \"zeta\": 1,\n  \"language\": \"de\",\n  \"alpha\": [\n    true,\n    1.5\n  ]\n}\n"
	if string(raw) != want {
		t.Errorf("got %q", raw)
	}
	if LoadSettings(filepath.Join(t.TempDir(), "missing.json")).Keys() != nil {
		t.Error("missing file must be empty")
	}
}

func TestCatalogueLoads(t *testing.T) {
	de, err := Catalogue("de")
	if err != nil || len(de) < 500 {
		t.Fatalf("catalogue: %d entries, %v", len(de), err)
	}
}
