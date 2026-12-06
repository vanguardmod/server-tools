// Package tail follows games.log like `tail -F`, but with byte offsets:
// every returned line carries the offset it starts at, so the caller can
// persist a resume point and pick up exactly there after a restart.
//
// Handled on purpose:
//   - partial lines: bytes after the last newline are held back until the
//     newline arrives (etlded writes whole lines, but a read can land in
//     the middle of one);
//   - rename rotation (logrotate create, or an admin moving the file): the
//     old file is drained to its end, then the new file is read from 0;
//   - copytruncate rotation: the file shrinks below our offset → restart
//     at 0;
//   - a missing file (server not started yet, between rotations): wait.
package tail

import (
	"bytes"
	"errors"
	"io"
	"os"
)

// Line is one complete log line without its newline.
type Line struct {
	Text string
	Off  int64 // byte offset of the first character in the file
}

// Tailer reads Path incrementally; call Poll repeatedly.
type Tailer struct {
	Path string

	f       *os.File
	id      string
	off     int64 // offset of the next byte to read
	partial []byte
	pOff    int64 // offset where partial starts
}

// maxPartial bounds a line that never ends (binary garbage, a wrong file):
// such bytes are dropped instead of growing memory without limit. ET log
// lines are at most ~1 KiB (G_LogPrintf buffer).
const maxPartial = 64 * 1024

// Open starts following. resume < 0 means "end of file" (first start: do
// not ship the history); otherwise resume is the saved offset in the file
// identified by resumeID — when the file is a different one now (rotated
// while the shipper was down) or shorter than resume, reading starts at 0.
// A missing file is not an error: Poll keeps trying to open it.
func (t *Tailer) Open(resume int64, resumeID string) error {
	fi, err := os.Stat(t.Path)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	f, err := os.Open(t.Path)
	if err != nil {
		return err
	}
	t.f, t.id = f, fileID(fi)
	switch {
	case resume < 0:
		t.off = fi.Size()
	case resumeID != "" && t.id != "" && resumeID != t.id:
		t.off = 0
	case resume > fi.Size():
		t.off = 0
	default:
		t.off = resume
	}
	t.pOff = t.off
	return nil
}

// ID is the identity of the file currently read ("" before it exists).
func (t *Tailer) ID() string { return t.id }

// Consumed is the offset up to which every byte belongs to a line already
// returned by Poll (the start of a held-back partial line). Saving it as
// the resume point never skips or repeats a line.
func (t *Tailer) Consumed() int64 { return t.pOff }

// Close releases the file.
func (t *Tailer) Close() error {
	if t.f == nil {
		return nil
	}
	err := t.f.Close()
	t.f = nil
	return err
}

// Poll returns the complete lines that arrived since the last call (maybe
// none). rotated reports that the path now names ANOTHER file (rename
// rotation, or the file appeared): etlded reopens games.log only at a map
// start, so the caller resets its match context. A copytruncate is not
// reported: etlded keeps writing the same open file, so the match that is
// in progress simply continues in the truncated file.
func (t *Tailer) Poll() (lines []Line, rotated bool, err error) {
	if t.f == nil {
		if err := t.Open(0, ""); err != nil || t.f == nil {
			return nil, false, err
		}
		// A file that appears after we started is new: read it from 0.
		rotated = true
	}

	lines, err = t.drain()
	if err != nil {
		return lines, rotated, err
	}

	// At EOF: did the path move on to another file, or shrink?
	fi, err := os.Stat(t.Path)
	if errors.Is(err, os.ErrNotExist) {
		return lines, rotated, nil // rotated away, new file not there yet
	}
	if err != nil {
		return lines, rotated, err
	}
	if id := fileID(fi); id != "" && t.id != "" && id != t.id {
		// Rename rotation: drain() above already read the old file to its
		// end; flush a final unterminated line, then switch.
		lines = append(lines, t.flushPartial()...)
		_ = t.f.Close()
		t.f = nil
		if err := t.Open(0, ""); err != nil {
			return lines, true, err
		}
		more, err := t.drain()
		return append(lines, more...), true, err
	}
	if fi.Size() < t.off {
		// copytruncate: same inode, content gone; continue at 0.
		t.off, t.partial, t.pOff = 0, nil, 0
		more, err := t.drain()
		return append(lines, more...), rotated, err
	}
	return lines, rotated, nil
}

// drain reads everything available from the current offset.
func (t *Tailer) drain() ([]Line, error) {
	var out []Line
	buf := make([]byte, 64*1024)
	for {
		n, err := t.f.ReadAt(buf, t.off)
		if n > 0 {
			out = append(out, t.split(buf[:n])...)
		}
		if errors.Is(err, io.EOF) || n == 0 {
			return out, nil
		}
		if err != nil {
			return out, err
		}
	}
}

// split appends data to the partial line and cuts out complete lines.
func (t *Tailer) split(data []byte) []Line {
	var out []Line
	t.off += int64(len(data))
	for {
		i := bytes.IndexByte(data, '\n')
		if i < 0 {
			t.partial = append(t.partial, data...)
			if len(t.partial) > maxPartial {
				t.partial, t.pOff = nil, t.off
			}
			return out
		}
		line := append(t.partial, data[:i]...)
		out = append(out, Line{Text: string(line), Off: t.pOff})
		t.pOff += int64(len(line)) + 1
		t.partial = nil
		data = data[i+1:]
	}
}

func (t *Tailer) flushPartial() []Line {
	if len(t.partial) == 0 {
		return nil
	}
	l := Line{Text: string(t.partial), Off: t.pOff}
	t.partial = nil
	return []Line{l}
}
