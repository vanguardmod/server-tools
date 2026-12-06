// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 wahke
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package catalog

import (
	"errors"
	"fmt"
	"io/fs"
	"math"
	"sort"
	"strings"
	"sync"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
	"github.com/vanguardmod/server-tools/config-builder/internal/pyyaml"
	"github.com/vanguardmod/server-tools/config-builder/internal/value"
	data "github.com/vanguardmod/server-tools/config-builder/src/vanguard_config_builder/data"
)

// ErrDatabase is wrapped by every load error (Python CvarDatabaseError).
var ErrDatabase = errors.New("cvar database error")

// Error is a load error with a user-facing message.
type Error struct{ Msg string }

func (e *Error) Error() string { return e.Msg }

// Unwrap lets errors.Is(err, ErrDatabase) work.
func (e *Error) Unwrap() error { return ErrDatabase }

var (
	bundledOnce sync.Once
	bundledDB   *DB
	bundledErr  error
)

// Bundled returns the embedded cvars.yaml, loaded and validated once.
func Bundled() (*DB, error) {
	bundledOnce.Do(func() {
		bundledDB, bundledErr = LoadFS(data.FS, "cvars.yaml")
	})
	return bundledDB, bundledErr
}

// LoadFS reads and validates a cvars.yaml from fsys (os.DirFS for a
// file on disk, data.FS for the bundled one). Error texts follow
// load_cvar_database: "cvar database not found: ...", "... is not
// valid YAML: ...", "root must be a mapping, got ...", "failed schema
// validation:\n...". The schema detail line is the Go port's own
// wording (pydantic's multi-line report cannot be reproduced exactly);
// the custom consistency messages keep Python's wording.
func LoadFS(fsys fs.FS, path string) (*DB, error) {
	raw, err := fs.ReadFile(fsys, path)
	if err != nil {
		return nil, &Error{fmt.Sprintf("cvar database not found: %s", path)}
	}
	return Parse(raw)
}

// Parse validates cvars.yaml content.
func Parse(raw []byte) (*DB, error) {
	doc, err := pyyaml.Load(raw)
	if err != nil {
		return nil, &Error{fmt.Sprintf("cvar database is not valid YAML: %v", err)}
	}
	if doc == nil || doc.Kind != pyyaml.Map {
		return nil, &Error{fmt.Sprintf("cvar database root must be a mapping, got %s", doc.TypeName())}
	}
	db, err := build(doc)
	if err != nil {
		return nil, &Error{"cvar database failed schema validation:\n" + err.Error()}
	}
	return db, nil
}

// ---------------------------------------------------------------------------
// Field decoding helpers (pydantic lax-mode equivalents)
// ---------------------------------------------------------------------------

// obj wraps a mapping node with the set of allowed keys, so unknown
// keys are rejected like extra="forbid".
type obj struct {
	n    *pyyaml.Node
	path string
}

func asObj(n *pyyaml.Node, path string) (obj, error) {
	if n == nil || n.Kind != pyyaml.Map {
		return obj{}, fmt.Errorf("%s: Input should be a valid dictionary, got %s", path, n.TypeName())
	}
	for _, p := range n.Pairs {
		if p.Key.Kind() != value.KindStr {
			return obj{}, fmt.Errorf("%s: keys must be strings, got %s", path, p.Key.Repr())
		}
	}
	return obj{n, path}, nil
}

func (o obj) forbidExtra(allowed ...string) error {
	ok := map[string]bool{}
	for _, a := range allowed {
		ok[a] = true
	}
	for _, p := range o.n.Pairs {
		if !ok[p.Key.AsStr()] {
			return fmt.Errorf("%s.%s: Extra inputs are not permitted", o.path, p.Key.AsStr())
		}
	}
	return nil
}

func (o obj) get(key string) (*pyyaml.Node, bool) { return o.n.Get(key) }

func (o obj) sub(key string) string { return o.path + "." + key }

func scalarOf(n *pyyaml.Node) (value.Value, bool) {
	if n == nil || n.Kind != pyyaml.Scalar {
		return value.Value{}, false
	}
	return n.Scalar, true
}

// reqStr: required str field (pydantic str rejects numbers in v2).
func (o obj) reqStr(key string) (string, error) {
	n, ok := o.get(key)
	if !ok {
		return "", fmt.Errorf("%s: Field required", o.sub(key))
	}
	v, ok := scalarOf(n)
	if !ok || v.Kind() != value.KindStr {
		return "", fmt.Errorf("%s: Input should be a valid string", o.sub(key))
	}
	return v.AsStr(), nil
}

// optStr: optional str | None field; returns (value, present-and-not-None).
func (o obj) optStr(key string) (string, bool, error) {
	n, ok := o.get(key)
	if !ok {
		return "", false, nil
	}
	v, ok := scalarOf(n)
	if ok && v.IsNone() {
		return "", false, nil
	}
	if !ok || v.Kind() != value.KindStr {
		return "", false, fmt.Errorf("%s: Input should be a valid string", o.sub(key))
	}
	return v.AsStr(), true, nil
}

// optBool: pydantic lax bool (bool, 0/1, the usual words).
func (o obj) optBool(key string, def bool) (bool, error) {
	n, ok := o.get(key)
	if !ok {
		return def, nil
	}
	v, ok := scalarOf(n)
	if ok {
		switch v.Kind() {
		case value.KindBool:
			return v.AsBool(), nil
		case value.KindInt, value.KindFloat:
			if v.Equal(value.Int(0)) {
				return false, nil
			}
			if v.Equal(value.Int(1)) {
				return true, nil
			}
		case value.KindStr:
			switch strings.ToLower(v.AsStr()) {
			case "0", "off", "f", "false", "n", "no":
				return false, nil
			case "1", "on", "t", "true", "y", "yes":
				return true, nil
			}
		}
	}
	return false, fmt.Errorf("%s: Input should be a valid boolean", o.sub(key))
}

// laxInt: pydantic lax int (int, bool, integral float, numeric str).
func laxInt(v value.Value) (int64, bool) {
	switch v.Kind() {
	case value.KindInt:
		return v.AsInt64()
	case value.KindBool:
		if v.AsBool() {
			return 1, true
		}
		return 0, true
	case value.KindFloat:
		f := v.AsFloat()
		if f == math.Trunc(f) && !math.IsInf(f, 0) && math.Abs(f) < 1<<62 {
			return int64(f), true
		}
	case value.KindStr:
		if n, ok := pyfmt.ParseInt(v.AsStr()); ok && n.IsInt64() {
			return n.Int64(), true
		}
	}
	return 0, false
}

// laxFloat: pydantic lax float (float, int, bool, numeric str).
func laxFloat(v value.Value) (float64, bool) {
	switch v.Kind() {
	case value.KindFloat, value.KindInt, value.KindBool, value.KindStr:
		return v.ToFloat()
	}
	return 0, false
}

func (o obj) reqInt(key string) (int64, error) {
	n, ok := o.get(key)
	if !ok {
		return 0, fmt.Errorf("%s: Field required", o.sub(key))
	}
	v, ok := scalarOf(n)
	if ok {
		if i, ok := laxInt(v); ok {
			return i, nil
		}
	}
	return 0, fmt.Errorf("%s: Input should be a valid integer", o.sub(key))
}

// scalarUnion: `bool | int | float | str` smart union — keeps the YAML
// type as is (pydantic picks the exact-type member).
func scalarUnion(n *pyyaml.Node, path string, allowNone bool) (value.Value, error) {
	v, ok := scalarOf(n)
	if !ok || (v.IsNone() && !allowNone) {
		return value.Value{}, fmt.Errorf("%s: Input should be a valid boolean, integer, number or string", path)
	}
	return v, nil
}

func (o obj) list(key string) ([]*pyyaml.Node, bool, error) {
	n, ok := o.get(key)
	if !ok {
		return nil, false, nil
	}
	if n == nil || n.Kind != pyyaml.Seq {
		return nil, true, fmt.Errorf("%s: Input should be a valid list", o.sub(key))
	}
	return n.Items, true, nil
}

// ---------------------------------------------------------------------------
// Building the database
// ---------------------------------------------------------------------------

func build(doc *pyyaml.Node) (*DB, error) {
	root, _ := asObj(doc, "CvarsFileV1")
	root.path = ""
	if err := root.forbidExtraTop(); err != nil {
		return nil, err
	}
	// schema_version: Literal[1]
	sv, ok := root.get("schema_version")
	if !ok {
		return nil, errors.New("schema_version: Field required")
	}
	if v, ok := scalarOf(sv); !ok || v.Kind() != value.KindInt || !v.Equal(value.Int(1)) {
		return nil, errors.New("schema_version: Input should be 1")
	}

	db := &DB{byName: map[string]*Cvar{}, notConfReason: map[string]string{}}

	// categories
	catNodes, present, err := root.list("categories")
	if err != nil {
		return nil, err
	}
	if !present {
		return nil, errors.New("categories: Field required")
	}
	var cats []Category
	for i, cn := range catNodes {
		co, err := asObj(cn, fmt.Sprintf("categories.%d", i))
		if err != nil {
			return nil, err
		}
		if err := co.forbidExtra("id", "label", "order"); err != nil {
			return nil, err
		}
		id, err := co.reqStr("id")
		if err != nil {
			return nil, err
		}
		label, err := co.reqStr("label")
		if err != nil {
			return nil, err
		}
		order, err := co.reqInt("order")
		if err != nil {
			return nil, err
		}
		cats = append(cats, Category{ID: id, Label: label, Order: int(order)})
	}

	// cvars
	cvNode, ok := root.get("cvars")
	if !ok {
		return nil, errors.New("cvars: Field required")
	}
	cvObj, err := asObj(cvNode, "cvars")
	if err != nil {
		return nil, err
	}
	for _, p := range cvObj.n.Pairs {
		name := p.Key.AsStr()
		c, err := buildCvar(name, p.Value)
		if err != nil {
			return nil, err
		}
		db.cvars = append(db.cvars, c)
		db.byName[name] = c
	}

	// rules
	ruleNodes, _, err := root.list("rules")
	if err != nil {
		return nil, err
	}
	for i, rn := range ruleNodes {
		r, err := buildRule(rn, fmt.Sprintf("rules.%d", i))
		if err != nil {
			return nil, err
		}
		db.rules = append(db.rules, r)
	}

	// not_configurable: dict[str, str]
	if ncNode, ok := root.get("not_configurable"); ok {
		nc, err := asObj(ncNode, "not_configurable")
		if err != nil {
			return nil, err
		}
		for _, p := range nc.n.Pairs {
			v, ok := scalarOf(p.Value)
			if !ok || v.Kind() != value.KindStr {
				return nil, fmt.Errorf("not_configurable.%s: Input should be a valid string", p.Key.AsStr())
			}
			db.notConfigurable = append(db.notConfigurable, p.Key.AsStr())
			db.notConfReason[p.Key.AsStr()] = v.AsStr()
		}
	}

	// Categories sorted by `order`; sort.SliceStable keeps YAML order
	// for equal values, like Python's stable sorted().
	db.categories = append([]Category(nil), cats...)
	sortCategories(db.categories)

	if err := checkConsistency(db, cats); err != nil {
		return nil, err
	}
	return db, nil
}

func sortCategories(c []Category) {
	sort.SliceStable(c, func(i, j int) bool { return c[i].Order < c[j].Order })
}

func (o obj) forbidExtraTop() error {
	for _, p := range o.n.Pairs {
		switch p.Key.AsStr() {
		case "schema_version", "categories", "cvars", "rules", "not_configurable":
		default:
			return fmt.Errorf("%s: Extra inputs are not permitted", p.Key.AsStr())
		}
	}
	return nil
}

var baseKeys = []string{"type", "category", "description", "archive", "secret", "since_version",
	"deprecated", "release", "requires", "inactive_value", "default"}

func buildCvar(name string, n *pyyaml.Node) (*Cvar, error) {
	path := "cvars." + name
	o, err := asObj(n, path)
	if err != nil {
		return nil, err
	}
	typ, err := o.reqStr("type")
	if err != nil {
		return nil, fmt.Errorf("%s: Unable to extract tag using discriminator 'type'", path)
	}
	extra := map[string][]string{
		TypeBool:    nil,
		TypeInt:     {"range", "common_values", "allow_percent", "allow_zero"},
		TypeFloat:   {"range", "common_values"},
		TypeString:  {"format", "color_codes"},
		TypeEnum:    {"options"},
		TypeBitmask: {"flags", "zero_label"},
	}
	keys, known := extra[typ]
	if !known {
		return nil, fmt.Errorf("%s: Input tag %s found using 'type' does not match any of the expected tags: 'bool', 'int', 'float', 'string', 'enum', 'bitmask'", path, pyfmt.Repr(typ))
	}
	o.path = path + "." + typ
	if err := o.forbidExtra(append(append([]string{}, baseKeys...), keys...)...); err != nil {
		return nil, err
	}
	c := &Cvar{Name: name, Type: typ}
	if c.Category, err = o.reqStr("category"); err != nil {
		return nil, err
	}
	if c.Description, err = o.reqStr("description"); err != nil {
		return nil, err
	}
	if c.Archive, err = o.optBool("archive", true); err != nil {
		return nil, err
	}
	if c.Secret, err = o.optBool("secret", false); err != nil {
		return nil, err
	}
	if c.SinceVersion, c.HasSinceVersion, err = o.optStr("since_version"); err != nil {
		return nil, err
	}
	if c.Deprecated, err = o.optBool("deprecated", false); err != nil {
		return nil, err
	}
	if rn, ok := o.get("release"); ok {
		if v, isScalar := scalarOf(rn); !(isScalar && v.IsNone()) {
			if c.Release, err = buildRelease(rn, o.sub("release")); err != nil {
				return nil, err
			}
		}
	}
	reqs, _, err := o.list("requires")
	if err != nil {
		return nil, err
	}
	for i, rn := range reqs {
		ro, err := asObj(rn, fmt.Sprintf("%s.%d", o.sub("requires"), i))
		if err != nil {
			return nil, err
		}
		if err := ro.forbidExtra("cvar", "value", "message"); err != nil {
			return nil, err
		}
		var r Requirement
		if r.Cvar, err = ro.reqStr("cvar"); err != nil {
			return nil, err
		}
		vn, ok := ro.get("value")
		if !ok {
			return nil, fmt.Errorf("%s: Field required", ro.sub("value"))
		}
		if r.Value, err = scalarUnion(vn, ro.sub("value"), false); err != nil {
			return nil, err
		}
		if r.Message, r.HasMessage, err = ro.optStr("message"); err != nil {
			return nil, err
		}
		c.Requires = append(c.Requires, r)
	}
	if iv, ok := o.get("inactive_value"); ok {
		if c.InactiveValue, err = scalarUnion(iv, o.sub("inactive_value"), true); err != nil {
			return nil, err
		}
	}

	dn, ok := o.get("default")
	if !ok {
		return nil, fmt.Errorf("%s: Field required", o.sub("default"))
	}
	dv, _ := scalarOf(dn)
	switch typ {
	case TypeBool, TypeInt, TypeBitmask:
		i, ok := laxInt(dv)
		if !ok {
			return nil, fmt.Errorf("%s: Input should be a valid integer", o.sub("default"))
		}
		c.Default = value.Int(i)
	case TypeFloat:
		f, ok := laxFloat(dv)
		if !ok {
			return nil, fmt.Errorf("%s: Input should be a valid number", o.sub("default"))
		}
		c.Default = value.Float(f)
	default:
		if dn == nil || dn.Kind != pyyaml.Scalar || dv.Kind() != value.KindStr {
			return nil, fmt.Errorf("%s: Input should be a valid string", o.sub("default"))
		}
		c.Default = dv
	}

	switch typ {
	case TypeBool:
		if !c.Default.Equal(value.Int(0)) && !c.Default.Equal(value.Int(1)) {
			return nil, fmt.Errorf("%s: Value error, bool default must be 0 or 1, got %s", o.path, c.Default.Repr())
		}
	case TypeInt, TypeFloat:
		isInt := typ == TypeInt
		if isInt {
			if c.AllowPercent, err = o.optBool("allow_percent", false); err != nil {
				return nil, err
			}
			if c.AllowZero, err = o.optBool("allow_zero", false); err != nil {
				return nil, err
			}
		}
		if rn, ok := o.get("range"); ok {
			if v, isScalar := scalarOf(rn); !(isScalar && v.IsNone()) {
				if rn == nil || rn.Kind != pyyaml.Seq || len(rn.Items) != 2 {
					return nil, fmt.Errorf("%s: Input should be a valid tuple of 2 items", o.sub("range"))
				}
				var bounds [2]value.Value
				for i, it := range rn.Items {
					v, _ := scalarOf(it)
					if isInt {
						n, ok := laxInt(v)
						if !ok {
							return nil, fmt.Errorf("%s.%d: Input should be a valid integer", o.sub("range"), i)
						}
						bounds[i] = value.Int(n)
					} else {
						f, ok := laxFloat(v)
						if !ok {
							return nil, fmt.Errorf("%s.%d: Input should be a valid number", o.sub("range"), i)
						}
						bounds[i] = value.Float(f)
					}
				}
				c.Range = &Range{Lo: bounds[0], Hi: bounds[1]}
			}
		}
		cv, _, err := o.list("common_values")
		if err != nil {
			return nil, err
		}
		for i, it := range cv {
			v, _ := scalarOf(it)
			if isInt {
				n, ok := laxInt(v)
				if !ok {
					return nil, fmt.Errorf("%s.%d: Input should be a valid integer", o.sub("common_values"), i)
				}
				c.CommonValues = append(c.CommonValues, value.Int(n))
			} else {
				f, ok := laxFloat(v)
				if !ok {
					return nil, fmt.Errorf("%s.%d: Input should be a valid number", o.sub("common_values"), i)
				}
				c.CommonValues = append(c.CommonValues, value.Float(f))
			}
		}
		if c.Range != nil {
			lo, _ := c.Range.Lo.ToFloat()
			hi, _ := c.Range.Hi.ToFloat()
			d, _ := c.Default.ToFloat()
			if lo > hi {
				return nil, fmt.Errorf("%s: Value error, range[0]=%s is greater than range[1]=%s", o.path, c.Range.Lo, c.Range.Hi)
			}
			if !(isInt && c.AllowZero && d == 0) && !(lo <= d && d <= hi) {
				return nil, fmt.Errorf("%s: Value error, default %s outside range [%s..%s]", o.path, c.Default, c.Range.Lo, c.Range.Hi)
			}
		}
	case TypeString:
		f, has, err := o.optStr("format")
		if err != nil {
			return nil, err
		}
		if has {
			switch f {
			// db_file_or_empty: vg_progressdb (mod v0.15.0), see
			// adminlevels.DBFileName. The error text mirrors pydantic's
			// Literal message, which lists every allowed value.
			case "duration", "duration_or_off", "mod_file", "mod_file_or_empty", "db_file_or_empty":
			default:
				return nil, fmt.Errorf("%s: Input should be 'duration', 'duration_or_off', 'mod_file', 'mod_file_or_empty' or 'db_file_or_empty'", o.sub("format"))
			}
			c.Format = f
		}
		// 0.10.2 colour preview flag; same lax bool parsing as archive.
		if c.ColorCodes, err = o.optBool("color_codes", false); err != nil {
			return nil, err
		}
	case TypeEnum:
		opts, present, err := o.list("options")
		if err != nil {
			return nil, err
		}
		if !present {
			return nil, fmt.Errorf("%s: Field required", o.sub("options"))
		}
		for i, on := range opts {
			oo, err := asObj(on, fmt.Sprintf("%s.%d", o.sub("options"), i))
			if err != nil {
				return nil, err
			}
			if err := oo.forbidExtra("value", "label"); err != nil {
				return nil, err
			}
			var opt Option
			if opt.Value, err = oo.reqStr("value"); err != nil {
				return nil, err
			}
			if opt.Label, err = oo.reqStr("label"); err != nil {
				return nil, err
			}
			c.Options = append(c.Options, opt)
		}
		if len(c.Options) == 0 {
			return nil, fmt.Errorf("%s: Value error, enum cvar must declare at least one option", o.path)
		}
		found := false
		for _, opt := range c.Options {
			if opt.Value == c.Default.AsStr() {
				found = true
			}
		}
		if !found {
			vals := c.EnumValues()
			sorted := uniqueSorted(vals)
			return nil, fmt.Errorf("%s: Value error, default '%s' is not in options %s", o.path, c.Default.AsStr(), pyfmt.ReprList(sorted))
		}
	case TypeBitmask:
		flags, present, err := o.list("flags")
		if err != nil {
			return nil, err
		}
		if !present {
			return nil, fmt.Errorf("%s: Field required", o.sub("flags"))
		}
		for i, fn := range flags {
			fo, err := asObj(fn, fmt.Sprintf("%s.%d", o.sub("flags"), i))
			if err != nil {
				return nil, err
			}
			if err := fo.forbidExtra("value", "label"); err != nil {
				return nil, err
			}
			var f Flag
			if f.Value, err = fo.reqInt("value"); err != nil {
				return nil, err
			}
			if f.Label, err = fo.reqStr("label"); err != nil {
				return nil, err
			}
			c.Flags = append(c.Flags, f)
		}
		if c.ZeroLabel, _, err = o.optStr("zero_label"); err != nil {
			return nil, err
		}
		if len(c.Flags) == 0 {
			return nil, fmt.Errorf("%s: Value error, bitmask cvar must declare at least one flag", o.path)
		}
		seen := map[int64]bool{}
		for _, f := range c.Flags {
			if f.Value <= 0 || f.Value&(f.Value-1) != 0 {
				return nil, fmt.Errorf("%s: Value error, flag value %d is not a power of two", o.path, f.Value)
			}
			if seen[f.Value] {
				return nil, fmt.Errorf("%s: Value error, duplicate flag value %d", o.path, f.Value)
			}
			seen[f.Value] = true
		}
		d, _ := c.Default.AsInt64()
		if d < 0 || d&^c.Mask() != 0 {
			return nil, fmt.Errorf("%s: Value error, default %d uses bits outside the declared flags (mask %d)", o.path, d, c.Mask())
		}
		c.Range = &Range{Lo: value.Int(0), Hi: value.Int(c.Mask())}
	}
	return c, nil
}

func uniqueSorted(vals []string) []string {
	seen := map[string]bool{}
	var out []string
	for _, v := range vals {
		if !seen[v] {
			seen[v] = true
			out = append(out, v)
		}
	}
	// Python sorts str by code point; Go's string comparison is by
	// UTF-8 bytes, which orders identically.
	sort.Strings(out)
	return out
}

func buildRelease(n *pyyaml.Node, path string) (*Release, error) {
	o, err := asObj(n, path)
	if err != nil {
		return nil, err
	}
	if err := o.forbidExtra("status", "missing_on", "reason"); err != nil {
		return nil, err
	}
	r := &Release{MissingOn: []string{}}
	if r.Status, err = o.reqStr("status"); err != nil {
		return nil, err
	}
	switch r.Status {
	case ReleaseUnavailable, ReleasePartial, ReleaseNoEffect:
	default:
		return nil, fmt.Errorf("%s: Input should be 'unavailable', 'partial' or 'no_effect'", o.sub("status"))
	}
	items, _, err := o.list("missing_on")
	if err != nil {
		return nil, err
	}
	for i, it := range items {
		v, ok := scalarOf(it)
		if !ok || v.Kind() != value.KindStr {
			return nil, fmt.Errorf("%s.%d: Input should be a valid string", o.sub("missing_on"), i)
		}
		r.MissingOn = append(r.MissingOn, v.AsStr())
	}
	if rs, has, err := o.optStr("reason"); err != nil {
		return nil, err
	} else if has {
		r.Reason = rs
	}
	if r.Status == ReleasePartial && len(r.MissingOn) == 0 {
		return nil, fmt.Errorf("%s: Value error, release status 'partial' needs missing_on", path)
	}
	if r.Status != ReleasePartial && len(r.MissingOn) > 0 {
		return nil, fmt.Errorf("%s: Value error, missing_on only makes sense with 'partial', not %s", path, pyfmt.Repr(r.Status))
	}
	return r, nil
}

func buildRule(n *pyyaml.Node, path string) (Rule, error) {
	var r Rule
	o, err := asObj(n, path)
	if err != nil {
		return r, err
	}
	if r.Kind, err = o.reqStr("kind"); err != nil {
		return r, fmt.Errorf("%s: Unable to extract tag using discriminator 'kind'", path)
	}
	o.path = path + "." + r.Kind
	switch r.Kind {
	case KindConflict:
		if err := o.forbidExtra("id", "description", "kind", "severity", "when", "message"); err != nil {
			return r, err
		}
		r.Severity = SeverityWarning
	case KindIncreasing:
		if err := o.forbidExtra("id", "description", "kind", "severity", "cvars", "message"); err != nil {
			return r, err
		}
		r.Severity = SeverityError
	default:
		return r, fmt.Errorf("%s: Input tag %s found using 'kind' does not match any of the expected tags: 'conflict', 'increasing'", path, pyfmt.Repr(r.Kind))
	}
	if r.ID, err = o.reqStr("id"); err != nil {
		return r, err
	}
	if r.Description, r.HasDesc, err = o.optStr("description"); err != nil {
		return r, err
	}
	if _, ok := o.get("severity"); ok {
		s, err := o.reqStr("severity")
		if err != nil || (s != SeverityError && s != SeverityWarning) {
			return r, fmt.Errorf("%s: Input should be 'error' or 'warning'", o.sub("severity"))
		}
		r.Severity = s
	}
	if r.Kind == KindConflict {
		when, present, err := o.list("when")
		if err != nil {
			return r, err
		}
		if !present {
			return r, fmt.Errorf("%s: Field required", o.sub("when"))
		}
		if len(when) < 1 {
			return r, fmt.Errorf("%s: List should have at least 1 item after validation, not 0", o.sub("when"))
		}
		for i, wn := range when {
			wo, err := asObj(wn, fmt.Sprintf("%s.%d", o.sub("when"), i))
			if err != nil {
				return r, err
			}
			if err := wo.forbidExtra("cvar", "op", "value"); err != nil {
				return r, err
			}
			var c Condition
			if c.Cvar, err = wo.reqStr("cvar"); err != nil {
				return r, err
			}
			if c.Op, err = wo.reqStr("op"); err != nil {
				return r, err
			}
			switch c.Op {
			case "==", "!=", "<", "<=", ">", ">=":
			default:
				return r, fmt.Errorf("%s: Input should be '==', '!=', '<', '<=', '>' or '>='", wo.sub("op"))
			}
			vn, ok := wo.get("value")
			if !ok {
				return r, fmt.Errorf("%s: Field required", wo.sub("value"))
			}
			if c.Value, err = scalarUnion(vn, wo.sub("value"), false); err != nil {
				return r, err
			}
			r.When = append(r.When, c)
		}
		if r.Message, err = o.reqStr("message"); err != nil {
			return r, err
		}
		r.HasMessage = true
	} else {
		cv, present, err := o.list("cvars")
		if err != nil {
			return r, err
		}
		if !present {
			return r, fmt.Errorf("%s: Field required", o.sub("cvars"))
		}
		for i, it := range cv {
			v, ok := scalarOf(it)
			if !ok || v.Kind() != value.KindStr {
				return r, fmt.Errorf("%s.%d: Input should be a valid string", o.sub("cvars"), i)
			}
			r.Cvars = append(r.Cvars, v.AsStr())
		}
		if len(r.Cvars) < 2 {
			return r, fmt.Errorf("%s: List should have at least 2 items after validation, not %d", o.sub("cvars"), len(r.Cvars))
		}
		if r.Message, r.HasMessage, err = o.optStr("message"); err != nil {
			return r, err
		}
	}
	return r, nil
}
