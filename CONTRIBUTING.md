# Contributing to server-tools

**Deutsch:** [CONTRIBUTING.de.md](CONTRIBUTING.de.md)

The general rules (workflow, Conventional Commits, comment rule,
changelog, English + German, bug reports, security) are in the
[organisation guide](https://github.com/vanguardmod/.github/blob/main/CONTRIBUTING.md).
This file adds what is special about this monorepo.

## Layout

Each tool lives in its own folder and is self-contained: `config-builder/`
(GUI + CLI for `server.cfg`) and `updater/` (`vanguard-update`). A change
inside one tool only runs that tool's CI (path filters). Bug reports:
name the tool and its version (`--version` or the About dialog).

## Build, lint and test

**config-builder** is written in Go since v0.10.0 (Go 1.24 or newer, CI
uses 1.27; module root `config-builder/`). Run the same checks as CI:

    cd config-builder
    test -z "$(gofmt -l .)"
    go vet ./...
    go run honnef.co/go/tools/cmd/staticcheck@2026.2.2 ./...
    CGO_ENABLED=0 go test ./...      # core, CLI, parity goldens
    go test ./internal/gui/...       # GUI logic (cgo + GL/X11/Wayland headers)
    go build ./cmd/vanguard-config-builder   # GUI + CLI binary

A CLI-only binary needs no C compiler:
`CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder`. The
GUI build needs cgo and, on Linux, the OpenGL/X11/Wayland development
packages listed in the config builder's
[README](config-builder/README.md#run-from-source).

The legacy Python implementation stays in the folder until the Go
release is verified; its tests still run in CI, and two of them guard
data Go uses too (`tests/test_i18n.py` also scans the Go `i18n.T`/`i18n.N`
literals). After changing data files or shared behaviour, refresh the
parity goldens with `python tools/make_golden.py` (Python 3.13.5):

    cd config-builder
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements-dev.txt
    ruff check .
    python -m pytest tests/ -v

**updater**: Python 3.10 or newer, same commands in `updater/`
(`ruff check .`, `python -m pytest tests/ -v`). It is a single
stdlib-only file (`updater/vanguard_update.py`) and its tests never
touch the network. `official-servers/` is shell + config files: run
`official-servers/tests/run_tests.sh` (with the config builder installed,
so the generated `profile.cfg` files are compared); after changing a
profile in `official-servers/profiles/`, run
`official-servers/tools/build-configs.sh` and commit the result.

## Rules for this repository

- **Changelog per tool.** A change to a tool adds a line under
  `## [Unreleased]` in `<tool>/CHANGELOG.md`. Changes to the shared
  workflows, the repository layout or the top-level docs go into the
  root [CHANGELOG.md](CHANGELOG.md). The release workflow uses the
  tool's changelog section as release text.
- **English and German.** Every user-visible string of the config
  builder needs EN + DE, in the code (Go `i18n.T()`, legacy Python `_()`)
  and in the data YAMLs; the test suite enforces it. How: [config-builder/docs/TRANSLATIONS.md](config-builder/docs/TRANSLATIONS.md).
  The config builder README has a German version
  ([README.de.md](config-builder/README.de.md)); keep both in step.
- **Cvars follow the mod.** New or changed cvars in `cvars.yaml` use the
  defaults from the mod source and set `since_version`; see
  [CVAR_DATABASE_SCHEMA.md](config-builder/docs/CVAR_DATABASE_SCHEMA.md).
- **Comment everything** you add or change, including YAML entries and
  workflow steps (why, and what it interacts with).
- **No secrets** in profiles, test fixtures or example configs (rcon
  passwords, salts, tokens). Use obvious placeholders.
- Releases (maintainers): bump `<tool>/VERSION`, rename `[Unreleased]`,
  tag `<tool>-vX.Y.Z`; see the [README](README.md#versioning-and-releases).
- A new tool follows [README → Adding a New Tool](README.md#adding-a-new-tool)
  and gets its own `CHANGELOG.md` and a row in the root changelog's table.
