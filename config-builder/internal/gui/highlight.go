// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

//go:build !nogui && cgo

package gui

import (
	"sort"
	"strings"
	"unicode"
)

// textPart is one piece of a search-result line: either plain text or
// a piece that matched one of the query terms (drawn highlighted).
type textPart struct {
	Text  string
	Match bool
}

// queryTerms splits a search query the way internal/search does
// (whitespace-separated, case-insensitive), so the highlighted pieces
// are exactly the terms the matcher looked for.
func queryTerms(query string) []string {
	return strings.Fields(query)
}

// highlightParts splits text into plain and matching pieces for every
// case-insensitive occurrence of any term. Overlapping or touching
// matches are merged into one highlighted piece.
//
// Works on runes with a per-rune unicode.ToLower instead of
// strings.ToLower on the whole string: ToLower can change the byte
// length of some characters, which would shift the match offsets
// against the original text (German descriptions contain ä/ö/ü/ß).
// A per-rune mapping is 1:1, so rune indexes of the folded text are
// valid in the original.
func highlightParts(text string, terms []string) []textPart {
	runes := []rune(text)
	folded := make([]rune, len(runes))
	for i, r := range runes {
		folded[i] = unicode.ToLower(r)
	}
	type span struct{ from, to int }
	var spans []span
	for _, term := range terms {
		t := []rune(term)
		for i := range t {
			t[i] = unicode.ToLower(t[i])
		}
		if len(t) == 0 {
			continue
		}
		for i := 0; i+len(t) <= len(folded); i++ {
			if runesEqual(folded[i:i+len(t)], t) {
				spans = append(spans, span{i, i + len(t)})
			}
		}
	}
	if len(spans) == 0 {
		return []textPart{{Text: text}}
	}
	sort.Slice(spans, func(a, b int) bool { return spans[a].from < spans[b].from })
	// Merge overlapping / adjacent spans ("fun" and "fun_t" in one name).
	merged := []span{spans[0]}
	for _, s := range spans[1:] {
		last := &merged[len(merged)-1]
		if s.from <= last.to {
			if s.to > last.to {
				last.to = s.to
			}
			continue
		}
		merged = append(merged, s)
	}
	var parts []textPart
	pos := 0
	for _, s := range merged {
		if s.from > pos {
			parts = append(parts, textPart{Text: string(runes[pos:s.from])})
		}
		parts = append(parts, textPart{Text: string(runes[s.from:s.to]), Match: true})
		pos = s.to
	}
	if pos < len(runes) {
		parts = append(parts, textPart{Text: string(runes[pos:])})
	}
	return parts
}

func runesEqual(a, b []rune) bool {
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}
