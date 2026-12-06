// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package search finds cvars by name, description or label — the Go
// port of core/search.py (the GUI's "Find cvar" / Ctrl+F).
//
// Matching: every whitespace-separated term of the query (case-folded
// like Python's str.casefold) must occur somewhere in the cvar's
// searchable text — name, English description and its German
// translation, enum options, bitmask flag labels, zero_label, category
// label (English + German). Ranking: exact name, name prefix, name
// substring (first term only), then text hits; catalogue order within
// each group.
package search

import (
	"sort"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// Rank buckets, lower sorts first.
const (
	RankExactName = iota
	RankNamePrefix
	RankNameSubstring
	RankText
)

// SearchableTexts returns every text of one cvar the search looks at:
// the name, the English texts, then the German twin of every English
// text the catalogue knows. categoryLabels maps category id -> English
// label (nil = do not search category labels).
func SearchableTexts(c *catalog.Cvar, catalogue map[string]string, categoryLabels map[string]string) []string {
	english := []string{c.Description}
	if c.Type == catalog.TypeEnum {
		english = append(english, c.EnumValues()...)
	}
	for _, f := range c.Flags {
		if f.Label != "" {
			english = append(english, f.Label)
		}
	}
	if c.ZeroLabel != "" {
		english = append(english, c.ZeroLabel)
	}
	if len(categoryLabels) > 0 {
		if l := categoryLabels[c.Category]; l != "" {
			english = append(english, l)
		}
	}
	texts := append([]string{c.Name}, english...)
	for _, t := range english {
		if t == "" {
			continue
		}
		if de, ok := catalogue[t]; ok {
			texts = append(texts, de)
		}
	}
	return texts
}

// Search returns the names of the cvars matching query, best first.
// catalogue is the English -> German map (i18n.Catalogue("de"); nil =
// English only); categories are searched by their labels.
func Search(query string, db *catalog.DB, catalogue map[string]string, categories []catalog.Category) []string {
	terms := pyfmt.Split(pyfmt.Casefold(query))
	if len(terms) == 0 {
		return nil
	}
	labels := map[string]string{}
	for _, c := range categories {
		labels[c.ID] = c.Label
	}
	type hit struct {
		rank, order int
		name        string
	}
	var hits []hit
	for order, c := range db.Cvars() {
		hay := pyfmt.Casefold(strings.Join(SearchableTexts(c, catalogue, labels), "\n"))
		all := true
		for _, t := range terms {
			if !strings.Contains(hay, t) {
				all = false
				break
			}
		}
		if !all {
			continue
		}
		folded := pyfmt.Casefold(c.Name)
		first := terms[0]
		rank := RankText
		switch {
		case len(terms) == 1 && folded == first:
			rank = RankExactName
		case strings.HasPrefix(folded, first):
			rank = RankNamePrefix
		case strings.Contains(folded, first):
			rank = RankNameSubstring
		}
		hits = append(hits, hit{rank, order, c.Name})
	}
	sort.Slice(hits, func(i, j int) bool {
		if hits[i].rank != hits[j].rank {
			return hits[i].rank < hits[j].rank
		}
		return hits[i].order < hits[j].order
	})
	out := make([]string, len(hits))
	for i, h := range hits {
		out[i] = h.name
	}
	return out
}
