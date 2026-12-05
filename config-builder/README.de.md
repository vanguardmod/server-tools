# config-builder (Deutsch)

Desktop-GUI und CLI, um `server.cfg`-Dateien für VanguardMod zu erzeugen und zu
prüfen — ohne Cvars von Hand im Texteditor zu pflegen. Die ausführliche
Dokumentation ist auf Englisch: [README.md](README.md).

## Sprache

Oberfläche, Meldungen, Tooltips, Profile und alle gut 330 Cvar-Beschreibungen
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

## Admin-System (ab 0.7)

Der Bereich **Server-Admin** enthält die Cvars des VanguardMod-Adminsystems
(ab Mod v0.10.0): Hauptschalter `vg_admin`, die Dateinamen von Level-Datei,
Datenbank und Log, Verfallszeit und Limit der Verwarnungen. Darunter
bearbeitet **Admin-Level-Datei** die `vg_adminlevels.cfg`: Level-Liste,
Name, Begrüßung (`[n]` = Spielername, `[l]` = Level-Name, mit Vorschau) und
ein Haken pro Recht (`kick (k)`, `ban (b)`, ... `immune (!)`; der Tooltip
sagt, was es erlaubt). Start sind die sechs Standard-Level des Mods; doppelte
Nummern, unbekannte Rechte und zu lange Texte werden sofort gemeldet. Die
Datei lässt sich importieren/exportieren und wird beim Export der
`server.cfg` standardmäßig daneben geschrieben (unter dem Namen aus
`vg_adminlevels`; vor dem Ersetzen einer anderen Datei kommt eine Rückfrage).
Die Admin-Datenbank `vg_admin.db` gehört dem Server und wird nie geschrieben.

Auf der Kommandozeile:

```bash
vanguard-config-builder admin-levels generate -o vg_adminlevels.cfg   # Standard-Level
vanguard-config-builder admin-levels generate --from alt.cfg -o vg_adminlevels.cfg
vanguard-config-builder admin-levels validate vg_adminlevels.cfg      # Exit 2 bei Fehlern
```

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
