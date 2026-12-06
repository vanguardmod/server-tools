// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package argparse

import (
	"fmt"
	"regexp"
	"strings"
)

// This file ports argparse.HelpFormatter (Python 3.13) for the action
// kinds the CLI uses. Function names follow the Python methods so the
// two can be compared side by side.

var asciiSpace = regexp.MustCompile(`[ \t\n\r\f\v]+`)

func spaces(n int) string {
	if n <= 0 {
		return ""
	}
	return strings.Repeat(" ", n)
}

func (a *Action) metavar() string {
	if a.Metavar != "" {
		return a.Metavar
	}
	if a.Choices != nil {
		return "{" + strings.Join(a.Choices, ",") + "}"
	}
	if len(a.Options) > 0 {
		return strings.ToUpper(a.Dest)
	}
	return a.Dest
}

func (a *Action) formatArgs() string {
	if a.Kind == SubParsers {
		return a.metavar() + " ..."
	}
	return a.metavar()
}

// invocation is _format_action_invocation.
func (a *Action) invocation() string {
	if len(a.Options) == 0 {
		return a.metavar()
	}
	if a.nargs0() {
		return strings.Join(a.Options, ", ")
	}
	return strings.Join(a.Options, ", ") + " " + a.formatArgs()
}

// usageParts is _get_actions_usage_parts (no mutually exclusive groups).
func usageParts(actions []*Action) []string {
	var parts []string
	for _, a := range actions {
		var part string
		if len(a.Options) == 0 {
			part = a.formatArgs()
		} else {
			if a.Kind == BoolOpt {
				part = strings.Join(a.Options, " | ")
			} else if a.nargs0() {
				part = a.Options[0]
			} else {
				part = a.Options[0] + " " + a.formatArgs()
			}
			if !a.Required {
				part = "[" + part + "]"
			}
		}
		parts = append(parts, part)
	}
	return parts
}

// FormatUsage returns "usage: ...\n" (format_usage).
func (p *Parser) FormatUsage() string {
	return strings.TrimRight(p.formatUsageRaw(), "\n") + "\n"
}

func (p *Parser) formatUsageRaw() string {
	prefix := "usage: "
	prog := p.Prog
	opts, poss := p.optionals(), p.positionals()
	all := append(append([]*Action{}, opts...), poss...)
	actionUsage := strings.Join(usageParts(all), " ")
	usage := prog
	if actionUsage != "" {
		usage = prog + " " + actionUsage
	}
	textWidth := p.width()
	if runeLen(prefix)+runeLen(usage) > textWidth {
		optParts := usageParts(opts)
		posParts := usageParts(poss)
		getLines := func(parts []string, indent string, prefix *string) []string {
			var lines []string
			var line []string
			indentLen := runeLen(indent)
			lineLen := indentLen - 1
			if prefix != nil {
				lineLen = runeLen(*prefix) - 1
			}
			for _, part := range parts {
				if lineLen+1+runeLen(part) > textWidth && len(line) > 0 {
					lines = append(lines, indent+strings.Join(line, " "))
					line = nil
					lineLen = indentLen - 1
				}
				line = append(line, part)
				lineLen += runeLen(part) + 1
			}
			if len(line) > 0 {
				lines = append(lines, indent+strings.Join(line, " "))
			}
			if prefix != nil && len(lines) > 0 {
				lines[0] = string([]rune(lines[0])[indentLen:])
			}
			return lines
		}
		var lines []string
		if float64(runeLen(prefix)+runeLen(prog)) <= 0.75*float64(textWidth) {
			indent := spaces(runeLen(prefix) + runeLen(prog) + 1)
			switch {
			case len(optParts) > 0:
				lines = getLines(append([]string{prog}, optParts...), indent, &prefix)
				lines = append(lines, getLines(posParts, indent, nil)...)
			case len(posParts) > 0:
				lines = getLines(append([]string{prog}, posParts...), indent, &prefix)
			default:
				lines = []string{prog}
			}
		} else {
			indent := spaces(runeLen(prefix))
			parts := append(append([]string{}, optParts...), posParts...)
			lines = getLines(parts, indent, nil)
			if len(lines) > 1 {
				lines = nil
				lines = append(lines, getLines(optParts, indent, nil)...)
				lines = append(lines, getLines(posParts, indent, nil)...)
			}
			lines = append([]string{prog}, lines...)
		}
		usage = strings.Join(lines, "\n")
	}
	return prefix + usage + "\n\n"
}

// fillText is _fill_text / _split_lines (whitespace collapsed first).
func collapse(text string) string {
	return strings.TrimSpace(asciiSpace.ReplaceAllString(text, " "))
}

// formatText is _format_text at indent 0 (descriptions, version).
func (p *Parser) formatText(text string) string {
	w := p.width()
	if w < 11 {
		w = 11
	}
	return strings.Join(wrap(collapse(text), w, "", ""), "\n") + "\n\n"
}

// FormatHelp is format_help.
func (p *Parser) FormatHelp() string {
	width := p.width()
	maxHelpPos := 24
	if m := width - 20; m < maxHelpPos {
		maxHelpPos = m
		if maxHelpPos < 4 {
			maxHelpPos = 4
		}
	}
	// _action_max_length over every argument of every section,
	// sub-command pseudo-actions at one extra indent level.
	maxLen := 0
	measure := func(a *Action) {
		if l := runeLen(a.invocation()) + 2; l > maxLen {
			maxLen = l
		}
		for _, s := range a.subs {
			if l := runeLen(s.name) + 4; l > maxLen {
				maxLen = l
			}
		}
	}
	for _, a := range p.positionals() {
		measure(a)
	}
	for _, a := range p.optionals() {
		measure(a)
	}
	helpPos := maxLen + 2
	if helpPos > maxHelpPos {
		helpPos = maxHelpPos
	}
	helpWidth := width - helpPos
	if helpWidth < 11 {
		helpWidth = 11
	}

	formatAction := func(invocation, help string, indent int) string {
		actionWidth := helpPos - indent - 2
		var b strings.Builder
		indentFirst := 0
		switch {
		case help == "":
			fmt.Fprintf(&b, "%s%s\n", spaces(indent), invocation)
			return b.String()
		case runeLen(invocation) <= actionWidth:
			fmt.Fprintf(&b, "%s%s  ", spaces(indent), invocation+spaces(actionWidth-runeLen(invocation)))
		default:
			fmt.Fprintf(&b, "%s%s\n", spaces(indent), invocation)
			indentFirst = helpPos
		}
		help = strings.ReplaceAll(strings.ReplaceAll(help, "%(prog)s", p.Prog), "%%", "%")
		lines := wrap(collapse(help), helpWidth, "", "")
		if len(lines) > 0 {
			fmt.Fprintf(&b, "%s%s\n", spaces(indentFirst), lines[0])
			for _, l := range lines[1:] {
				fmt.Fprintf(&b, "%s%s\n", spaces(helpPos), l)
			}
		}
		return b.String()
	}

	var b strings.Builder
	b.WriteString(p.formatUsageRaw())
	if p.Description != "" {
		b.WriteString(p.formatText(p.Description))
	}
	section := func(heading string, actions []*Action) {
		if len(actions) == 0 {
			return
		}
		b.WriteString(heading + ":\n")
		for _, a := range actions {
			b.WriteString(formatAction(a.invocation(), a.Help, 2))
			for _, s := range a.subs {
				b.WriteString(formatAction(s.name, s.help, 4))
			}
		}
		b.WriteString("\n")
	}
	// Sections are joined like _Section.format_help: "\n" + heading +
	// items + "\n"; format_help then squeezes 3+ newlines to 2 and
	// strips. Writing usage/description with their "\n\n" endings and
	// a blank line after each section gives the same result.
	section("positional arguments", p.positionals())
	section("options", p.optionals())
	return strings.TrimRight(b.String(), "\n") + "\n"
}

// PrintHelp writes FormatHelp to Out.
func (p *Parser) PrintHelp() { fmt.Fprint(p.Out, p.FormatHelp()) }
