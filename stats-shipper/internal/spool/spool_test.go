package spool

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestPutPendingOrderAndTrim(t *testing.T) {
	s := &Spool{Dir: t.TempDir(), Max: 2}
	for _, id := range []string{"aaaa", "bbbb", "cccc"} {
		if err := s.Put(id, map[string]string{"match_id": id}); err != nil {
			t.Fatal(err)
		}
	}
	files, _ := s.Pending()
	if len(files) != 2 || !strings.HasSuffix(files[0], "-bbbb.json") || !strings.HasSuffix(files[1], "-cccc.json") {
		t.Fatalf("files = %v", files)
	}
}

// The website answers 503 twice (outage), then 201: nothing is lost, the
// file goes away only after the 2xx, and the key travels as Bearer token.
func TestFlushRetriesUntilAccepted(t *testing.T) {
	var calls atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer vgm_test" || r.Header.Get("Content-Type") != "application/json" {
			w.WriteHeader(401)
			return
		}
		b, _ := io.ReadAll(r.Body)
		if !strings.Contains(string(b), `"match_id":"m1"`) {
			w.WriteHeader(400)
			return
		}
		if calls.Add(1) <= 2 {
			w.WriteHeader(503)
			return
		}
		w.WriteHeader(201)
		w.Write([]byte(`{"ok":true}`))
	}))
	defer srv.Close()

	s := &Spool{Dir: t.TempDir()}
	s.Put("m1", map[string]string{"match_id": "m1"})
	snd := &Sender{URL: srv.URL, Key: "vgm_test"}

	w1 := snd.Flush(context.Background(), s)
	w2 := snd.Flush(context.Background(), s)
	if w1 < 4*time.Second || w1 > 6*time.Second || w2 < 8*time.Second || w2 > 12*time.Second {
		t.Fatalf("backoff %v then %v", w1, w2)
	}
	if files, _ := s.Pending(); len(files) != 1 {
		t.Fatal("file lost during outage")
	}
	if w := snd.Flush(context.Background(), s); w != 0 {
		t.Fatalf("wait after success = %v", w)
	}
	if files, _ := s.Pending(); len(files) != 0 {
		t.Fatal("file not removed after 201")
	}
}

func TestFlushNetworkDownKeepsFile(t *testing.T) {
	s := &Spool{Dir: t.TempDir()}
	s.Put("m1", map[string]string{"match_id": "m1"})
	snd := &Sender{URL: "http://127.0.0.1:1/api/v1/matches", Key: "k", Client: &http.Client{Timeout: time.Second}}
	if w := snd.Flush(context.Background(), s); w == 0 {
		t.Fatal("expected a retry wait")
	}
	if files, _ := s.Pending(); len(files) != 1 {
		t.Fatal("file lost")
	}
}

func TestRejectedAndAuthAndRateLimit(t *testing.T) {
	status := 422
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if status == 429 {
			w.Header().Set("Retry-After", "42")
		}
		w.WriteHeader(status)
		w.Write([]byte(`{"message":"x"}`))
	}))
	defer srv.Close()
	snd := &Sender{URL: srv.URL, Key: "k"}

	// 422: moved to rejected/ with a reason file, never retried.
	s := &Spool{Dir: t.TempDir()}
	s.Put("m1", map[string]string{})
	if w := snd.Flush(context.Background(), s); w != 0 {
		t.Fatalf("422 wait = %v", w)
	}
	rej, _ := filepath.Glob(filepath.Join(s.Dir, "rejected", "*.json.reason"))
	if files, _ := s.Pending(); len(files) != 0 || len(rej) != 1 {
		t.Fatal("422 not rejected")
	}
	if b, _ := os.ReadFile(rej[0]); !strings.Contains(string(b), "HTTP 422") {
		t.Fatalf("reason = %s", b)
	}

	// 403 (unverified / wrong key): keep the file, wait long.
	status = 403
	s.Put("m2", map[string]string{})
	if w := snd.Flush(context.Background(), s); w < 7*time.Minute {
		t.Fatalf("auth wait = %v", w)
	}
	if files, _ := s.Pending(); len(files) != 1 {
		t.Fatal("403 dropped the match")
	}

	// 429 with Retry-After is honoured.
	status = 429
	if w := snd.Flush(context.Background(), s); w != 42*time.Second {
		t.Fatalf("429 wait = %v", w)
	}
}
