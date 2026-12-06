package tail

import (
	"os"
	"path/filepath"
	"testing"
)

func appendTo(t *testing.T, path, s string) {
	t.Helper()
	f, err := os.OpenFile(path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.WriteString(s); err != nil {
		t.Fatal(err)
	}
	f.Close()
}

func texts(ls []Line) []string {
	out := make([]string, len(ls))
	for i, l := range ls {
		out[i] = l.Text
	}
	return out
}

func eq(t *testing.T, got []Line, want ...string) {
	t.Helper()
	g := texts(got)
	if len(g) != len(want) {
		t.Fatalf("got %q, want %q", g, want)
	}
	for i := range g {
		if g[i] != want[i] {
			t.Fatalf("got %q, want %q", g, want)
		}
	}
}

func TestPartialLinesAndOffsets(t *testing.T) {
	p := filepath.Join(t.TempDir(), "games.log")
	appendTo(t, p, "one\ntw")
	tl := &Tailer{Path: p}
	if err := tl.Open(0, ""); err != nil {
		t.Fatal(err)
	}
	ls, _, _ := tl.Poll()
	eq(t, ls, "one")
	appendTo(t, p, "o\nthree\n")
	ls, _, _ = tl.Poll()
	eq(t, ls, "two", "three")
	if ls[0].Off != 4 || ls[1].Off != 8 {
		t.Fatalf("offsets %d %d", ls[0].Off, ls[1].Off)
	}
}

func TestResumeAtOffsetAndFromEnd(t *testing.T) {
	p := filepath.Join(t.TempDir(), "games.log")
	appendTo(t, p, "a\nb\nc\n")
	fi, _ := os.Stat(p)

	tl := &Tailer{Path: p}
	tl.Open(2, fileID(fi))
	ls, _, _ := tl.Poll()
	eq(t, ls, "b", "c")

	end := &Tailer{Path: p}
	end.Open(-1, "")
	ls, _, _ = end.Poll()
	eq(t, ls)
	appendTo(t, p, "d\n")
	ls, _, _ = end.Poll()
	eq(t, ls, "d")

	// Saved id of another file (rotated while down) → start at 0.
	other := &Tailer{Path: p}
	other.Open(4, "999:999")
	ls, _, _ = other.Poll()
	eq(t, ls, "a", "b", "c", "d")
}

func TestRenameRotationDrainsOldFile(t *testing.T) {
	dir := t.TempDir()
	p := filepath.Join(dir, "games.log")
	appendTo(t, p, "old1\n")
	tl := &Tailer{Path: p}
	tl.Open(0, "")
	ls, _, _ := tl.Poll()
	eq(t, ls, "old1")

	appendTo(t, p, "old2\n") // written before the rename, not yet read
	if err := os.Rename(p, p+".1"); err != nil {
		t.Fatal(err)
	}
	appendTo(t, p, "new1\n")
	ls, rotated, err := tl.Poll()
	if err != nil || !rotated {
		t.Fatalf("rotated=%v err=%v", rotated, err)
	}
	eq(t, ls, "old2", "new1")
}

func TestCopyTruncate(t *testing.T) {
	p := filepath.Join(t.TempDir(), "games.log")
	appendTo(t, p, "aaaa\nbbbb\n")
	tl := &Tailer{Path: p}
	tl.Open(0, "")
	tl.Poll()
	if err := os.Truncate(p, 0); err != nil {
		t.Fatal(err)
	}
	appendTo(t, p, "c\n")
	ls, rotated, _ := tl.Poll()
	if rotated {
		t.Fatal("copytruncate must not reset the match context")
	}
	eq(t, ls, "c")
}

func TestMissingFileAppearsLater(t *testing.T) {
	p := filepath.Join(t.TempDir(), "games.log")
	tl := &Tailer{Path: p}
	if err := tl.Open(-1, ""); err != nil {
		t.Fatal(err)
	}
	ls, _, err := tl.Poll()
	if err != nil || len(ls) != 0 {
		t.Fatalf("%v %v", ls, err)
	}
	appendTo(t, p, "first\n")
	ls, _, _ = tl.Poll()
	eq(t, ls, "first")
}
