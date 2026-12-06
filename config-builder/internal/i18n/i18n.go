// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package i18n is the Go port of i18n.py: English is the source
// language, every displayed string goes through T(), which looks the
// English text up in the German catalogue (data/locale/de.yaml, a flat
// "English: Deutsch" mapping shared with the Python implementation) and
// falls back to the English text.
//
// The catalogue is keyed by the exact English text, so the Go code must
// use exactly the same English literals as the Python code for the same
// message — that is what keeps both implementations translating
// identically from one file. tests/test_i18n.py scans Go sources for
// i18n.T("...") / i18n.N("...") literals too, so a Go-only string needs
// a German entry like a Python one, and an entry used only by Go is not
// reported as stale.
//
// Language selection (Resolve), first match wins, same as Python:
//  1. CLI --lang en|de
//  2. environment variable VGM_LANG
//  3. the choice saved from the GUI ("language" in settings.json, the
//     same file the Python GUI writes, so both builds share it)
//  4. the OS locale: de* -> German, anything else -> English
//
// The package default is English, so library users and tests never
// depend on the machine's locale.
package i18n

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyjson"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyyaml"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
	data "github.com/vanguardmod/server-tools/config-builder/src/vanguard_config_builder/data"
)

// SupportedLanguages lists the language codes, English (source and
// fallback) first.
var SupportedLanguages = []string{"en", "de"}

// DefaultLanguage is the source language.
const DefaultLanguage = "en"

// LanguageNames are the native names for a language menu — deliberately
// untranslated so a user who cannot read the current UI language still
// finds their own.
var LanguageNames = map[string]string{"en": "English", "de": "Deutsch"}

// EnvVar overrides the saved/OS language.
const EnvVar = "VGM_LANG"

// AppDirName / SettingsFile name the per-user settings location; they
// are the Python values so both builds read and write the same file.
const (
	AppDirName   = "vanguard-config-builder"
	SettingsFile = "settings.json"
)

// current holds the active language. Python keeps a module global; the
// Go GUI may call T() from goroutines (Fyne callbacks), so an atomic
// value keeps it race-free at no cost.
var current atomic.Value

func init() { current.Store(DefaultLanguage) }

// ErrLocale is wrapped by catalogue loading errors (Python LocaleError).
var ErrLocale = errors.New("locale catalogue error")

var (
	catMu    sync.Mutex
	catCache = map[string]map[string]string{}
)

// Catalogue returns the English -> lang mapping from the bundled
// catalogue (cached). English has none (empty map). A malformed bundle
// returns an error wrapping ErrLocale; the Go tests load it, so a
// broken catalogue fails CI rather than silently showing English.
func Catalogue(lang string) (map[string]string, error) {
	if lang == DefaultLanguage {
		return map[string]string{}, nil
	}
	catMu.Lock()
	defer catMu.Unlock()
	if m, ok := catCache[lang]; ok {
		return m, nil
	}
	path := "locale/" + lang + ".yaml"
	raw, err := data.FS.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("%w: cannot read locale catalogue %s: %v", ErrLocale, path, err)
	}
	m, err := ParseCatalogue(raw)
	if err != nil {
		return nil, fmt.Errorf("%w: %s: %v", ErrLocale, path, err)
	}
	catCache[lang] = m
	return m, nil
}

// ParseCatalogue parses a catalogue file: a mapping with a "messages:"
// mapping of strings to strings (same check as Python's load_catalogue).
func ParseCatalogue(raw []byte) (map[string]string, error) {
	doc, err := pyyaml.Load(raw)
	if err != nil {
		return nil, err
	}
	msgs, ok := doc.Get("messages")
	if !ok || msgs == nil || msgs.Kind != pyyaml.Map {
		return nil, errors.New("expected a 'messages:' mapping of strings to strings")
	}
	out := make(map[string]string, len(msgs.Pairs))
	for _, p := range msgs.Pairs {
		if p.Key.Kind() != value.KindStr || p.Value == nil || p.Value.Kind != pyyaml.Scalar || p.Value.Scalar.Kind() != value.KindStr {
			return nil, errors.New("expected a 'messages:' mapping of strings to strings")
		}
		out[p.Key.AsStr()] = p.Value.Scalar.AsStr()
	}
	return out, nil
}

// T translates English text into the active language (Python's _()).
// Empty text, English, unknown texts (e.g. a user-edited cvars.yaml)
// and an unreadable catalogue all fall back to the English text.
func T(text string) string {
	lang := Language()
	if text == "" || lang == DefaultLanguage {
		return text
	}
	m, err := Catalogue(lang)
	if err != nil {
		return text
	}
	if t, ok := m[text]; ok {
		return t
	}
	return text
}

// N marks text for the catalogue without translating it (Python's
// N_()), for package-level constants translated later with T().
func N(text string) string { return text }

// Language returns the active language code.
func Language() string { return current.Load().(string) }

// SetLanguage activates lang (normalised; unknown values fall back to
// English) and returns the language actually activated.
func SetLanguage(lang string) string {
	l := NormalizeLanguage(lang)
	if l == "" {
		l = DefaultLanguage
	}
	current.Store(l)
	return l
}

// NormalizeLanguage maps a locale-ish string ("de", "de_DE.UTF-8",
// "German_Germany", "EN") to a supported code, or "" for anything else
// ("fr_FR", "C", "POSIX", empty).
func NormalizeLanguage(v string) string {
	s := strings.ToLower(strings.TrimSpace(v))
	if s == "" {
		return ""
	}
	if strings.HasPrefix(s, "de") || strings.HasPrefix(s, "german") {
		return "de"
	}
	if strings.HasPrefix(s, "en") || strings.HasPrefix(s, "english") {
		return "en"
	}
	return ""
}

// Getenv is the environment lookup; a variable so tests can inject one.
type Getenv func(string) string

// DetectOSLanguage returns "de" for a German OS UI language, else "en".
// Order as in Python: LANGUAGE, LC_ALL, LC_MESSAGES, LANG (first set one
// decides; LANGUAGE may be a list "de:en"), then the Windows UI
// language. Python's last resort, locale.getlocale(), has no portable
// Go equivalent without cgo; on Linux it yields the same "en" when no
// variable is set, on macOS app bundles (no LANG) the Go build falls
// back to English — documented difference.
func DetectOSLanguage(env Getenv) string {
	if env == nil {
		env = os.Getenv
	}
	for _, name := range []string{"LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"} {
		raw := env(name)
		if raw == "" {
			continue
		}
		first := strings.Split(raw, ":")[0]
		if first != "" && first != "C" && first != "POSIX" {
			if l := NormalizeLanguage(first); l != "" {
				return l
			}
			return DefaultLanguage
		}
	}
	if runtime.GOOS == "windows" {
		if l := windowsUILanguage(); l != "" {
			return l
		}
	}
	return DefaultLanguage
}

// Resolve picks the UI language: cli > VGM_LANG > saved > OS.
func Resolve(cliLang string) string {
	return ResolveWith(cliLang, os.Getenv, nil)
}

// ResolveWith is Resolve with an injectable environment and settings
// object (nil settings = read settings.json from disk).
func ResolveWith(cliLang string, env Getenv, settings *pyjson.Object) string {
	if env == nil {
		env = os.Getenv
	}
	for _, c := range []string{cliLang, env(EnvVar)} {
		if l := NormalizeLanguage(c); l != "" {
			return l
		}
	}
	if settings == nil {
		settings = LoadSettings(SettingsPathEnv(env))
	}
	if v, ok := settings.Get("language"); ok {
		// Python: str(settings.get("language") or ""). Only a string
		// can normalise to a language; other JSON types never do.
		if s, ok := v.(string); ok {
			if l := NormalizeLanguage(s); l != "" {
				return l
			}
		}
	}
	return DetectOSLanguage(env)
}

// ConfigDir is the per-user config directory (not created): %APPDATA%
// on Windows, ~/Library/Application Support on macOS, $XDG_CONFIG_HOME
// (default ~/.config) elsewhere — the same rules as Python's
// config_dir, so both builds share settings.json.
func ConfigDir(env Getenv) string {
	if env == nil {
		env = os.Getenv
	}
	var base string
	switch {
	case runtime.GOOS == "windows" && env("APPDATA") != "":
		base = env("APPDATA")
	case runtime.GOOS == "darwin":
		base = filepath.Join(homeDir(env), "Library", "Application Support")
	default:
		base = env("XDG_CONFIG_HOME")
		if base == "" {
			base = filepath.Join(homeDir(env), ".config")
		}
	}
	return filepath.Join(base, AppDirName)
}

func homeDir(env Getenv) string {
	if runtime.GOOS == "windows" {
		if h := env("USERPROFILE"); h != "" {
			return h
		}
	} else if h := env("HOME"); h != "" {
		return h
	}
	h, _ := os.UserHomeDir()
	return h
}

// SettingsPath is the path of settings.json for the real environment.
func SettingsPath() string { return SettingsPathEnv(os.Getenv) }

// SettingsPathEnv is SettingsPath with an injectable environment.
func SettingsPathEnv(env Getenv) string {
	return filepath.Join(ConfigDir(env), SettingsFile)
}

// LoadSettings reads settings.json; an absent, unreadable or non-object
// file yields an empty object (never an error, like Python).
func LoadSettings(path string) *pyjson.Object {
	raw, err := os.ReadFile(path)
	if err != nil {
		return pyjson.NewObject()
	}
	v, err := pyjson.Loads(raw)
	if err != nil {
		return pyjson.NewObject()
	}
	if obj, ok := v.(*pyjson.Object); ok {
		return obj
	}
	return pyjson.NewObject()
}

// SaveLanguage persists lang in settings.json (path "" = default),
// keeping other keys and their order. Returns false if the file could
// not be written; the language still applies to the running session.
func SaveLanguage(lang, path string) bool {
	if path == "" {
		path = SettingsPath()
	}
	obj := LoadSettings(path)
	obj.Set("language", lang)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return false
	}
	return os.WriteFile(path, []byte(pyjson.Dumps(obj)+"\n"), 0o644) == nil
}
