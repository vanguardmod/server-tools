// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyfmt

import (
	"errors"
	"fmt"
	"strings"
)

// ErrTemplate is returned by Format for templates this subset of
// str.format cannot render.
var ErrTemplate = errors.New("bad message template")

// Format renders a Python str.format template with named fields only:
// "{name}" is replaced by fields[name], "{{" and "}}" are literal
// braces. That is the whole syntax the catalogue templates (validator
// messages, requires/rule messages, German translations) use.
//
// Deliberately NOT supported: positional fields ("{}", "{0}"), format
// specs ("{x:>5}"), conversions ("{x!r}") and attribute/index access.
// Python would accept some of them; the Go loader rejects a template
// using them with a load error, so such a template can never reach a
// user at runtime with a different rendering than in Python. A missing
// field returns an error naming it (Python raises KeyError).
func Format(template string, fields map[string]string) (string, error) {
	var b strings.Builder
	rs := []rune(template)
	for i := 0; i < len(rs); i++ {
		r := rs[i]
		switch r {
		case '{':
			if i+1 < len(rs) && rs[i+1] == '{' {
				b.WriteRune('{')
				i++
				continue
			}
			end := -1
			for j := i + 1; j < len(rs); j++ {
				if rs[j] == '}' {
					end = j
					break
				}
				if rs[j] == '{' {
					break
				}
			}
			if end < 0 {
				return "", fmt.Errorf("%w: single '{' encountered", ErrTemplate)
			}
			name := string(rs[i+1 : end])
			if name == "" || strings.ContainsAny(name, ":!.[") || isAllDigits(name) {
				return "", fmt.Errorf("%w: unsupported field {%s}", ErrTemplate, name)
			}
			v, ok := fields[name]
			if !ok {
				return "", fmt.Errorf("%w: unknown field %s", ErrTemplate, Repr(name))
			}
			b.WriteString(v)
			i = end
		case '}':
			if i+1 < len(rs) && rs[i+1] == '}' {
				b.WriteRune('}')
				i++
				continue
			}
			return "", fmt.Errorf("%w: single '}' encountered", ErrTemplate)
		default:
			b.WriteRune(r)
		}
	}
	return b.String(), nil
}

// MustFormat is Format for templates that were validated at load time
// (catalogue, translations) or are compiled-in literals. If one still
// fails, the template is returned unrendered rather than crashing the
// GUI; the unit tests render every template once, so this never
// happens with the bundled data.
func MustFormat(template string, fields map[string]string) string {
	s, err := Format(template, fields)
	if err != nil {
		return template
	}
	return s
}

func isAllDigits(s string) bool {
	for _, r := range s {
		if r < '0' || r > '9' {
			return false
		}
	}
	return s != ""
}

// Fields returns the field names a template uses, in order of first use,
// or an error for templates Format cannot render. Used by the loader's
// template check and by the i18n placeholder test.
func Fields(template string) ([]string, error) {
	var names []string
	seen := map[string]bool{}
	rs := []rune(template)
	for i := 0; i < len(rs); i++ {
		switch rs[i] {
		case '{':
			if i+1 < len(rs) && rs[i+1] == '{' {
				i++
				continue
			}
			end := -1
			for j := i + 1; j < len(rs); j++ {
				if rs[j] == '}' {
					end = j
					break
				}
				if rs[j] == '{' {
					break
				}
			}
			if end < 0 {
				return nil, fmt.Errorf("%w: single '{' encountered", ErrTemplate)
			}
			name := string(rs[i+1 : end])
			if name == "" || strings.ContainsAny(name, ":!.[") || isAllDigits(name) {
				return nil, fmt.Errorf("%w: unsupported field {%s}", ErrTemplate, name)
			}
			if !seen[name] {
				seen[name] = true
				names = append(names, name)
			}
			i = end
		case '}':
			if i+1 < len(rs) && rs[i+1] == '}' {
				i++
				continue
			}
			return nil, fmt.Errorf("%w: single '}' encountered", ErrTemplate)
		}
	}
	return names, nil
}
