// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package parity

import (
	"encoding/hex"
	"math"
	"strconv"
	"testing"
)

// parseHexFloat reads Python's float.hex() output ("0x1.8p+1", "inf",
// "-0x0.0p+0"), so the float inputs reach Go bit-exact.
func parseHexFloat(t *testing.T, s string) float64 {
	t.Helper()
	switch s {
	case "inf":
		return math.Inf(1)
	case "-inf":
		return math.Inf(-1)
	case "nan":
		return math.NaN()
	}
	f, err := strconv.ParseFloat(s, 64)
	if err != nil {
		t.Fatalf("hex float %q: %v", s, err)
	}
	return f
}

func decodeHex(t *testing.T, s string) []byte {
	t.Helper()
	b, err := hex.DecodeString(s)
	if err != nil {
		t.Fatal(err)
	}
	return b
}
