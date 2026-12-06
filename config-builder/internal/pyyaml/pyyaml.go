// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package pyyaml loads YAML into an ordered tree typed the way PyYAML's
// safe loader (what the Python implementation uses) would type it.
//
// Why not decode with yaml.v3 directly: yaml.v3 implements YAML 1.2
// typing, PyYAML implements YAML 1.1. They disagree on plain scalars
// that matter for a game config: PyYAML reads `yes`/`no`/`on`/`off` as
// booleans, `1e3` (no dot) as a *string*, `010` as octal 8, `1_000` as
// 1000 and `1:30` as the sexagesimal 90. A profile value typed
// differently would be written differently into the cfg ("True" vs
// "yes"), so yaml.v3 is only used as the parser (yaml.Node keeps order,
// style and line numbers) and every plain scalar is re-resolved here
// with PyYAML's regular expressions and constructors.
package pyyaml

import (
	"errors"
	"fmt"
	"math"
	"math/big"
	"regexp"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"

	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Kind of a Node.
type Kind int

// Node kinds: a mapping, a sequence or a scalar.
const (
	Scalar Kind = iota
	Map
	Seq
)

// Pair is one mapping entry; keys are scalars (usually str).
type Pair struct {
	Key   value.Value
	Value *Node
}

// Node is a loaded YAML node. Mappings keep the document order and
// follow PyYAML for duplicate keys: the last value wins, at the
// position of the first occurrence (that is what building a dict does).
type Node struct {
	Kind   Kind
	Scalar value.Value
	Pairs  []Pair
	Items  []*Node
	Line   int
}

// Get returns the value of a str key in a mapping node.
func (n *Node) Get(key string) (*Node, bool) {
	if n == nil || n.Kind != Map {
		return nil, false
	}
	for _, p := range n.Pairs {
		if p.Key.Kind() == value.KindStr && p.Key.AsStr() == key {
			return p.Value, true
		}
	}
	return nil, false
}

// TypeName is Python's type(x).__name__ of what PyYAML would build for
// this node ("dict", "list", "str", "int", ...), used in error messages
// such as "root must be a mapping, got list".
func (n *Node) TypeName() string {
	if n == nil {
		return "NoneType"
	}
	switch n.Kind {
	case Map:
		return "dict"
	case Seq:
		return "list"
	}
	switch n.Scalar.Kind() {
	case value.KindBool:
		return "bool"
	case value.KindInt:
		return "int"
	case value.KindFloat:
		return "float"
	case value.KindStr:
		return "str"
	}
	return "NoneType"
}

// Load parses one YAML document. An empty document yields nil (PyYAML
// returns None for it).
func Load(text []byte) (*Node, error) {
	var doc yaml.Node
	if err := yaml.Unmarshal(text, &doc); err != nil {
		return nil, err
	}
	if doc.Kind == 0 || len(doc.Content) == 0 {
		return nil, nil
	}
	return convert(doc.Content[0], 0)
}

// maxDepth guards against alias bombs / runaway recursion.
const maxDepth = 200

func convert(n *yaml.Node, depth int) (*Node, error) {
	if depth > maxDepth {
		return nil, errors.New("YAML nesting too deep")
	}
	switch n.Kind {
	case yaml.AliasNode:
		return convert(n.Alias, depth+1)
	case yaml.DocumentNode:
		if len(n.Content) == 0 {
			return nil, nil
		}
		return convert(n.Content[0], depth+1)
	case yaml.SequenceNode:
		out := &Node{Kind: Seq, Line: n.Line}
		for _, c := range n.Content {
			cn, err := convert(c, depth+1)
			if err != nil {
				return nil, err
			}
			out.Items = append(out.Items, cn)
		}
		return out, nil
	case yaml.MappingNode:
		out := &Node{Kind: Map, Line: n.Line}
		for i := 0; i+1 < len(n.Content); i += 2 {
			kn, vn := n.Content[i], n.Content[i+1]
			// YAML 1.1 merge key ("<<: *base"), supported by PyYAML's
			// SafeLoader: entries of the merged mapping(s) are added
			// unless the mapping sets them itself.
			if kn.Kind == yaml.ScalarNode && kn.Value == "<<" && kn.Style&(yaml.SingleQuotedStyle|yaml.DoubleQuotedStyle) == 0 {
				merged, err := convert(vn, depth+1)
				if err != nil {
					return nil, err
				}
				var sources []*Node
				switch {
				case merged != nil && merged.Kind == Map:
					sources = []*Node{merged}
				case merged != nil && merged.Kind == Seq:
					sources = merged.Items
				default:
					return nil, fmt.Errorf("line %d: expected a mapping or list of mappings for merging", kn.Line)
				}
				for _, src := range sources {
					if src == nil || src.Kind != Map {
						return nil, fmt.Errorf("line %d: expected a mapping for merging", kn.Line)
					}
					for _, p := range src.Pairs {
						if !hasKey(out, p.Key) {
							out.Pairs = append(out.Pairs, p)
						}
					}
				}
				continue
			}
			kc, err := convert(kn, depth+1)
			if err != nil {
				return nil, err
			}
			if kc == nil || kc.Kind != Scalar {
				return nil, fmt.Errorf("line %d: unhashable mapping key", kn.Line)
			}
			vc, err := convert(vn, depth+1)
			if err != nil {
				return nil, err
			}
			setPair(out, kc.Scalar, vc)
		}
		return out, nil
	case yaml.ScalarNode:
		v, err := resolveScalar(n)
		if err != nil {
			return nil, err
		}
		if v.IsNone() {
			// A null value is represented as a nil child so callers can
			// tell "key: (nothing)" from a missing key via Get.
			return &Node{Kind: Scalar, Scalar: v, Line: n.Line}, nil
		}
		return &Node{Kind: Scalar, Scalar: v, Line: n.Line}, nil
	}
	return nil, fmt.Errorf("line %d: unsupported YAML node", n.Line)
}

func hasKey(m *Node, k value.Value) bool {
	for _, p := range m.Pairs {
		if keyEqual(p.Key, k) {
			return true
		}
	}
	return false
}

// keyEqual mirrors dict key identity: Python hashes 1, 1.0 and True to
// the same key; str only matches str.
func keyEqual(a, b value.Value) bool { return a.Equal(b) }

func setPair(m *Node, k value.Value, v *Node) {
	for i, p := range m.Pairs {
		if keyEqual(p.Key, k) {
			m.Pairs[i].Value = v
			return
		}
	}
	m.Pairs = append(m.Pairs, Pair{Key: k, Value: v})
}

// PyYAML 1.1 implicit resolvers (yaml/resolver.py), applied to plain
// (unquoted, untagged) scalars only — quoted scalars are always str.
var (
	reBool  = regexp.MustCompile(`^(?:yes|Yes|YES|no|No|NO|true|True|TRUE|false|False|FALSE|on|On|ON|off|Off|OFF)$`)
	reInt   = regexp.MustCompile(`^(?:[-+]?0b[0-1_]+|[-+]?0[0-7_]+|[-+]?(?:0|[1-9][0-9_]*)|[-+]?0x[0-9a-fA-F_]+|[-+]?[1-9][0-9_]*(?::[0-5]?[0-9])+)$`)
	reFloat = regexp.MustCompile(`^(?:[-+]?(?:[0-9][0-9_]*)\.[0-9_]*(?:[eE][-+][0-9]+)?|\.[0-9][0-9_]*(?:[eE][-+][0-9]+)?|[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+\.[0-9_]*|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$`)
	reNull  = regexp.MustCompile(`^(?:~|null|Null|NULL|)$`)
	reTime  = regexp.MustCompile(`^(?:[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]|[0-9][0-9][0-9][0-9]-[0-9][0-9]?-[0-9][0-9]?(?:[Tt]|[ \t]+)[0-9][0-9]?:[0-9][0-9]:[0-9][0-9](?:\.[0-9]*)?(?:[ \t]*(?:Z|[-+][0-9][0-9]?(?::[0-9][0-9])?))?)$`)
)

func resolveScalar(n *yaml.Node) (value.Value, error) {
	tagged := n.Style&yaml.TaggedStyle != 0
	quoted := n.Style&(yaml.SingleQuotedStyle|yaml.DoubleQuotedStyle|yaml.LiteralStyle|yaml.FoldedStyle) != 0
	if tagged {
		switch n.Tag {
		case "!!str", "tag:yaml.org,2002:str":
			return value.Str(n.Value), nil
		case "!!int", "tag:yaml.org,2002:int":
			return constructInt(n.Value)
		case "!!float", "tag:yaml.org,2002:float":
			return constructFloat(n.Value)
		case "!!bool", "tag:yaml.org,2002:bool":
			return constructBool(n.Value)
		case "!!null", "tag:yaml.org,2002:null":
			return value.None(), nil
		}
		return value.Value{}, fmt.Errorf("line %d: unsupported tag %s", n.Line, n.Tag)
	}
	if quoted {
		return value.Str(n.Value), nil
	}
	s := n.Value
	switch {
	case reNull.MatchString(s):
		return value.None(), nil
	case reBool.MatchString(s):
		return constructBool(s)
	case reInt.MatchString(s):
		return constructInt(s)
	case reFloat.MatchString(s):
		return constructFloat(s)
	case reTime.MatchString(s):
		// PyYAML would build a datetime/date object; nothing in the
		// config builder accepts one, so refuse it clearly instead of
		// guessing a string form.
		return value.Value{}, fmt.Errorf("line %d: timestamps are not supported: %s", n.Line, s)
	}
	return value.Str(s), nil
}

func constructBool(s string) (value.Value, error) {
	switch strings.ToLower(s) {
	case "yes", "true", "on":
		return value.Bool(true), nil
	case "no", "false", "off":
		return value.Bool(false), nil
	}
	return value.Value{}, fmt.Errorf("invalid bool %q", s)
}

// constructInt is PyYAML's SafeConstructor.construct_yaml_int.
func constructInt(s string) (value.Value, error) {
	v := strings.ReplaceAll(s, "_", "")
	sign := int64(1)
	if v != "" && (v[0] == '-' || v[0] == '+') {
		if v[0] == '-' {
			sign = -1
		}
		v = v[1:]
	}
	n := new(big.Int)
	var ok bool
	switch {
	case v == "0":
		return value.Int(0), nil
	case strings.HasPrefix(v, "0b"):
		_, ok = n.SetString(v[2:], 2)
	case strings.HasPrefix(v, "0x"):
		_, ok = n.SetString(v[2:], 16)
	case strings.HasPrefix(v, "0"):
		_, ok = n.SetString(v[1:], 8)
	case strings.Contains(v, ":"):
		digits := strings.Split(v, ":")
		base := big.NewInt(1)
		ok = true
		for i := len(digits) - 1; i >= 0; i-- {
			d, err := strconv.ParseInt(digits[i], 10, 64)
			if err != nil {
				ok = false
				break
			}
			n.Add(n, new(big.Int).Mul(big.NewInt(d), base))
			base.Mul(base, big.NewInt(60))
		}
	default:
		_, ok = n.SetString(v, 10)
	}
	if !ok {
		return value.Value{}, fmt.Errorf("invalid int %q", s)
	}
	n.Mul(n, big.NewInt(sign))
	return value.BigInt(n), nil
}

// constructFloat is PyYAML's SafeConstructor.construct_yaml_float.
func constructFloat(s string) (value.Value, error) {
	v := strings.ToLower(strings.ReplaceAll(s, "_", ""))
	sign := 1.0
	if v != "" && (v[0] == '-' || v[0] == '+') {
		if v[0] == '-' {
			sign = -1
		}
		v = v[1:]
	}
	switch {
	case v == ".inf":
		return value.Float(sign * math.Inf(1)), nil
	case v == ".nan":
		return value.Float(math.NaN()), nil
	case strings.Contains(v, ":"):
		parts := strings.Split(v, ":")
		total, base := 0.0, 1.0
		for i := len(parts) - 1; i >= 0; i-- {
			f, err := strconv.ParseFloat(parts[i], 64)
			if err != nil {
				return value.Value{}, fmt.Errorf("invalid float %q", s)
			}
			total += f * base
			base *= 60
		}
		return value.Float(sign * total), nil
	}
	f, err := strconv.ParseFloat(v, 64)
	if err != nil {
		if ne, ok := err.(*strconv.NumError); !ok || ne.Err != strconv.ErrRange {
			return value.Value{}, fmt.Errorf("invalid float %q", s)
		}
	}
	return value.Float(sign * f), nil
}
