# config-builder (Deutsch)

Desktop-GUI und CLI, um `server.cfg`-Dateien für VanguardMod zu erzeugen und zu
prüfen — ohne Cvars von Hand im Texteditor zu pflegen. Die ausführliche
Dokumentation ist auf Englisch: [README.md](README.md).

**Stand:** aktuelles Release **v0.12.0** (`config-builder-v0.12.0`: die
Cvar-Datenbank folgt Mod v0.16.0 - die 29 Verstecken-Cvars
`vg_fun_hns*`, die Server-Banner-Cvars `vg_banners*`, die Admin-Rechte
`banner` und `leveledit` im Level-Editor, und
`vg_fun_tripmines_classes` als veraltet markiert). v0.11.0: die
Cvar-Datenbank folgt Mod v0.15.0 - die Stolperdraht-Minen-Cvars
`vg_fun_tripmines*`, die eigene Fortschritts-Datenbank `vg_progressdb`,
`g_luaModuleList`, und XP speichern, Prestige, Skill-Rating und
Lua-Skripte sind nicht mehr als „nicht in Release-Builds“ ausgegraut).
v0.10.2: eine Live-Vorschau zeigt Servername, MOTD und Admin-Begrüßungen beim Tippen in
den echten ET-Farben; Admin-Rechte `war` und `insanity` für Mod
v0.14.0). v0.10.1: die
Presets schreiben `g_customConfig ""`, damit ETLegacys
`configs/defaultpublic.config` nicht mehr bei jedem Mapstart Klassenlimits,
Warmup und Teamausgleich zurücksetzt; das Cup-Preset setzt zusätzlich
`sv_wh_active 1` und `g_pronedelay 1`; der Validator warnt, wenn
`defaultpublic` Werte der cfg überschreiben würde). v0.10.0 war das
erste in **Go** gebaute Release: ein natives Programm, das in unter einer Sekunde
startet und Seiten sofort wechselt (gemessen rund 2,4-mal schneller bis
zum ersten Fenster und 4-mal schneller bis zur Fun-Modus-Seite als die
Python-Version); ein immer sichtbares Suchfeld über der Bereichsliste
(Strg+F); eigene Profildateien speichern und laden; ein Kopieren-Knopf
unter der Vorschau; die CLI ist unverändert, Byte für Byte.

## Sprache

Oberfläche, Meldungen, Tooltips, Profile und alle rund 490 Cvar-Beschreibungen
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

## Cvar suchen (ab 0.10.0)

Über der Bereichsliste steht immer ein Suchfeld. **Strg+F** (unter macOS
Cmd+F) oder **Datei → Cvar suchen...** setzt den Cursor hinein. Die Suche
läuft über alle Bereiche auf einmal: Cvar-Name, englische und deutsche
Beschreibung, die Bezeichnungen von Optionen und Bits sowie der Name des
Bereichs; alle eingegebenen Wörter müssen passen, Treffer im Namen stehen
oben. Die Treffer ersetzen die Bereichsliste, der passende Text ist
hervorgehoben und jeder Treffer nennt seinen Bereich. Ein Klick auf einen
Treffer (oder Enter für den ersten) öffnet den Bereich, scrollt zur Cvar,
lässt ihren Namen kurz aufleuchten und setzt den Cursor in ihr
Eingabefeld — so findest du z. B. `vg_fun_tyranny` auf der langen
Fun-Modus-Seite sofort. **Esc** oder das X leert die Suche und zeigt
wieder die Bereichsliste. (0.9.1 hatte dafür ein eigenes Suchfenster.)

Cvars, deren Voraussetzung gerade nicht erfüllt ist (etwa `vg_fun_tyranny`
bei `vg_fun 0`), bleiben sichtbar und bearbeitbar; ihr Name ist
ausgegraut und darunter steht orange „benötigt vg_fun=1“.

## Bedienung (ab 0.10.0)

- Menüs: **Datei** (Cvar suchen..., server.cfg importieren...,
  server.cfg exportieren..., Beenden), **Profil** (Laden: <Profil>,
  Profildatei laden..., Profil speichern...), **Language / Sprache**,
  **Hilfe** (Über).
- **Profil speichern...** schreibt die aktuellen Werte — nur die, die vom
  Standard abweichen — als Profil-YAML
  ([Profilformat, englisch](docs/PROFILE_FORMAT.md)); **Profildatei
  laden...** wendet so eine Datei wieder an (auch eine mit `extends: cup`).
- Unter der Vorschau (nur lesbar): **Aktualisieren**, **Kopieren** (in die
  Zwischenablage) und **Exportieren...**.
- Tooltips: über Cvar-Name oder Beschreibung fahren oder auf den
  (i)-Knopf neben dem Eingabefeld klicken.
- Tasten: Strg+F Suche, Esc Suche leeren, Strg+Q Beenden (unter macOS
  jeweils Cmd). „Cvars & Profile neu laden“ (Strg+R) gibt es nicht mehr:
  die Daten stecken im Programm.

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
`seen (E)`, `adminchat (A)` und `report (T)`, ab 0.10 mit `bot (I)`
(Omni-Bot-Steuerung, Mod v0.14.0). Start sind die sechs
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
ignorieren sie: `g_allowBotSwap` (nur Debug-Builds), die Engine-Datenbank
(`db_mode`, `db_uri`: ohne Wirkung, weil die Mod ihre eigene Datei
`vg_progressdb` nutzt und nie die `etl.db` der Engine) sowie Omni-Bot unter
linux-armv7. Seit Mod v0.15.0 haben die Release-Builds SQLite und Lua, daher
sind Lua (`lua_modules`, `lua_allowedModules`), Skill-Rating, Prestige und
XP-Speicherung (`g_xpSaver`, `g_xpSaverMaxAge`, 0 = für immer) nicht mehr
markiert; neu ist `vg_progressdb` (reiner Dateiname mit Endung `.db`, der
Validator prüft die Regel der Mod). Die markierten Cvars sind ausgegraut mit einem orangen Hinweis („In
VanguardMod-Release-Builds nicht verfügbar“), werden mit ihrem Standardwert
nie in die `server.cfg` geschrieben, und der Validator warnt, wenn eine davon
gesetzt ist. Quelle ist die `reference.json` des Handbuchs;
`tools/sync_release_status.py` aktualisiert den Schnappschuss, gegen den die
Tests prüfen.

## Download und Start

Fertige Programme gibt es unter
[Releases](https://github.com/vanguardmod/server-tools/releases) (Tags
`config-builder-v*`), je eine eigenständige Datei pro Plattform, nichts
zu installieren:

| Plattform | Datei (`<version>` z. B. `v0.12.0`) | GUI | Hinweise |
|---|---|---|---|
| Linux x64 | `vanguard-config-builder-linux-x64-<version>` | ja | in jedem Release; glibc 2.35+ (Ubuntu 22.04+, Debian 12+), Desktop-Bibliotheken siehe unten |
| Linux ARM64 | `vanguard-config-builder-linux-arm64-<version>` | ja | Raspberry Pi 3/4/5 mit 64-Bit-System, ARM-Server; glibc 2.35+ |
| Linux x86 (32 Bit) | `vanguard-config-builder-linux-x86-<version>` | **nur CLI** | statisch, läuft auf jedem 32-Bit-x86-Linux |
| Linux ARMv7 (32 Bit) | `vanguard-config-builder-linux-armv7-<version>` | **nur CLI** | Raspberry Pi mit 32-Bit-System; statisch |
| Windows x64 | `vanguard-config-builder-windows-x64-<version>.exe` | ja | in jedem Release |
| Windows x86 (32 Bit) | `vanguard-config-builder-windows-x86-<version>.exe` | ja | 32-Bit-Windows 10/11 |
| Windows ARM64 | `vanguard-config-builder-windows-arm64-<version>.exe` | **nur CLI** | Windows 11 auf ARM; Konsolenprogramm |
| macOS Apple Silicon | `vanguard-config-builder-macos-arm64-<version>` | ja | M1 und neuer, macOS 11+ |
| macOS Intel | `vanguard-config-builder-macos-x64-<version>` | ja | Intel-Macs, macOS 11+ |

Linux x64 und Windows x64 sind in jedem Release; die anderen Dateien
werden angehängt, sobald ihr Build fertig ist, und können nachgereicht
werden. Die Release Notes nennen immer genau die angehängten Dateien.

**Nur CLI** (ab v0.10.0): Der grafische Editor braucht OpenGL und einen
C-Compiler für die Zielplattform, die es für diese drei Plattformen im
Release-Build nicht gibt. Die Dateien enthalten alle Unterbefehle
(`generate`, `validate`, ...) — das, was ein Server braucht. Ohne
Unterbefehl gestartet melden sie „Dieser Build des Config Builders hat
keine GUI“ und enden mit Exit-Code `3`. Bis v0.9.1 hatten diese
Plattformen einen GUI-Build (PyInstaller).

**Linux-GUI:** braucht glibc 2.35 oder neuer und die üblichen
Desktop-Bibliotheken OpenGL, X11 und die Wayland-Client-Bibliothek; unter
Debian/Ubuntu `libgl1 libx11-6 libwayland-client0 libxcursor1
libxrandr2 libxinerama1 libxi6`, auf jedem Desktop schon vorhanden. Auf
einem Server ohne Desktop nimmst du einfach die Unterbefehle, die keine
dieser Bibliotheken brauchen.

Unter Linux und macOS die Datei zuerst ausführbar machen
(`chmod +x <datei>`). Die macOS-Dateien sind nicht von Apple notarisiert:
einmal `xattr -d com.apple.quarantine <datei>` ausführen (oder die Datei
unter Systemeinstellungen → Datenschutz & Sicherheit erlauben).

Die Windows-Dateien für x64 und x86 sind GUI-Programme: Unterbefehle
funktionieren, ihre Ausgabe erscheint aber nicht in einem interaktiven
`cmd`-/PowerShell-Fenster; leite sie um (`... validate server.cfg >
ergebnis.txt`). Die Windows-ARM64-Datei (nur CLI) ist ein normales
Konsolenprogramm. Die Ordner-Version (`…-windows-x64-<version>.zip`,
v0.6.1–v0.9.1) gibt es nicht mehr: die Go-`.exe` muss nichts entpacken
und startet sofort.

## Aus dem Quellcode bauen

Für eine Plattform ohne fertige Datei (FreeBSD, musl/Alpine, ältere glibc,
andere CPUs) oder zum Mitentwickeln brauchst du **Go 1.24 oder neuer**
(die CI baut mit Go 1.27). Das Go-Modul liegt in `config-builder/`;
Cvar-Datenbank, Profile, Übersetzungen und Logo werden beim Bauen ins
Programm eingebettet.

```bash
cd config-builder
go build ./cmd/vanguard-config-builder            # GUI + CLI
./vanguard-config-builder                          # GUI
./vanguard-config-builder --help                   # CLI

# nur CLI: kein cgo, kein C-Compiler, lässt sich für jede Plattform bauen
CGO_ENABLED=0 go build -tags nogui ./cmd/vanguard-config-builder
```

Der GUI-Build nutzt [Fyne](https://fyne.io) und braucht cgo, also einen
C-Compiler, unter Linux außerdem die Entwicklungsdateien von OpenGL, X11
und Wayland. Unter Debian/Ubuntu:

```bash
sudo apt install gcc pkg-config libgl1-mesa-dev xorg-dev libwayland-dev libxkbcommon-dev wayland-protocols
```

(dieselbe Liste wie im Job `gui-build` in
`.github/workflows/config-builder-ci.yml`). Windows braucht einen
MinGW-gcc, macOS die Xcode-Kommandozeilenwerkzeuge. Ohne cgo
(`CGO_ENABLED=0`) wird der Build automatisch ein reiner CLI-Build.

Prüfungen wie in der CI:

```bash
cd config-builder
test -z "$(gofmt -l .)"
go vet ./...
go run honnef.co/go/tools/cmd/staticcheck@2026.2.2 ./...
CGO_ENABLED=0 go test ./...       # Kern, CLI, Paritätstests
go test ./internal/gui/...        # GUI-Logik ohne Fenster (braucht cgo)
```

`internal/parity` vergleicht die Ausgabe der Go-Version Byte für Byte mit
Goldens, die `tools/make_golden.py` aus dem Python-Paket erzeugt (Python
3.13.5, weil sich der Hilfetext von argparse zwischen Versionen
unterscheidet); nach Änderungen an den Datendateien
`python tools/make_golden.py` ausführen, sonst schlägt der CI-Job
`golden` fehl.

**Alte Python-Version (bis sie entfernt wird).** Die bisherige
Python/tkinter-Umsetzung liegt noch in `src/vanguard_config_builder/`: Sie
liefert die Referenzausgabe für die Paritätstests und wird gelöscht,
sobald das Go-Release geprüft ist. Sie braucht Python 3.10+ mit Tkinter
(`pip install -e .`, dann `vanguard-config-builder`; Tests:
`pip install -r requirements-dev.txt`, `python -m pytest tests/ -v`,
`ruff check .`). Suchfeld, Profildateien und Kopieren-Knopf hat sie nicht;
neue Funktionen gibt es nur noch in Go.

## Mitmachen

**Jeder sichtbare Text braucht Englisch und Deutsch.** Neue Texte (auch neue
Cvars in `cvars.yaml`) bekommen ihren deutschen Eintrag in
`src/vanguard_config_builder/data/locale/de.yaml` im selben Commit;
`tests/test_i18n.py` schlägt sonst fehl (auch für Texte im Go-Code,
`i18n.T("...")` / `i18n.N("...")`). Siehe
[docs/TRANSLATIONS.md](docs/TRANSLATIONS.md).
