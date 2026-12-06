#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
#
# update.sh — update the mod for all official instances (systemd variant).
#
# Usage (as root):
#   update.sh --check      only ask GitHub: exit 0 = up to date,
#                          10 = update available (vanguard-update codes)
#   update.sh [ARGS...]    stop all instances, run vanguard-update ARGS,
#                          start them again (e.g. update.sh --tag v0.14.0,
#                          update.sh --rollback)
#
# Why a wrapper: the three instances share ONE ETLegacy install, and
# vanguard-update refuses to replace files while an etlded uses that
# directory (a running server keeps the old game module loaded). So all
# instances stop together (vanguard-official.target), the updater runs as
# the file owner (never as root, it must not create root-owned files),
# and the servers start again even when the update failed, so a failed
# download never leaves the official servers offline.
#
# Which updater: $VG_UPDATER if set, else `vanguard-update` from PATH,
# else the copy in this repository (../../updater/vanguard_update.py),
# which needs only python3 — no pipx install required.
#
# Cron example (nightly check, update when needed; root's crontab):
#   30 5 * * *  /opt/server-tools/official-servers/scripts/update.sh --check -q \
#               || [ $? -ne 10 ] || /opt/server-tools/official-servers/scripts/update.sh

set -euo pipefail

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=/dev/null
[ -f /etc/default/vanguard-official ] && . /etc/default/vanguard-official
VG_ETL_DIR="${VG_ETL_DIR:-/opt/etlegacy}"
VG_USER="${VG_USER:-vanguard}"

if [ -n "${VG_UPDATER:-}" ]; then
    read -r -a UPDATER <<< "$VG_UPDATER"
elif command -v vanguard-update >/dev/null 2>&1; then
    UPDATER=(vanguard-update)
elif [ -f "$PKG_DIR/../updater/vanguard_update.py" ]; then
    UPDATER=(python3 "$PKG_DIR/../updater/vanguard_update.py")
else
    echo "update.sh: no updater found (install vanguard-update or set VG_UPDATER)" >&2
    exit 1
fi

# Run the updater as the owner of the server files.
as_user() {
    if [ "$(id -un)" = "$VG_USER" ]; then "$@"; else runuser -u "$VG_USER" -- "$@"; fi
}

# --check / --dry-run never change files: no need to stop anything.
for a in "$@"; do
    if [ "$a" = "--check" ] || [ "$a" = "--dry-run" ]; then
        exec_rc=0
        as_user "${UPDATER[@]}" --etl-dir "$VG_ETL_DIR" "$@" || exec_rc=$?
        exit "$exec_rc"
    fi
done

if [ "$(id -u)" -ne 0 ]; then
    echo "update.sh: run as root (it stops and starts the systemd units)" >&2
    exit 1
fi

echo "update.sh: stopping all official instances"
systemctl stop vanguard-official.target
rc=0
as_user "${UPDATER[@]}" --etl-dir "$VG_ETL_DIR" "$@" || rc=$?
echo "update.sh: updater exit code $rc; starting the instances again"
systemctl start vanguard-official.target
exit "$rc"
