# official-servers

Fertige Konfiguration für die **offiziellen VanguardMod-Gameserver**,
also die Server, die das Projekt selbst betreibt und auf
[vanguardmod.com](https://vanguardmod.com/de/servers) als „Offiziell“
listet. Normales Linux mit systemd oder ein Pterodactyl-Panel
([Pterodactyl (Panel)](#pterodactyl-panel)). Nichts hier lädt etwas herunter,
öffnet einen Port oder startet von selbst einen Server: jeden Schritt
führst du selbst aus.

[English version](README.md)

| Instanz | Port (UDP) | Modus | Spieler | Bots | Rangliste |
|---|---|---|---|---|---|
| **Official Cup** (`cup`) | 27960 | 6v6 Stopwatch, Cup-Regeln, `vg_fun 0` | 12 + 2 private Slots | keine | Cup |
| **Official Fun** (`fun`) | 27961 | Public-Fun-Modus: Doppelsprung, Wurfmesser, Dog Tags, Kill-Serien, Killer-Info, Goomba, Schubsen, Verwundete ziehen, tot stellen, Granaten wegkicken, Stolperdraht-Minen für Pioniere, Admin-Spaßbefehle | 24 + 2 private | Omni-bot füllt bis 12 Spieler auf, Stärke 4 | Fun |
| **Official Insanity/War** (`insanity`) | 27962 | Fun-Basis + auf jeder Map ein anderer Waffenkrieg und andere Insanity-Schalter (`maps/<map>.vgfun`) | 20 + 2 private | Omni-bot füllt bis 10 Spieler auf, Stärke 5 | Fun |

Map-Rotation aller drei: die sechs Original-W:ET-Maps aus `pak0.pk3`
(oasis, battery, goldrush, radar, railgun, fueldump). Jeder Client hat
sie, niemand lädt etwas herunter, keine Lizenzfrage.

Insanity, Map für Map (nur Waffenkrieg-Modi, die auf Mod-`main` sind):

| Map | Waffenkrieg | Schalter |
|---|---|---|
| oasis | panzer | keine Ladebalken-Kosten, sofortiger Respawn |
| battery | sniper | nur Kopfschüsse + Instagib (ein Kopfschuss tötet), sofortiger Respawn |
| goldrush | rifle | unendlich Munition, verrückte Schwerkraft (normale Wellen: das Gold wird eskortiert) |
| radar | knife | halbe Schwerkraft, unendlich Sprint, sofortiger Respawn |
| railgun | aus (alle Waffen) | unendlich Munition, keine Ladebalken-Kosten, sofortiger Respawn, Stolperdraht-Minen (ab Mod v0.15.0) |
| fueldump | aus (alle Waffen) | Instagib, verrückte Schwerkraft, sofortiger Respawn, Stolperdraht-Minen (ab Mod v0.15.0) |

## Inhalt

```
official-servers/
├── profiles/official-{cup,fun,insanity}.yaml   Server-Cvars (Profilformat des Config Builders)
├── instances/<cup|fun|insanity>/
│   ├── server.cfg        Einstieg: exec profile, secrets, local, mapcycle (Paket)
│   ├── profile.cfg       ERZEUGT aus profiles/ von tools/build-configs.sh (Paket)
│   ├── mapcycle.cfg      Map-Rotation, endet mit "vstr d1" (Paket)
│   ├── secrets.cfg       Passwörter, Platzhalter CHANGE_ME (Admin)
│   ├── instance.env      Port + Bots an/aus für run.sh (Admin)
│   ├── omni-bot.cfg      fun, insanity: Bot-Anzahl/Stärke (Paket)
│   ├── vg_banners.cfg    Server-Banner EN+DE, Mod v0.16.0 (Admin)
│   └── maps/*.vgfun      insanity: Waffenkrieg + Schalter je Map (Paket)
├── common/vg_adminlevels.cfg   Admin-Level 0-5 (Admin)
├── common/local.cfg            leere Datei für eigene Anpassungen (Admin)
├── scripts/install.sh          legt die Instanzen an, erzeugt systemd/logrotate
├── scripts/run.sh              startet eine Instanz (systemd ExecStart)
├── scripts/check-secrets.sh    verweigert den Start, solange Platzhalter/schwache Passwörter da sind
├── scripts/update.sh           alle stoppen, vanguard-update, alle starten
├── systemd/                    vanguard-official@.service, .target, /etc/default-Datei,
│                               vanguard-stats@.service (Match-Statistik-Shipper, optional)
├── logrotate/vanguard-official
├── tools/build-configs.sh      profile.cfg neu erzeugen (braucht den Config Builder)
├── tools/render_profile.py     Helfer: rendert eine Profildatei mit dem Config-Builder-CLI
└── tests/run_tests.sh          Offline-Tests (CI: official-servers-ci.yml)
```

**Paket-Dateien** überschreibt jeder `install.sh`-Lauf (so kommen
Konfig-Updates an). **Admin-Dateien** werden einmal kopiert und danach
nie wieder angefasst: Passwörter, geänderte Ports, Admin-Level und
`local.cfg` überstehen Updates.

Warum die Server-Cvars in `profiles/` stehen und nicht in einer
handgeschriebenen cfg: sie werden mit dem
[Config Builder](../config-builder/) erzeugt, der jeden Wert gegen seinen
Cvar-Katalog prüft (`--warnings-as-errors`), und sie erweitern dessen
eigene Presets (`official-cup` erweitert `cup`, `official-fun` erweitert
`public`, `official-insanity` erweitert `official-fun`). Sie sind nicht in
den Config Builder eingebaut, damit seine GUI bei drei
Schnellprofil-Knöpfen bleibt; `official-cup.yaml` / `official-fun.yaml`
lassen sich trotzdem mit „Profildatei laden...“ in der Go-GUI laden.

Ein ETLegacy-Verhalten schalten die Profile bewusst ab: `g_customConfig`
(Standard `defaultpublic`) lädt bei jedem Mapstart
`configs/defaultpublic.config` und überschreibt still Werte aus der
server.cfg (im lokalen Test verlor das Cup-Preset seine Klassenlimits und
das Warmup, der Fun-Server bekam Friendly Fire zurück). Die offiziellen
Profile setzen `g_customConfig ""` und geben die gewünschten Werte selbst
an.

Spielerfortschritt (braucht Mod v0.15.0 oder neuer): **Fun** und
**Insanity/War** speichern die XP pro Spieler-GUID und behalten sie für
immer (`g_xpSaver 15`, `g_xpSaverMaxAge 0`: Wiederherstellung beim
Reconnect, bleibt über Map-Restarts und neue Maps erhalten, eine doppelte
GUID trennt den alten Client); Prestige und Skill-Rating sind an
(`g_prestige 1`, `g_skillRating 2`, die Mod-Standardwerte). **Cup** hat
keine XP-Speicherung (`g_xpSaver 0`): jedes Match beginnt bei 0 XP;
Prestige und Rating bleiben auf den Standardwerten, im Stopwatch
aktualisiert die Engine sie ohnehin nicht. Alles liegt in der eigenen
SQLite-Datei der Mod, `vanguard/vg_progress.db` im fs_homepath der
Instanz (`vg_progressdb`; nicht die `etl.db` der Engine, `db_mode` /
`db_uri` spielen keine Rolle). Das sind Laufzeitdaten, die ein Update nie
anfasst: diese eine Datei sichern, um die Ränge zu behalten, oder (bei
gestopptem Server) löschen, um sie zurückzusetzen. Mit einer älteren Mod
bewirken die Cvars nichts.

## Voraussetzungen

- Linux x86_64 mit systemd (Debian 12/13, Ubuntu 22.04+), root für die
  Installation, `bash`, `coreutils`. `python3` (3.10+) nur für den
  Updater; die Server selbst brauchen kein Python.
- **Pro Instanz** (lokal gemessen mit 12/10 Omni-bots, ohne Menschen:
  115-146 MB RSS, 3-4 % eines Kerns): **0,5-1 vCPU und 512 MB RAM**
  einplanen; volle Server mit sv_fps 40 (Cup) brauchen pro Spieler am
  meisten CPU. Alle drei zusammen passen auf **2 vCPU / 2 GB RAM**.
  Platte: ~400 MB für ETLegacy + W:ET-Dateien + Mod, dazu ~100 MB pro
  Bot-Instanz (eigene Omni-bot-Kopie) und die Logs.
- **Ports:** ein UDP-Port pro Instanz, Standard 27960 (cup), 27961
  (fun), 27962 (insanity). Sonst muss nichts erreichbar sein (rcon läuft
  über den Spielport).
- ETLegacy-2.83.x-Server, die Original-W:ET-Dateien `pak0.pk3`,
  `pak1.pk3`, `pak2.pk3`, das VanguardMod-Server-Release.

## Installation

Alle Befehle als root, wenn nicht anders gesagt. Die Pfade sind die
Standardwerte; andere gehen mit `--etl-dir` / `--root` von `install.sh`.

1. **Paket holen** (das ganze server-tools-Repository, weil `update.sh`
   den Updater daneben benutzt):

   ```bash
   git clone https://github.com/vanguardmod/server-tools /opt/server-tools
   ```

2. **ETLegacy und den Mod** nach `/opt/etlegacy` installieren (eine
   Installation für alle drei Instanzen):

   - ETLegacy-2.83.x-Server für Linux x86_64 von
     [etlegacy.com/download](https://www.etlegacy.com/download), so
     entpackt, dass `/opt/etlegacy/etlded.x86_64` existiert;
   - `pak0.pk3`, `pak1.pk3`, `pak2.pk3` des Originalspiels nach
     `/opt/etlegacy/etmain/`;
   - den Mod: `python3 /opt/server-tools/updater/vanguard_update.py --etl-dir /opt/etlegacy`
     (installiert das neueste Release mit SHA-256-Prüfung; es entsteht
     `/opt/etlegacy/vanguard/` samt `vanguard/omni-bot/`).

3. **Instanzen anlegen** (legt den Benutzer `vanguard`, die
   Instanzordner unter `/srv/vanguard-official/`, die systemd-Units und
   die logrotate-Datei an; startet nichts):

   ```bash
   /opt/server-tools/official-servers/scripts/install.sh
   chown -R vanguard:vanguard /opt/etlegacy    # der Updater läuft als dieser Benutzer
   ```

## Passwörter setzen

Jede Instanz hat `/srv/vanguard-official/<instanz>/vanguard/secrets.cfg`
mit vier Platzhaltern: `rconpassword`, `refereePassword`,
`shoutcastPassword`, `sv_privatePassword`. Jedes `CHANGE_ME_...` durch
einen langen Zufallswert ersetzen, pro Server ein anderes rcon-Passwort,
z. B.:

```bash
openssl rand -base64 18 | tr -d '/+='    # ein Passwort
nano /srv/vanguard-official/cup/vanguard/secrets.cfg
/opt/server-tools/official-servers/scripts/check-secrets.sh /srv/vanguard-official/cup
```

`check-secrets.sh` läuft vor jedem Start (`run.sh`) und **verweigert den
Start**, solange ein Platzhalter übrig ist oder ein Passwort zu kurz ist
(rcon < 12, andere < 8 Zeichen), `"`, `\` oder `;` enthält oder das
rcon-Passwort wiederverwendet wird. Die Unit endet dann mit Code 78 und
versucht es nicht erneut; `journalctl -u vanguard-official@cup` zeigt
den Grund.

Website-API-Key: die Gameserver brauchen heute **keinen** (die Seite
fragt den Serverstatus selbst ab, die globale Banliste ist öffentlich).
Ein `vgm_...`-Key aus `/server-admin` ist nur für den WolfGuard-Agenten,
der noch nicht veröffentlicht ist. Sobald er kommt, gehört der Key nach
`/srv/vanguard-official/<instanz>/wolfguard-api.key` (Modus 0600); die
Prüfung verweigert auch diese Datei, solange ein Platzhalter darin steht.

## Online gehen

```bash
systemctl enable --now vanguard-official.target \
  vanguard-official@cup vanguard-official@fun vanguard-official@insanity
journalctl -u vanguard-official@fun -f       # Konsolenausgabe
```

UDP 27960-27962 in der Firewall öffnen (z. B.
`ufw allow 27960:27962/udp`). `/etc/default/vanguard-official` setzt
`VG_DEDICATED=2`, die Server melden sich also bei den Master-Servern und
erscheinen im Serverbrowser im Spiel.

**Erster Admin** (der Besitzer): auf den Server verbinden, dann per rcon
oder in der Serverkonsole:

```
/rcon <passwort> vg_admin_setlevel <dein Slot oder Name> 5
```

Level 5 = Server Owner (`* immune leveledit`). Die Level stehen in
`vg_adminlevels.cfg` (Mod-Standard, dazu `bot` für Level 3, damit Admins
die Omni-bots steuern können). Seit Mod v0.16.0 hat nur Level 5
`leveledit` (Level im Spiel bearbeiten mit `!level` oder der Seite
LEVEL im Admin-Menü; `*` enthält es nicht). Admins speichert der Mod per
GUID-Hash in `vg_admin.db`.

**Server-Banner (Mod v0.16.0):** jede Instanz bekommt ihre eigene
`vanguard/vg_banners.cfg` (wechselnde Meldungen auf Englisch und
Deutsch: vanguardmod.com, der Community-Discord als `vanguardmod.com/discord`
(leitet immer zur aktuellen Einladung weiter, muss also nie geändert werden), `!help`,
`/vg_funinfo` auf den Fun-Servern). Admins mit dem Recht `banner`
(Level 4 und 5) bearbeiten sie im Spiel mit `!banner` oder der Seite
BANNER im Admin-Menü; die Mod schreibt die Datei neu, darum kopiert
`install.sh` sie nur, wenn sie fehlt. Ältere Mods ignorieren die Datei. Ohne die Datei zeigt die Mod keine
Banner. Das Pterodactyl-Egg lädt sie noch nicht (Folgeaufgabe in
vanguardmod/pterodactyl): `instances/<x>/vg_banners.cfg` über den File
Manager des Panels hochladen oder die Banner im Spiel anlegen.

## Auf der Website eintragen und als offiziell markieren

1. Auf vanguardmod.com einloggen, **Konto → Server-Betreiber →
   „Server-Betreiber werden“**, dann **/server-admin → Meine Server →
   Neu**: Name, IP, Port jeder Instanz (drei Einträge).
2. Ein **Site-Admin** öffnet **/admin → Server**, prüft den Eintrag und
   klickt **Verifizieren** (nur verifizierte und gelistete Server
   erscheinen in der öffentlichen Liste).
3. In derselben Liste den **Stern-Knopf „Als offiziell markieren“**
   (englisch „Mark official“) klicken, bestätigen. Der Server bekommt das
   Abzeichen „Offiziell“ und steht auf `/servers` ganz oben;
   `?filter=official` zeigt nur offizielle Server. Setzen oder entfernen
   („Offiziell entfernen“) können nur Site-Admins; Server-Betreiber können
   ihre eigenen Server nicht markieren.

Cup- oder Fun-Rangliste braucht auf der Website keine Einstellung: der
Mod kennzeichnet jedes Match aus `vg_fun` mit `mode=cup` / `mode=fun`.

## Aktualisieren

- **Mod** (alle Instanzen teilen `/opt/etlegacy`):

  ```bash
  /opt/server-tools/official-servers/scripts/update.sh --check   # 0 = aktuell, 10 = Update da
  /opt/server-tools/official-servers/scripts/update.sh           # alle stoppen, aktualisieren, starten
  /opt/server-tools/official-servers/scripts/update.sh --rollback
  ```

  Es stoppt `vanguard-official.target`, führt `vanguard-update` (aus dem
  PATH, sonst `../updater/vanguard_update.py`) als Benutzer `vanguard`
  aus und startet die Server wieder, auch wenn das Update fehlschlug.
  Cron-Beispiel im Kopf des Skripts.
- **Konfiguration** (dieses Paket): `git -C /opt/server-tools pull`,
  danach erneut `official-servers/scripts/install.sh` und
  `systemctl restart vanguard-official.target`. Paket-Dateien werden
  ersetzt, Admin-Dateien bleiben.
- **Eine Server-Einstellung ändern:** `profiles/official-<x>.yaml`
  bearbeiten, `tools/build-configs.sh` ausführen (braucht
  `pip install -e config-builder`), beides committen. Für eine schnelle
  Anpassung nur auf einem Host stattdessen `local.cfg`.

## Pterodactyl (Panel)

Die drei offiziellen Server laufen statt mit systemd auch auf einem
[Pterodactyl](https://pterodactyl.io)-Panel. Das
[VanguardMod-Egg](https://github.com/vanguardmod/pterodactyl) installiert
genau die Dateien dieses Pakets (`SERVER_PROFILE` = `cup`, `fun` oder
`insanity`), ein Panel-Server verhält sich also wie die gleichnamige
systemd-Instanz. Dieser Abschnitt listet die Panel-Einstellungen Feld für
Feld; das [README des Eggs](https://github.com/vanguardmod/pterodactyl/blob/main/README.de.md)
erklärt jede Variable ausführlicher.

### Egg importieren oder aktualisieren

1. `egg-vanguardmod.json` aus dem neuesten Release herunterladen:
   <https://github.com/vanguardmod/pterodactyl/releases/latest/download/egg-vanguardmod.json>
2. Panel: **Admin → Nests → Import Egg**, Datei und Nest (z. B.
   „Wolfenstein“) wählen, **Save**. Ist das Egg schon importiert, spielst
   du die neue Datei **darüber** ein, statt ein zweites Egg anzulegen: das
   vorhandene Egg unter **Admin → Nests** öffnen, die Datei im Kasten
   **Update Egg** oben auf der Egg-Seite wählen und bestätigen. Bestehende
   Server behalten ihre Variablenwerte.
3. Das Egg öffnen und **Docker Images** prüfen. Dort muss genau stehen:

   ```
   VanguardMod|ghcr.io/vanguardmod/gameserver:latest
   ```

   Egg v1.0.0 hatte ein Label mit Klammern, das das Panel beim Speichern
   des Eggs oder eines Servers ablehnt; ab v1.0.1 steht dort die Zeile
   oben.
4. Das Image `ghcr.io/vanguardmod/gameserver` ist **öffentlich**: die
   Nodes brauchen keine Registry-Zugangsdaten.

### Einstellungen für alle drei Server

- **Passwörter**: jedes Passwort ist dein eigenes, **mindestens 8
  Zeichen, verschieden von jedem anderen** (von den anderen Feldern und
  von den anderen beiden Servern). Für rcon nimm 12 oder mehr, wie es
  `check-secrets.sh` auf den systemd-Servern verlangt. Nicht erlaubt:
  `"`, `;`, `\` (das Startskript lehnt sie ab, weil sie die cfg-Zeile
  beenden würden).
- **Leer** heißt: der Wert aus dem Profil gilt. Felder, die unten als
  „leer“ oder „Standard“ markiert sind, bleiben genau so.
- **Nicht ändern**: `VG_VERSION` = `latest`, `ETL_VERSION` = `latest`
  (neueste Releases bei jeder Neuinstallation, wöchentlich von der
  Egg-CI getestet), `HUNK_MEGS` = `256`, `PUBLIC_SERVER` = `1` (auf den
  Master-Servern gelistet), `WG_BANLIST` = `1` (globale Bannliste, kein
  Schlüssel nötig). Nur für Admins und für den Server-Besitzer
  unsichtbar: `ETL_ARCH` = `auto`, `PROFILE_REPO` =
  `vanguardmod/server-tools`, `PROFILE_REF` = `main`. `WG_BRIDGE` und
  `WG_BRIDGE_SECRET` bleiben **leer**, solange die WolfGuard-Bridge
  nicht benutzt wird.
- **FastDL**: `FASTDL_URL` = `https://dl.vanguardmod.com` bei allen drei
  Servern (ab Egg v1.1.0; siehe [FastDL](#fastdl-schnelle-downloads)).
- **Auto-Update**: `AUTO_UPDATE` = `1` (Standard, ab Egg v1.1.0). Jeder
  Neustart installiert dann ein neueres VanguardMod-Release (mit
  Prüfsummen-Kontrolle; die ersetzten Dateien bleiben in `.vg-previous/`)
  und frischt die Profildateien aus `PROFILE_REPO@PROFILE_REF` auf;
  `local.cfg` und die Passwörter werden nie angefasst, und jeder Fehler
  erzeugt nur eine Warnung. Ein geplanter täglicher Neustart (Panel
  **Schedules**: Power-Aktion „restart“) hält die offiziellen Server so
  ohne Neuinstallation aktuell. Die ETLegacy-Engine wird weiterhin nur
  durch **Reinstall** aktualisiert. Details: Egg-README, Abschnitt
  „Aktualisieren“.
- **Startup Command**: der Standard des Eggs (`./vanguard-start.sh`),
  nicht bearbeiten.
- **Allocation**: ein **UDP**-Port pro Server; in der Firewall der Node
  für UDP öffnen (TCP ist nicht nötig). Keine zusätzlichen Allocations.
- **Ressourcen**: Swap `0`, Block IO Weight Standard (`500`). **OOM
  Killer: einschalten.** Die Limits liegen weit über dem gemessenen
  Verbrauch (etwa 145 MB RSS und 4,5 % eines Kerns mit Bots), er greift
  also nur bei einem echten Speicherleck, und dann ist ein beendeter
  Server, den das Panel neu startet, besser als einer, der am
  Speicherlimit hängt.
- **Feature Limits**: Datenbanken `0`, Allocations `0`, Backups nach
  Wunsch (z. B. `2`; wichtig in einem Backup sind vor allem
  `vanguard/vg_admin.db` und `local.cfg`).
- **Skip Egg Install Script**: aus. **Start Server when Installed**: an.

### Official Cup

| Panel-Feld | Wert |
|---|---|
| Core Details: Server Name | `VanguardMod Official Cup` |
| Core Details: Description | `Official Cup, profile cup (6v6 stopwatch, no bots)` |
| Allocation | `27960` (UDP) |
| CPU Limit | `100` % |
| Memory | `512` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | eingeschaltet |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^3Official Cup ^7\| 6v6` |
| `SERVER_PROFILE` (Server Profile) | `cup` |
| `RCON_PASSWORD` (RCON Password) | **Pflicht**: dein eigenes, mindestens 8 Zeichen (12+ empfohlen), verschieden von jedem anderen |
| `SERVER_PASSWORD` (Server Password) | leer (öffentlicher Server) |
| `REFEREE_PASSWORD` (Referee Password) | **Pflicht für cup**: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | empfohlen: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = keine Shoutcaster) |
| `PRIVATE_PASSWORD` (Private Slot Password) | **Pflicht für cup**: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (die 2 privaten Slots) |
| `MAX_PLAYERS` (Max Players) | leer = Profil: 14 (12 + 2 privat) |
| `MAP` (Start Map) | leer = Rotation des Profils (radar zuerst) |
| `SERVER_MOTD` (Message of the Day) | leer = MOTD des Profils |
| `OMNIBOT` (Omni-bot) | `auto` (= aus bei cup) |
| `BOT_MAXBOTS`, `BOT_MINBOTS`, `BOT_DIFFICULTY` | leer (keine Bots auf cup) |
| `VG_VERSION`, `ETL_VERSION` | `latest` (Standard) |
| `HUNK_MEGS` | `256` (Standard) |
| `PUBLIC_SERVER` | `1` (Standard) |
| `WG_BANLIST` | `1` (Standard) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | Standard (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | leer |

### Official Fun

| Panel-Feld | Wert |
|---|---|
| Core Details: Server Name | `VanguardMod Official Fun` |
| Core Details: Description | `Official Fun, profile fun (fun mode, Omni-bots)` |
| Allocation | `27961` (UDP) |
| CPU Limit | `150` % |
| Memory | `768` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | eingeschaltet |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^2Official Fun ^7\| bots` |
| `SERVER_PROFILE` (Server Profile) | `fun` |
| `RCON_PASSWORD` (RCON Password) | **Pflicht**: dein eigenes, mindestens 8 Zeichen (12+ empfohlen), verschieden von jedem anderen |
| `SERVER_PASSWORD` (Server Password) | leer (öffentlicher Server) |
| `REFEREE_PASSWORD` (Referee Password) | empfohlen: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = kein Referee-Login) |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | optional: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = keine Shoutcaster) |
| `PRIVATE_PASSWORD` (Private Slot Password) | empfohlen: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = die 2 privaten Slots bleiben unbenutzbar) |
| `MAX_PLAYERS` (Max Players) | leer = Profil: 26 (24 + 2 privat) |
| `MAP` (Start Map) | leer = Rotation des Profils |
| `SERVER_MOTD` (Message of the Day) | leer = MOTD des Profils |
| `OMNIBOT` (Omni-bot) | `auto` (= an bei fun) |
| `BOT_MAXBOTS` (Bots: fill up to) | leer = Profil: 12 Spieler |
| `BOT_MINBOTS` (Bots: always keep) | leer = Profil: `-1` (Bots gehen, wenn Menschen kommen) |
| `BOT_DIFFICULTY` (Bots: difficulty) | leer = Profil: `4` |
| `VG_VERSION`, `ETL_VERSION` | `latest` (Standard) |
| `HUNK_MEGS` | `256` (Standard) |
| `PUBLIC_SERVER` | `1` (Standard) |
| `WG_BANLIST` | `1` (Standard) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | Standard (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | leer |

### Official Insanity/War

| Panel-Feld | Wert |
|---|---|
| Core Details: Server Name | `VanguardMod Official Insanity/War` |
| Core Details: Description | `Official Insanity/War, profile insanity (weapon wars, Omni-bots)` |
| Allocation | `27962` (UDP) |
| CPU Limit | `150` % |
| Memory | `768` MB |
| Swap | `0` |
| Disk Space | `2048` MB (2 GB) |
| OOM Killer | eingeschaltet |
| Docker Image | `VanguardMod` (`ghcr.io/vanguardmod/gameserver:latest`) |
| `SERVER_NAME` (Server Name) | `^7Vanguard^1Mod ^7\| ^1Official Insanity/War ^7\| bots` |
| `SERVER_PROFILE` (Server Profile) | `insanity` |
| `RCON_PASSWORD` (RCON Password) | **Pflicht**: dein eigenes, mindestens 8 Zeichen (12+ empfohlen), verschieden von jedem anderen |
| `SERVER_PASSWORD` (Server Password) | leer (öffentlicher Server) |
| `REFEREE_PASSWORD` (Referee Password) | empfohlen: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = kein Referee-Login) |
| `SHOUTCAST_PASSWORD` (Shoutcaster Password) | optional: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = keine Shoutcaster) |
| `PRIVATE_PASSWORD` (Private Slot Password) | empfohlen: dein eigenes, mindestens 8 Zeichen, verschieden von jedem anderen (leer = die 2 privaten Slots bleiben unbenutzbar) |
| `MAX_PLAYERS` (Max Players) | leer = Profil: 22 (20 + 2 privat) |
| `MAP` (Start Map) | leer = Rotation des Profils (die Kriege pro Map brauchen sie) |
| `SERVER_MOTD` (Message of the Day) | leer = MOTD des Profils |
| `OMNIBOT` (Omni-bot) | `auto` (= an bei insanity) |
| `BOT_MAXBOTS` (Bots: fill up to) | leer = Profil: 10 Spieler |
| `BOT_MINBOTS` (Bots: always keep) | leer = Profil: `-1` (Bots gehen, wenn Menschen kommen) |
| `BOT_DIFFICULTY` (Bots: difficulty) | leer = Profil: `5` |
| `VG_VERSION`, `ETL_VERSION` | `latest` (Standard) |
| `HUNK_MEGS` | `256` (Standard) |
| `PUBLIC_SERVER` | `1` (Standard) |
| `WG_BANLIST` | `1` (Standard) |
| `ETL_ARCH`, `PROFILE_REPO`, `PROFILE_REF` | Standard (`auto`, `vanguardmod/server-tools`, `main`) |
| `WG_BRIDGE`, `WG_BRIDGE_SECRET` | leer |

`SERVER_NAME` schreibt das Egg immer, er ersetzt also den `sv_hostname`
des Profils; die Werte oben sind die Namen aus den Profilen, damit die
Panel-Server genauso erscheinen wie die systemd-Server. Diese drei
Server dürfen „Official“ heißen, weil sie die eigenen des Projekts sind;
andere Hoster dürfen das Wort nicht verwenden (siehe README des Eggs).

### Nach dem ersten Start

1. Zuerst läuft die Installation (Engine, die 260 MB Retail-Paks, Mod,
   Profil). Danach muss die Konsole **`Opening IP socket`** zeigen; bei
   dieser Zeile schaltet das Panel den Server auf „running“. Bleibt er
   auf „starting“, steht der Fehler in den Zeilen darüber (meist ein
   belegter Port oder ein fehlendes Passwort).
2. Mit ET verbinden (`/connect <host>:<port>`) und dich in der
   Spielkonsole zum Besitzer machen:

   ```
   /rcon <rcon-passwort> vg_admin_setlevel <dein Slot oder Name> 5
   ```

   (oder `vg_admin_setlevel <slot> 5` in die Panel-Konsole tippen).
   Level 5 = Server Owner.
3. Eigene Änderungen gehören in **`vanguard/local.cfg`** (Panel **File
   Manager**). Sie läuft nach dem Profil und den Panel-Werten, gewinnt
   also gegen beide, und keine Neuinstallation fasst sie an. Bearbeite
   nicht `server.cfg`, `profile.cfg`, `mapcycle.cfg`, `omni-bot.cfg` oder
   `maps/*.vgfun`: eine Neuinstallation ersetzt sie.
4. **Updates: Settings → Reinstall Server.** Mit `latest` installiert das
   das neueste ETLegacy und VanguardMod und die aktuellen Profildateien
   dieses Pakets.
   - **Ersetzt:** `etlded`, `legacy/`, `etmain/*.cfg`, der Mod
     (`vanguard/qagame*`, `tvgame*`, `vanguard_v*.pk3`, das alte pk3 wird
     entfernt), `omni-bot/`, die Profildateien (`server.cfg`,
     `profile.cfg`, `mapcycle.cfg`, `omni-bot.cfg`, `maps/*.vgfun`) und
     `vanguard/etconfig_server.cfg` (die gespeicherten Cvars der Engine;
     die WolfGuard-Werte `wg_*` bleiben). `vanguard/secrets.cfg` wird
     ohnehin bei jedem Start aus den Panel-Werten neu geschrieben.
   - **Bleibt:** `vanguard/local.cfg`, `vg_adminlevels.cfg`, `vg_banners.cfg`,
     `vg_admin.db` (Admins), `wolfguard/` (Bann-Cache), `games.log` und
     `etmain/pak0-2.pk3`, wenn die Prüfsumme stimmt.

   Das Image selbst wird wöchentlich mit Debian-Sicherheitsupdates neu
   gebaut; Wings lädt es beim nächsten Serverstart.
5. **Website:** die drei Server unter **/server-admin → Meine Server →
   Neu** eintragen (Name, öffentliche IP der Node, Port), von einem
   Site-Admin verifizieren lassen und **„Als offiziell markieren“**
   klicken, genau wie unter
   [Auf der Website eintragen und als offiziell markieren](#auf-der-website-eintragen-und-als-offiziell-markieren).

## FastDL (schnelle Downloads)

Spieler, denen ein pk3 fehlt (eine neue VanguardMod-Version, eine eigene
Map), würden es sonst über UDP mit ein paar hundert KB/s vom Gameserver
laden. Mit FastDL leitet der Server sie zu einem Webspace um, und sie
laden über HTTPS mit voller Geschwindigkeit. Die offiziellen Server
nutzen **`https://dl.vanguardmod.com`** (bei allen drei dieselbe URL).

Aufbau des Webspace (ETLegacy fragt nach `<URL>/<Ordner>/<Datei>`, genau
so geschrieben wie die Datei auf dem Gameserver heißt; Groß-/Kleinschreibung
zählt):

```
https://dl.vanguardmod.com/vanguard/vanguard_v<version>.pk3   die Mod (lädt der Release-Workflow von vanguard hoch;
                                                              seit v0.15.1 mit Nullen aufgefüllt: vanguard_v000.015.001.pk3)
https://dl.vanguardmod.com/etmain/<map>.pk3                   eigene Maps (lädt der Owner hoch)
https://dl.vanguardmod.com/etmain/maps.txt                    sha256-Manifest der eigenen Maps
```

Das Mod-pk3 jedes veröffentlichten VanguardMod-Releases wird automatisch
hochgeladen (die neuesten Releases bleiben liegen, damit noch nicht neu
installierte Server weiter funktionieren). `maps.txt` erzeugt ein
zeitgesteuerter Workflow in vanguardmod/vanguard automatisch neu
(stündlich, oder sofort über **Actions → fastdl-maps → Run workflow**);
für andere Webspaces siehe `tools/fastdl-manifest.sh` in
vanguardmod/pterodactyl.

Warum der Gameserver die Map auch braucht: ETLegacy nennt dem Client
Größe und Prüfsumme der eigenen Kopie des Servers, deshalb müssen die
Datei auf dem Webspace und die auf dem Gameserver identisch sein.

### Panel-Server

Ab Egg v1.1.0: bei jedem der drei Server **`FASTDL_URL`** (FastDL URL)
auf `https://dl.vanguardmod.com` setzen. Bei jedem Start schreibt das Egg
dann die vier Cvars unten und kopiert jede in `maps.txt` gelistete Map,
die fehlt oder sich geändert hat, nach `etmain/` (sha256-geprüft).
FastDL-Probleme erzeugen nur `WARNING: FastDL: …`; der Server startet
immer. Eine neue eigene Map kommt beim nächsten **Neustart** auf die
Server; trag sie in `vanguard/local.cfg` in die Rotation ein, wenn sie
gespielt werden soll.

### systemd-Server

In die `vanguard/local.cfg` jeder Instanz:

```
// FastDL: send clients to the web space for missing pk3s
set sv_allowDownload "1"
set sv_wwwDownload "1"
set sv_wwwBaseURL "https://dl.vanguardmod.com"
set sv_wwwDlDisconnected "1"
```

Warum diese Werte: `sv_allowDownload 1` ist Pflicht, sonst lehnt
ETLegacy jeden Download ab, bevor es den Rest ansieht; `sv_wwwBaseURL`
ohne abschließendes `/` (ETLegacy hängt es selbst an);
`sv_wwwDlDisconnected 1` lässt den Spieler den Server während des
Downloads verlassen; danach verbindet er sich von selbst neu. Mit `0`
bleibt er verbunden, und der Server sammelt für ihn jede Chatzeile,
Kill-Meldung und Spieler-Änderung (die Bots!); nach einem langen
Download (die Mod-pk3 ist über 20 MB groß) waren mehr als die 256
Befehle aufgelaufen, die die Engine puffert, und der Spieler flog mit
„CL_GetServerCommand: a reliable command was cycled out". Der Preis von
`1`: Der Slot ist währenddessen frei, und ein gescheiterter HTTP-Download
endet mit einer Fehlermeldung statt mit dem langsamen UDP-Download vom
Server. `sv_wwwFallbackURL` leer lassen: es würde bei einem gescheiterten
HTTP-Download das Spiel des Clients beenden und eine Webseite öffnen.

Die systemd-Server haben keinen automatischen Map-Abgleich. Die eigenen
Maps müssen in `/opt/etlegacy/etmain/` liegen (gemeinsam für alle drei
Instanzen): selbst dorthin kopieren, oder genau das holen, was
`maps.txt` listet, per Prüfsumme geprüft (Dateien mit falscher
Prüfsumme, unsicheren Namen, Original-Paks und Mod-pk3s werden
übersprungen):

```bash
# als der Benutzer, dem /opt/etlegacy gehört (systemd User=), danach die Instanzen neu starten
URL=https://dl.vanguardmod.com
cd /opt/etlegacy/etmain || exit 1
curl -fsSL "$URL/etmain/maps.txt" -o maps.txt.new &&
grep -E '^[0-9a-f]{64}  [A-Za-z0-9_+-][A-Za-z0-9_.+-]*\.pk3$' maps.txt.new |
  grep -vE '  (pak[0-9]|mp_bin|vanguard|zzz_vanguard)' |
  while read -r sum name; do
    echo "$sum  $name" | sha256sum -c --status 2>/dev/null && continue
    curl -fsSL "$URL/etmain/$name" -o "$name.part" &&
      echo "$sum  $name.part" | sha256sum -c --status &&
      mv "$name.part" "$name" && echo "updated $name"
    rm -f "$name.part"
  done
rm -f maps.txt.new
```

## Match-Statistiken (stats-shipper)

Der [stats-shipper](../stats-shipper/README.de.md) schickt jedes beendete
Match aus `games.log` an vanguardmod.com (Fun-Rangliste, Spielerprofile,
die Karten der offiziellen Server auf der Startseite). Er liest nur das
Log; der Spielserver wartet nie auf ihn.

1. Auf der Website im Server-Admin-Bereich den Server öffnen →
   **API-Schlüssel** → **Schlüssel erstellen** mit der Fähigkeit
   **`matches.submit`**. Der Server muss verifiziert sein (siehe „Auf der
   Website eintragen“ oben).
2. Das Programm (statisch, ohne Abhängigkeiten) von den
   [Releases](https://github.com/vanguardmod/server-tools/releases)
   (`stats-shipper-v*`) installieren und gegen `SHA256SUMS` prüfen:

   ```bash
   V=v0.1.0; A=x86_64   # oder aarch64
   cd /tmp && curl -fsSLO "https://github.com/vanguardmod/server-tools/releases/download/stats-shipper-$V/vanguard-stats-shipper-linux-$A" \
     -fsSLO "https://github.com/vanguardmod/server-tools/releases/download/stats-shipper-$V/SHA256SUMS" &&
     sha256sum -c --ignore-missing SHA256SUMS &&
     sudo install -m 0755 "vanguard-stats-shipper-linux-$A" /usr/local/bin/vanguard-stats-shipper
   ```

3. Den Schlüssel nur für root lesbar ablegen, eine Datei pro Instanz,
   und die Unit einschalten:

   ```bash
   sudo install -d -m 0755 /etc/vanguard-official
   sudo sh -c 'umask 077; cat > /etc/vanguard-official/fun.stats-key'   # vgm_…-Schlüssel einfügen, dann Strg-D
   sudo systemctl daemon-reload
   sudo systemctl enable --now vanguard-stats@fun
   journalctl -u vanguard-stats@fun -f
   ```

`vanguard-stats@<instanz>.service` (von `install.sh` installiert) hängt an
`vanguard-official@<instanz>.service`: Die Unit startet nach dem Server,
stoppt mit ihm und startet mit ihm neu. Ohne Schlüsseldatei startet sie gar
nicht. Der Schlüssel kommt als systemd-Credential (`LoadCredential`) zum
Prozess und steht deshalb nie in einer Kommandozeile oder in der Umgebung.
Leseposition und noch nicht gesendete Matches liegen in
`<root>/<instanz>/.stats-shipper/`; ein Ausfall der Website kostet nichts.
`VG_STATS_URL` in `/etc/default/vanguard-official` ändert die Website
(Standard `https://vanguardmod.com`).

Was gesendet wird: Map, Modus, Spieltyp, Zeiten, Punkte, Gewinner und pro
Spieler der GUID-**Hash** (SHA-256 der cl_guid, so wie die Mod ihn
loggt), Name, Team, Kills, Tode, XP, Spielzeit,
Schüsse/Treffer/Kopftreffer/Schaden und Hundemarken. Nie die rohe
cl_guid, nie eine IP. Details:
[stats-shipper README](../stats-shipper/README.de.md#was-gesendet-wird).

## Dateien wiederverwenden (andere Launcher)

Für Pterodactyl nimm das Egg (Abschnitt oben); es erledigt all das.
Alles, was ein anderer Launcher für Instanz `<x>` (`cup`, `fun`, `insanity`)
braucht, sind einfache Dateien auf dem Branch `main`, abrufbar per URL:
`https://raw.githubusercontent.com/vanguardmod/server-tools/main/official-servers/<pfad>`.

| Datei im fs_homepath des Servers | Quellpfad |
|---|---|
| `vanguard/server.cfg` | `instances/<x>/server.cfg` |
| `vanguard/profile.cfg` | `instances/<x>/profile.cfg` |
| `vanguard/mapcycle.cfg` | `instances/<x>/mapcycle.cfg` |
| `vanguard/secrets.cfg` | `instances/<x>/secrets.cfg` (die vier Werte füllen) |
| `vanguard/local.cfg` | `common/local.cfg` |
| `vanguard/vg_adminlevels.cfg` | `common/vg_adminlevels.cfg` |
| `vanguard/vg_banners.cfg` | `instances/<x>/vg_banners.cfg` (Mod v0.16.0; nur wenn sie fehlt) |
| `vanguard/maps/<map>.vgfun` | `instances/insanity/maps/*.vgfun` (nur insanity) |
| `<omnibot_path>/et/user/omni-bot.cfg` | `instances/<x>/omni-bot.cfg` (fun, insanity) |

Oder den ganzen Satz lokal bauen: `scripts/install.sh --no-system
--root <ordner> --instances <x>` schreibt genau dieses Layout nach
`<ordner>/<x>/`, ohne das System anzufassen. Die Engine startet mit
`+set fs_game vanguard +set fs_homepath <ordner>/<x> +set net_port
<port> +set omnibot_path <absoluter Pfad> +exec server.cfg`, vor jedem
Start `scripts/check-secrets.sh <ordner>/<x>` ausführen. Werte, die ein
Launcher aus eigenen Variablen setzen will (Hostname, Slots, Bots),
gehören in `local.cfg` (läuft nach `profile.cfg`) oder `omni-bot.cfg`;
Passwörter in `secrets.cfg`.

## Tests

`tests/run_tests.sh` (CI: `.github/workflows/official-servers-ci.yml`)
prüft Syntax/shellcheck, dass `profile.cfg` zu den Profilen passt, dass
das ausgelieferte Paket den Start verweigert, die Passwortregeln, die
Sidecar-Schlüssel und das Install-Layout. Die echten Server zu starten
braucht die W:ET-Dateien und geht von Hand: mit `--no-system` in einen
Temp-Ordner installieren, Test-Passwörter eintragen, dann
`VG_DEDICATED=1 VG_ETL_DIR=... VG_OFFICIAL_ROOT=... scripts/run.sh fun`
(`VG_DEDICATED=1` hält einen Testserver von der Master-Liste fern).

## Lizenz

GPL-3.0-or-later, wie der Rest dieses Repositorys.
