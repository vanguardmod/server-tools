# stats-shipper

[Deutsch](README.de.md)

`vanguard-stats-shipper` sends finished matches from a VanguardMod server to
vanguardmod.com. The matches then show up on the fun leaderboard, the player
profiles and the official server cards on the home page.

It is a small companion process next to `etlded`. It only **reads**
`games.log`; the mod itself never talks to the network. One static binary,
no runtime dependencies (Go, standard library only), Linux x86_64 and
aarch64.

- [How it works](#how-it-works)
- [Get a stats key](#get-a-stats-key)
- [Run it](#run-it)
- [Configuration](#configuration)
- [What is sent](#what-is-sent)
- [Files it writes](#files-it-writes)
- [Troubleshooting](#troubleshooting)
- [Building and testing](#building-and-testing)

## How it works

1. It follows `games.log` like `tail -F`. It copes with partial lines, log
   rotation (rename or copytruncate) and a missing file.
2. It puts one match together from `InitGame` to `ShutdownGame`. Only a
   match that reached `Exit:` counts. Warmup, `map_restart` and a map vote
   in the middle of a map send nothing.
3. A finished match is written to a local **spool** directory first. Only
   then does the resume point in `state.json` move on.
4. It sends the spool to `POST /api/v1/matches` and deletes a file only
   after the website answered 2xx. On a network error, 5xx or 429 it retries
   with exponential backoff (5 s up to 10 min, with jitter). A website
   outage or a restart of the shipper therefore loses no match.
5. Every match has a deterministic id. If the shipper re-reads a match
   after a crash, the website recognises the id and keeps the match only
   once.

Lines it reads (ETLegacy + VanguardMod): `InitGame … mode=cup|fun`, `map:`,
`gametype:`, `gametime:`, `ClientUserinfoChanged` (name, team), `Kill:`,
`WeaponStats:`, `ClientDisconnect:`, `Exit:`, `score:`, `axis:/allies:`,
and the mod's own `VG_Player:` (GUID hash, mod v0.15.0), `VG_Match:`
(winner, after v0.15.0) and `VG_DogTag: stats` (dog tags, v0.15.0).
Not shipped yet: the Hide 'n Seek lines `VG_HnS:` (mod v0.16.0; round
start/end, finds, one `score` line per player and round; format in the
mod's `docs/VG_FUN_MODE.md`, "Hide 'n Seek"). The parser skips them, so a
Hide 'n Seek map still ships its kills and the map result.

## Get a stats key

1. Register the server on vanguardmod.com (server admin area). The server
   must be **verified**: stats from unverified servers are refused because
   they would land on public leaderboards.
2. In the server admin area open your server, then **API keys** →
   **Create key**. Tick the ability **`matches.submit`** ("send match
   stats"). Copy the key (`vgm_…`). It is shown only once.
3. Give the key to the shipper (below). Treat it like a password.

## Run it

### Pterodactyl

Since egg-v1.2.0 the binary is in the `ghcr.io/vanguardmod/gameserver`
image. Set the panel variable **Stats key** (`STATS_KEY`) and restart the
server. The start script then runs the shipper in the background and the
console prints `stats: sending finished matches to …`. Leave `STATS_KEY`
empty to switch it off. Details:
[pterodactyl README](https://github.com/vanguardmod/pterodactyl#match-stats).

### systemd (official-servers)

See [official-servers/README.md](../official-servers/README.md#match-stats-stats-shipper):
`vanguard-stats@<instance>.service` runs next to
`vanguard-official@<instance>.service` and stops with it. The key file is
`/etc/vanguard-official/<instance>.stats-key` (mode 0600).

### By hand

```sh
export STATS_KEY=vgm_your_key_here
./vanguard-stats-shipper -log /path/to/server/vanguard/games.log
```

The server must write `games.log`: `set g_log "games.log"` (the official
profiles and the egg do). With the default `g_logTimestamp 1` play times
come from the log itself.

## Configuration

| Flag | Env | Default | Meaning |
|---|---|---|---|
| `-log` | `STATS_LOG` | (required) | path of `games.log` |
| `-url` | `STATS_URL` | `https://vanguardmod.com` | website base URL or full endpoint; `http://` only for localhost |
| `-key-file` | `STATS_KEY_FILE` | | file with the key; otherwise `STATS_KEY` from the environment. Never pass the key as an argument (`ps` shows arguments to every user) |
| `-state-dir` | `STATS_STATE_DIR` | `<log dir>/.stats-shipper` | `state.json` and the spool |
| `-from-start` | | off | first run only: read the whole existing log (backfill). Default: start at the end, so old history is not sent |
| `-parent-pid` | | | exit when that process is gone (the egg passes etlded's PID) |
| `-mod-version` | `STATS_MOD_VERSION` | | sent as `mod_version` |
| `-once` | | | read to the end, try to send once, exit |
| `-dry-run` | | | print the matches as JSON instead of sending (no key needed) |
| `-poll` | | `1s` | how often the log is checked |
| `-version` | | | print the version |

Exit codes: `0` normal stop (SIGTERM/SIGINT or parent gone), `1` runtime
error, `2` bad configuration (no key, key not `vgm_…`, non-https URL).

## What is sent

One JSON document per finished match (`schema: 1`):

```json
{
  "schema": 1,
  "match_id": "81246ad8-3bf5-5bb9-8e12-18a6aeb642e1",
  "map": "oasis", "gametype": "objective", "mode": "fun",
  "started_at": "2026-12-06T12:00:53Z", "ended_at": "2026-12-06T12:06:53Z",
  "duration_seconds": 360,
  "winner": "axis", "score_axis": 328, "score_allies": 159,
  "exit_reason": "Timelimit hit.",
  "participants": [
    {
      "client": 0, "guid": "<64 hex: SHA-256 of cl_guid>", "name": "^1Player",
      "team": "axis", "bot": false,
      "kills": 14, "deaths": 5, "score": 74, "time_played_seconds": 359,
      "headshots": 6, "damage_given": 1405, "damage_received": 425,
      "shots_fired": 74, "shots_hit": 35,
      "dogtags": { "collected": 6, "denied": 1 }
    }
  ]
}
```

- `guid` is the **guid_sha256** the mod writes into `games.log`
  (`VG_Player`, `VG_DogTag`), the same value `/vg_link` and WolfGuard
  use. The raw `cl_guid` is never in `games.log`, and the shipper never
  sends an IP address. Without a hash (old mod, player without a valid
  GUID) `guid` is `null` and the website does not store the row.
- `name` is the in-game name with colour codes; the website shows it
  without them.
- Bots are sent with `"bot": true`; the website does not store them.
- `winner` is `null` when the log does not name it (objective maps before
  the mod's `VG_Match` line).
- `dogtags` exists only on servers with `vg_fun_dogtags 1`. Older servers
  simply leave it out.

Website rules: only verified servers, at most 64 participants, `match_id`
unique per server, the match at most 30 days old.

## Files it writes

In the state dir (default `<log dir>/.stats-shipper/`, mode 0700):

- `state.json`: installation id, file id of `games.log`, resume offset.
- `spool/*.json`: matches waiting to be sent (at most 2000; the oldest is
  dropped beyond that, with a log line).
- `spool/rejected/`: matches the website refused as invalid (HTTP 400/413/422),
  with a `.reason` file. They are not retried. At most 100 are kept.

Deleting the state dir resets everything. The next start then begins at the
end of the log.

## Troubleshooting

| Log line | Meaning |
|---|---|
| `HTTP 401 … check STATS_KEY` | key wrong, revoked or expired, or without `matches.submit` |
| `HTTP 403 … server is verified` | server not verified on the website yet; the spool is kept |
| `rejected … (moved to rejected/)` | the website refused the match (see the `.reason` file) |
| `match finished: … 0 with GUID hash` | the server runs a mod without `VG_Player` (before v0.15.0): the match is counted, players are not |
| nothing after `following …` | `games.log` is not written (check `g_log`) or no match has ended yet |

## Building and testing

```sh
cd stats-shipper
go test ./...
CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -X main.version=$(sed s/^v// VERSION)" -o vanguard-stats-shipper .
```

The tests use a `games.log` recorded on a VanguardMod test server with
Omni-bots (fun mode, dog tags on), plus synthetic logs for humans, team
kills, reconnects, every `g_logTimestamp` format, rotation and the
spool/retry logic. Releases: tag `stats-shipper-vX.Y.Z` → GitHub Release
with `vanguard-stats-shipper-linux-x86_64` and `-linux-aarch64` and
`SHA256SUMS`.
