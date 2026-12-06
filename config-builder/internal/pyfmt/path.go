// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package pyfmt

import (
	"runtime"
	"strings"
)

// PathStr is str(pathlib.Path(s)): the CLI converts every path argument
// with type=Path and prints it back in messages ("x.cfg: OK"), so
// "./x.cfg" is shown as "x.cfg" and "a//b/" as "a/b". pathlib's rules
// on POSIX: empty -> ".", repeated slashes collapse, "." components are
// dropped, a trailing slash is removed, ".." is kept (unlike
// filepath.Clean, which resolves it), and exactly two leading slashes
// are preserved (POSIX leaves "//" implementation-defined).
//
// On Windows pathlib uses backslashes and drive letters; the Go port
// mirrors the common cases there (forward slashes become backslashes,
// same collapsing), which is enough for messages — the golden tests run
// on Linux.
func PathStr(s string) string {
	if runtime.GOOS == "windows" {
		return windowsPathStr(s)
	}
	return posixPathStr(s)
}

func posixPathStr(s string) string {
	if s == "" {
		return "."
	}
	root := ""
	switch {
	case strings.HasPrefix(s, "//") && !strings.HasPrefix(s, "///"):
		root = "//"
	case strings.HasPrefix(s, "/"):
		root = "/"
	}
	var parts []string
	for _, p := range strings.Split(s, "/") {
		if p == "" || p == "." {
			continue
		}
		parts = append(parts, p)
	}
	joined := root + strings.Join(parts, "/")
	if joined == "" {
		return "."
	}
	return joined
}

func windowsPathStr(s string) string {
	if s == "" {
		return "."
	}
	s = strings.ReplaceAll(s, "/", `\`)
	drive := ""
	if len(s) >= 2 && s[1] == ':' {
		drive, s = s[:2], s[2:]
	}
	root := ""
	if strings.HasPrefix(s, `\`) {
		root = `\`
	}
	var parts []string
	for _, p := range strings.Split(s, `\`) {
		if p == "" || p == "." {
			continue
		}
		parts = append(parts, p)
	}
	joined := drive + root + strings.Join(parts, `\`)
	if joined == "" {
		return "."
	}
	return joined
}
