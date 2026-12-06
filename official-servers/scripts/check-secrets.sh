#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
#
# check-secrets.sh — refuse to start an official server with placeholders.
#
# Usage: check-secrets.sh <instance-dir>
#   <instance-dir> is the instance's fs_homepath, e.g.
#   /srv/vanguard-official/cup (it contains vanguard/secrets.cfg).
#
# Why this exists: the package ships every secret as an obvious
# placeholder (CHANGE_ME_...), never as a real value. A server started
# with a placeholder rcon password is taken over by anyone who has read
# this public repository, so run.sh calls this script before every start
# and refuses to start (exit 78 = EX_CONFIG, which the systemd unit lists
# in RestartPreventExitStatus so systemd does not retry in a loop).
#
# What is checked (exit 1 on the first failing instance, all problems
# listed; secret VALUES are never printed, only file:line and the key):
#   1. no "CHANGE_ME" anywhere in the instance's config files
#      (vanguard/*.cfg, vanguard/maps/*.vgfun, instance.env) and in the
#      optional website API key file (wolfguard-api.key);
#   2. secrets.cfg sets rconpassword, refereePassword, shoutcastPassword
#      and sv_privatePassword, each non-empty;
#   3. lengths: rconpassword >= 12, the others >= 8 characters;
#   4. no '"', '\', ';' or control characters (they would end the quoted
#      value in the cfg and let the rest run as console commands);
#   5. rconpassword is not reused as one of the other passwords (those are
#      handed to referees/casters; reusing it would hand out rcon).
#
# Exit codes: 0 ok, 1 placeholders/weak secrets found, 2 usage error.

set -euo pipefail

if [ $# -ne 1 ] || [ ! -d "$1" ]; then
    echo "usage: $0 <instance-dir>   (the instance's fs_homepath)" >&2
    exit 2
fi

INST_DIR="${1%/}"
SECRETS="$INST_DIR/vanguard/secrets.cfg"
problems=0

# Report one problem. Never pass a secret value in here.
fail() {
    echo "check-secrets: $*" >&2
    problems=$((problems + 1))
}

# --- 1. placeholders anywhere ---------------------------------------------
# nullglob: a missing maps/ folder simply yields no files.
shopt -s nullglob
files=("$INST_DIR"/vanguard/*.cfg "$INST_DIR"/vanguard/maps/*.vgfun)
[ -f "$INST_DIR/instance.env" ] && files+=("$INST_DIR/instance.env")
# The website API key (vgm_...) is only needed by the WolfGuard agent,
# which is not released yet: a missing file is fine, a file that still
# holds the placeholder is not (it means someone started to set it up).
[ -f "$INST_DIR/wolfguard-api.key" ] && files+=("$INST_DIR/wolfguard-api.key")
shopt -u nullglob

for f in "${files[@]}"; do
    # Only setting lines count: whole-line comments (// in cfg, # in env,
    # vgfun and key files) may explain the placeholders without blocking
    # the start. Only the line number is shown, the text could contain a
    # half-edited secret.
    while read -r lineno; do
        fail "placeholder CHANGE_ME left in ${f#"$INST_DIR"/} line $lineno"
    done < <(awk '/CHANGE_ME/ && !/^[[:space:]]*(\/\/|#)/ { print FNR }' "$f")
done

# --- 2..5. the secrets file itself -------------------------------------------
if [ ! -f "$SECRETS" ]; then
    fail "missing ${SECRETS#"$INST_DIR"/} (copy it from the package: install.sh does that)"
else
    # Extract the value of `set <key> "<value>"` (also seta/sets). The cfg
    # syntax allows other forms, but secrets.cfg is ours and uses exactly
    # this one; a line the regex cannot read counts as "not set", which
    # fails safe.
    get_secret() {
        sed -n -E "s/^[[:space:]]*set[as]?[[:space:]]+$1[[:space:]]+\"(.*)\"[[:space:]]*(\/\/.*)?$/\1/p" "$SECRETS" | tail -n 1
    }
    declare -A minlen=(
        [rconpassword]=12
        [refereePassword]=8
        [shoutcastPassword]=8
        [sv_privatePassword]=8
    )
    rcon="$(get_secret rconpassword)"
    for key in rconpassword refereePassword shoutcastPassword sv_privatePassword; do
        val="$(get_secret "$key")"
        if [ -z "$val" ]; then
            fail "$key is not set (or empty) in secrets.cfg"
            continue
        fi
        if [ "${#val}" -lt "${minlen[$key]}" ]; then
            fail "$key is shorter than ${minlen[$key]} characters"
        fi
        # The extraction regex is greedy, so a value with an inner '"'
        # still shows up here and is refused.
        if [[ "$val" == *'"'* || "$val" == *\\* || "$val" == *';'* ]] \
            || printf '%s' "$val" | LC_ALL=C grep -q '[[:cntrl:]]'; then
            fail "$key contains a forbidden character (\" \\ ; or a control character)"
        fi
        if [ "$key" != rconpassword ] && [ -n "$rcon" ] && [ "$val" = "$rcon" ]; then
            fail "$key must not be the same as rconpassword"
        fi
    done
fi

if [ "$problems" -gt 0 ]; then
    echo "check-secrets: $problems problem(s) in $INST_DIR - refusing to start." >&2
    echo "check-secrets: edit $SECRETS (README: \"Set the secrets\")." >&2
    exit 1
fi
echo "check-secrets: $INST_DIR ok"
