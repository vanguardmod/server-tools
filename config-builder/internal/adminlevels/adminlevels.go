// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package adminlevels reads, checks and writes the VanguardMod admin
// levels file (vg_adminlevels.cfg) — the Go port of core/admin_levels.py.
//
// Everything mirrors the mod's own parser in g_vg_admin_core.c
// (vg_AdminDB_ParseLine, vg_Admin_ParseFlags, vg_AdminDB_WriteLevels),
// so what the builder accepts is exactly what the server loads: only a
// leading "#" is a comment, keys are case-insensitive, unknown keys and
// sections are skipped, letters are applied before flags, "*" grants
// everything except immune and leveledit (mod v0.16.0), "-" removes.
//
// The admin *database* (vg_admin.db) is never touched: the server
// writes it on every change, a tool writing it would race the server.
package adminlevels

import (
	"fmt"
	"math/big"
	"regexp"
	"sort"
	"strings"
	"unicode/utf8"

	"github.com/vanguardmod/server-tools/config-builder/internal/i18n"
	"github.com/vanguardmod/server-tools/config-builder/internal/issues"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// Format constants (g_vg_admin_core.h / docs/ADMIN.md).
const (
	VersionLine     = "# vg_adminlevels 1"
	DefaultFilename = "vg_adminlevels.cfg"
	MaxLevels       = 32
	LevelMax        = 999999
	NameMax         = 39
	GreetingMax     = 127
	FlagsMax        = 255
	LineMax         = 511
	Immune          = "immune"
	// LevelEdit is the mod v0.16.0 level editor permission; like Immune
	// it is not part of "*" (vg_Admin_PermInStar in g_vg_admin_core.c).
	LevelEdit = "leveledit"
)

// Permission is one (name, letter) pair, in the mod's order (also the
// order of GUI checkboxes and of names in a written flags line).
type Permission struct {
	Name   string
	Letter string
}

// Permissions is vg_admin_perms[] of the mod.
var Permissions = []Permission{
	{"help", "h"}, {"admintest", "a"}, {"time", "t"}, {"listplayers", "i"},
	{"kick", "k"}, {"ban", "b"}, {"permban", "P"}, {"unban", "u"},
	{"showbans", "B"}, {"mute", "m"}, {"warn", "w"}, {"put", "p"},
	{"spec999", "S"}, {"setlevel", "s"}, {"levlist", "l"}, {"readconfig", "G"},
	{"lock", "K"}, {"shuffle", "f"}, {"swap", "W"}, {"restart", "r"},
	{"map", "M"}, {"nextmap", "n"}, {"cancelvote", "c"}, {"passvote", "V"},
	{"rename", "R"},
	// Admin phase 2 (vanguard#54).
	{"finger", "F"}, {"seen", "E"}, {"adminchat", "A"}, {"report", "T"},
	// Mod v0.13.0 fun-mode commands.
	{"slap", "x"}, {"fling", "y"}, {"launch", "L"}, {"throw", "o"},
	{"pip", "j"}, {"pop", "O"}, {"burn", "U"}, {"lol", "D"},
	// Mod v0.14.0 Omni-bot control (vanguard#90). Same place as in the
	// mod's table (after the fun commands, before immune) because the
	// order is also the order of a written flags line and of the GUI
	// checkboxes; only "*" grants it by default, so DefaultLevels is
	// unchanged. Must stay in sync with PERMISSIONS in admin_levels.py
	// (the parity goldens catch a drift).
	// v0.14.0 (vanguard#92): weapon wars / insanity switches, fun mode
	// only, "*" only by default; placed like in the mod's table
	// (g_vg_admin_core.c: war, insanity, bot, immune).
	{"war", "X"},
	{"insanity", "N"},
	{"bot", "I"},
	// Mod v0.16.0: server banners (!banner, d = display) and the level
	// editor (!level, C = Configure levels), before immune like in the
	// mod's table. "banner" is part of "*", "leveledit" is not. Must
	// stay in sync with PERMISSIONS in admin_levels.py.
	{"banner", "d"},
	{"leveledit", "C"},
	{"immune", "!"},
}

// PermissionNames lists the names in table order.
var PermissionNames = func() []string {
	out := make([]string, len(Permissions))
	for i, p := range Permissions {
		out[i] = p.Name
	}
	return out
}()

var (
	byName   = map[string]string{}
	byLetter = map[rune]string{}
)

func init() {
	for _, p := range Permissions {
		byName[strings.ToLower(p.Name)] = p.Name
		r, _ := utf8.DecodeRuneInString(p.Letter)
		byLetter[r] = p.Name
	}
}

// PermissionLabels says what each permission grants (English; translate
// with i18n.T when shown). Same literals as Python's N_() marks.
var PermissionLabels = map[string]string{
	"help":        i18n.N("!help: list allowed commands"),
	"admintest":   i18n.N("!admintest: announce your level"),
	"time":        i18n.N("!time: server time"),
	"listplayers": i18n.N("!listplayers: slots, levels, short ids"),
	"kick":        i18n.N("!kick a player"),
	"ban":         i18n.N("!ban with a duration"),
	"permban":     i18n.N("!ban without a duration (permanent)"),
	"unban":       i18n.N("!unban a local ban"),
	"showbans":    i18n.N("!showbans: list local bans"),
	"mute":        i18n.N("!mute / !unmute"),
	"warn":        i18n.N("!warn a player"),
	"put":         i18n.N("!put a player into a team"),
	"spec999":     i18n.N("!spec999: move 999-ping players to spectators"),
	"setlevel":    i18n.N("!setlevel: promote / demote players"),
	"levlist":     i18n.N("!levlist / !levinfo"),
	"readconfig":  i18n.N("!readconfig: reload levels and database"),
	"lock":        i18n.N("!lock / !unlock the teams"),
	"shuffle":     i18n.N("!shuffle the teams"),
	"swap":        i18n.N("!swap the teams"),
	"restart":     i18n.N("!restart the map"),
	"map":         i18n.N("!map: change the map"),
	"nextmap":     i18n.N("!nextmap: advance the rotation"),
	"cancelvote":  i18n.N("!cancelvote"),
	"passvote":    i18n.N("!passvote"),
	"rename":      i18n.N("!rename a player"),
	"finger":      i18n.N("!finger: level, aliases, warnings, mute and ban of a player"),
	"seen":        i18n.N("!seen: when a name was last on the server"),
	"adminchat":   i18n.N("!ac / /ac admin chat; also receives player reports"),
	"report":      i18n.N("!report a player to the online admins"),
	"slap":        i18n.N("!slap: a little damage and a push (fun mode)"),
	"fling":       i18n.N("!fling a player in a random direction (fun mode)"),
	"launch":      i18n.N("!launch a player into the air (fun mode)"),
	"throw":       i18n.N("!throw a player forward (fun mode)"),
	"pip":         i18n.N("!pip: harmless sparks at a player's feet (fun mode)"),
	"pop":         i18n.N("!pop: knock a player's helmet off (fun mode)"),
	"burn":        i18n.N("!burn: set a player on fire (fun mode)"),
	"lol":         i18n.N("!lol: a player drops live grenades (fun mode)"),
	"war":         i18n.N("!war: show or set the weapon war (fun mode)"),
	"insanity":    i18n.N("!insanity: list or switch the insanity features: instant spawn, unlimited ammo, cams, ... (fun mode)"),
	"bot":         i18n.N("!bot: Omni-bot control (add/kick bots, bot count, difficulty)"),
	"banner":      i18n.N("!banner: edit the rotating server banners (admin menu BANNERS page)"),
	"leveledit":   i18n.N("!level: edit the admin levels in game (admin menu LEVELS page; not part of *)"),
	"immune":      i18n.N("immune: only the console can target this level"),
}

// Level is one [level] section with the texts as written in the file
// (letters/flags verbatim, so re-writing a hand-made file keeps the
// author's notation).
type Level struct {
	Level    int64
	Name     string
	Greeting string
	Letters  string
	Flags    string
	// Line is the 1-based line of the [level] header in a parsed file,
	// 0 for levels made in the GUI; only used in messages.
	Line int
}

// PermSet is a set of permission names.
type PermSet map[string]bool

// Permissions returns the names this level grants (unknown tokens ignored).
func (l *Level) Permissions() PermSet {
	p, _ := ResolvePermissions(l.Letters, l.Flags)
	return p
}

// SetPermissions replaces letters/flags with a canonical flags line.
func (l *Level) SetPermissions(perms PermSet) {
	l.Letters = ""
	l.Flags = CanonicalFlags(perms)
}

// DefaultLevels returns the six levels the mod writes when the levels
// file is missing (vg_AdminDB_DefaultLevels), token for token.
func DefaultLevels() []Level {
	base := "help admintest time report"
	regular := base + " listplayers seen"
	moderator := regular + " kick mute warn put spec999 showbans finger adminchat"
	admin := moderator + " ban unban lock shuffle swap restart map nextmap" +
		" cancelvote passvote rename levlist"
	return []Level{
		{Level: 0, Name: "Guest", Flags: base},
		{Level: 1, Name: "Regular", Flags: regular},
		{Level: 2, Name: "Moderator", Greeting: "^3Moderator ^7[n] ^3has connected", Flags: moderator},
		{Level: 3, Name: "Admin", Greeting: "^3Admin ^7[n] ^3has connected", Flags: admin},
		{Level: 4, Name: "Senior Admin", Greeting: "^3Senior Admin ^7[n] ^3has connected", Flags: "*"},
		// v0.16.0: the owner also gets the level editor (not part of "*").
		{Level: 5, Name: "Server Owner", Greeting: "^3Server Owner ^7[n] ^3has connected", Flags: "* immune leveledit"},
	}
}

// notInStar reports the permissions "*" leaves out (immune, and since
// mod v0.16.0 leveledit).
func notInStar(n string) bool {
	return n == Immune || n == LevelEdit
}

// allButImmune lists what "*" grants (the name predates leveledit).
func allButImmune() []string {
	var out []string
	for _, n := range PermissionNames {
		if !notInStar(n) {
			out = append(out, n)
		}
	}
	return out
}

// ResolvePermissions resolves letters then flags like vg_Admin_ParseFlags
// and returns the granted names plus the tokens the mod would report as
// unknown (in order).
func ResolvePermissions(letters, flags string) (PermSet, []string) {
	perms := PermSet{}
	var unknown []string
	grant := true
	for _, ch := range letters {
		switch ch {
		case ' ', '\t':
			continue
		case '-':
			grant = false
			continue
		case '*':
			for _, n := range allButImmune() {
				if grant {
					perms[n] = true
				} else {
					delete(perms, n)
				}
			}
			continue
		}
		name, ok := byLetter[ch]
		if !ok {
			unknown = append(unknown, string(ch))
			continue
		}
		if grant {
			perms[name] = true
		} else {
			delete(perms, name)
		}
	}
	// Python: re.split(r"[\s,]+", flags) with Unicode \s.
	toks := strings.FieldsFunc(flags, func(r rune) bool { return r == ',' || pyfmt.IsSpace(r) })
	for _, tok := range toks {
		g := true
		nameTok := tok
		if strings.HasPrefix(tok, "-") && len(tok) > 1 {
			g = false
			nameTok = tok[1:]
		}
		if nameTok == "*" {
			for _, n := range allButImmune() {
				if g {
					perms[n] = true
				} else {
					delete(perms, n)
				}
			}
			continue
		}
		name, ok := byName[pyfmt.Lower(nameTok)]
		if !ok {
			unknown = append(unknown, tok)
			continue
		}
		if g {
			perms[name] = true
		} else {
			delete(perms, name)
		}
	}
	return perms, unknown
}

// CanonicalFlags is the shortest readable flags text granting exactly perms.
func CanonicalFlags(perms PermSet) string {
	all := true
	for _, n := range allButImmune() {
		if !perms[n] {
			all = false
			break
		}
	}
	if all {
		// "*" plus the extras it leaves out, in table order
		// (leveledit before immune), like admin_levels.py and the mod.
		out := []string{"*"}
		for _, n := range PermissionNames {
			if notInStar(n) && perms[n] {
				out = append(out, n)
			}
		}
		return strings.Join(out, " ")
	}
	var out []string
	for _, n := range PermissionNames {
		if perms[n] {
			out = append(out, n)
		}
	}
	return strings.Join(out, " ")
}

// LettersOf is the letter string for perms.
func LettersOf(perms PermSet) string {
	var b strings.Builder
	for _, p := range Permissions {
		if perms[p.Name] {
			b.WriteString(p.Letter)
		}
	}
	return b.String()
}

var greetingRE = regexp.MustCompile(`\[([nl])\]`)

// FormatGreeting fills [n] (player) and [l] (level name) like the mod.
func FormatGreeting(template, player, levelName string) string {
	return greetingRE.ReplaceAllStringFunc(template, func(m string) string {
		if m == "[n]" {
			return player
		}
		return levelName
	})
}

// ParseResult is ParseLevels' output.
type ParseResult struct {
	Levels         []Level
	Issues         []issues.Issue
	HasVersionLine bool
}

var sanitized = map[rune]bool{'"': true, ';': true, '\\': true}

func tr(template string, fields map[string]string) string {
	return pyfmt.MustFormat(i18n.T(template), fields)
}

// isASCIIDigits is re.fullmatch(r"\d+") — Unicode digits included,
// like Python; ParseInt converts them.
func isDigits(s string) bool {
	if s == "" {
		return false
	}
	for _, r := range s {
		if _, ok := pyfmt.DigitValue(r); !ok {
			return false
		}
	}
	return true
}

// ParseLevels parses a levels file. Never fails: like the mod, a broken
// line is reported and skipped.
func ParseLevels(text string) ParseResult {
	var levels []Level
	var out []issues.Issue
	var cur *Level
	curValid := false
	inSection := false
	firstLine := ""

	report := func(lineNo int, template, severity string, kw map[string]string) {
		out = append(out, issues.New(tr("line {line}: {message}", map[string]string{
			"line": fmt.Sprint(lineNo), "message": tr(template, kw),
		}), severity))
	}
	commit := func() {
		if cur != nil {
			if curValid {
				levels = append(levels, *cur)
			} else {
				report(cur.Line, "[level] without a valid 'level =' is dropped by the server", issues.Error, nil)
			}
		}
		cur = nil
	}

	for idx, raw := range pyfmt.Splitlines(text) {
		lineNo := idx + 1
		if lineNo == 1 {
			firstLine = pyfmt.Strip(raw)
		}
		if pyfmt.Len(raw) > LineMax {
			report(lineNo, "line longer than {max} characters; the server cuts it", issues.Error,
				map[string]string{"max": fmt.Sprint(LineMax)})
		}
		s := pyfmt.Strip(raw)
		if s == "" || strings.HasPrefix(s, "#") {
			continue
		}
		if strings.HasPrefix(s, "[") {
			commit()
			end := strings.Index(s, "]")
			if end < 0 {
				report(lineNo, "broken section header", issues.Error, nil)
				inSection = false
				continue
			}
			section := pyfmt.Lower(pyfmt.Strip(s[1:end]))
			inSection = true
			switch section {
			case "level":
				cur = &Level{Line: lineNo}
				curValid = false
			case "admin", "ban", "mute", "warn":
				report(lineNo, "[{section}] belongs in the admin database (vg_admin.db), not in the levels file",
					issues.Warning, map[string]string{"section": section})
			default:
				report(lineNo, "unknown section [{section}] is ignored", issues.Warning,
					map[string]string{"section": section})
			}
			continue
		}
		if !strings.Contains(s, "=") {
			report(lineNo, "line without '=' is ignored", issues.Warning, nil)
			continue
		}
		if !inSection {
			report(lineNo, "key outside of a section is ignored", issues.Warning, nil)
			continue
		}
		if cur == nil {
			continue
		}
		k, v, _ := strings.Cut(s, "=")
		key := pyfmt.Lower(pyfmt.Strip(k))
		val := pyfmt.Strip(v)
		switch key {
		case "level":
			ok := false
			if isDigits(val) {
				if n, okp := pyfmt.ParseInt(val); okp && n.Cmp(big.NewInt(LevelMax)) <= 0 {
					cur.Level = n.Int64()
					curValid = true
					ok = true
				}
			}
			if !ok {
				report(lineNo, "invalid level number '{value}' (0..{max})", issues.Error,
					map[string]string{"value": val, "max": fmt.Sprint(LevelMax)})
			}
		case "name":
			cur.Name = val
		case "greeting":
			cur.Greeting = val
		case "letters":
			cur.Letters = val
		case "flags":
			cur.Flags = val
		default:
			report(lineNo, "unknown key '{key}' is ignored", issues.Warning, map[string]string{"key": key})
		}
	}
	commit()
	return ParseResult{Levels: levels, Issues: out, HasVersionLine: firstLine == VersionLine}
}

// ValidateLevels checks a level list for what the mod would reject,
// cut or ignore.
func ValidateLevels(levels []Level) []issues.Issue {
	var out []issues.Issue
	where := func(l Level) string {
		if l.Line != 0 {
			return tr("level {level} (line {line})", map[string]string{"level": fmt.Sprint(l.Level), "line": fmt.Sprint(l.Line)})
		}
		return tr("level {level}", map[string]string{"level": fmt.Sprint(l.Level)})
	}
	add := func(l Level, template, severity string, kw map[string]string) {
		out = append(out, issues.New(where(l)+": "+tr(template, kw), severity))
	}
	if len(levels) > MaxLevels {
		out = append(out, issues.New(tr("{count} levels defined; the server loads at most {max}",
			map[string]string{"count": fmt.Sprint(len(levels)), "max": fmt.Sprint(MaxLevels)}), issues.Error))
	}
	seen := map[int64]bool{}
	for _, l := range levels {
		if l.Level < 0 || l.Level > LevelMax {
			add(l, "level number must be between 0 and {max}", issues.Error, map[string]string{"max": fmt.Sprint(LevelMax)})
		}
		if seen[l.Level] {
			add(l, "level number is used twice; the server keeps only the later one", issues.Error, nil)
		}
		seen[l.Level] = true
		if pyfmt.Strip(l.Name) == "" {
			add(l, "level has no name (shown by !levlist and !admintest)", issues.Warning, nil)
		}
		for _, kv := range []struct {
			key, val string
			limit    int
		}{{"name", l.Name, NameMax}, {"greeting", l.Greeting, GreetingMax}, {"letters", l.Letters, FlagsMax}, {"flags", l.Flags, FlagsMax}} {
			if pyfmt.Len(kv.val) > kv.limit {
				add(l, "{key} is longer than {max} characters; the server cuts it", issues.Error,
					map[string]string{"key": kv.key, "max": fmt.Sprint(kv.limit)})
			}
		}
		for _, kv := range []struct{ key, val string }{{"name", l.Name}, {"greeting", l.Greeting}} {
			set := map[rune]bool{}
			for _, c := range kv.val {
				if sanitized[c] || c < 0x20 || c == 0x7f {
					set[c] = true
				}
			}
			if len(set) > 0 {
				var bad []rune
				for c := range set {
					bad = append(bad, c)
				}
				sort.Slice(bad, func(i, j int) bool { return bad[i] < bad[j] })
				parts := make([]string, len(bad))
				for i, c := range bad {
					parts[i] = pyfmt.Repr(string(c))
				}
				add(l, "{key} contains characters the server replaces: {chars}", issues.Warning,
					map[string]string{"key": kv.key, "chars": strings.Join(parts, " ")})
			}
		}
		if _, unknown := ResolvePermissions(l.Letters, l.Flags); len(unknown) > 0 {
			add(l, "unknown permission(s): {tokens}", issues.Error, map[string]string{"tokens": strings.Join(unknown, " ")})
		}
	}
	if len(levels) > 0 && !seen[0] {
		out = append(out, issues.New(i18n.T("no level 0 defined: players without an admin record get no commands at all"), issues.Warning))
	}
	return out
}

// CheckFile parses text and validates the result; parse issues first,
// a missing version line as the very first (warning) issue.
func CheckFile(text string) ([]Level, []issues.Issue) {
	res := ParseLevels(text)
	var out []issues.Issue
	if !res.HasVersionLine {
		out = append(out, issues.New(tr("first line is not '{line}' (the server still loads the file)",
			map[string]string{"line": VersionLine}), issues.Warning))
	}
	out = append(out, res.Issues...)
	out = append(out, ValidateLevels(res.Levels)...)
	return res.Levels, out
}

// WriteLevels renders levels in the mod's file layout, sorted by number
// (stable, like Python's sorted). English only: the file is read by the
// server and shared between communities.
func WriteLevels(levels []Level) string {
	out := []string{
		VersionLine,
		"# VanguardMod admin levels (docs/ADMIN.md). Edit freely, then run",
		"# !readconfig or change the map. letters: one letter per permission;",
		"# flags: permission names. '*' = everything except immune and",
		"# leveledit, '-name' (or '-' before letters) removes. [n] in a",
		"# greeting is the player's name, [l] the level name. Permission",
		"# table: docs/ADMIN.md.",
		"# Written by the VanguardMod Config Builder.",
	}
	sorted := append([]Level(nil), levels...)
	sort.SliceStable(sorted, func(i, j int) bool { return sorted[i].Level < sorted[j].Level })
	for _, l := range sorted {
		out = append(out, "", "[level]",
			fmt.Sprintf("level = %d", l.Level),
			"name = "+l.Name,
			"greeting = "+l.Greeting,
			"letters = "+l.Letters,
			"flags = "+l.Flags)
	}
	return strings.Join(out, "\n") + "\n"
}
