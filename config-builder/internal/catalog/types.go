// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

// Package catalog loads and validates the cvar database (cvars.yaml),
// the Go port of core/cvar_database.py.
//
// The YAML file is the single source of truth for both implementations
// (see src/vanguard_config_builder/data/embed.go). The schema is
// documented in docs/CVAR_DATABASE_SCHEMA.md; this package enforces the
// same rules as the pydantic models: field types (with pydantic's lax
// coercions where the Python side relies on them), unknown keys
// rejected, ranges, enum options, bitmask flags, requires references,
// value types and cycles, rule references and message templates. A
// broken embedded catalogue therefore fails the Go tests just like it
// fails the Python ones.
//
// Values keep their Python type (package value): a float cvar's default
// is a Python float even when the YAML says `1`, because pydantic
// coerces it — and str() of it ("1.0") is what Python prints.
package catalog

import (
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
)

// Cvar types (the YAML `type:` discriminator).
const (
	TypeBool    = "bool"
	TypeInt     = "int"
	TypeFloat   = "float"
	TypeString  = "string"
	TypeEnum    = "enum"
	TypeBitmask = "bitmask"
)

// Category groups cvars on one GUI page.
type Category struct {
	ID    string
	Label string // English; translate with i18n.T for display
	Order int
}

// Requirement is one entry of a cvar's `requires` list: the owning cvar
// only has an effect while Cvar holds Value.
type Requirement struct {
	Cvar  string
	Value value.Value
	// Message is the optional custom warning template ("" = default
	// template; Python's `message or DEFAULT` treats None and "" alike).
	Message string
	// HasMessage distinguishes "message: null/absent" from an explicit
	// value; only used to mirror model_dump() in parity dumps.
	HasMessage bool
}

// Release statuses (cvar `release.status`).
const (
	ReleaseUnavailable = "unavailable"
	ReleasePartial     = "partial"
	ReleaseNoEffect    = "no_effect"
)

// Release describes what VanguardMod release builds do with a cvar.
type Release struct {
	Status    string
	MissingOn []string
	Reason    string
}

// Option is one enum option.
type Option struct {
	Value string
	Label string
}

// Flag is one bit of a bitmask cvar.
type Flag struct {
	Value int64
	Label string
}

// Range is an inclusive [Lo, Hi] range. For int cvars both are Python
// ints, for float cvars Python floats, for bitmasks (0, mask) — the
// legacy shape (as_legacy_dict) the validator and GUI read.
type Range struct {
	Lo, Hi value.Value
}

// LoFloat / HiFloat return the bounds as float64 (convenience for GUIs).
func (r *Range) LoFloat() float64 { f, _ := r.Lo.ToFloat(); return f }

// HiFloat returns the upper bound as float64.
func (r *Range) HiFloat() float64 { f, _ := r.Hi.ToFloat(); return f }

// Cvar is one validated catalogue entry with every field of the legacy
// metadata dict (core/cvar_database.py as_legacy_dict); fields that do
// not apply to the type hold their neutral value.
type Cvar struct {
	Name        string
	Type        string
	Category    string
	Description string // English
	Default     value.Value
	Archive     bool
	Secret      bool
	// SinceVersion is "" when the YAML has none (see HasSinceVersion).
	SinceVersion    string
	HasSinceVersion bool
	Deprecated      bool
	Release         *Release // nil = available everywhere
	Requires        []Requirement
	// InactiveValue is None when unset (= use Default).
	InactiveValue value.Value

	// Range: int/float ranges, (0, mask) for bitmasks, nil otherwise
	// (enum options are in Options; Python's legacy `range` for enums
	// is the option value list, see EnumValues).
	Range        *Range
	CommonValues []value.Value
	AllowPercent bool   // int only
	AllowZero    bool   // int only
	Format       string // string only: duration, duration_or_off, mod_file, mod_file_or_empty, db_file_or_empty
	ColorCodes   bool   // string only (0.10.2): value uses ET colour codes; the GUI shows a colour preview
	Options      []Option
	Flags        []Flag
	ZeroLabel    string // bitmask only
}

// Mask ORs every declared flag (bitmask cvars; 0 otherwise).
func (c *Cvar) Mask() int64 {
	var m int64
	for _, f := range c.Flags {
		m |= f.Value
	}
	return m
}

// EnumValues is the flat option value list (Python's legacy `range`
// for enum cvars).
func (c *Cvar) EnumValues() []string {
	out := make([]string, len(c.Options))
	for i, o := range c.Options {
		out[i] = o.Value
	}
	return out
}

// Condition is one `cvar op value` test of a conflict rule.
type Condition struct {
	Cvar  string
	Op    string
	Value value.Value
}

// Rule kinds and severities.
const (
	KindConflict   = "conflict"
	KindIncreasing = "increasing"
)

// Rule is one top-level cross-cvar rule.
type Rule struct {
	ID          string
	Kind        string
	Severity    string
	Description string
	HasDesc     bool
	When        []Condition // conflict
	Cvars       []string    // increasing
	Message     string      // conflict: required; increasing: "" = default
	HasMessage  bool
}

// DB is a loaded, validated cvar database.
type DB struct {
	categories      []Category // sorted by Order (stable)
	cvars           []*Cvar    // catalogue (YAML) order
	byName          map[string]*Cvar
	rules           []Rule
	notConfigurable []string // names in YAML order
	notConfReason   map[string]string
}

// Categories returns the categories sorted by their `order` field.
func (db *DB) Categories() []Category { return append([]Category(nil), db.categories...) }

// Cvars returns the cvars in catalogue order. The pointers are shared;
// treat them as read-only.
func (db *DB) Cvars() []*Cvar { return db.cvars }

// Lookup returns a cvar by exact name.
func (db *DB) Lookup(name string) (*Cvar, bool) {
	c, ok := db.byName[name]
	return c, ok
}

// Len is the number of cvars.
func (db *DB) Len() int { return len(db.cvars) }

// Rules returns the cross-cvar rules in YAML order.
func (db *DB) Rules() []Rule { return db.rules }

// NotConfigurable returns the names of cvars that exist but cannot be
// set from a cfg, in YAML order, and the name -> reason map.
func (db *DB) NotConfigurable() ([]string, map[string]string) {
	return db.notConfigurable, db.notConfReason
}

// New assembles a DB from already-built parts without validation — for
// unit tests and hand-made tables (the Python tests pass hand-built
// legacy dicts the same way). Categories are sorted by Order.
func New(categories []Category, cvars []*Cvar, rules []Rule, notConfigurable map[string]string) *DB {
	db := &DB{byName: map[string]*Cvar{}, rules: rules, notConfReason: map[string]string{}}
	db.categories = append([]Category(nil), categories...)
	sortCategories(db.categories)
	for _, c := range cvars {
		db.cvars = append(db.cvars, c)
		db.byName[c.Name] = c
	}
	for n, r := range notConfigurable {
		db.notConfigurable = append(db.notConfigurable, n)
		db.notConfReason[n] = r
	}
	return db
}
