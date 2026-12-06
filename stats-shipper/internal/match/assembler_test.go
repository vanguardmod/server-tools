package match

import (
	"bufio"
	"os"
	"strings"
	"testing"
	"time"
)

// feedFile runs a whole fixture through a fresh assembler and returns every
// emitted match. Offsets are the real byte offsets of each line.
func feedFile(t *testing.T, path string) []Finished {
	t.Helper()
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	a := &Assembler{Instance: "test", LogID: "1:2"}
	var out []Finished
	var off int64
	now := time.Date(2026, 12, 6, 12, 0, 0, 0, time.UTC)
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		line := sc.Text()
		if fin := a.Feed(line, off, now); fin != nil {
			out = append(out, *fin)
		}
		off += int64(len(line)) + 1
	}
	return out
}

func feedLines(a *Assembler, lines ...string) []Finished {
	var out []Finished
	var off int64
	now := time.Date(2026, 12, 6, 12, 0, 0, 0, time.UTC)
	for _, l := range lines {
		if fin := a.Feed(l, off, now); fin != nil {
			out = append(out, *fin)
		}
		off += int64(len(l)) + 1
	}
	return out
}

// Recorded on a VanguardMod rig (headless etlded, 8 Omni-bots, oasis, fun
// mode with vg_fun_dogtags 1, mod main with the VG_Player line). It holds a
// warmup segment ended by ShutdownGame without Exit, one full match, and a
// trailing open warmup — exactly one match must come out.
func TestRigFixtureBotsFunDogTags(t *testing.T) {
	got := feedFile(t, "testdata/rig_bots_fun_dogtags.log")
	if len(got) != 1 {
		t.Fatalf("matches = %d, want 1", len(got))
	}
	p := got[0].Payload
	if p.Map != "oasis" || p.Gametype != "objective" || p.Mode != "fun" || p.Schema != 1 {
		t.Fatalf("header = %+v", p)
	}
	if p.ExitReason != "Timelimit hit." || p.DurationSeconds != 360 {
		t.Fatalf("exit/duration = %q %d", p.ExitReason, p.DurationSeconds)
	}
	if p.ScoreAxis == nil || *p.ScoreAxis != 328 || *p.ScoreAllies != 159 {
		t.Fatalf("team scores = %v %v", p.ScoreAxis, p.ScoreAllies)
	}
	if p.Winner != nil {
		t.Fatalf("winner = %v, want nil (objective timelimit, no VG_Match line)", *p.Winner)
	}
	// gametime "Sun Dec 06 12:00:53 2026" is the start (server local time).
	start, _ := time.ParseInLocation("Mon Jan 02 15:04:05 2006", "Sun Dec 06 12:00:53 2026", time.Local)
	if p.StartedAt != start.UTC().Format(time.RFC3339) {
		t.Fatalf("started_at = %s", p.StartedAt)
	}
	if len(p.Participants) != 8 {
		t.Fatalf("participants = %d, want 8", len(p.Participants))
	}
	var vic *Participant
	for i := range p.Participants {
		q := &p.Participants[i]
		if !q.Bot || q.Guid != nil {
			t.Fatalf("bot flag/guid wrong for %+v", q)
		}
		if q.DogTags == nil {
			t.Fatalf("dog tags missing for client %d", q.Client)
		}
		if q.Client == 7 {
			vic = q
		}
	}
	if vic == nil || vic.Score != 103 || vic.Team != "axis" || vic.DogTags.Collected != 5 || vic.DogTags.Denied != 3 {
		t.Fatalf("client 7 = %+v", vic)
	}
	if vic.Name != "^o[BOT]^7Vic" {
		t.Fatalf("name = %q", vic.Name)
	}
	// WeaponStats "7 0 33693861 …": sums of hits / atts / headshots.
	if vic.ShotsFired == 0 || vic.ShotsHit > vic.ShotsFired || vic.DamageGiven != 393 || vic.DamageReceived != 301 {
		t.Fatalf("weapon stats = %+v", vic)
	}
	if vic.TimePlayedSeconds < 350 || vic.TimePlayedSeconds > 360 {
		t.Fatalf("time played = %d", vic.TimePlayedSeconds)
	}
	// Re-reading the same log gives the same id (idempotent retries).
	again := feedFile(t, "testdata/rig_bots_fun_dogtags.log")
	if again[0].Payload.MatchID != p.MatchID {
		t.Fatal("match id is not deterministic")
	}
}

const guidA = "cd6c1f7d1dc6717d6371d2647910ca71ba3bf0b611083d322466b8843b4285b6"

// A human with a GUID hash, kills incl. a team kill and a suicide, a
// reconnect into the same slot, and the mod's winner line.
func TestHumanSessionsKillsAndWinner(t *testing.T) {
	a := &Assembler{Instance: "i", LogID: "l"}
	got := feedLines(a,
		`       0 InitGame: \mapname\supply mode=cup`,
		`       0 map: supply`,
		`       0 gametype: Stopwatch`,
		`       0 gametime: Sun Dec 06 12:00:00 2026`,
		`    1000 ClientUserinfoChanged: 0 n\^1Red^7Fox\t\1\c\0`,
		`    1000 ClientConnect: 0 mode=cup`,
		`    1000 ClientBegin: 0`,
		`    1000 VG_Player: client=0 guid=`+guidA+` team=axis`,
		`    1000 ClientUserinfoChanged: 1 n\Blue\t\2\c\0`,
		`    1000 VG_Player: client=1 guid=- team=allies`,
		`    1000 ClientUserinfoChanged: 2 n\Mate\t\1\c\0`,
		`    1000 VG_Player: client=2 guid=bot team=axis`,
		`    5000 Kill: 0 1 10: Red killed Blue by MOD_MP40 mode=cup`,
		`    6000 Kill: 0 2 10: Red killed Mate by MOD_MP40 mode=cup`, // team kill
		`    7000 Kill: 1 1 37: Blue killed Blue by MOD_SUICIDE mode=cup`,
		`    8000 Kill: 1022 0 30: <world> killed Red by MOD_FALLING mode=cup`,
		`   21000 WeaponStats: 0 0 8 3 10 1 0 2 100 50 0 0 0 0 0 0 0 100.0 0 0 mode=cup`,
		`   21000 ClientDisconnect: 0 mode=cup`,
		`   31000 ClientUserinfoChanged: 0 n\Newbie\t\2\c\0`,
		`   31000 VG_Player: client=0 guid=- team=allies`,
		`   61000 Exit: Timelimit hit.`,
		`   61000 score: 7  ping: 50  client: 0 Newbie`,
		`   61000 axis:10  allies:12`,
		`   61100 VG_Match: winner=allies`,
		`   61200 Exit: Timelimit hit. (already triggered)`,
		`   99000 ShutdownGame:`,
	)
	if len(got) != 1 {
		t.Fatalf("matches = %d", len(got))
	}
	p := got[0].Payload
	if p.Mode != "cup" || p.Gametype != "stopwatch" || p.Winner == nil || *p.Winner != "allies" || p.DurationSeconds != 61 {
		t.Fatalf("header = %+v", p)
	}
	byName := map[string]Participant{}
	for _, q := range p.Participants {
		byName[q.Name] = q
	}
	red := byName["^1Red^7Fox"]
	if red.Guid == nil || *red.Guid != guidA || red.Kills != 1 || red.Deaths != 1 || red.Team != "axis" {
		t.Fatalf("red = %+v", red)
	}
	if red.TimePlayedSeconds != 20 || red.ShotsHit != 3 || red.ShotsFired != 10 || red.Headshots != 2 || red.DamageGiven != 100 {
		t.Fatalf("red stats = %+v", red)
	}
	if nb := byName["Newbie"]; nb.Guid != nil || nb.Score != 7 || nb.TimePlayedSeconds != 30 || nb.Team != "allies" {
		t.Fatalf("newbie = %+v", nb)
	}
	if bl := byName["Blue"]; bl.Deaths != 2 || bl.Kills != 0 {
		t.Fatalf("blue = %+v", bl)
	}
	if mt := byName["Mate"]; !mt.Bot {
		t.Fatalf("mate = %+v", mt)
	}
}

// Logs of a v0.15.0 server without VG_Player but with the dog-tag block
// still yield GUIDs from the block; a log from an older mod (no VG_Player,
// no block) yields participants without GUID, which the website skips.
func TestGuidFallbackFromDogTagBlock(t *testing.T) {
	base := []string{
		`       0 InitGame: x mode=fun`,
		`       0 map: oasis`,
		`       0 gametype: Objective`,
		`    1000 ClientUserinfoChanged: 3 n\Fox\t\1`,
		`   60000 Exit: Wolf EndRound.`,
	}
	withBlock := append(append([]string{}, base...),
		`   60100 VG_DogTag: stats client=3 team=axis collected=4 denied=1 guid=`+guidA+` mode=fun name=Fox`,
		`   60100 VG_DogTag: stats end players=1`,
		`   90000 ShutdownGame:`)
	got := feedLines(&Assembler{}, withBlock...)
	q := got[0].Payload.Participants[0]
	if q.Guid == nil || *q.Guid != guidA || q.DogTags == nil || q.DogTags.Collected != 4 {
		t.Fatalf("block fallback = %+v", q)
	}

	old := append(append([]string{}, base...), `   90000 ShutdownGame:`)
	got = feedLines(&Assembler{}, old...)
	q = got[0].Payload.Participants[0]
	if q.Guid != nil || q.DogTags != nil {
		t.Fatalf("old log = %+v", q)
	}
}

// Every g_logTimestamp shape is understood; without a prefix the reading
// time is used.
func TestTimestampFormats(t *testing.T) {
	for name, pre := range map[string][2]string{
		"ms":      {"   10000 ", "   70000 "},
		"min:sec": {"  0:10 ", "  1:10 "},
		"wall":    {"23:59.50 ", "00:00.50 "}, // across midnight
		"min1000": {"1000:10", "1001:10"},
	} {
		a := &Assembler{}
		got := feedLines(a,
			pre[0]+`InitGame: x mode=fun`, pre[0]+`map: m`, pre[0]+`gametype: Objective`,
			pre[0]+`ClientUserinfoChanged: 0 n\A\t\1`,
			pre[1]+`Exit: Timelimit hit.`, pre[1]+`ShutdownGame:`)
		if len(got) != 1 || got[0].Payload.DurationSeconds != 60 || got[0].Payload.Participants[0].TimePlayedSeconds != 60 {
			t.Fatalf("%s: %+v", name, got)
		}
	}
}

// Warmup / map_restart / vote segments end without Exit: nothing is sent.
// Unknown gametypes and pre-v0.7.0 logs without mode= are dropped too.
func TestUnfinishedAndUnknownAreDropped(t *testing.T) {
	cases := [][]string{
		{`0 InitGame: x mode=fun`, `0 map: m`, `0 gametype: Objective`, `5 ShutdownGame:`},
		{`0 InitGame: x mode=fun`, `0 map: m`, `0 gametype: Cooperative`, `5 Exit: Timelimit hit.`, `6 ShutdownGame:`},
		{`0 InitGame: x`, `0 map: m`, `0 gametype: Objective`, `5 Exit: Timelimit hit.`, `6 ShutdownGame:`},
	}
	for i, c := range cases {
		if got := feedLines(&Assembler{}, c...); len(got) != 0 {
			t.Fatalf("case %d emitted %+v", i, got)
		}
	}
	// A new InitGame finishes a match whose ShutdownGame is missing.
	got := feedLines(&Assembler{}, `0 InitGame: x mode=fun`, `0 map: m`, `0 gametype: Objective`,
		`5000 Exit: Timelimit hit.`, `9000 InitGame: x mode=fun`)
	if len(got) != 1 {
		t.Fatalf("crash recovery: %d", len(got))
	}
}

func TestInProgressAndIdleFlush(t *testing.T) {
	a := &Assembler{}
	feedLines(a, `0 InitGame: x mode=fun`, `0 map: m`, `0 gametype: Objective`)
	if off, ok := a.InProgress(); !ok || off != 0 {
		t.Fatal("expected open match at offset 0")
	}
	now := time.Date(2026, 12, 6, 12, 0, 0, 0, time.UTC)
	a.Feed(`9000 Exit: Timelimit hit.`, 100, now)
	if a.IdleFlush(now.Add(time.Minute), 5*time.Minute) != nil {
		t.Fatal("flushed too early")
	}
	if a.IdleFlush(now.Add(6*time.Minute), 5*time.Minute) == nil {
		t.Fatal("idle flush missing")
	}
	if _, ok := a.InProgress(); ok {
		t.Fatal("still open after flush")
	}
}

func TestCRLFAndLongNames(t *testing.T) {
	long := strings.Repeat("x", 100)
	got := feedLines(&Assembler{}, "0 InitGame: x mode=fun\r", "0 map: m\r", "0 gametype: Objective\r",
		`0 ClientUserinfoChanged: 0 n\`+long+`\t\2`+"\r", "60000 Exit: Timelimit hit.\r", "60000 ShutdownGame:\r")
	if len(got) != 1 || got[0].Payload.Map != "m" || len([]rune(got[0].Payload.Participants[0].Name)) != 64 {
		t.Fatalf("%+v", got)
	}
}
