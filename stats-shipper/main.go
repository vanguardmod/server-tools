// vanguard-stats-shipper: follows a VanguardMod server's games.log,
// assembles every finished match and sends it to vanguardmod.com
// (POST /api/v1/matches) with a server API key. Owner design "API +
// Log-Shipper" (2026-12-06): the mod itself stays free of network code
// and secrets; this companion process is the only thing that talks HTTP.
//
// Lifecycle: started next to etlded (Pterodactyl egg: background process
// of vanguard-start.sh; systemd: its own unit bound to the server unit).
// It never blocks or slows the game server — it only reads the log file.
//
// Durability: finished match → spool file (atomic rename) → resume
// offset saved → send with retry/backoff → delete on 2xx. A crash at any
// point re-reads the open match on the next start; the deterministic match
// id makes the website drop a second copy.
package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"github.com/vanguardmod/server-tools/stats-shipper/internal/match"
	"github.com/vanguardmod/server-tools/stats-shipper/internal/spool"
	"github.com/vanguardmod/server-tools/stats-shipper/internal/tail"
)

// version is set at build time (-ldflags "-X main.version=…") from VERSION.
var version = "dev"

// state is the resume file (state.json in the state dir).
type state struct {
	Version  int    `json:"version"`
	Instance string `json:"instance"` // random, part of every match id
	FileID   string `json:"file_id"`  // device:inode of games.log
	Offset   int64  `json:"offset"`   // where to start reading next time
}

type config struct {
	logPath   string
	endpoint  string
	key       string
	stateDir  string
	fromStart bool
	once      bool
	dryRun    bool
	poll      time.Duration
	parentPID int
	modVer    string
}

func main() {
	cfg, err := parseConfig(os.Args[1:])
	if err != nil {
		fmt.Fprintln(os.Stderr, "stats-shipper:", err)
		os.Exit(2)
	}
	logger := log.New(os.Stderr, "stats-shipper: ", log.LstdFlags)
	if err := run(cfg, logger); err != nil {
		logger.Print(err)
		os.Exit(1)
	}
}

// parseConfig reads flags with environment fallbacks. Env names match the
// Pterodactyl egg variables (STATS_URL, STATS_KEY); the key can also come
// from a file (systemd: never put a secret on the command line, where
// `ps` shows it to every local user).
func parseConfig(args []string) (config, error) {
	fs := flag.NewFlagSet("vanguard-stats-shipper", flag.ContinueOnError)
	var c config
	var keyFile string
	var showVersion bool
	fs.StringVar(&c.logPath, "log", os.Getenv("STATS_LOG"), "path of games.log (env STATS_LOG)")
	fs.StringVar(&c.endpoint, "url", envOr("STATS_URL", "https://vanguardmod.com"), "website base URL or full endpoint (env STATS_URL)")
	fs.StringVar(&keyFile, "key-file", os.Getenv("STATS_KEY_FILE"), "file holding the server API key (env STATS_KEY_FILE; else env STATS_KEY)")
	fs.StringVar(&c.stateDir, "state-dir", os.Getenv("STATS_STATE_DIR"), "directory for state.json and the spool (env STATS_STATE_DIR; default <log dir>/.stats-shipper)")
	fs.BoolVar(&c.fromStart, "from-start", false, "on the very first run read games.log from the beginning (default: from its end)")
	fs.BoolVar(&c.once, "once", false, "read to the end of the log, send the spool once, then exit")
	fs.BoolVar(&c.dryRun, "dry-run", false, "print finished matches as JSON to stdout instead of spooling/sending")
	fs.DurationVar(&c.poll, "poll", time.Second, "log poll interval")
	fs.IntVar(&c.parentPID, "parent-pid", 0, "exit when this process is gone (the egg passes the PID etlded runs as)")
	fs.StringVar(&c.modVer, "mod-version", os.Getenv("STATS_MOD_VERSION"), "VanguardMod version sent with each match (optional)")
	fs.BoolVar(&showVersion, "version", false, "print the version and exit")
	if err := fs.Parse(args); err != nil {
		return c, err
	}
	if showVersion {
		fmt.Println(version)
		os.Exit(0)
	}
	if c.logPath == "" {
		return c, errors.New("-log (or STATS_LOG) is required")
	}
	if strings.TrimSpace(c.endpoint) == "" {
		// An empty -url (e.g. systemd's ${VG_STATS_URL} on a host whose
		// defaults file predates the variable) means the default site.
		c.endpoint = "https://vanguardmod.com"
	}
	c.key = strings.TrimSpace(os.Getenv("STATS_KEY"))
	if keyFile != "" {
		b, err := os.ReadFile(keyFile)
		if err != nil {
			return c, fmt.Errorf("key file: %w", err)
		}
		c.key = strings.TrimSpace(string(b))
	}
	if !c.dryRun {
		if c.key == "" {
			return c, errors.New("no API key: set STATS_KEY or -key-file (create one on vanguardmod.com, server admin -> API keys, ability matches.submit)")
		}
		if !strings.HasPrefix(c.key, "vgm_") {
			return c, errors.New("the API key must start with vgm_")
		}
		ep, err := endpoint(c.endpoint)
		if err != nil {
			return c, err
		}
		c.endpoint = ep
	}
	if c.stateDir == "" {
		c.stateDir = filepath.Join(filepath.Dir(c.logPath), ".stats-shipper")
	}
	if c.poll < 100*time.Millisecond {
		c.poll = 100 * time.Millisecond
	}
	return c, nil
}

// endpoint accepts "https://vanguardmod.com" or the full endpoint URL.
// Plain http is allowed only for localhost (tests, a local website): the
// key travels in a header and must not cross the internet unencrypted.
func endpoint(raw string) (string, error) {
	u, err := url.Parse(strings.TrimSpace(raw))
	if err != nil || u.Host == "" {
		return "", fmt.Errorf("STATS_URL %q is not a URL", raw)
	}
	host := u.Hostname()
	if u.Scheme != "https" && !(u.Scheme == "http" && (host == "localhost" || host == "127.0.0.1" || host == "::1")) {
		return "", fmt.Errorf("STATS_URL must use https (http only for localhost)")
	}
	if u.Path == "" || u.Path == "/" {
		u.Path = "/api/v1/matches"
	}
	return u.String(), nil
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func run(cfg config, logger *log.Logger) error {
	if err := os.MkdirAll(cfg.stateDir, 0o700); err != nil {
		return err
	}
	st, fresh := loadState(cfg.stateDir)
	if st.Instance == "" {
		st.Instance = randomHex(16)
	}

	sp := &spool.Spool{Dir: filepath.Join(cfg.stateDir, "spool"), Max: 2000, Logf: logger.Printf}
	snd := &spool.Sender{
		URL:       cfg.endpoint,
		Key:       cfg.key,
		UserAgent: "vanguard-stats-shipper/" + version,
		Client:    &http.Client{Timeout: 20 * time.Second},
	}

	tl := &tail.Tailer{Path: cfg.logPath}
	resume := st.Offset
	if fresh && !cfg.fromStart {
		resume = -1 // first start: do not ship the server's whole history
	}
	if err := tl.Open(resume, st.FileID); err != nil {
		return err
	}
	defer tl.Close()

	asm := &match.Assembler{Instance: st.Instance, LogID: tl.ID()}
	logger.Printf("v%s following %s -> %s (state %s)", version, cfg.logPath, redactURL(cfg.endpoint, cfg.dryRun), cfg.stateDir)

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	emit := func(fin *match.Finished) {
		if fin == nil {
			return
		}
		fin.Payload.ModVersion = cfg.modVer
		n := 0
		for _, p := range fin.Payload.Participants {
			if p.Guid != nil {
				n++
			}
		}
		logger.Printf("match finished: %s %s (%s) %ds, %d participants, %d with GUID hash, id %s",
			fin.Payload.Map, fin.Payload.Mode, fin.Payload.Gametype, fin.Payload.DurationSeconds,
			len(fin.Payload.Participants), n, fin.Payload.MatchID)
		if cfg.dryRun {
			b, _ := json.MarshalIndent(fin.Payload, "", "  ")
			fmt.Println(string(b))
			return
		}
		if err := sp.Put(fin.Payload.MatchID, fin.Payload); err != nil {
			logger.Printf("spool: %v", err) // the resume point stays, so the match is re-read
		}
	}

	var nextSend time.Time // zero = send now
	for {
		lines, rotated, err := tl.Poll()
		if err != nil {
			logger.Printf("read %s: %v", cfg.logPath, err)
		}
		now := time.Now()
		if rotated {
			emit(asm.IdleFlush(now, 0)) // an exited match cannot continue in a new file
			asm = &match.Assembler{Instance: st.Instance, LogID: tl.ID()}
		}
		for _, l := range lines {
			emit(asm.Feed(l.Text, l.Off, now))
		}
		emit(asm.IdleFlush(now, 10*time.Minute))

		// Resume point: the open match's InitGame, else everything read.
		off := tl.Consumed()
		if o, ok := asm.InProgress(); ok {
			off = o
		}
		if !cfg.dryRun && (off != st.Offset || tl.ID() != st.FileID) {
			st.Offset, st.FileID = off, tl.ID()
			if err := saveState(cfg.stateDir, st); err != nil {
				logger.Printf("state: %v", err)
			}
		}

		if !cfg.dryRun && !now.Before(nextSend) {
			if wait := snd.Flush(ctx, sp); wait > 0 {
				nextSend = time.Now().Add(wait)
			} else {
				nextSend = time.Now().Add(30 * time.Second) // periodic re-check of the spool
			}
		}
		if cfg.once && len(lines) == 0 {
			return nil
		}
		if cfg.parentPID > 0 && !alive(cfg.parentPID) {
			logger.Printf("server process %d is gone - stopping", cfg.parentPID)
			finalFlush(snd, sp)
			return nil
		}
		select {
		case <-ctx.Done():
			logger.Print("stop signal - stopping")
			finalFlush(snd, sp)
			return nil
		case <-time.After(cfg.poll):
		}
	}
}

// finalFlush gives a just-finished match one short chance to leave before
// the process ends; whatever does not make it stays in the spool.
func finalFlush(snd *spool.Sender, sp *spool.Spool) {
	if snd.Key == "" {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	snd.Flush(ctx, sp)
}

// alive: signal 0 checks existence without touching the process.
func alive(pid int) bool {
	err := syscall.Kill(pid, 0)
	return err == nil || errors.Is(err, syscall.EPERM)
}

func loadState(dir string) (state, bool) {
	var st state
	b, err := os.ReadFile(filepath.Join(dir, "state.json"))
	if err != nil {
		return state{Version: 1}, true
	}
	if json.Unmarshal(b, &st) != nil || st.Version != 1 {
		return state{Version: 1}, true
	}
	return st, false
}

func saveState(dir string, st state) error {
	b, _ := json.Marshal(st)
	tmp := filepath.Join(dir, ".state.json.tmp")
	if err := os.WriteFile(tmp, b, 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, filepath.Join(dir, "state.json"))
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

// redactURL prints only scheme://host/path — never a key (the key is a
// header, but a careless admin could paste it into the URL).
func redactURL(raw string, dry bool) string {
	if dry {
		return "stdout (dry run)"
	}
	u, err := url.Parse(raw)
	if err != nil {
		return "?"
	}
	return u.Scheme + "://" + u.Host + u.Path
}
