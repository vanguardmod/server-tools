// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors

package cli

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
	"runtime"
	"strings"
	"syscall"

	"github.com/vanguardmod/server-tools/config-builder/internal/pyfmt"
)

// pyOSError renders err like str(OSError) in Python: "[Errno 2] No such
// file or directory: 'x.cfg'". The CLI prints these after "error:
// cannot read ...", and users (and the golden tests) see them, so the
// Go build reproduces the format: errno number, the C library message
// (Go's messages are the glibc ones in lower case, so only the first
// letter is raised) and the repr() of the path as given.
func pyOSError(err error, path string) string {
	var errno syscall.Errno
	num, msg := 0, ""
	switch {
	case errors.As(err, &errno) && runtime.GOOS != "windows":
		num, msg = int(errno), errno.Error()
	case errors.Is(err, fs.ErrNotExist):
		num, msg = 2, "no such file or directory"
	case errors.Is(err, fs.ErrPermission):
		num, msg = 13, "permission denied"
	default:
		var pe *fs.PathError
		if errors.As(err, &pe) {
			return fmt.Sprintf("%s: %s", pe.Err, pyfmt.Repr(path))
		}
		return err.Error()
	}
	if msg != "" {
		msg = strings.ToUpper(msg[:1]) + msg[1:]
	}
	return fmt.Sprintf("[Errno %d] %s: %s", num, msg, pyfmt.Repr(path))
}

// readText is Path.read_text(encoding="utf-8", errors="replace"):
// invalid UTF-8 becomes U+FFFD the way Python replaces it, and text
// mode turns \r\n and \r into \n.
func readText(path string) (string, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return pyfmt.UniversalNewlines(pyfmt.DecodeUTF8Replace(raw)), nil
}

// writeText is Path.write_text(text, encoding="utf-8"): text mode
// writes os.linesep for every "\n", so on Windows the Python build
// writes CRLF files; the Go build does the same.
func writeText(path, text string) error {
	if runtime.GOOS == "windows" {
		text = strings.ReplaceAll(text, "\n", "\r\n")
	}
	return os.WriteFile(path, []byte(text), 0o666)
}
