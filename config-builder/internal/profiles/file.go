// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package profiles

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/rules"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Save/load of a user profile file, for the Go GUI ("Save profile…" /
// "Open profile…"). The Python Tk GUI has no such feature, so there is
// no Python output to be byte-identical with; the contract instead is
// PROFILE_FORMAT.md: what WriteProfile produces is a valid *base*
// profile that ParseProfile (and Python's load_profile_set) reads back
// to exactly the same values. That round trip is what the tests check.

// LoadProfileFile reads one profile YAML from disk. A base profile
// resolves on its own; a profile with `extends:` resolves against
// bundled (the shipped profiles), so a user can save "cup with my
// hostname" as `extends: cup` + overrides. The file's stem is its name
// in the chain, so it may shadow a bundled profile of the same name.
// With db != nil unknown cvars are an error, like Resolve.
func LoadProfileFile(path string, bundled *Set, db *catalog.DB) (*Resolved, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, perr("cannot read profile %s: %v", path, err)
	}
	fname := filepath.Base(path)
	p, err := ParseProfile(fname, raw)
	if err != nil {
		return nil, err
	}
	stem := strings.TrimSuffix(fname, filepath.Ext(fname))
	merged := map[string]*Profile{}
	if bundled != nil {
		for k, v := range bundled.profiles {
			merged[k] = v
		}
	}
	merged[stem] = p
	return NewSet(merged).Resolve(stem, db)
}

// WriteProfile serialises values as a base profile (profile_name,
// description, values:) and keeps only cvars whose value differs from
// the catalogue default — the file then says what the admin changed,
// and a later catalogue default change still reaches every cvar that
// was left alone. Unknown cvars (not in db) are kept: they came from an
// imported cfg and dropping them would lose data silently. Order is the
// order of values (the GUI keeps catalogue order).
func WriteProfile(name, description string, values *value.Values, db *catalog.DB) []byte {
	var b strings.Builder
	b.WriteString("# VanguardMod config builder profile (format: PROFILE_FORMAT.md)\n")
	b.WriteString("profile_name: " + yamlString(name) + "\n")
	b.WriteString("description: " + yamlString(description) + "\n")
	var lines []string
	values.Each(func(k string, v value.Value) {
		if c, ok := db.Lookup(k); ok && rules.IsDefault(v, c) {
			return
		}
		lines = append(lines, "  "+yamlKey(k)+": "+yamlScalar(v)+"\n")
	})
	if len(lines) == 0 {
		// "values: {}" — an empty block mapping would read as null,
		// which the schema rejects.
		b.WriteString("values: {}\n")
	} else {
		b.WriteString("values:\n")
		for _, l := range lines {
			b.WriteString(l)
		}
	}
	return []byte(b.String())
}

// plainKey: cvar names are identifiers; anything else (or a YAML 1.1
// bool/null word such as "on" or "y") is quoted so it stays a string key.
var plainKey = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_]*$`)

var yaml11Words = map[string]bool{
	"y": true, "n": true, "yes": true, "no": true, "on": true, "off": true,
	"true": true, "false": true, "null": true,
}

func yamlKey(k string) string {
	if plainKey.MatchString(k) && !yaml11Words[strings.ToLower(k)] {
		return k
	}
	return yamlString(k)
}

// yamlScalar writes v so PyYAML 1.1 reads back the same Python type:
// ints plain, floats always with a "." (PyYAML's float pattern needs
// one: "1e+16" would load as a string), strings always double-quoted
// (so "1", "yes" or "0x10" stay strings).
func yamlScalar(v value.Value) string {
	switch v.Kind() {
	case value.KindNone:
		return "null"
	case value.KindBool:
		if v.AsBool() {
			return "true"
		}
		return "false"
	case value.KindInt:
		return v.String()
	case value.KindFloat:
		f := v.AsFloat()
		switch s := pyfmt.FloatRepr(f); s {
		case "inf":
			return ".inf"
		case "-inf":
			return "-.inf"
		case "nan":
			return ".nan"
		default:
			if !strings.Contains(s, ".") {
				// "1e+16" -> "1.0e+16"
				if i := strings.IndexByte(s, 'e'); i >= 0 {
					return s[:i] + ".0" + s[i:]
				}
				return s + ".0"
			}
			return s
		}
	}
	return yamlString(v.AsStr())
}

// yamlString double-quotes s. Printable text (including non-ASCII) is
// written as is; control characters, C1, line/paragraph separators,
// BOM and non-characters are escaped, because a YAML reader rejects
// them raw or changes them (line folding).
func yamlString(s string) string {
	var b strings.Builder
	b.WriteByte('"')
	for _, r := range s {
		switch {
		case r == '"':
			b.WriteString(`\"`)
		case r == '\\':
			b.WriteString(`\\`)
		case r == '\n':
			b.WriteString(`\n`)
		case r == '\t':
			b.WriteString(`\t`)
		case r < 0x20 || (r >= 0x7f && r <= 0x9f):
			fmt.Fprintf(&b, `\x%02X`, r)
		case r == 0x2028 || r == 0x2029 || r == 0xFEFF || r == 0xFFFE || r == 0xFFFF:
			fmt.Fprintf(&b, `\u%04X`, r)
		default:
			b.WriteRune(r)
		}
	}
	b.WriteByte('"')
	return b.String()
}
