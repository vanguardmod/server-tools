# official-servers

Fertige Konfiguration für die **offiziellen VanguardMod-Gameserver**,
also die Server, die das Projekt selbst betreibt und auf
[vanguardmod.com](https://vanguardmod.com/de/servers) als „Offiziell“
listet. Normales Linux mit systemd. Nichts hier lädt etwas herunter,
öffnet einen Port oder startet von selbst einen Server: jeden Schritt
führst du selbst aus.

[English version](README.md)

| Instanz | Port (UDP) | Modus | Spieler | Bots | Rangliste |
|---|---|---|---|---|---|
| **Official Cup** (`cup`) | 27960 | 6v6 Stopwatch, Cup-Regeln, `vg_fun 0` | 12 + 2 private Slots | keine | Cup |
| **Official Fun** (`fun`) | 27961 | Public-Fun-Modus: Doppelsprung, Wurfmesser, Dog Tags, Kill-Serien, Killer-Info, Goomba, Schubsen, Verwundete ziehen, tot stellen, Granaten wegkicken, Admin-Spaßbefehle | 24 + 2 private | Omni-bot füllt bis 12 Spieler auf, Stärke 4 | Fun |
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
| railgun | aus (alle Waffen) | unendlich Munition, keine Ladebalken-Kosten, sofortiger Respawn |
| fueldump | aus (alle Waffen) | Instagib, verrückte Schwerkraft, sofortiger Respawn |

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
│   └── maps/*.vgfun      insanity: Waffenkrieg + Schalter je Map (Paket)
├── common/vg_adminlevels.cfg   Admin-Level 0-5 (Admin)
├── common/local.cfg            leere Datei für eigene Anpassungen (Admin)
├── scripts/install.sh          legt die Instanzen an, erzeugt systemd/logrotate
├── scripts/run.sh              startet eine Instanz (systemd ExecStart)
├── scripts/check-secrets.sh    verweigert den Start, solange Platzhalter/schwache Passwörter da sind
├── scripts/update.sh           alle stoppen, vanguard-update, alle starten
├── systemd/                    vanguard-official@.service, .target, /etc/default-Datei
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

Level 5 = Server Owner (`* immune`). Die Level stehen in
`vg_adminlevels.cfg` (Mod-Standard, dazu `bot` für Level 3, damit Admins
die Omni-bots steuern können). Admins speichert der Mod per GUID-Hash in
`vg_admin.db`.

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

## Dateien wiederverwenden (andere Launcher, z. B. Pterodactyl)

Alles, was ein Launcher für Instanz `<x>` (`cup`, `fun`, `insanity`)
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
