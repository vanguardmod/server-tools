// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package value

// Values is an insertion-ordered map from cvar name to Value — the Go
// twin of the Python dict the generator, parser and validator pass
// around. Order is part of the output: generate_cfg writes cvars in
// dict order and the validator reports issues in config order, so a
// plain Go map (random iteration order) is not an option.
//
// Set on an existing key keeps the key's original position and only
// replaces the value, exactly like assigning to a Python dict key (the
// cfg parser relies on that for a cvar set twice).
type Values struct {
	keys  []string
	index map[string]int
	vals  []Value
}

// NewValues returns an empty ordered map.
func NewValues() *Values {
	return &Values{index: map[string]int{}}
}

// Set stores v under name (see the type comment for the ordering rule).
func (m *Values) Set(name string, v Value) {
	if m.index == nil {
		m.index = map[string]int{}
	}
	if i, ok := m.index[name]; ok {
		m.vals[i] = v
		return
	}
	m.index[name] = len(m.keys)
	m.keys = append(m.keys, name)
	m.vals = append(m.vals, v)
}

// Get returns the value for name and whether it is present.
func (m *Values) Get(name string) (Value, bool) {
	if m == nil {
		return Value{}, false
	}
	i, ok := m.index[name]
	if !ok {
		return Value{}, false
	}
	return m.vals[i], true
}

// Has reports whether name is present (Python's `name in values`).
func (m *Values) Has(name string) bool {
	if m == nil {
		return false
	}
	_, ok := m.index[name]
	return ok
}

// Delete removes name, keeping the order of the remaining keys.
func (m *Values) Delete(name string) {
	i, ok := m.index[name]
	if !ok {
		return
	}
	m.keys = append(m.keys[:i], m.keys[i+1:]...)
	m.vals = append(m.vals[:i], m.vals[i+1:]...)
	delete(m.index, name)
	for j := i; j < len(m.keys); j++ {
		m.index[m.keys[j]] = j
	}
}

// Len is the number of entries.
func (m *Values) Len() int {
	if m == nil {
		return 0
	}
	return len(m.keys)
}

// Keys returns the names in insertion order (a copy).
func (m *Values) Keys() []string {
	if m == nil {
		return nil
	}
	return append([]string(nil), m.keys...)
}

// Each calls fn for every entry in insertion order.
func (m *Values) Each(fn func(name string, v Value)) {
	if m == nil {
		return
	}
	for i, k := range m.keys {
		fn(k, m.vals[i])
	}
}

// Clone returns an independent copy (Values are immutable, so a
// shallow copy of the slices is enough).
func (m *Values) Clone() *Values {
	out := NewValues()
	m.Each(out.Set)
	return out
}

// Update copies every entry of o into m (Python's dict.update): new
// keys are appended, existing keys keep their position.
func (m *Values) Update(o *Values) {
	o.Each(m.Set)
}
