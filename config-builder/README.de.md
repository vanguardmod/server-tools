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

## Cvar suchen (ab 0.9.1)

**Datei → Cvar suchen...** oder **Strg+F** öffnet ein Suchfenster, das alle
Bereiche auf einmal durchsucht: Cvar-Name, englische und deutsche
Beschreibung sowie die Bezeichnungen von Optionen und Bits. Enter oder ein
Doppelklick öffnet den passenden Bereich, scrollt zur Zeile und lässt den
Namen kurz aufleuchten — so findest du z. B. `vg_fun_tyranny` auf der langen
Fun-Modus-Seite sofort. Cvars, deren Voraussetzung gerade nicht erfüllt ist
(etwa `vg_fun_tyranny` bei `vg_fun 0`), bleiben sichtbar und bearbeitbar; ihr
Name ist ausgegraut und darunter steht orange „benötigt vg_fun=1“.

## Admin-System (ab 0.7)

Der Bereich **Server-Admin** enthält die Cvars des VanguardMod-Adminsystems
(ab Mod v0.10.0): Hauptschalter `vg_admin`, die Dateinamen von Level-Datei,
Datenbank und Log, Verfallszeit und Limit der Verwarnungen, ab 0.8 auch die
Aufbewahrung des Namensverlaufs `vg_admin_historyexpire` (`90d`, `perm` oder
`off`; Admin-Phase 2). Darunter
bearbeitet **Admin-Level-Datei** die `vg_adminlevels.cfg`: Level-Liste,
Name, Begrüßung (`[n]` = Spielername, `[l]` = Level-Name, mit Vorschau) und
ein Haken pro Recht (`kick (k)`, `ban (b)`, ... `immune (!)`; der Tooltip
sagt, was es erlaubt), ab 0.8 mit den Rechten der Admin-Phase 2 `finger (F)`,
`seen (E)`, `adminchat (A)` und `report (T)`. Start sind die sechs
Standard-Level des Mods (ab 0.8 die Vorlage der Phase 2: Guest zusätzlich
`report`, Regular `seen`, Moderator `finger` und `adminchat`); doppelte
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

## Fun-Modus: Schwerkraft und Map-Einstellungen (ab 0.8)

`vg_fun_gravity` setzt die Schwerkraft der Spieler (0 = aus, sonst 100–1600;
Werte dazwischen meldet der Validator, weil der Mod sie still anpasst),
`vg_fun_mapsettings` (Standard 1) entscheidet, ob Fun-Einstellungen, die eine
Map mitbringt, gelten. `vg_fun_weaponwar` akzeptiert zusätzlich `off` und
`none`. Wie alle `vg_fun_*`-Cvars wirken sie nur mit `vg_fun 1`.

## Cvars, die Release-Builds nicht haben (ab 0.8)

Einige ETLegacy-Cvars schalten die VanguardMod-Release-Builds ab oder
ersetzen sie durch Platzhalter: Lua (`lua_modules`, `lua_allowedModules`),
Skill-Rating, Prestige, `g_allowBotSwap` (nur Debug-Builds), XP-Speicher und
Datenbank (`g_xpSaver*`, `db_*`: ohne Wirkung) sowie Omni-Bot unter
linux-armv7. Sie sind ausgegraut mit einem orangen Hinweis („In
VanguardMod-Release-Builds nicht verfügbar“), werden mit ihrem Standardwert
nie in die `server.cfg` geschrieben, und der Validator warnt, wenn eine davon
gesetzt ist. Quelle ist die `reference.json` des Handbuchs;
`tools/sync_release_status.py` aktualisiert den Schnappschuss, gegen den die
Tests prüfen.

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

## Go-Version (in Arbeit)

Neben dem Python-Paket entsteht eine Go-Version von Kern und CLI
(`go.mod` in `config-builder/`, `cmd/vanguard-config-builder/`,
`internal/...`; die Datendateien werden aus
`src/vanguard_config_builder/data/` eingebettet). Ihre Ausgabe muss
Byte für Byte der Python-Version entsprechen:

```bash
cd config-builder
CGO_ENABLED=0 go test ./...          # Unit- und Paritätstests
go run ./cmd/vanguard-config-builder --help
python tools/make_golden.py          # nach Python-Änderungen: Goldens erneuern
```

`internal/parity/testdata/golden/` wird aus dem Python-Paket erzeugt
(Python 3.13, weil sich das Hilfe-Layout von argparse zwischen Versionen
unterscheidet); CI schlägt fehl, wenn die Dateien veraltet sind.

## Mitmachen

**Jeder sichtbare Text braucht Englisch und Deutsch.** Neue Texte (auch neue
Cvars in `cvars.yaml`) bekommen ihren deutschen Eintrag in
`src/vanguard_config_builder/data/locale/de.yaml` im selben Commit;
`tests/test_i18n.py` schlägt sonst fehl (auch für Texte im Go-Code,
`i18n.T("...")`). Siehe
[docs/TRANSLATIONS.md](docs/TRANSLATIONS.md).
