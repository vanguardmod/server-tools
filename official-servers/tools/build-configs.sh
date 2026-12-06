#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 VanguardMod Project Contributors
#
# build-configs.sh — regenerate instances/*/profile.cfg from config-builder.
#
# Usage: build-configs.sh [--check]
#   --check  do not write; exit 1 if a committed profile.cfg differs from
#            what config-builder generates now (CI runs this)
#
# Why generated and committed: the server cvars of each official server
# live in ONE place, the profiles official-cup / official-fun /
# official-insanity in ../profiles/ (config-builder profile format,
# extending the bundled cup / public presets; tools/render_profile.py
# explains why they are not bundled into the config builder).
# The config builder validates them against its cvar catalogue
# (--warnings-as-errors), so a typo or an out-of-range value fails here
# instead of on the live server. The result is committed so that a server
# host needs neither Python nor the config builder: install.sh just copies.
#
# Which Python: $VG_PYTHON if set, else python3; it must have the config
# builder installed (pip install -e config-builder), render_profile.py
# runs its CLI. The header is left out
# (--no-header: it carries a timestamp) and replaced by our own fixed
# one, so the files only change when the profile does.

set -euo pipefail

PKG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

PY="${VG_PYTHON:-python3}"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
status=0

for inst in cup fun insanity; do
    profile="official-$inst"
    out="$PKG_DIR/instances/$inst/profile.cfg"
    # stderr stays visible (validation errors); the "wrote ..." line on
    # stdout is noise here.
    "$PY" "$PKG_DIR/tools/render_profile.py" "$profile" -o "$tmp/body.cfg" \
        --no-header --warnings-as-errors >/dev/null
    {
        echo "// ============================================================================="
        echo "// GENERATED - do not edit. Source: official-servers/profiles/$profile.yaml"
        echo "// (config-builder profile format), rendered with the config builder by"
        echo "// official-servers/tools/build-configs.sh."
        echo "// Change the profile and re-run the script; per-server tweaks go into"
        echo "// local.cfg, passwords into secrets.cfg (server.cfg explains the order)."
        echo "// ============================================================================="
        echo
        cat "$tmp/body.cfg"
    } > "$tmp/profile.cfg"
    if [ "$CHECK" = 1 ]; then
        if ! diff -u "$out" "$tmp/profile.cfg"; then
            echo "build-configs: $out is stale - run tools/build-configs.sh" >&2
            status=1
        fi
    else
        cp "$tmp/profile.cfg" "$out"
        echo "build-configs: wrote ${out#"$PKG_DIR"/}"
    fi
done
exit "$status"
