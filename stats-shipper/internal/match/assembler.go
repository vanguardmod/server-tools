package match

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Assembler builds matches from games.log lines, one line at a time.
//
// A match is the stretch between `InitGame:` and the next `ShutdownGame:`
// (or the next `InitGame:` if the server died without one). Only a match
// that reached `Exit:` is emitted: warmup segments, map_restarts and votes
// that change the map before the end are not finished matches and would
// only add noise rounds to the website.
//
// Lines used (ETLegacy + VanguardMod, verified against a rig games.log):
//
//	InitGame: <cs> mode=<cup|fun>      start, mode
//	map: <name> / gametype: <name>     map, gametype (logged right after)
//	gametime: Sun Dec 06 12:00:53 2026 wall-clock start (server local time)
//	ClientUserinfoChanged: <n> n\<name>\t\<team>…  name, team 1/2/3
//	VG_Player: client=<n> guid=<hash|bot|-> team=<…>  GUID hash (mod v0.15.0)
//	Kill: <killer> <victim> <mod>: …   kills/deaths
//	WeaponStats: <n> <rounds> <mask> … shots, hits, headshots, damage
//	ClientDisconnect: <n>              session end (slot may be reused)
//	Exit: <reason>                     match end (not "(already triggered)")
//	score: <xp>  ping: <p>  client: <n> <name>   final score per player
//	axis:<n>  allies:<n>               team scores
//	VG_Match: winner=<axis|allies|draw>  winner (mod, after v0.15.0)
//	VG_DogTag: stats client=<n> … collected=<n> denied=<n> guid=<…> …
//
// Timing: every line carries the g_logTimestamp prefix (default: level
// time in ms). Durations and play times come from those deltas, so a log
// re-read after a restart gives the same numbers; the absolute start is
// the `gametime:` line. Without a prefix (g_logTimestamp 0) the reading
// time is used, which is only exact while tailing live.
type Assembler struct {
	// Instance is a random id of this shipper installation (state dir),
	// LogID identifies the log file (device:inode). Both go into the
	// deterministic match id, see matchID.
	Instance string
	LogID    string

	cur      *game
	lastTOD  float64 // last HH:MM.SS value, for the midnight wrap
	todShift float64
}

// Finished is an emitted match plus the log offset its InitGame line
// started at (diagnostics).
type Finished struct {
	Payload     Payload
	StartOffset int64
}

// game is the match being assembled.
type game struct {
	startOffset int64
	initT       float64
	haveT       bool
	readStart   time.Time // reading time of InitGame (fallback start)
	gametime    time.Time // parsed `gametime:` line
	mode        string
	mapName     string
	gametype    string
	exited      bool
	exitT       float64
	exitRead    time.Time
	exitReason  string
	winner      string
	scoreAxis   *int
	scoreAllies *int
	active      map[int]*session // by client slot
	done        []*session       // disconnected sessions
	lastT       float64
	lastRead    time.Time
}

// session is one player in one slot from (first sight) to disconnect.
type session struct {
	client    int
	guid      string // "" unknown, "bot", or 64 hex
	name      string
	team      string // axis|allies|spectator|""
	teamSince float64
	timeAxis  float64
	timeAll   float64
	kills     int
	deaths    int
	score     int
	hits      int
	shots     int
	heads     int
	dmgGiven  int
	dmgRecv   int
	dogtags   *DogTags
}

// prefix matches every g_logTimestamp shape G_LogPrintf writes:
// "%8i " (level time ms, default), "%3i:%02i " / "%i:%02i" (startup
// relative), "HH:MM.SS " (vanilla wall clock) — or nothing.
var (
	reTOD   = regexp.MustCompile(`^(\d{2}):(\d{2})\.(\d{2}) `)
	reMinS  = regexp.MustCompile(`^\s*(\d+):(\d{2}) ?`)
	reMs    = regexp.MustCompile(`^\s*(\d+) `)
	reKill  = regexp.MustCompile(`^Kill: (\d+) (\d+) (\d+):`)
	reScore = regexp.MustCompile(`^score: (-?\d+)\s+ping: \d+\s+client: (\d+) `)
	reTeams = regexp.MustCompile(`^axis:(-?\d+)\s+allies:(-?\d+)\s*$`)
	reVGP   = regexp.MustCompile(`^VG_Player: client=(\d{1,2}) guid=([0-9a-f]{64}|bot|-) team=(axis|allies|spectator)\s*$`)
	reVGM   = regexp.MustCompile(`^VG_Match: winner=(axis|allies|draw)\s*$`)
	reDTS   = regexp.MustCompile(`^VG_DogTag: stats client=(\d{1,2}) team=(axis|allies) collected=(\d{1,4}) denied=(\d{1,4}) guid=([0-9a-f]{64}|bot|-) mode=\w+ name=`)
	reSlot  = regexp.MustCompile(`^(\d{1,2})\b`)
)

// gametypes maps ETLegacy's gameNames[] (the `gametype:` line) to the
// website's enum. Single Player / Cooperative never run on a server and
// are not accepted by the website, so such a match is dropped.
var gametypes = map[string]string{
	"Objective":         "objective",
	"Stopwatch":         "stopwatch",
	"Campaign":          "campaign",
	"Last Man Standing": "lms",
	"Map Voting":        "mapvoting",
}

const worldEntity = 1022 // ENTITYNUM_WORLD: falling, drowning, map hazards

// stamp splits a raw line into its time value (seconds, ok=false when the
// line has no prefix) and the payload text.
func (a *Assembler) stamp(line string) (float64, bool, string) {
	if m := reTOD.FindStringSubmatch(line); m != nil {
		h, _ := strconv.Atoi(m[1])
		mi, _ := strconv.Atoi(m[2])
		s, _ := strconv.Atoi(m[3])
		t := float64(h*3600+mi*60+s) + a.todShift
		// Wall-clock prefix wraps at midnight: keep the timeline monotonic.
		if t+43200 < a.lastTOD {
			a.todShift += 86400
			t += 86400
		}
		a.lastTOD = t
		return t, true, line[len(m[0]):]
	}
	if m := reMinS.FindStringSubmatch(line); m != nil {
		mi, _ := strconv.Atoi(m[1])
		s, _ := strconv.Atoi(m[2])
		return float64(mi*60 + s), true, line[len(m[0]):]
	}
	if m := reMs.FindStringSubmatch(line); m != nil {
		ms, _ := strconv.ParseInt(m[1], 10, 64)
		return float64(ms) / 1000, true, line[len(m[0]):]
	}
	return 0, false, strings.TrimLeft(line, " ")
}

// InProgress reports whether a match is open and the log offset of its
// InitGame line. The tailer stores that offset as the resume point, so a
// restart re-reads the open match from its start instead of losing it.
func (a *Assembler) InProgress() (int64, bool) {
	if a.cur == nil {
		return 0, false
	}
	return a.cur.startOffset, true
}

// Feed processes one complete line (without the newline) that starts at
// byte offset off of the log; now is the reading time. It returns the
// match finished by this line, if any.
func (a *Assembler) Feed(line string, off int64, now time.Time) *Finished {
	line = strings.TrimRight(line, "\r")
	t, haveT, text := a.stamp(line)

	switch {
	case strings.HasPrefix(text, "InitGame:"):
		fin := a.finish()
		a.cur = &game{
			startOffset: off,
			initT:       t,
			haveT:       haveT,
			readStart:   now,
			mode:        modeOf(text),
			active:      map[int]*session{},
		}
		a.cur.lastT, a.cur.lastRead = t, now
		return fin
	case strings.HasPrefix(text, "ShutdownGame:"):
		return a.finish()
	}

	g := a.cur
	if g == nil {
		return nil // lines before the first InitGame we saw: no context
	}
	if !haveT {
		// No log prefix: measure in reading time relative to InitGame.
		t = now.Sub(g.readStart).Seconds() + g.initT
	}
	g.lastT, g.lastRead = t, now

	switch {
	case strings.HasPrefix(text, "map: "):
		g.mapName = strings.TrimSpace(text[5:])
	case strings.HasPrefix(text, "gametype: "):
		g.gametype = gametypes[strings.TrimSpace(text[10:])]
	case strings.HasPrefix(text, "gametime: "):
		if ts, err := time.ParseInLocation("Mon Jan 02 15:04:05 2006", strings.TrimSpace(text[10:]), time.Local); err == nil {
			g.gametime = ts
		}
	case strings.HasPrefix(text, "ClientUserinfoChanged: "):
		g.userinfo(text[len("ClientUserinfoChanged: "):], t)
	case strings.HasPrefix(text, "VG_Player: "):
		if m := reVGP.FindStringSubmatch(text); m != nil {
			s := g.slot(atoi(m[1]))
			if m[2] != "-" {
				s.guid = m[2]
			}
			if !g.exited {
				s.setTeam(m[3], t)
			}
		}
	case strings.HasPrefix(text, "Kill: "):
		if m := reKill.FindStringSubmatch(text); m != nil && !g.exited {
			g.kill(atoi(m[1]), atoi(m[2]))
		}
	case strings.HasPrefix(text, "WeaponStats: "):
		g.weaponStats(text[len("WeaponStats: "):])
	case strings.HasPrefix(text, "ClientDisconnect: "):
		if m := reSlot.FindStringSubmatch(text[len("ClientDisconnect: "):]); m != nil {
			g.disconnect(atoi(m[1]), t)
		}
	case strings.HasPrefix(text, "Exit: "):
		reason := strings.TrimSpace(text[6:])
		if !g.exited && !strings.HasSuffix(reason, "(already triggered)") {
			g.exited, g.exitT, g.exitRead, g.exitReason = true, t, now, reason
			for _, s := range g.active {
				s.closeTeam(t)
			}
		}
	case strings.HasPrefix(text, "score: "):
		if m := reScore.FindStringSubmatch(text); m != nil {
			g.slot(atoi(m[2])).score = atoi(m[1])
		}
	case strings.HasPrefix(text, "axis:"):
		if m := reTeams.FindStringSubmatch(text); m != nil {
			ax, al := clampScore(atoi(m[1])), clampScore(atoi(m[2]))
			g.scoreAxis, g.scoreAllies = &ax, &al
		}
	case strings.HasPrefix(text, "VG_Match: "):
		if m := reVGM.FindStringSubmatch(text); m != nil {
			g.winner = m[1]
		}
	case strings.HasPrefix(text, "VG_DogTag: stats client="):
		if m := reDTS.FindStringSubmatch(text); m != nil {
			s := g.slot(atoi(m[1]))
			s.dogtags = &DogTags{Collected: atoi(m[3]), Denied: atoi(m[4])}
			if m[5] != "-" && s.guid == "" {
				s.guid = m[5] // fallback for logs without VG_Player
			}
		}
	}
	return nil
}

// IdleFlush finishes a match that reached Exit but whose ShutdownGame
// never came (server killed during the intermission), once nothing was
// read for idle. Returns nil otherwise.
func (a *Assembler) IdleFlush(now time.Time, idle time.Duration) *Finished {
	if a.cur == nil || !a.cur.exited || now.Sub(a.cur.lastRead) < idle {
		return nil
	}
	return a.finish()
}

func (g *game) slot(n int) *session {
	if s, ok := g.active[n]; ok {
		return s
	}
	s := &session{client: n}
	g.active[n] = s
	return s
}

// userinfo reads name (n) and team (t) from the player configstring.
func (g *game) userinfo(rest string, t float64) {
	m := reSlot.FindStringSubmatch(rest)
	if m == nil {
		return
	}
	s := g.slot(atoi(m[1]))
	parts := strings.Split(strings.TrimSpace(rest[len(m[1]):]), `\`)
	for i := 0; i+1 < len(parts); i += 2 {
		switch parts[i] {
		case "n":
			s.name = parts[i+1]
		case "t":
			if g.exited {
				continue // teams are frozen once the match is over
			}
			switch parts[i+1] {
			case "1":
				s.setTeam("axis", t)
			case "2":
				s.setTeam("allies", t)
			default:
				s.setTeam("spectator", t)
			}
		}
	}
}

func (s *session) setTeam(team string, t float64) {
	if team == s.team {
		return
	}
	s.closeTeam(t)
	s.team, s.teamSince = team, t
}

// closeTeam books the time since the last team change onto the team.
func (s *session) closeTeam(t float64) {
	if d := t - s.teamSince; d > 0 {
		switch s.team {
		case "axis":
			s.timeAxis += d
		case "allies":
			s.timeAll += d
		}
	}
	s.teamSince = t
}

// kill counts a death for the victim and a kill for the killer — not for
// suicides, world kills or team kills (ET's own scoring punishes those;
// counting them as kills would reward team killing on the leaderboard).
func (g *game) kill(killer, victim int) {
	v := g.slot(victim)
	v.deaths++
	if killer == victim || killer == worldEntity || killer < 0 || killer > 63 {
		return
	}
	k := g.slot(killer)
	if k.team != "" && k.team == v.team {
		return
	}
	k.kills++
}

// weaponStats decodes G_createStats: "<client> <rounds> <mask> {hits atts
// kills deaths headshots} per set mask bit, then damage_given
// damage_received …". The line is cumulative for the session, so the last
// one wins. Anything that does not decode cleanly is ignored.
func (g *game) weaponStats(rest string) {
	f := strings.Fields(rest)
	if len(f) < 3 {
		return
	}
	nums := make([]int64, 0, len(f))
	for _, x := range f {
		v, err := strconv.ParseInt(x, 10, 64)
		if err != nil {
			break // the float time-played percentage or "mode=…" ends the ints we need
		}
		nums = append(nums, v)
	}
	if len(nums) < 3 || nums[0] < 0 || nums[0] > 63 {
		return
	}
	mask := uint64(nums[2])
	var hits, shots, heads int64
	i := 3
	for bit := 0; bit < 64; bit++ {
		if mask&(1<<uint(bit)) == 0 {
			continue
		}
		if i+5 > len(nums) {
			return
		}
		hits += nums[i]
		shots += nums[i+1]
		heads += nums[i+4]
		i += 5
	}
	s := g.slot(int(nums[0]))
	s.hits, s.shots, s.heads = int(hits), int(shots), int(heads)
	if mask != 0 && i+2 <= len(nums) {
		s.dmgGiven, s.dmgRecv = int(nums[i]), int(nums[i+1])
	}
}

func (g *game) disconnect(n int, t float64) {
	s, ok := g.active[n]
	if !ok {
		return
	}
	if !g.exited {
		s.closeTeam(t)
	}
	delete(g.active, n)
	g.done = append(g.done, s)
}

// finish closes the open match and returns it if it is a finished match.
func (a *Assembler) finish() *Finished {
	g := a.cur
	a.cur = nil
	if g == nil || !g.exited || g.mapName == "" || g.gametype == "" {
		return nil
	}
	if g.mode != "cup" && g.mode != "fun" {
		return nil // pre-v0.7.0 log without mode=: cup/fun unknown
	}

	duration := g.exitT - g.initT
	if duration < 0 {
		duration = 0
	}
	start := g.gametime
	if start.IsZero() {
		start = g.readStart
	}
	end := start.Add(time.Duration(duration * float64(time.Second)))

	p := Payload{
		Schema:          1,
		MatchID:         a.matchID(g, start),
		Map:             g.mapName,
		Gametype:        g.gametype,
		Mode:            g.mode,
		StartedAt:       start.UTC().Format(time.RFC3339),
		EndedAt:         end.UTC().Format(time.RFC3339),
		DurationSeconds: int(duration),
		ScoreAxis:       g.scoreAxis,
		ScoreAllies:     g.scoreAllies,
		ExitReason:      truncate(g.exitReason, 64),
		Participants:    []Participant{},
	}
	if w := g.winner; w != "" {
		p.Winner = &w
	} else if w := winnerFromExit(g.exitReason); w != "" {
		p.Winner = &w
	}

	all := append(append([]*session{}, g.done...), sortedActive(g.active)...)
	for _, s := range all {
		if s.timeAxis == 0 && s.timeAll == 0 && s.team != "axis" && s.team != "allies" {
			continue // only ever a spectator: not a participant
		}
		team := s.team
		if s.timeAxis > s.timeAll {
			team = "axis"
		} else if s.timeAll > s.timeAxis {
			team = "allies"
		}
		if team != "axis" && team != "allies" {
			continue
		}
		part := Participant{
			Client:            s.client,
			Name:              truncate(s.name, 64),
			Team:              team,
			Bot:               s.guid == "bot",
			Kills:             s.kills,
			Deaths:            s.deaths,
			Score:             max(0, s.score),
			TimePlayedSeconds: int(s.timeAxis + s.timeAll),
			Headshots:         s.heads,
			DamageGiven:       s.dmgGiven,
			DamageReceived:    s.dmgRecv,
			ShotsFired:        s.shots,
			ShotsHit:          min(s.hits, s.shots),
			DogTags:           s.dogtags,
		}
		if part.Name == "" {
			part.Name = fmt.Sprintf("client %d", s.client)
		}
		if len(s.guid) == 64 {
			gu := s.guid
			part.Guid = &gu
		}
		if len(p.Participants) < 64 { // website limit (MAX_CLIENTS)
			p.Participants = append(p.Participants, part)
		}
	}
	return &Finished{Payload: p, StartOffset: g.startOffset}
}

// matchID is a deterministic RFC 4122-shaped id (version 5 layout over
// SHA-256): the same match read twice — after a shipper restart, which
// re-reads the open match from its InitGame offset — yields the same id,
// so the website's idempotency key drops the second copy.
func (a *Assembler) matchID(g *game, start time.Time) string {
	h := sha256.Sum256([]byte(fmt.Sprintf("%s|%s|%d|%d|%s", a.Instance, a.LogID, g.startOffset, start.Unix(), g.mapName)))
	b := h[:16]
	b[6] = (b[6] & 0x0f) | 0x50
	b[8] = (b[8] & 0x3f) | 0x80
	x := hex.EncodeToString(b)
	return x[0:8] + "-" + x[8:12] + "-" + x[12:16] + "-" + x[16:20] + "-" + x[20:32]
}

// winnerFromExit reads the winner from the exit texts that name it (LMS,
// surrender). Objective exits ("Timelimit hit.", "Wolf EndRound.") do
// not: there only the mod's VG_Match line knows the winner.
func winnerFromExit(reason string) string {
	switch reason {
	case "Allied team eliminated.", "Axis team wins by drawing First Blood.", "Axis team has the most survivors.", "Allies Surrender":
		return "axis"
	case "Axis team eliminated.", "Allied team wins by drawing First Blood.", "Allied team has the most survivors.", "Axis Surrender":
		return "allies"
	}
	return ""
}

func modeOf(text string) string {
	if i := strings.LastIndex(text, " mode="); i >= 0 {
		return strings.TrimSpace(text[i+6:])
	}
	return ""
}

func sortedActive(m map[int]*session) []*session {
	out := make([]*session, 0, len(m))
	for n := 0; n < 64; n++ {
		if s, ok := m[n]; ok {
			out = append(out, s)
		}
	}
	return out
}

func atoi(s string) int {
	v, _ := strconv.Atoi(s)
	return v
}

func clampScore(v int) int {
	return min(max(v, 0), 65535)
}

func truncate(s string, n int) string {
	r := []rune(s)
	if len(r) > n {
		return string(r[:n])
	}
	return s
}
