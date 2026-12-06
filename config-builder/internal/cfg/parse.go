// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package cfg

import (
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// stripInlineComment removes a trailing "// comment" outside double
// quotes (the engine's COM_Parse does the same), so URLs inside quotes
// survive. Returns the line unchanged (not stripped) when there is no
// comment, exactly like Python.
func stripInlineComment(line string) string {
	inQuotes := false
	for i := 0; i < len(line); i++ {
		switch line[i] {
		case '"':
			inQuotes = !inQuotes
		case '/':
			if !inQuotes && strings.HasPrefix(line[i:], "//") {
				return pyfmt.Strip(line[:i])
			}
		}
	}
	return line
}

// stripQuotes is Python's s.strip().strip('"').
func stripQuotes(s string) string {
	return strings.Trim(pyfmt.Strip(s), `"`)
}

// Parse reads server.cfg text into ordered values (parse_cfg). With a
// db, names are mapped case-insensitively to the catalogue spelling and
// int/bool/bitmask values become Python ints, float values Python
// floats when they parse; everything else (and unknown cvars) stays a
// string. db may be nil for a raw, string-only parse.
func Parse(text string, db *catalog.DB) *value.Values {
	out := value.NewValues()
	canonical := map[string]string{}
	if db != nil {
		for _, c := range db.Cvars() {
			canonical[pyfmt.Lower(c.Name)] = c.Name
		}
	}
	for _, raw := range pyfmt.Splitlines(text) {
		line := pyfmt.Strip(raw)
		if line == "" || strings.HasPrefix(line, "//") {
			continue
		}
		line = stripInlineComment(line)
		parts := pyfmt.SplitN(line, 2)
		if len(parts) < 2 {
			continue
		}
		var name, val string
		switch pyfmt.Lower(parts[0]) {
		case "set", "seta", "sets", "setu":
			if len(parts) < 3 {
				continue
			}
			name = parts[1]
			val = stripQuotes(parts[2])
		default:
			name = parts[0]
			val = stripQuotes(parts[1])
			if len(parts) > 2 {
				val = stripQuotes(parts[1] + " " + parts[2])
			}
		}
		if c, ok := canonical[pyfmt.Lower(name)]; ok {
			name = c
		}
		v := value.Str(val)
		if db != nil {
			if c, ok := db.Lookup(name); ok {
				switch c.Type {
				case catalog.TypeInt, catalog.TypeBool, catalog.TypeBitmask:
					if n, ok := pyfmt.ParseInt(val); ok {
						v = value.BigInt(n)
					}
				case catalog.TypeFloat:
					if f, ok := pyfmt.ParseFloat(val); ok {
						v = value.Float(f)
					}
				}
			}
		}
		out.Set(name, v)
	}
	return out
}
