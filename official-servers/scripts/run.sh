#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
#
# run.sh — start one VanguardMod official server instance in the foreground.
#
# Usage: run.sh <instance>        (cup | fun | insanity, or any installed name)
#
# Called by the systemd unit vanguard-official@<instance>.service; can be
# run by hand as the server user for a quick test (Ctrl+C stops it).
#
# Layout it expects (created by install.sh):
#   $VG_ETL_DIR                ETLegacy server install = fs_basepath
#                              (etlded.x86_64, etmain/pak0-2.pk3, vanguard/
#                              from the mod's server release, incl.
#                              vanguard/omni-bot/). One install serves all
#                              instances; vanguard-update updates it.
#   $VG_OFFICIAL_ROOT/<inst>   the instance = fs_homepath: instance.env,
#                              vanguard/{server,profile,secrets,local,
#                              mapcycle}.cfg, vg_adminlevels.cfg, maps/,
#                              and everything the server writes (games.log,
#                              vg_admin.db, wolfguard/, omni-bot copy).
#
# Environment (systemd reads /etc/default/vanguard-official):
#   VG_ETL_DIR        default /opt/etlegacy
#   VG_OFFICIAL_ROOT  default /srv/vanguard-official
#   VG_ETLDED         engine binary inside VG_ETL_DIR, default etlded.x86_64
#   VG_DEDICATED      2 = internet server (announced to the master servers,
#                     default), 1 = LAN only (used for local tests so a
#                     test server never shows up in the public browser)
#   VG_OMNIBOT_SRC    Omni-bot files to copy, default $VG_ETL_DIR/vanguard/omni-bot
#   VG_PIDFILE        optional: write the server PID here (local tests;
#                     the PID stays the same because of the final exec)
#
# Exit codes: 78 (EX_CONFIG) = refused to start because of the instance
# config (placeholders, missing files) — the unit does not restart on 78;
# 2 = usage error; otherwise etlded's own exit code.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ $# -ne 1 ]; then
    echo "usage: $0 <instance>" >&2
    exit 2
fi
INSTANCE="$1"
# The instance name becomes a path component: allow only simple names so
# "../x" can never point the server at another directory.
if ! [[ "$INSTANCE" =~ ^[a-z0-9][a-z0-9_-]{0,31}$ ]]; then
    echo "run.sh: invalid instance name '$INSTANCE' (a-z 0-9 _ -)" >&2
    exit 2
fi

VG_ETL_DIR="${VG_ETL_DIR:-/opt/etlegacy}"
VG_OFFICIAL_ROOT="${VG_OFFICIAL_ROOT:-/srv/vanguard-official}"
VG_ETLDED="${VG_ETLDED:-etlded.x86_64}"
VG_DEDICATED="${VG_DEDICATED:-2}"
VG_OMNIBOT_SRC="${VG_OMNIBOT_SRC:-$VG_ETL_DIR/vanguard/omni-bot}"
HOME_DIR="$VG_OFFICIAL_ROOT/$INSTANCE"

die_config() {
    echo "run.sh [$INSTANCE]: $*" >&2
    exit 78
}

[ -d "$HOME_DIR/vanguard" ] || die_config "$HOME_DIR/vanguard missing - run install.sh first"
[ -f "$HOME_DIR/instance.env" ] || die_config "$HOME_DIR/instance.env missing - run install.sh first"
[ -x "$VG_ETL_DIR/$VG_ETLDED" ] || die_config "$VG_ETL_DIR/$VG_ETLDED not found or not executable"
[ -f "$VG_ETL_DIR/etmain/pak0.pk3" ] || die_config "$VG_ETL_DIR/etmain/pak0.pk3 missing (original W:ET assets)"

# instance.env: VG_PORT, VG_OMNIBOT (see the file). Sourced, so it is
# trusted like this script: it lives in the instance dir that only the
# server user and root can write.
# shellcheck source=/dev/null
. "$HOME_DIR/instance.env"
: "${VG_PORT:?VG_PORT not set in instance.env}"
VG_OMNIBOT="${VG_OMNIBOT:-0}"
if ! [[ "$VG_PORT" =~ ^[0-9]+$ ]] || [ "$VG_PORT" -lt 1024 ] || [ "$VG_PORT" -gt 65535 ]; then
    die_config "VG_PORT '$VG_PORT' must be a number 1024..65535"
fi

# Placeholders / weak secrets: never start (see check-secrets.sh).
"$SCRIPT_DIR/check-secrets.sh" "$HOME_DIR" || die_config "secrets check failed"

# Omni-bot: each bot instance gets its own copy of the Omni-bot files,
# because Omni-bot reads its settings from <omnibot_path>/et/user/ and
# fun/insanity need different bot counts. The copy is refreshed from the
# install on every start (cp -a overwrites changed files and adds new ones),
# so a mod update brings new bot scripts/waypoints to every instance.
# Files the release no longer ships stay behind; harmless for Omni-bot.
OMNIBOT_DIR="$HOME_DIR/omni-bot"
if [ "$VG_OMNIBOT" = "1" ]; then
    [ -d "$VG_OMNIBOT_SRC" ] || die_config "Omni-bot files not found at $VG_OMNIBOT_SRC"
    [ -f "$HOME_DIR/omni-bot.cfg" ] || die_config "$HOME_DIR/omni-bot.cfg missing - run install.sh"
    mkdir -p "$OMNIBOT_DIR"
    cp -a "$VG_OMNIBOT_SRC/." "$OMNIBOT_DIR/"
    mkdir -p "$OMNIBOT_DIR/et/user" "$OMNIBOT_DIR/et/logs"
    # The package's settings win over whatever the last run left there.
    cp "$HOME_DIR/omni-bot.cfg" "$OMNIBOT_DIR/et/user/omni-bot.cfg"
fi

cd "$HOME_DIR"
if [ -n "${VG_PIDFILE:-}" ]; then
    echo "$$" > "$VG_PIDFILE"
fi

# +set before +exec: the paths must be known before server.cfg runs.
# omnibot_path must be absolute (the engine resolves it against the cwd).
# server.cfg chains profile/secrets/local/mapcycle and loads the first map.
exec "$VG_ETL_DIR/$VG_ETLDED" \
    +set dedicated "$VG_DEDICATED" \
    +set fs_basepath "$VG_ETL_DIR" \
    +set fs_homepath "$HOME_DIR" \
    +set fs_game vanguard \
    +set net_port "$VG_PORT" \
    +set omnibot_path "$OMNIBOT_DIR" \
    +exec server.cfg
