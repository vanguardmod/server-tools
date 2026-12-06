// Package match turns VanguardMod games.log lines into finished matches
// in the JSON shape of the website's POST /api/v1/matches (contract
// `schema: 1`, see the website's MatchesController and README.md).
package match

// Payload is one finished match, exactly the request body of
// POST /api/v1/matches. Field names and limits are part of the website
// contract; change them only together with the website.
type Payload struct {
	Schema          int           `json:"schema"`
	MatchID         string        `json:"match_id"`
	Map             string        `json:"map"`
	Gametype        string        `json:"gametype"`
	Mode            string        `json:"mode"`
	StartedAt       string        `json:"started_at"`
	EndedAt         string        `json:"ended_at"`
	DurationSeconds int           `json:"duration_seconds"`
	Winner          *string       `json:"winner"`
	ScoreAxis       *int          `json:"score_axis,omitempty"`
	ScoreAllies     *int          `json:"score_allies,omitempty"`
	ExitReason      string        `json:"exit_reason,omitempty"`
	ModVersion      string        `json:"mod_version,omitempty"`
	Participants    []Participant `json:"participants"`
}

// Participant is one player session of the match. Guid is the
// guid_sha256 from the mod's VG_Player / VG_DogTag lines, nil when the
// log has none (old mod, no valid cl_guid) — the website then skips the
// row, it never invents an identity.
type Participant struct {
	Client            int      `json:"client"`
	Guid              *string  `json:"guid"`
	Name              string   `json:"name"`
	Team              string   `json:"team"`
	Bot               bool     `json:"bot"`
	Kills             int      `json:"kills"`
	Deaths            int      `json:"deaths"`
	Score             int      `json:"score"`
	TimePlayedSeconds int      `json:"time_played_seconds"`
	Headshots         int      `json:"headshots"`
	DamageGiven       int      `json:"damage_given"`
	DamageReceived    int      `json:"damage_received"`
	ShotsFired        int      `json:"shots_fired"`
	ShotsHit          int      `json:"shots_hit"`
	DogTags           *DogTags `json:"dogtags,omitempty"`
}

// DogTags is the per-player dog-tag tally of the mod's stats block
// (vg_fun_dogtags, mod v0.15.0). Absent for servers without the feature.
type DogTags struct {
	Collected int `json:"collected"`
	Denied    int `json:"denied"`
}
