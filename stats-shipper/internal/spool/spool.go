// Package spool keeps finished matches on disk until the website has
// accepted them, and sends them with retry + backoff. A network outage, a
// website deploy or a shipper restart therefore loses nothing: a match is
// written to the spool BEFORE the tailer moves its resume point past it,
// and a file is deleted only after a 2xx answer.
package spool

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/rand/v2"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// Spool is a directory of pending match files (<unix-nanos>-<match_id>.json,
// so a name sort is oldest first) plus rejected/ for matches the website
// refused as invalid (kept for the admin to inspect, never retried).
type Spool struct {
	Dir string
	// Max pending files; beyond it the oldest is dropped (with a log line)
	// so a server whose key is wrong for months cannot fill the disk.
	Max int
	// Logf receives one line per event; nil = silent.
	Logf func(format string, args ...any)
}

const rejectedKeep = 100 // newest rejected files kept

func (s *Spool) logf(format string, args ...any) {
	if s.Logf != nil {
		s.Logf(format, args...)
	}
}

// Put stores one match atomically (temp file + rename: a crash never
// leaves half a JSON document that would then be rejected forever).
func (s *Spool) Put(matchID string, payload any) error {
	if err := os.MkdirAll(s.Dir, 0o700); err != nil {
		return err
	}
	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	name := fmt.Sprintf("%020d-%s.json", time.Now().UnixNano(), safe(matchID))
	tmp := filepath.Join(s.Dir, "."+name+".tmp")
	if err := os.WriteFile(tmp, data, 0o600); err != nil {
		return err
	}
	if err := os.Rename(tmp, filepath.Join(s.Dir, name)); err != nil {
		return err
	}
	s.trim()
	return nil
}

// Pending lists the spooled files, oldest first.
func (s *Spool) Pending() ([]string, error) {
	ents, err := os.ReadDir(s.Dir)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var out []string
	for _, e := range ents {
		if !e.IsDir() && strings.HasSuffix(e.Name(), ".json") && !strings.HasPrefix(e.Name(), ".") {
			out = append(out, e.Name())
		}
	}
	sort.Strings(out)
	return out, nil
}

func (s *Spool) trim() {
	if s.Max <= 0 {
		return
	}
	files, _ := s.Pending()
	for len(files) > s.Max {
		s.logf("spool full (%d files): dropping oldest %s", len(files), files[0])
		_ = os.Remove(filepath.Join(s.Dir, files[0]))
		files = files[1:]
	}
}

func (s *Spool) reject(name, why string) {
	dir := filepath.Join(s.Dir, "rejected")
	_ = os.MkdirAll(dir, 0o700)
	_ = os.Rename(filepath.Join(s.Dir, name), filepath.Join(dir, name))
	_ = os.WriteFile(filepath.Join(dir, name+".reason"), []byte(why+"\n"), 0o600)
	ents, _ := os.ReadDir(dir)
	var js []string
	for _, e := range ents {
		if strings.HasSuffix(e.Name(), ".json") {
			js = append(js, e.Name())
		}
	}
	sort.Strings(js)
	for len(js) > rejectedKeep {
		_ = os.Remove(filepath.Join(dir, js[0]))
		_ = os.Remove(filepath.Join(dir, js[0]+".reason"))
		js = js[1:]
	}
}

// Sender posts spooled matches to the website.
type Sender struct {
	URL       string // full endpoint, e.g. https://vanguardmod.com/api/v1/matches
	Key       string // server API key with ability matches.submit; never logged
	UserAgent string
	Client    *http.Client

	backoff time.Duration
}

// Backoff bounds: first retry after 5 s, doubling up to 10 min. An auth
// problem (401/403: wrong/revoked key, server not verified) waits the
// maximum right away — it needs the admin, not a fast retry.
const (
	minBackoff = 5 * time.Second
	maxBackoff = 10 * time.Minute
	// pace keeps a spool flush after an outage under the website's
	// 30 requests/minute limit.
	pace = 2500 * time.Millisecond
)

// Flush sends pending files oldest first until the spool is empty or a
// retryable failure occurs. It returns how long to wait before the next
// Flush (0 = spool empty, call again when something new is put).
func (snd *Sender) Flush(ctx context.Context, s *Spool) time.Duration {
	files, err := s.Pending()
	if err != nil {
		s.logf("spool: %v", err)
		return snd.fail(false)
	}
	for i, name := range files {
		if i > 0 {
			select {
			case <-ctx.Done():
				return 0
			case <-time.After(pace):
			}
		}
		data, err := os.ReadFile(filepath.Join(s.Dir, name))
		if err != nil {
			s.logf("spool: read %s: %v", name, err)
			continue
		}
		status, retryAfter, body, err := snd.post(ctx, data)
		switch {
		case err != nil:
			s.logf("send %s: %v (retrying)", name, err)
			return snd.fail(false)
		case status >= 200 && status < 300:
			s.logf("sent %s: %d %s", name, status, oneLine(body))
			_ = os.Remove(filepath.Join(s.Dir, name))
			snd.backoff = 0
		case status == http.StatusBadRequest || status == http.StatusRequestEntityTooLarge || status == http.StatusUnprocessableEntity:
			// The same bytes would fail the same way forever.
			s.logf("rejected %s: %d %s (moved to rejected/)", name, status, oneLine(body))
			s.reject(name, fmt.Sprintf("HTTP %d %s", status, oneLine(body)))
		case status == http.StatusUnauthorized || status == http.StatusForbidden:
			s.logf("send %s: HTTP %d %s - check STATS_KEY (ability matches.submit) and that the server is verified on the website; keeping the spool", name, status, oneLine(body))
			return snd.fail(true)
		case status == http.StatusTooManyRequests && retryAfter > 0:
			s.logf("send %s: rate limited, retry in %s", name, retryAfter)
			return min(retryAfter, maxBackoff)
		default:
			s.logf("send %s: HTTP %d (retrying)", name, status)
			return snd.fail(false)
		}
	}
	return 0
}

func (snd *Sender) fail(auth bool) time.Duration {
	if auth {
		snd.backoff = maxBackoff
	} else if snd.backoff == 0 {
		snd.backoff = minBackoff
	} else {
		snd.backoff = min(snd.backoff*2, maxBackoff)
	}
	// ±20 % jitter: many servers coming back after the same website
	// outage must not retry in lockstep.
	j := 0.8 + 0.4*rand.Float64()
	return time.Duration(float64(snd.backoff) * j)
}

func (snd *Sender) post(ctx context.Context, data []byte) (int, time.Duration, string, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, snd.URL, bytes.NewReader(data))
	if err != nil {
		return 0, 0, "", err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Authorization", "Bearer "+snd.Key)
	if snd.UserAgent != "" {
		req.Header.Set("User-Agent", snd.UserAgent)
	}
	c := snd.Client
	if c == nil {
		c = &http.Client{Timeout: 20 * time.Second}
	}
	resp, err := c.Do(req)
	if err != nil {
		return 0, 0, "", err
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 2048))
	var ra time.Duration
	if v, err := strconv.Atoi(resp.Header.Get("Retry-After")); err == nil && v > 0 {
		ra = time.Duration(v) * time.Second
	}
	return resp.StatusCode, ra, string(body), nil
}

func oneLine(s string) string {
	s = strings.Join(strings.Fields(s), " ")
	if len(s) > 200 {
		s = s[:200] + "…"
	}
	return s
}

// safe keeps file names to [0-9a-f-] (match ids are UUIDs anyway).
func safe(id string) string {
	return strings.Map(func(r rune) rune {
		if (r >= '0' && r <= '9') || (r >= 'a' && r <= 'f') || r == '-' {
			return r
		}
		return -1
	}, id)
}
