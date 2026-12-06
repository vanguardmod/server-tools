#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# ============================================================================
# config-builder — create / complete a GitHub Release (used by CI only)
# ============================================================================
# Usage: config-builder-sync-release.sh <tag> <version> <artifacts-dir>
#   tag            e.g. config-builder-v0.4.0
#   version        e.g. v0.4.0 (the part after the tag prefix)
#   artifacts-dir  directory that actions/download-artifact filled; every
#                  regular file below it is a release asset candidate
#
# Called by config-builder-release.yml in two places:
#   1. after the REQUIRED builds (Linux x64, Windows x64) — creates the
#      draft release with whatever binaries exist at that moment;
#   2. after the OPTIONAL builds (all other platforms) — attaches the ones
#      that succeeded. The same call also serves the manual "backfill"
#      mode that adds a missing binary to an EXISTING release.
#
# The script is idempotent, so running it again is always safe:
#   - the release is only created if it does not exist yet;
#   - an asset that is already attached is NEVER replaced (a published
#     binary must not silently change under its users);
#   - the "Downloads" table in the release body is regenerated from the
#     assets that are really attached, so it never lists a file that is
#     missing and never forgets one that was backfilled. Only the part
#     between the two HTML-comment markers is touched; manual edits to the
#     rest of the body survive.
#
# Needs: gh (preinstalled on GitHub runners) with GH_TOKEN set, and the
# repository checked out in the current directory (for the CHANGELOG).
# ============================================================================
set -euo pipefail

TAG="${1:?tag missing}"
VERSION="${2:?version missing}"
ARTIFACTS="${3:?artifacts dir missing}"

CHANGELOG="config-builder/CHANGELOG.md"
START_MARK="<!-- downloads:start -->"
END_MARK="<!-- downloads:end -->"
WORK="$(mktemp -d)"

# ---------------------------------------------------------------------------
# Platform id -> human-readable label, in the order the table shows them.
# The id is the part of the asset name between "vanguard-config-builder-"
# and "-<version>". Keep in sync with the platform list in
# config-builder-release.yml (job `plan`).
# ---------------------------------------------------------------------------
PLATFORMS=(
  "linux-x64|Linux x64 (Intel/AMD 64-bit)"
  "linux-arm64|Linux ARM64 (aarch64, e.g. Raspberry Pi 4/5 with 64-bit OS, ARM servers)"
  "linux-x86|Linux x86 (32-bit Intel/AMD, i386/i686)"
  "linux-armv7|Linux ARMv7 (32-bit ARM, armhf, e.g. Raspberry Pi with 32-bit OS)"
  "windows-x64|Windows x64 (64-bit)"
  "windows-x86|Windows x86 (32-bit)"
  "windows-arm64|Windows ARM64"
  "macos-arm64|macOS Apple Silicon (M1 and newer)"
  "macos-x64|macOS Intel"
)

# ---------------------------------------------------------------------------
# Go releases (0.10.0+): these platforms ship a CLI-only build (no GUI; see
# config-builder-release.yml for why). The table marks them, and the body
# of a new release explains it. Older (PyInstaller) releases had the GUI
# everywhere, so a backfill of such a tag must not mark anything.
# ---------------------------------------------------------------------------
GO_SINCE="0.10.0"
CLI_ONLY_IDS=" linux-x86 linux-armv7 windows-x86 windows-arm64 "
VBARE="${VERSION#v}"
VCORE="${VBARE%%-*}"   # 0.10.0-rc1 counts as 0.10.0
IS_GO=false
if [[ "$(printf '%s\n%s\n' "$GO_SINCE" "$VCORE" | sort -V | head -n1)" == "$GO_SINCE" ]]; then
  IS_GO=true
fi

# ---------------------------------------------------------------------------
# 1. Make sure the (draft) release exists.
# ---------------------------------------------------------------------------
if gh release view "$TAG" >/dev/null 2>&1; then
  echo "Release $TAG exists - completing it."
else
  echo "Release $TAG does not exist - creating draft."
  # Release notes = the matching "## [x.y.z]" block of the CHANGELOG.
  # The version in the heading has no leading "v" (VBARE, see above).
  NOTES=$(awk -v ver="$VBARE" '
    /^## \[/ {
      if (capture) exit
      if (index($0, "[" ver "]")) { capture = 1; next }
    }
    capture { print }
  ' "$CHANGELOG")
  [ -n "$NOTES" ] || NOTES="See CHANGELOG.md for details."

  if [[ "$IS_GO" == true ]]; then
    USAGE=$(cat <<'USAGE_EOF'
Download the binary for your platform and run it - one self-contained
file, nothing to install. On Linux and macOS make it executable first
(`chmod +x <file>`). The macOS binaries are not notarized: clear the
download quarantine once with `xattr -d com.apple.quarantine <file>`
(or allow it under System Settings -> Privacy & Security).

**Linux GUI** (x64 / ARM64): needs glibc 2.35 or newer (Ubuntu 22.04,
Debian 12 or later) and the usual desktop libraries: OpenGL, X11 and
the Wayland client library (`libgl1 libx11-6 libwayland-client0
libxcursor1 libxrandr2 libxinerama1 libxi6` on Debian/Ubuntu - present
on any desktop install). On a
server without a desktop, use the subcommands (`generate`, `validate`,
...), which need none of these.

**CLI only**: the files marked "CLI only" (Linux x86, Linux ARMv7,
Windows x86, Windows ARM64) are static command-line builds without the
GUI; they run on any system of that architecture.

See the [config-builder README][1] for full documentation.
USAGE_EOF
)
  else
    USAGE=$(cat <<'USAGE_EOF'
Download the binary for your platform and run it. No Python
installation required. On Linux and macOS make it executable first
(`chmod +x <file>`). The macOS binaries are not notarized: clear the
download quarantine once with `xattr -d com.apple.quarantine <file>`
(or allow it under System Settings -> Privacy & Security). See the
[config-builder README][1] for full documentation.
USAGE_EOF
)
  fi

  # The Downloads table starts as a placeholder between the markers and
  # is filled in by step 3 below — one code path for both cases.
  cat > "$WORK/body.md" <<EOF
**VanguardMod Config Builder ${VERSION}**

Desktop GUI tool for generating and validating VanguardMod
\`server.cfg\` files.

## Changes

${NOTES}

## Downloads

${START_MARK}
${END_MARK}

## Usage

${USAGE}

[1]: https://github.com/vanguardmod/server-tools/blob/main/config-builder/README.md
EOF

  PRERELEASE=()
  # A hyphen in the version (v0.5.0-rc1) marks a pre-release.
  [[ "$VERSION" == *-* ]] && PRERELEASE=(--prerelease)
  # Always a DRAFT: a human reviews and publishes it.
  gh release create "$TAG" --draft "${PRERELEASE[@]}" \
    --title "config-builder ${VERSION}" --notes-file "$WORK/body.md"
fi

# ---------------------------------------------------------------------------
# 2. Upload every built binary that is not attached yet.
# ---------------------------------------------------------------------------
gh release view "$TAG" --json assets --jq '.assets[].name' > "$WORK/existing.txt"
while IFS= read -r -d '' file; do
  name="$(basename "$file")"
  if grep -qxF "$name" "$WORK/existing.txt"; then
    echo "skip (already attached): $name"
  else
    echo "upload: $name"
    gh release upload "$TAG" "$file"
  fi
done < <(find "$ARTIFACTS" -type f -name 'vanguard-config-builder-*' -print0 | sort -z)

# ---------------------------------------------------------------------------
# 3. Regenerate the Downloads table from what is attached NOW.
# ---------------------------------------------------------------------------
gh release view "$TAG" --json assets --jq '.assets[].name' > "$WORK/existing.txt"
{
  echo "$START_MARK"
  echo "| Platform | File |"
  echo "|---|---|"
  for entry in "${PLATFORMS[@]}"; do
    id="${entry%%|*}"
    label="${entry#*|}"
    # Windows assets end in .exe, all others have no extension.
    for name in "vanguard-config-builder-${id}-${VERSION}" \
                "vanguard-config-builder-${id}-${VERSION}.exe"; do
      if grep -qxF "$name" "$WORK/existing.txt"; then
        shown="$label"
        if [[ "$IS_GO" == true && "$CLI_ONLY_IDS" == *" $id "* ]]; then
          shown="${label} - **CLI only** (no GUI)"
        fi
        echo "| ${shown} | \`${name}\` |"
      fi
    done
    # 0.6.1+: Windows x64 also ships a one-folder build as a zip, which
    # starts faster than the one-file .exe (nothing is unpacked to
    # %TEMP% and virus-scanned on every start).
    zip="vanguard-config-builder-${id}-${VERSION}.zip"
    if grep -qxF "$zip" "$WORK/existing.txt"; then
      echo "| ${label}, folder version (zip, starts faster: unzip, run \`vanguard-config-builder.exe\` inside) | \`${zip}\` |"
    fi
  done
  echo
  if [[ "$IS_GO" == true ]]; then
    echo "Platform not listed (or binary missing)? Build from source with"
    echo "Go - see the README."
  else
    echo "Platform not listed (or binary missing)? Run from source with"
    echo "Python 3.10 or newer - see \"Run from source\" in the README."
  fi
  echo "$END_MARK"
} > "$WORK/table.md"

gh release view "$TAG" --json body --jq '.body' > "$WORK/old-body.md"
if grep -qF "$START_MARK" "$WORK/old-body.md"; then
  # Replace everything from the start marker to the end marker
  # (inclusive) with the new table; keep the rest of the body as is.
  # (A body edited in the web UI may use CRLF line endings; the \r is
  # stripped first so the marker comparison still matches.)
  awk -v start="$START_MARK" -v end="$END_MARK" -v table="$WORK/table.md" '
    { sub(/\r$/, "") }
    $0 == start { while ((getline line < table) > 0) print line; skip = 1; next }
    $0 == end   { skip = 0; next }
    !skip       { print }
  ' "$WORK/old-body.md" > "$WORK/new-body.md"
else
  # A release created before this script existed has no markers:
  # append the table instead of guessing where the old one is.
  { cat "$WORK/old-body.md"; echo; echo "## Downloads"; echo; cat "$WORK/table.md"; } > "$WORK/new-body.md"
fi
gh release edit "$TAG" --notes-file "$WORK/new-body.md"

echo "Release $TAG now has:"
cat "$WORK/existing.txt"
