package main

import (
	"encoding/json"
	"io"
	"log"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"
)

func TestEndpoint(t *testing.T) {
	for in, want := range map[string]string{
		"https://vanguardmod.com":                    "https://vanguardmod.com/api/v1/matches",
		"https://vanguardmod.com/":                   "https://vanguardmod.com/api/v1/matches",
		"https://staging.example.org/api/v1/matches": "https://staging.example.org/api/v1/matches",
		"http://127.0.0.1:8077":                      "http://127.0.0.1:8077/api/v1/matches",
	} {
		got, err := endpoint(in)
		if err != nil || got != want {
			t.Fatalf("%s -> %q %v", in, got, err)
		}
	}
	for _, bad := range []string{"http://vanguardmod.com", "vanguardmod.com", "ftp://x/"} {
		if _, err := endpoint(bad); err == nil {
			t.Fatalf("%s accepted", bad)
		}
	}
}

func TestParseConfigNeedsKey(t *testing.T) {
	t.Setenv("STATS_KEY", "")
	if _, err := parseConfig([]string{"-log", "g.log"}); err == nil {
		t.Fatal("missing key accepted")
	}
	t.Setenv("STATS_KEY", "nope")
	if _, err := parseConfig([]string{"-log", "g.log"}); err == nil {
		t.Fatal("key without vgm_ accepted")
	}
	kf := filepath.Join(t.TempDir(), "key")
	os.WriteFile(kf, []byte("vgm_fromfile\n"), 0o600)
	c, err := parseConfig([]string{"-log", "/srv/x/vanguard/games.log", "-key-file", kf})
	if err != nil || c.key != "vgm_fromfile" || c.stateDir != "/srv/x/vanguard/.stats-shipper" {
		t.Fatalf("%+v %v", c, err)
	}
	if _, err := parseConfig([]string{"-log", "g.log", "-dry-run"}); err != nil {
		t.Fatalf("dry run needs no key: %v", err)
	}
}

// Whole pipeline against a fake website: the rig fixture yields exactly
// one POST; a second run with the same state dir sends nothing again
// (resume offset), and after deleting only the spool a full re-read
// produces the same match_id (website-side idempotency).
func TestRunOnceEndToEnd(t *testing.T) {
	var mu sync.Mutex
	var ids []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		var p struct {
			MatchID      string            `json:"match_id"`
			Participants []json.RawMessage `json:"participants"`
		}
		if json.Unmarshal(b, &p) != nil || r.Header.Get("Authorization") != "Bearer vgm_test" || r.URL.Path != "/api/v1/matches" {
			w.WriteHeader(400)
			return
		}
		mu.Lock()
		ids = append(ids, p.MatchID)
		mu.Unlock()
		w.WriteHeader(201)
	}))
	defer srv.Close()

	dir := t.TempDir()
	logPath := filepath.Join(dir, "games.log")
	src, _ := os.ReadFile("internal/match/testdata/rig_bots_fun_dogtags.log")
	os.WriteFile(logPath, src, 0o644)
	cfg := config{logPath: logPath, endpoint: srv.URL + "/api/v1/matches", key: "vgm_test",
		stateDir: filepath.Join(dir, "state"), fromStart: true, once: true, poll: 100 * time.Millisecond}
	quiet := log.New(io.Discard, "", 0)

	if err := run(cfg, quiet); err != nil {
		t.Fatal(err)
	}
	if len(ids) != 1 {
		t.Fatalf("posts = %d", len(ids))
	}
	if err := run(cfg, quiet); err != nil || len(ids) != 1 {
		t.Fatalf("second run posted again: %d %v", len(ids), err)
	}
	// Forget the resume offset but keep the installation id: same id again.
	b, _ := os.ReadFile(filepath.Join(dir, "state", "state.json"))
	var st state
	json.Unmarshal(b, &st)
	st.Offset = 0
	b, _ = json.Marshal(st)
	os.WriteFile(filepath.Join(dir, "state", "state.json"), b, 0o600)
	if err := run(cfg, quiet); err != nil || len(ids) != 2 || ids[0] != ids[1] {
		t.Fatalf("re-read ids = %v %v", ids, err)
	}
}
