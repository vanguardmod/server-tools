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

Python 3.10 oder neuer. Führ dieselben Prüfungen wie die CI im Ordner
des Werkzeugs aus:

    cd config-builder            # oder: cd updater
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements-dev.txt
    ruff check .
    python -m pytest tests/ -v

Config Builder aus dem Quellcode starten: `pip install -e .` in
`config-builder/`, dann `vanguard-config-builder` (GUI) oder
`vanguard-config-builder --help` (CLI); siehe seine
[README](config-builder/README.de.md). Der Updater ist eine einzelne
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
  braucht EN + DE, im Code (`_()`) und in den Daten-YAMLs; die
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
