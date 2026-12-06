// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package profiles loads and resolves profile templates — the Go port
// of core/profiles.py (format: docs/PROFILE_FORMAT.md).
//
// Base profiles (no `extends`) carry `values:`, concrete profiles carry
// `extends:` + `overrides:`. Files whose stem starts with "_" are
// abstract bases, hidden from ListNames. Resolve walks the chain (max
// depth 4, cycle detection) and merges root-to-leaf, last write wins.
// Values keep their YAML (PyYAML) types, because str() of them is what
// the generated cfg contains.
package profiles

import (
	"errors"
	"fmt"
	"io/fs"
	"path"
	"sort"
	"strings"
	"sync"

	"github.com/vanguardmod/server-tools/config-builder/internal/catalog"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyyaml"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
	data "github.com/vanguardmod/server-tools/config-builder/src/vanguard_config_builder/data"
)

// MaxInheritanceDepth caps an extends chain.
const MaxInheritanceDepth = 4

// ErrProfile is wrapped by every profile error (Python ProfileError).
var ErrProfile = errors.New("profile error")

// Error is a user-facing profile error; Error() is Python's str(exc).
type Error struct{ Msg string }

func (e *Error) Error() string { return e.Msg }

// Unwrap makes errors.Is(err, ErrProfile) work.
func (e *Error) Unwrap() error { return ErrProfile }

func perr(format string, a ...any) error { return &Error{fmt.Sprintf(format, a...)} }

// Profile is one raw, unresolved profile file.
type Profile struct {
	ProfileName string
	Description string
	Extends     string // "" = base profile
	HasExtends  bool
	Values      *value.Values // base profiles
	Overrides   *value.Values // concrete profiles
}

// Payload returns whichever of Values/Overrides is in use.
func (p *Profile) Payload() *value.Values {
	if p.HasExtends {
		return p.Overrides
	}
	return p.Values
}

// Resolved is a profile after merging its chain.
type Resolved struct {
	Name        string // file stem, e.g. "cup" (CLI --profile key)
	ProfileName string // human label, e.g. "Cup / Tournament"
	Description string
	Values      *value.Values
	Chain       []string // leaf to root, e.g. [cup _base]
}

// Set is a loaded set of profiles keyed by file stem.
type Set struct {
	profiles map[string]*Profile
}

// NewSet wraps already-parsed profiles (tests, GUI-loaded files).
func NewSet(p map[string]*Profile) *Set { return &Set{profiles: p} }

// Has reports whether stem is loaded.
func (s *Set) Has(stem string) bool { _, ok := s.profiles[stem]; return ok }

// Get returns the raw profile for stem.
func (s *Set) Get(stem string) (*Profile, bool) { p, ok := s.profiles[stem]; return p, ok }

// Len is the number of loaded files (bases included).
func (s *Set) Len() int { return len(s.profiles) }

// ListNames returns the user-visible stems, sorted (Python sorts str by
// code point; Go byte order on UTF-8 is the same order).
func (s *Set) ListNames() []string {
	var out []string
	for stem := range s.profiles {
		if !strings.HasPrefix(stem, "_") {
			out = append(out, stem)
		}
	}
	sort.Strings(out)
	return out
}

// Resolve merges the chain of name. With db != nil every resulting
// cvar must exist in it (a typo in a profile fails instead of silently
// producing an unknown-cvar line).
func (s *Set) Resolve(name string, db *catalog.DB) (*Resolved, error) {
	if _, ok := s.profiles[name]; !ok {
		return nil, perr("unknown profile: %s", pyfmt.Repr(name))
	}
	chain, err := s.buildChain(name)
	if err != nil {
		return nil, err
	}
	merged := value.NewValues()
	for i := len(chain) - 1; i >= 0; i-- {
		merged.Update(s.profiles[chain[i]].Payload())
	}
	if db != nil {
		var unknown []string
		for _, k := range merged.Keys() {
			if _, ok := db.Lookup(k); !ok {
				unknown = append(unknown, k)
			}
		}
		if len(unknown) > 0 {
			sort.Strings(unknown)
			return nil, perr("profile %s references unknown cvar(s): %s", pyfmt.Repr(name), pyfmt.ReprList(unknown))
		}
	}
	leaf := s.profiles[name]
	return &Resolved{Name: name, ProfileName: leaf.ProfileName, Description: leaf.Description,
		Values: merged, Chain: chain}, nil
}

func (s *Set) buildChain(name string) ([]string, error) {
	var chain []string
	seen := map[string]bool{}
	current, has := name, true
	for has {
		if seen[current] {
			return nil, perr("circular inheritance: %s", strings.Join(append(chain, current), " -> "))
		}
		p, ok := s.profiles[current]
		if !ok {
			if len(chain) > 0 {
				return nil, perr("profile %s extends unknown profile %s", pyfmt.Repr(chain[len(chain)-1]), pyfmt.Repr(current))
			}
			return nil, perr("unknown profile: %s", pyfmt.Repr(current))
		}
		seen[current] = true
		chain = append(chain, current)
		if len(chain) > MaxInheritanceDepth {
			return nil, perr("inheritance depth exceeds %d: %s", MaxInheritanceDepth, strings.Join(chain, " -> "))
		}
		current, has = p.Extends, p.HasExtends
	}
	return chain, nil
}

var (
	bundledOnce sync.Once
	bundledSet  *Set
	bundledErr  error
)

// Bundled returns the embedded profiles, loaded once.
func Bundled() (*Set, error) {
	bundledOnce.Do(func() {
		bundledSet, bundledErr = LoadFS(data.FS, "profiles")
	})
	return bundledSet, bundledErr
}

// LoadFS reads every *.yaml in dir of fsys, in sorted order like
// Python's sorted(glob("*.yaml")).
func LoadFS(fsys fs.FS, dir string) (*Set, error) {
	entries, err := fs.ReadDir(fsys, dir)
	if err != nil {
		return nil, perr("profiles directory not found: %s", dir)
	}
	var names []string
	for _, e := range entries {
		if !e.IsDir() && strings.HasSuffix(e.Name(), ".yaml") {
			names = append(names, e.Name())
		}
	}
	sort.Strings(names)
	set := &Set{profiles: map[string]*Profile{}}
	for _, fname := range names {
		raw, err := fs.ReadFile(fsys, path.Join(dir, fname))
		if err != nil {
			return nil, perr("profile %s is not valid YAML: %v", fname, err)
		}
		p, err := ParseProfile(fname, raw)
		if err != nil {
			return nil, err
		}
		set.profiles[strings.TrimSuffix(fname, ".yaml")] = p
	}
	return set, nil
}

// ParseProfile validates one profile file (fname is used in messages).
func ParseProfile(fname string, raw []byte) (*Profile, error) {
	doc, err := pyyaml.Load(raw)
	if err != nil {
		return nil, perr("profile %s is not valid YAML: %v", fname, err)
	}
	if doc == nil || doc.Kind != pyyaml.Map {
		return nil, perr("profile %s root must be a mapping, got %s", fname, doc.TypeName())
	}
	fail := func(detail string) error {
		return perr("profile %s failed schema validation:\n%s", fname, detail)
	}
	p := &Profile{Values: value.NewValues(), Overrides: value.NewValues()}
	hasName := false
	for _, pair := range doc.Pairs {
		if pair.Key.Kind() != value.KindStr {
			return nil, fail(fmt.Sprintf("%s: Extra inputs are not permitted", pair.Key.Repr()))
		}
		key := pair.Key.AsStr()
		n := pair.Value
		isStr := n != nil && n.Kind == pyyaml.Scalar && n.Scalar.Kind() == value.KindStr
		isNull := n != nil && n.Kind == pyyaml.Scalar && n.Scalar.IsNone()
		switch key {
		case "profile_name":
			if !isStr {
				return nil, fail("profile_name: Input should be a valid string")
			}
			p.ProfileName, hasName = n.Scalar.AsStr(), true
		case "description":
			if !isStr {
				return nil, fail("description: Input should be a valid string")
			}
			p.Description = n.Scalar.AsStr()
		case "extends":
			if isNull {
				p.HasExtends = false
				continue
			}
			if !isStr {
				return nil, fail("extends: Input should be a valid string")
			}
			p.Extends, p.HasExtends = n.Scalar.AsStr(), true
		case "values", "overrides":
			if n == nil || n.Kind != pyyaml.Map {
				return nil, fail(key + ": Input should be a valid dictionary")
			}
			target := p.Values
			if key == "overrides" {
				target = p.Overrides
			}
			for _, vp := range n.Pairs {
				if vp.Key.Kind() != value.KindStr {
					return nil, fail(fmt.Sprintf("%s.%s: Input should be a valid string", key, vp.Key.Repr()))
				}
				if vp.Value == nil || vp.Value.Kind != pyyaml.Scalar {
					// Python keeps lists/dicts (dict[str, Any]) and
					// would write their repr into the cfg; no profile
					// does that, the Go port refuses it explicitly.
					return nil, fail(fmt.Sprintf("%s.%s: only scalar values are supported", key, vp.Key.AsStr()))
				}
				target.Set(vp.Key.AsStr(), vp.Value.Scalar)
			}
		default:
			return nil, fail(key + ": Extra inputs are not permitted")
		}
	}
	if !hasName {
		return nil, fail("profile_name: Field required")
	}
	if !p.HasExtends && p.Overrides.Len() > 0 {
		return nil, fail("Value error, profile without `extends` must use `values:`, not `overrides:`")
	}
	if p.HasExtends && p.Values.Len() > 0 {
		return nil, fail("Value error, profile with `extends` must use `overrides:`, not `values:`")
	}
	return p, nil
}
