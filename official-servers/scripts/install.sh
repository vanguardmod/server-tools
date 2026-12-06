#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
#
# install.sh — lay out the official server instances on a Linux host.
#
# Usage (as root):
#   install.sh [--etl-dir DIR] [--root DIR] [--user NAME] [--destdir DIR]
#              [--instances "cup fun insanity"] [--no-system]
#
#   --etl-dir    ETLegacy server install (fs_basepath), default /opt/etlegacy
#   --root       where the instances live, default /srv/vanguard-official
#   --user       OS user that runs the servers, default vanguard
#   --destdir    prefix for EVERY path written (staging / tests): nothing
#                outside DIR is touched, no user is created, no chown
#   --instances  which instances to install, default "cup fun insanity"
#   --no-system  only the instance files: no systemd unit, no logrotate,
#                no /etc/default file, no user (e.g. Pterodactyl, tests)
#
# What it does NOT do, on purpose (the owner starts the servers later):
#   - no download of ETLegacy or the mod (README: "Install ETLegacy and the
#     mod"), no firewall change, no `systemctl enable/start`;
#   - never overwrites admin-owned files: secrets.cfg, local.cfg,
#     instance.env, vg_adminlevels.cfg, vg_banners.cfg (copied only when
#     missing: admins edit levels and banners in game, mod v0.16.0).
# Package-owned files are (over)written on every run, so re-running it
# after `git pull` is the way to update the configs:
#   server.cfg, profile.cfg, mapcycle.cfg, maps/*.vgfun, omni-bot.cfg.
#
# Idempotent: running it twice gives the same result.

set -euo pipefail

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ETL_DIR=/opt/etlegacy
ROOT=/srv/vanguard-official
RUN_USER=vanguard
DESTDIR=""
INSTANCES="cup fun insanity"
SYSTEM=1

while [ $# -gt 0 ]; do
    case "$1" in
        --etl-dir)   ETL_DIR="$2"; shift 2 ;;
        --root)      ROOT="$2"; shift 2 ;;
        --user)      RUN_USER="$2"; shift 2 ;;
        --destdir)   DESTDIR="${2%/}"; shift 2 ;;
        --instances) INSTANCES="$2"; shift 2 ;;
        --no-system) SYSTEM=0; shift ;;
        -h|--help)   sed -n '5,30p' "$0"; exit 0 ;;
        *) echo "install.sh: unknown option $1" >&2; exit 2 ;;
    esac
done

# Paths and the user name end up in a systemd unit and in sed
# replacements: keep them to characters that need no escaping.
for v in "$ETL_DIR" "$ROOT" "$PKG_DIR"; do
    [[ "$v" =~ ^/[A-Za-z0-9._/-]*$ ]] || { echo "install.sh: path '$v' must be absolute, [A-Za-z0-9._/-] only" >&2; exit 2; }
done
[[ "$RUN_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || { echo "install.sh: bad user name '$RUN_USER'" >&2; exit 2; }

# A real install (no --destdir) changes /etc and creates a user: root only.
if [ -z "$DESTDIR" ] && [ "$SYSTEM" = 1 ] && [ "$(id -u)" -ne 0 ]; then
    echo "install.sh: run as root (or use --destdir / --no-system)" >&2
    exit 1
fi

# copy_owned SRC DST: package-owned file, always (over)written.
copy_owned() { install -m 0644 "$1" "$2"; echo "  wrote   ${2#"$DESTDIR"}"; }
# copy_once SRC DST MODE: admin-owned file, only if missing.
copy_once() {
    if [ -e "$2" ]; then
        echo "  kept    ${2#"$DESTDIR"} (admin-owned, exists)"
    else
        install -m "$3" "$1" "$2"; echo "  created ${2#"$DESTDIR"}"
    fi
}
# render SRC DST: fill the @...@ placeholders of a template.
render() {
    sed -e "s|@PKG_DIR@|$PKG_DIR|g" -e "s|@ETL_DIR@|$ETL_DIR|g" \
        -e "s|@ROOT@|$ROOT|g" -e "s|@USER@|$RUN_USER|g" "$1" > "$2"
    chmod 0644 "$2"
    echo "  wrote   ${2#"$DESTDIR"}"
}

# --- system user ------------------------------------------------------------
if [ -z "$DESTDIR" ] && [ "$SYSTEM" = 1 ] && ! id "$RUN_USER" >/dev/null 2>&1; then
    # No login shell, no home of its own: the user only runs etlded.
    useradd --system --home-dir "$ROOT" --shell /usr/sbin/nologin "$RUN_USER"
    echo "  created system user $RUN_USER"
fi

# --- instances --------------------------------------------------------------
for inst in $INSTANCES; do
    src="$PKG_DIR/instances/$inst"
    [ -d "$src" ] || { echo "install.sh: unknown instance '$inst' (no $src)" >&2; exit 2; }
    dst="$DESTDIR$ROOT/$inst"
    echo "instance $inst -> ${dst#"$DESTDIR"}"
    mkdir -p "$dst/vanguard"
    for f in server.cfg profile.cfg mapcycle.cfg; do
        copy_owned "$src/$f" "$dst/vanguard/$f"
    done
    if [ -d "$src/maps" ]; then
        mkdir -p "$dst/vanguard/maps"
        for f in "$src"/maps/*.vgfun; do
            copy_owned "$f" "$dst/vanguard/maps/$(basename "$f")"
        done
    fi
    [ -f "$src/omni-bot.cfg" ] && copy_owned "$src/omni-bot.cfg" "$dst/omni-bot.cfg"
    # 0600: passwords, readable by the server user only.
    copy_once "$src/secrets.cfg" "$dst/vanguard/secrets.cfg" 0600
    copy_once "$PKG_DIR/common/local.cfg" "$dst/vanguard/local.cfg" 0644
    copy_once "$PKG_DIR/common/vg_adminlevels.cfg" "$dst/vanguard/vg_adminlevels.cfg" 0644
    # Server banners (mod v0.16.0): per instance (the cup server has no
    # fun-mode hint). Admin-owned like the levels file - the mod rewrites
    # it on every !banner / BANNERS page change - so only when missing.
    [ -f "$src/vg_banners.cfg" ] && copy_once "$src/vg_banners.cfg" "$dst/vanguard/vg_banners.cfg" 0644
    copy_once "$src/instance.env" "$dst/instance.env" 0644
    if [ -z "$DESTDIR" ] && [ "$SYSTEM" = 1 ]; then
        chown -R "$RUN_USER:$RUN_USER" "$dst"
    fi
done

# --- systemd, logrotate, defaults -----------------------------------------
if [ "$SYSTEM" = 1 ]; then
    mkdir -p "$DESTDIR/etc/systemd/system" "$DESTDIR/etc/logrotate.d" "$DESTDIR/etc/default"
    render "$PKG_DIR/systemd/vanguard-official@.service" "$DESTDIR/etc/systemd/system/vanguard-official@.service"
    render "$PKG_DIR/systemd/vanguard-official.target" "$DESTDIR/etc/systemd/system/vanguard-official.target"
    # Match stats shipper (optional per instance: it only starts when
    # /etc/vanguard-official/<instance>.stats-key exists, see README).
    render "$PKG_DIR/systemd/vanguard-stats@.service" "$DESTDIR/etc/systemd/system/vanguard-stats@.service"
    mkdir -p "$DESTDIR/etc/vanguard-official"
    chmod 0755 "$DESTDIR/etc/vanguard-official"
    render "$PKG_DIR/logrotate/vanguard-official" "$DESTDIR/etc/logrotate.d/vanguard-official"
    # Admin-owned after the first install (it may hold a changed path).
    tmp="$(mktemp)"
    render "$PKG_DIR/systemd/vanguard-official.default" "$tmp" >/dev/null
    copy_once "$tmp" "$DESTDIR/etc/default/vanguard-official" 0644
    rm -f "$tmp"
    if [ -z "$DESTDIR" ]; then
        systemctl daemon-reload
    fi
fi

cat <<EOF

Done. Next steps (README "Go live"):
  1. Fill the secrets:  $ROOT/<instance>/vanguard/secrets.cfg  (CHANGE_ME)
  2. Check:             $PKG_DIR/scripts/check-secrets.sh $ROOT/<instance>
  3. Enable + start:    systemctl enable --now vanguard-official.target \\
                          vanguard-official@cup vanguard-official@fun vanguard-official@insanity
  4. Open UDP ports 27960-27962 in the firewall.
EOF
