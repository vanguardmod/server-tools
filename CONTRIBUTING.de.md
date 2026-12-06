# Bei server-tools mitmachen

**English:** [CONTRIBUTING.md](CONTRIBUTING.md)

Die allgemeinen Regeln (Ablauf, Conventional Commits, Kommentar-Regel,
Changelog, Englisch + Deutsch, Bug-Reports, Sicherheit) stehen im
[Leitfaden der Organisation](https://github.com/vanguardmod/.github/blob/main/CONTRIBUTING.de.md).
Diese Datei ergänzt, was in diesem Monorepo besonders ist.

## Aufbau

Jedes Werkzeug liegt in einem eigenen Ordner und ist eigenständig:
`config-builder/` (GUI + CLI für die `server.cfg`) und `updater/`
(`vanguard-update`). Eine Änderung in einem Werkzeug startet nur dessen
CI (Pfadfilter). Bug-Reports: nenn das Werkzeug und seine Version
(`--version` oder der Über-Dialog).

## Bauen, Lint und Tests

Der **Config Builder** ist seit v0.10.0 in Go geschrieben (Go 1.24 oder
neuer, die CI nutzt 1.27; Modul-Wurzel `config-builder/`). Dieselben
Prüfungen wie die CI:

    cd config-builder
    test -z "$(gofmt -l .)"
    go vet ./...
    go run honnef.co/go/tools/cmd/staticcheck@2026.2.2 ./...
    CGO_ENABLED=0 go test ./...      # Kern, CLI, Paritäts-Goldens
    go test ./internal/gui/...       # GUI-Logik (cgo + GL/X11/Wayland-Header)
    go build ./cmd/vanguard-config-builder   # Programm mit GUI und CLI

Ein reines CLI-Programm braucht keinen C-Compiler:
`CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder`. Der
GUI-Build braucht cgo und unter Linux die Entwicklungspakete für
OpenGL/X11/Wayland aus der
[README](config-builder/README.de.md#aus-dem-quellcode-bauen) des Config
Builders.

Die alte Python-Umsetzung bleibt im Ordner, bis das Go-Release geprüft
ist; ihre Tests laufen weiter in der CI, und zwei davon prüfen Daten,
die auch Go nutzt (`tests/test_i18n.py` durchsucht auch die
`i18n.T`/`i18n.N`-Literale im Go-Code). Nach Änderungen an Datendateien
oder gemeinsamem Verhalten die Paritäts-Goldens mit
`python tools/make_golden.py` (Python 3.13.5) erneuern:

    cd config-builder
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements-dev.txt
    ruff check .
    python -m pytest tests/ -v

**Updater**: Python 3.10 oder neuer, dieselben Befehle in `updater/`
(`ruff check .`, `python -m pytest tests/ -v`). Er ist eine einzelne
Datei nur mit Standardbibliothek (`updater/vanguard_update.py`), seine
Tests greifen nie aufs Netz zu. `official-servers/` besteht aus Shell-
und Konfigurationsdateien: `official-servers/tests/run_tests.sh`
ausführen (mit installiertem Config Builder, damit die erzeugten
`profile.cfg`-Dateien verglichen werden); nach einer Profiländerung in
`official-servers/profiles/` `official-servers/tools/build-configs.sh`
ausführen und das Ergebnis committen.

## Regeln für dieses Repository

- **Changelog pro Werkzeug.** Eine Änderung an einem Werkzeug bekommt
  eine Zeile unter `## [Unreleased]` in `<werkzeug>/CHANGELOG.md`.
  Änderungen an den gemeinsamen Workflows, am Aufbau des Repositorys
  oder an den Dokumenten im Wurzelverzeichnis kommen in die
  [CHANGELOG.md](CHANGELOG.md) im Wurzelverzeichnis. Der
  Release-Workflow nutzt den Abschnitt aus dem Changelog des Werkzeugs
  als Release-Text.
- **Englisch und Deutsch.** Jeder sichtbare Text des Config Builders
  braucht EN + DE, im Code (Go `i18n.T()`, alte Python-Version `_()`)
  und in den Daten-YAMLs; die
  Testsuite prüft das. Wie es geht:
  [config-builder/docs/TRANSLATIONS.md](config-builder/docs/TRANSLATIONS.md).
  Die README des Config Builders gibt es auch auf Deutsch
  ([README.de.md](config-builder/README.de.md)); halte beide gleich.
- **Cvars folgen der Mod.** Neue oder geänderte Cvars in `cvars.yaml`
  nutzen die Standardwerte aus dem Mod-Quellcode und setzen
  `since_version`; siehe
  [CVAR_DATABASE_SCHEMA.md](config-builder/docs/CVAR_DATABASE_SCHEMA.md).
- **Alles kommentieren**, was du hinzufügst oder änderst, auch
  YAML-Einträge und Workflow-Schritte (warum, und womit es
  zusammenspielt).
- **Keine Geheimnisse** in Profilen, Test-Fixtures oder
  Beispiel-Configs (rcon-Passwörter, Salts, Tokens). Nimm offensichtliche
  Platzhalter.
- Releases (Maintainer): `<werkzeug>/VERSION` erhöhen, `[Unreleased]`
  umbenennen, `<werkzeug>-vX.Y.Z` taggen; siehe
  [README](README.md#versioning-and-releases).
- Ein neues Werkzeug folgt [README → Adding a New Tool](README.md#adding-a-new-tool)
  und bekommt eine eigene `CHANGELOG.md` und eine Zeile in der Tabelle
  der Changelog im Wurzelverzeichnis.
