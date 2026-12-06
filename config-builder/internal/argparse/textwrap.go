// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package argparse

import (
	"strings"
	"unicode"
)

// This file ports the part of Python's textwrap.TextWrapper that
// argparse uses (wrap/fill with default options: break_long_words,
// break_on_hyphens, drop_whitespace). argparse has already collapsed
// every ASCII whitespace run to one space and stripped the text, so the
// input only contains single spaces between words.
//
// The tricky bit is TextWrapper.wordsep_re, which splits words after
// hyphens ("--warnings-as-errors" -> "--warnings-", "as-", "errors").
// Go's regexp has no look-around, so the chunker below walks the text
// and evaluates the same conditions by hand. Getting this exactly right
// is what makes the German help text break at "--warnings-as-" like
// Python does.

// isWordChar is Python's \w on str: alphanumerics (any script) and "_".
func isWordChar(r rune) bool {
	return r == '_' || unicode.IsLetter(r) || unicode.IsNumber(r)
}

// isLetter is textwrap's `[^\d\W]`: a word character that is not a
// decimal digit.
func isLetter(r rune) bool { return isWordChar(r) && !unicode.IsDigit(r) }

// isWordPunct is textwrap's word_punct `[\w!"\'&.,?]`.
func isWordPunct(r rune) bool { return isWordChar(r) || strings.ContainsRune(`!"'&.,?`, r) }

func at(rs []rune, i int) rune {
	if i < 0 || i >= len(rs) {
		return -1
	}
	return rs[i]
}

// chunks splits text into words / hyphen pieces and single spaces, like
// TextWrapper._split with break_on_hyphens=True.
func chunks(text string) []string {
	rs := []rune(text)
	var out []string
	i := 0
	for i < len(rs) {
		if rs[i] == ' ' {
			j := i
			for j < len(rs) && rs[j] == ' ' {
				j++
			}
			out = append(out, string(rs[i:j]))
			i = j
			continue
		}
		// em-dash between words: (?<=wp) -{2,} (?=\w)
		if isWordPunct(at(rs, i-1)) && at(rs, i) == '-' && at(rs, i+1) == '-' {
			j := i
			for j < len(rs) && rs[j] == '-' {
				j++
			}
			// greedy dashes must be followed by a word character;
			// backtracking to fewer dashes would leave a '-' next,
			// which is not \w, so only the full run can match.
			if isWordChar(at(rs, j)) {
				out = append(out, string(rs[i:j]))
				i = j
				continue
			}
		}
		// word, possibly hyphenated: nws+? followed by one of the ends.
		end := -1
		for j := i + 1; j <= len(rs); j++ {
			// j = candidate end of the lazy nws+? part (exclusive);
			// rs[i:j] never contains a space because (b) below stops
			// at the first one.
			// (a) hyphenated word: -(?: (?<=lt{2}-) | (?<=lt-lt-)) (?= lt -? lt)
			if at(rs, j) == '-' {
				lb := (isLetter(at(rs, j-2)) && isLetter(at(rs, j-1))) ||
					(isLetter(at(rs, j-3)) && at(rs, j-2) == '-' && isLetter(at(rs, j-1)))
				la := isLetter(at(rs, j+1)) && (isLetter(at(rs, j+2)) ||
					(at(rs, j+2) == '-' && isLetter(at(rs, j+3))))
				if lb && la {
					end = j + 1
					break
				}
			}
			// (b) end of word: (?= ws | \Z)
			if j == len(rs) || rs[j] == ' ' {
				end = j
				break
			}
			// (c) em-dash: (?<=wp) (?=-{2,}\w)
			if isWordPunct(at(rs, j-1)) && at(rs, j) == '-' && at(rs, j+1) == '-' {
				k := j
				for k < len(rs) && rs[k] == '-' {
					k++
				}
				if isWordChar(at(rs, k)) {
					end = j
					break
				}
			}
		}
		if end < 0 {
			end = len(rs)
		}
		out = append(out, string(rs[i:end]))
		i = end
	}
	return out
}

func runeLen(s string) int { return len([]rune(s)) }

// wrap is TextWrapper(width, initial_indent, subsequent_indent).wrap.
func wrap(text string, width int, initial, subsequent string) []string {
	cs := chunks(text)
	// reversed stack, like Python
	for l, r := 0, len(cs)-1; l < r; l, r = l+1, r-1 {
		cs[l], cs[r] = cs[r], cs[l]
	}
	var lines []string
	for len(cs) > 0 {
		var cur []string
		curLen := 0
		indent := initial
		if len(lines) > 0 {
			indent = subsequent
		}
		w := width - runeLen(indent)
		if strings.TrimSpace(cs[len(cs)-1]) == "" && len(lines) > 0 {
			cs = cs[:len(cs)-1]
		}
		for len(cs) > 0 {
			l := runeLen(cs[len(cs)-1])
			if curLen+l <= w {
				cur = append(cur, cs[len(cs)-1])
				cs = cs[:len(cs)-1]
				curLen += l
			} else {
				break
			}
		}
		if len(cs) > 0 && runeLen(cs[len(cs)-1]) > w {
			// _handle_long_word
			spaceLeft := 1
			if w >= 1 {
				spaceLeft = w - curLen
			}
			chunk := []rune(cs[len(cs)-1])
			end := spaceLeft
			if len(chunk) > spaceLeft {
				hy := -1
				for k := spaceLeft - 1; k >= 0; k-- {
					if k < len(chunk) && chunk[k] == '-' {
						hy = k
						break
					}
				}
				if hy > 0 {
					nonDash := false
					for _, c := range chunk[:hy] {
						if c != '-' {
							nonDash = true
						}
					}
					if nonDash {
						end = hy + 1
					}
				}
			}
			if end > len(chunk) {
				end = len(chunk)
			}
			cur = append(cur, string(chunk[:end]))
			cs[len(cs)-1] = string(chunk[end:])
			curLen = 0
			for _, c := range cur {
				curLen += runeLen(c)
			}
		}
		if len(cur) > 0 && strings.TrimSpace(cur[len(cur)-1]) == "" {
			curLen -= runeLen(cur[len(cur)-1])
			cur = cur[:len(cur)-1]
		}
		if len(cur) > 0 {
			lines = append(lines, indent+strings.Join(cur, ""))
		}
	}
	return lines
}
