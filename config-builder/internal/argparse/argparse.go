// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package argparse is a small, faithful port of the parts of Python
// 3.13's argparse that the config builder's CLI uses: options with zero
// or one argument, store_true, BooleanOptionalAction, choices, help and
// version actions, positionals, sub-commands, prefix abbreviations,
// "--opt=value", "-oVALUE", "--", and argparse's help/usage formatter
// (HelpFormatter + textwrap).
//
// Why port argparse instead of using the flag package: the Go CLI must
// print the same usage lines, error messages ("the following arguments
// are required: --profile, -o/--output", "invalid choice: 'fr' (choose
// from en, de)", "ambiguous option: ...") and help pages as the Python
// CLI, and accept the same spellings (Python accepts `--prof cup`).
// Scripts and the docs rely on both. The golden tests compare the
// output for COLUMNS=80 byte for byte; the reference is Python 3.13
// (earlier versions quote choices differently and lay out usage of
// "-o, --output PATH" differently).
//
// argparse's own phrases ("usage:", "options", "show this help message
// and exit", error texts) stay English in both implementations — they
// come from the Python stdlib, which the tool does not translate.
package argparse

import (
	"fmt"
	"io"
	"os"
	"regexp"
	"strconv"
	"strings"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// Kind of action.
type Kind int

// Action kinds.
const (
	Store      Kind = iota // one argument
	StoreTrue              // flag
	BoolOpt                // --x / --no-x (BooleanOptionalAction)
	Help                   // -h/--help
	Version                // --version
	SubParsers             // sub-command positional (nargs=PARSER)
)

// Action is one argument definition.
type Action struct {
	Kind     Kind
	Options  []string // empty for positionals
	Dest     string
	Metavar  string
	Help     string
	Choices  []string
	Required bool
	// Default is stored in the namespace when the action is not seen;
	// nil means "no default" (Python None), Suppress means "leave unset".
	Default any
	// IsPath converts the argument like type=Path (str(Path(x))).
	IsPath bool
	// VersionText for Kind == Version ("%(prog)s" is replaced).
	VersionText string
	// sub-commands
	subs []*subChoice
}

type subChoice struct {
	name   string
	help   string
	parser *Parser
}

// Suppress is argparse.SUPPRESS as a default value.
var Suppress = &struct{ s string }{"==SUPPRESS=="}

// Parser is an argument parser.
type Parser struct {
	Prog        string
	Description string
	actions     []*Action
	optMap      map[string]*Action
	optOrder    []string
	// Width overrides the terminal width (columns - 2) for tests.
	Width int
	// Out / Err receive help and errors.
	Out, Err io.Writer
}

// Namespace holds parse results.
type Namespace map[string]any

// Exit is returned (panicked internally) when the parser wants to exit
// (help, version, error).
type Exit struct{ Code int }

// NewParser creates a parser with -h/--help, like ArgumentParser.
func NewParser(prog, description string, out, errw io.Writer) *Parser {
	p := &Parser{Prog: prog, Description: description, optMap: map[string]*Action{}, Out: out, Err: errw}
	p.Add(&Action{Kind: Help, Options: []string{"-h", "--help"}, Dest: "help",
		Help: "show this help message and exit", Default: Suppress})
	return p
}

// Add registers an action (parents are added by calling Add with the
// same definition; actions are copied so parsers do not share state).
func (p *Parser) Add(a *Action) *Action {
	c := *a
	p.actions = append(p.actions, &c)
	for _, o := range c.Options {
		if _, dup := p.optMap[o]; !dup {
			p.optOrder = append(p.optOrder, o)
		}
		p.optMap[o] = &c
	}
	return &c
}

// AddSubParser adds a sub-command to a SubParsers action and returns
// its parser (prog = "<parent prog> <name>").
func (p *Parser) AddSubParser(sub *Action, name, help, description string) *Parser {
	sp := NewParser(p.Prog+" "+name, description, p.Out, p.Err)
	sp.Width = p.Width
	sub.subs = append(sub.subs, &subChoice{name: name, help: help, parser: sp})
	return sp
}

func (p *Parser) width() int {
	if p.Width > 0 {
		return p.Width
	}
	return TerminalColumns() - 2
}

// TerminalColumns is shutil.get_terminal_size().columns: COLUMNS if it
// is a positive integer, else the terminal width of stdout, else 80.
func TerminalColumns() int {
	if c, err := strconv.Atoi(os.Getenv("COLUMNS")); err == nil && c > 0 {
		return c
	}
	if c := terminalWidth(); c > 0 {
		return c
	}
	return 80
}

func (p *Parser) positionals() []*Action {
	var out []*Action
	for _, a := range p.actions {
		if len(a.Options) == 0 {
			out = append(out, a)
		}
	}
	return out
}

func (p *Parser) optionals() []*Action {
	var out []*Action
	for _, a := range p.actions {
		if len(a.Options) > 0 {
			out = append(out, a)
		}
	}
	return out
}

func (a *Action) nargs0() bool {
	return a.Kind == StoreTrue || a.Kind == BoolOpt || a.Kind == Help || a.Kind == Version
}

// actionName is _get_action_name.
func actionName(a *Action) string {
	if a == nil {
		return ""
	}
	if len(a.Options) > 0 {
		return strings.Join(a.Options, "/")
	}
	if a.Metavar != "" {
		return a.Metavar
	}
	return a.Dest
}

type argError struct {
	action *Action
	msg    string
}

func (e *argError) Error() string {
	if e.action == nil {
		return e.msg
	}
	return "argument " + actionName(e.action) + ": " + e.msg
}

// Parse is parse_args: errors print usage + "prog: error: ..." to Err
// and return Exit{2}; help/version return Exit{0}.
func (p *Parser) Parse(args []string) (ns Namespace, exit *Exit) {
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(*Exit); ok {
				ns, exit = nil, e
				return
			}
			panic(r)
		}
	}()
	ns, extras := p.parseKnownArgs(args, nil)
	if len(extras) > 0 {
		p.fail("unrecognized arguments: " + strings.Join(extras, " "))
	}
	return ns, nil
}

// ParseKnownLang is the CLI's pre-parse of --lang (parse_known_args of
// a parser that only knows --lang). It never fails.
func ParseKnownLang(args []string) (value string, ok bool) {
	p := &Parser{Prog: "pre", optMap: map[string]*Action{}, Out: io.Discard, Err: io.Discard}
	p.Add(&Action{Kind: Store, Options: []string{"--lang"}, Dest: "lang"})
	var ns Namespace
	func() {
		defer func() { _ = recover() }()
		ns, _ = p.parseKnownArgs(args, nil)
	}()
	if v, found := ns["lang"].(string); found {
		return v, true
	}
	return "", false
}

func (p *Parser) fail(msg string) {
	fmt.Fprint(p.Err, p.FormatUsage())
	fmt.Fprintf(p.Err, "%s: error: %s\n", p.Prog, msg)
	panic(&Exit{Code: 2})
}

type optTuple struct {
	action   *Action
	optStr   string
	sep      *string
	explicit *string
}

func strp(s string) *string { return &s }

var negNumber = regexp.MustCompile(`^-\d+$|^-\d*\.\d+$`)

func (p *Parser) parseOptional(arg string) []optTuple {
	if arg == "" || arg[0] != '-' {
		return nil
	}
	if a, ok := p.optMap[arg]; ok {
		return []optTuple{{a, arg, nil, nil}}
	}
	if len([]rune(arg)) == 1 {
		return nil
	}
	if o, e, found := strings.Cut(arg, "="); found {
		if a, ok := p.optMap[o]; ok {
			return []optTuple{{a, o, strp("="), strp(e)}}
		}
	}
	if t := p.optionTuples(arg); len(t) > 0 {
		return t
	}
	if negNumber.MatchString(arg) {
		return nil // no option looks like a negative number here
	}
	if strings.Contains(arg, " ") {
		return nil
	}
	return []optTuple{{nil, arg, nil, nil}}
}

func (p *Parser) optionTuples(arg string) []optTuple {
	var out []optTuple
	rs := []rune(arg)
	prefix, explicit, found := strings.Cut(arg, "=")
	var sep, exp *string
	if found {
		sep, exp = strp("="), strp(explicit)
	}
	if rs[1] == '-' {
		for _, o := range p.optOrder {
			if strings.HasPrefix(o, prefix) {
				out = append(out, optTuple{p.optMap[o], o, sep, exp})
			}
		}
		return out
	}
	short := string(rs[:2])
	shortExp := string(rs[2:])
	for _, o := range p.optOrder {
		if o == short {
			out = append(out, optTuple{p.optMap[o], o, strp(""), strp(shortExp)})
		} else if strings.HasPrefix(o, prefix) {
			out = append(out, optTuple{p.optMap[o], o, sep, exp})
		}
	}
	return out
}

func nargsPattern(a *Action) string {
	if len(a.Options) > 0 {
		if a.nargs0() {
			return `^([AO]{0})`
		}
		return `^([A])`
	}
	if a.Kind == SubParsers {
		return `^(-*A[-AO]*)`
	}
	return `^(-*A-*)`
}

func (p *Parser) matchArgument(a *Action, pattern string) int {
	m := regexp.MustCompile(nargsPattern(a)).FindStringSubmatch(pattern)
	if m == nil {
		panic(&argError{a, "expected one argument"})
	}
	return len(m[1])
}

func (p *Parser) matchPartial(actions []*Action, pattern string) []int {
	for i := len(actions); i > 0; i-- {
		var pat strings.Builder
		for _, a := range actions[:i] {
			pat.WriteString(strings.TrimPrefix(nargsPattern(a), "^"))
		}
		re := regexp.MustCompile("^" + pat.String())
		m := re.FindStringSubmatchIndex(pattern)
		if m != nil {
			var res []int
			for g := 1; g*2 < len(m); g++ {
				res = append(res, m[2*g+1]-m[2*g])
			}
			end := m[1]
			if end < len(pattern) && pattern[end] == 'O' {
				for len(res) > 0 && res[len(res)-1] == 0 {
					res = res[:len(res)-1]
				}
			}
			return res
		}
	}
	return nil
}

func (p *Parser) parseKnownArgs(args []string, ns Namespace) (Namespace, []string) {
	if ns == nil {
		ns = Namespace{}
	}
	for _, a := range p.actions {
		if a.Default == Suppress {
			continue
		}
		if _, ok := ns[a.Dest]; !ok {
			ns[a.Dest] = a.Default
		}
	}
	var err error
	var extras []string
	func() {
		defer func() {
			if r := recover(); r != nil {
				if ae, ok := r.(*argError); ok {
					err = ae
					return
				}
				panic(r)
			}
		}()
		extras = p.doParse(args, ns)
	}()
	if err != nil {
		p.fail(err.Error())
	}
	if u, ok := ns["\x00unrecognized"].([]string); ok {
		extras = append(extras, u...)
		delete(ns, "\x00unrecognized")
	}
	return ns, extras
}

func (p *Parser) doParse(args []string, ns Namespace) []string {
	optIdx := map[int][]optTuple{}
	var pat strings.Builder
	for i := 0; i < len(args); i++ {
		if args[i] == "--" {
			pat.WriteByte('-')
			for i++; i < len(args); i++ {
				pat.WriteByte('A')
			}
			break
		}
		if t := p.parseOptional(args[i]); t != nil {
			optIdx[i] = t
			pat.WriteByte('O')
		} else {
			pat.WriteByte('A')
		}
	}
	pattern := pat.String()
	seen := map[*Action]bool{}

	takeAction := func(a *Action, argStrs []string, optStr string) {
		seen[a] = true
		switch a.Kind {
		case Help:
			p.PrintHelp()
			panic(&Exit{Code: 0})
		case Version:
			// format_help strips surrounding newlines and adds one.
			fmt.Fprint(p.Out, strings.Trim(p.formatText(strings.ReplaceAll(a.VersionText, "%(prog)s", p.Prog)), "\n")+"\n")
			panic(&Exit{Code: 0})
		case StoreTrue:
			ns[a.Dest] = true
		case BoolOpt:
			ns[a.Dest] = !strings.HasPrefix(optStr, "--no-")
		case Store:
			v := argStrs[0]
			if a.IsPath {
				v = pyfmt.PathStr(v)
			}
			if a.Choices != nil && !contains(a.Choices, v) {
				panic(&argError{a, fmt.Sprintf("invalid choice: %s (choose from %s)", pyfmt.Repr(v), strings.Join(a.Choices, ", "))})
			}
			ns[a.Dest] = v
		case SubParsers:
			name := argStrs[0]
			var names []string
			var chosen *subChoice
			for _, s := range a.subs {
				names = append(names, s.name)
				if s.name == name {
					chosen = s
				}
			}
			if chosen == nil {
				panic(&argError{a, fmt.Sprintf("invalid choice: %s (choose from %s)", pyfmt.Repr(name), strings.Join(names, ", "))})
			}
			ns[a.Dest] = name
			subNS, rest := chosen.parser.parseKnownArgs(argStrs[1:], nil)
			for k, v := range subNS {
				ns[k] = v
			}
			if len(rest) > 0 {
				u, _ := ns["\x00unrecognized"].([]string)
				ns["\x00unrecognized"] = append(u, rest...)
			}
		}
	}

	var extras []string
	positionals := p.positionals()

	consumeOptional := func(start int) int {
		tuples := optIdx[start]
		if len(tuples) > 1 {
			var names []string
			for _, t := range tuples {
				names = append(names, t.optStr)
			}
			panic(&argError{nil, fmt.Sprintf("ambiguous option: %s could match %s", args[start], strings.Join(names, ", "))})
		}
		t := tuples[0]
		a, optStr, sep, explicit := t.action, t.optStr, t.sep, t.explicit
		type at struct {
			a    *Action
			args []string
			opt  string
		}
		var todo []at
		var stop int
		for {
			if a == nil {
				extras = append(extras, args[start])
				return start + 1
			}
			if explicit != nil {
				count := 1
				if a.nargs0() {
					count = 0
				}
				optRunes := []rune(optStr)
				if count == 0 && optRunes[1] != '-' && *explicit != "" {
					if (sep != nil && *sep != "") || strings.HasPrefix(*explicit, "-") {
						panic(&argError{a, "ignored explicit argument " + pyfmt.Repr(*explicit)})
					}
					todo = append(todo, at{a, nil, optStr})
					er := []rune(*explicit)
					optStr = "-" + string(er[0])
					if na, ok := p.optMap[optStr]; ok {
						a = na
						rest := string(er[1:])
						switch {
						case rest == "":
							sep, explicit = nil, nil
						case rest[0] == '=':
							sep, explicit = strp("="), strp(rest[1:])
						default:
							sep, explicit = strp(""), strp(rest)
						}
					} else {
						extras = append(extras, "-"+*explicit)
						stop = start + 1
						break
					}
				} else if count == 1 {
					stop = start + 1
					todo = append(todo, at{a, []string{*explicit}, optStr})
					break
				} else {
					panic(&argError{a, "ignored explicit argument " + pyfmt.Repr(*explicit)})
				}
			} else {
				s := start + 1
				n := p.matchArgument(a, pattern[s:])
				stop = s + n
				todo = append(todo, at{a, args[s:stop], optStr})
				break
			}
		}
		for _, x := range todo {
			takeAction(x.a, x.args, x.opt)
		}
		return stop
	}

	consumePositionals := func(start int) int {
		counts := p.matchPartial(positionals, pattern[start:])
		for i, n := range counts {
			a := positionals[i]
			argStrs := append([]string(nil), args[start:start+n]...)
			if a.Kind == SubParsers {
				if pattern[start] == '-' {
					argStrs = argStrs[1:]
				}
			} else if strings.Contains(pattern[start:start+n], "-") {
				argStrs = removeFirst(argStrs, "--")
			}
			start += n
			takeAction(a, argStrs, "")
		}
		positionals = positionals[len(counts):]
		return start
	}

	maxOpt := -1
	for i := range optIdx {
		if i > maxOpt {
			maxOpt = i
		}
	}
	start := 0
	for start <= maxOpt {
		next := start
		for next <= maxOpt {
			if _, ok := optIdx[next]; ok {
				break
			}
			next++
		}
		if start != next {
			end := consumePositionals(start)
			if end > start {
				start = end
				continue
			}
			start = end
		}
		if _, ok := optIdx[start]; !ok {
			extras = append(extras, args[start:next]...)
			start = next
		}
		start = consumeOptional(start)
	}
	stop := consumePositionals(start)
	extras = append(extras, args[stop:]...)

	var required []string
	for _, a := range p.actions {
		if !seen[a] && (a.Required || (len(a.Options) == 0 && a.Kind != SubParsers)) {
			required = append(required, actionName(a))
		}
	}
	if len(required) > 0 {
		panic(&argError{nil, "the following arguments are required: " + strings.Join(required, ", ")})
	}
	return extras
}

func contains(xs []string, s string) bool {
	for _, x := range xs {
		if x == s {
			return true
		}
	}
	return false
}

func removeFirst(xs []string, s string) []string {
	for i, x := range xs {
		if x == s {
			return append(xs[:i:i], xs[i+1:]...)
		}
	}
	return xs
}
