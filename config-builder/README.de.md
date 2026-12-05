# config-builder (Deutsch)

Desktop-GUI und CLI, um `server.cfg`-Dateien für VanguardMod zu erzeugen und zu
prüfen — ohne Cvars von Hand im Texteditor zu pflegen. Die ausführliche
Dokumentation ist auf Englisch: [README.md](README.md).

## Sprache

Oberfläche, Meldungen, Tooltips, Profile und alle gut 320 Cvar-Beschreibungen
gibt es auf Englisch und Deutsch. Die Sprache wird so gewählt (der erste
Treffer gewinnt):

1. Kommandozeile: `--lang de` bzw. `--lang en`
   (z. B. `vanguard-config-builder --lang de validate server.cfg`)
2. Umgebungsvariable `VGM_LANG=de`
3. die Auswahl im Menü **Language / Sprache** der GUI — sie greift sofort
   (eingegebene Werte und der geöffnete Bereich bleiben erhalten) und wird in
   `settings.json` in deinem Konfigurationsordner gespeichert
4. die Systemsprache: deutsches Locale (`de*`) → Deutsch, sonst Englisch

Absichtlich englisch bleiben: die Cvar-Namen, die erzeugte `server.cfg` samt
Kommentaren (cfg-Dateien werden zwischen Communities geteilt), die
`[error]`/`[warning]`-Markierungen der CLI und `list-cvars --format json`.

## Download und Start

Fertige Programme für Windows, Linux und macOS gibt es unter
[Releases](https://github.com/vanguardmod/server-tools/releases) (Tags
`config-builder-v*`).

**Windows: langsamer Start?** Die einzelne `.exe` entpackt bei jedem Start
ihr gebündeltes Python, Tcl/Tk und die Datendateien in einen temporären
Ordner, und der Virenscanner prüft jede dieser Dateien — das kann einige
Sekunden dauern. Die Ordner-Version
(`vanguard-config-builder-windows-x64-<version>.zip`, ab v0.6.1) entfällt
das: an beliebiger Stelle entpacken und
`vanguard-config-builder\vanguard-config-builder.exe` starten; der Ordner
`_internal` muss daneben bleiben. Gleiches Programm, gleiche Funktionen.
(v0.6.1 hat außerdem die einzelne `.exe` von rund 1000 auf rund 270
entpackte Dateien verkleinert.)

Aus dem Quellcode:

```bash
cd config-builder
pip install -e .
vanguard-config-builder            # GUI
vanguard-config-builder --help     # CLI
```

## Mitmachen

**Jeder sichtbare Text braucht Englisch und Deutsch.** Neue Texte (auch neue
Cvars in `cvars.yaml`) bekommen ihren deutschen Eintrag in
`src/vanguard_config_builder/data/locale/de.yaml` im selben Commit;
`tests/test_i18n.py` schlägt sonst fehl. Siehe
[docs/TRANSLATIONS.md](docs/TRANSLATIONS.md).
