# config-builder (Deutsch)

Desktop-GUI und CLI, um `server.cfg`-Dateien für VanguardMod zu erzeugen und zu
prüfen — ohne Cvars von Hand im Texteditor zu pflegen. Die ausführliche
Dokumentation ist auf Englisch: [README.md](README.md).

## Sprache

Oberfläche, Meldungen, Tooltips, Profile und alle rund 300 Cvar-Beschreibungen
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
`config-builder-v*`). Aus dem Quellcode:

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
