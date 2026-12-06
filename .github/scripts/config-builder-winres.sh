#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# ============================================================================
# config-builder — Windows .exe resources (icon, version info, manifest)
# ============================================================================
# Usage (from config-builder/): bash ../.github/scripts/config-builder-winres.sh [arch,...]
#
# Writes cmd/vanguard-config-builder/rsrc_windows_<arch>.syso. The Go
# linker picks up every *.syso of the main package automatically when it
# builds for that GOOS/GOARCH, so `go build ./cmd/vanguard-config-builder`
# then produces an .exe with:
#   * the VanguardMod shield as file icon (Explorer, taskbar, Alt+Tab) -
#     the multi-size assets/favicon.ico the Tk build used at runtime;
#   * version info (Properties -> Details) from config-builder/VERSION;
#   * a "gui" manifest: per-monitor DPI awareness (sharp text on scaled
#     displays) and modern common controls.
#
# go-winres runs via `go run module@version`: a pinned build-time tool
# that never becomes a dependency of the module (go.mod stays untouched).
# The .syso files are build output and not committed (.gitignore).
# ============================================================================
set -euo pipefail

GO_WINRES_VERSION="v0.3.3"
ARCHS="${1:-amd64,386,arm64}"
VERSION="$(tr -d '[:space:]' < VERSION)"
# Windows version resources want four numeric parts: 0.10.0 -> 0.10.0.0.
NUMERIC="${VERSION%%-*}.0"

go run "github.com/tc-hib/go-winres@${GO_WINRES_VERSION}" simply \
  --arch "$ARCHS" \
  --out cmd/vanguard-config-builder/rsrc \
  --icon src/vanguard_config_builder/assets/favicon.ico \
  --manifest gui \
  --product-name "VanguardMod Config Builder" \
  --file-description "VanguardMod Config Builder" \
  --original-filename "vanguard-config-builder.exe" \
  --copyright "2026 wahke, VanguardMod Project Contributors (GPL-3.0-or-later)" \
  --product-version "$NUMERIC" \
  --file-version "$NUMERIC"
ls -l cmd/vanguard-config-builder/*.syso
