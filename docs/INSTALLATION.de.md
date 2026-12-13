# NAS Owl – Installationsanleitung (Version 2.0.1)

> Integration und NAS-App haben eigene Versionsnummern. Diese Anleitung gilt für die Integration 2.0.1 mit der NAS-App 1.0.4.
> English version: [INSTALLATION.en.md](INSTALLATION.en.md).

NAS Owl zeigt den Zustand der RAID-Verbünde, Volumes und Platten einer WD My Cloud mit OS 5 in Home Assistant,
mit eigener Karte und NAS-Alarmen. Getestet ist der Aufbau mit einer **My Cloud EX2 Ultra** (Firmware 5.33.102 und
5.33.103, 2 × WD40EFAX im RAID 1). Inoffizielles Community-Projekt, nicht mit Western Digital, DAB-LABS (SMART Sniffer) oder
Home Assistant verbunden. Ohne Gewähr; ersetzt kein Backup.

> Schreibweise: Befehle für die **NAS** stehen in `text`-Blöcken. Du gibst sie selbst in einer SSH-Sitzung ein
> (Benutzer `sshd`). Alle NAS-Befehle hier lesen nur, außer es steht ausdrücklich dabei. `<NAS-IP>` durch die Adresse
> der NAS ersetzen. SSH brauchst du nur zum Prüfen und für den optionalen SMART-Sniffer-Agenten.

## Überblick

| Teil | Wo | Was |
|---|---|---|
| NAS-App `nas_owl` | NAS (WD-Dashboard → Apps) | schreibt alle 5 Minuten (einstellbar, bei Wiederaufbau jede Minute) `status.json` in den RAM; startet auf Wunsch den SMART-Sniffer-Agenten; kündigt sich per mDNS an (abschaltbar) |
| Integration `nas_owl` | Home Assistant | holt `http://<NAS-IP>/nas_owl/status.json` (mit HTTPS `https://<NAS-IP>:8543/…`) jede Minute (ohne Anmeldung, nur lesend), Entitäten, Alarme |
| Karte `custom:nas-owl-card` | Home Assistant | bringt die Integration selbst mit, keine eigene Installation |

Was die App auf der NAS tut und was nicht:
- Sie liest nur Kernel-Speicher (`/proc/mdstat`, `/sys/block/md*`, `/proc/mounts`) und die Belegungszähler der Volumes.
  Kein `mdadm -D` (liest von den Platten), kein awk (gibt es auf der NAS nicht).
- Sie schreibt im Betrieb nur in den RAM (`/tmp/nas_owl.d`, `/var/www/nas_owl`, `/etc/avahi/services`).
  Auf das Datenvolume schreibt sie nur beim ersten Start die Geräte-ID `/mnt/HD/HD_a2/.nas_owl/id` und wenn jemand
  auf der NAS-Seite Einstellungen speichert (`/mnt/HD/HD_a2/.nas_owl/settings`, siehe Teil G).
- Die Schleife läuft aus einer Kopie im RAM und liest nichts vom Datenvolume. Ihr Protokoll liegt im RAM.
- Den optionalen SMART-Sniffer-Agenten startet sie mit Ausgabe in den RAM (`/tmp/nas_owl.d/agent.log`).
- Eigene SMART-Werte (nur ohne SMART Sniffer): `smartctl -d sat -n standby,3`, nur wenn die Platte seit der letzten Abfrage
  ohnehin Zugriffe hatte, höchstens alle 30 Minuten (einstellbar). Eine schlafende Platte wird nie geweckt.

## Voraussetzungen

- WD My Cloud mit **My Cloud OS 5**. Fertige Pakete gibt es für die **EX2 Ultra**; andere OS-5-Modelle brauchen ein eigenes
  Paket (Teil J, ungetestet). Das App-Paket braucht Firmware 5.27.100 oder neuer; getestet sind 5.33.102 und 5.33.103.
- **Home Assistant 2026.11** oder neuer, das die NAS über Port 80 erreicht, mit HTTPS über Port 8543.
- Optional: SSH auf der NAS (im WD-Dashboard einschalten, Benutzer `sshd`), zum Prüfen und für den SMART-Sniffer-Agenten.
- Optional: [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) für Temperatur und SMART-Werte der Platten (Teil B).

## Teil A – NAS-App installieren

**A1 Paket holen.** Aus den [Releases](https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases) die Datei für dein Modell laden,
für die EX2 Ultra `MyCloudEX2Ultra_nas_owl_1.0.4.bin`, dazu die `.sha256`, beide in denselben Ordner, und die Prüfsumme
prüfen (unter Linux `sha256sum -c`):
```bash
shasum -a 256 -c MyCloudEX2Ultra_nas_owl_1.0.4.bin.sha256
```
Erwartet: `MyCloudEX2Ultra_nas_owl_1.0.4.bin: OK`. Die `.bin` aufheben: Nach Firmware-Updates kann die App fehlen und muss neu installiert werden.

**A2 Installieren.** WD-Dashboard → Apps → **App manuell installieren** → die `.bin`.
Erwartung: „NAS Owl“ erscheint in der App-Liste und ist eingeschaltet. Sonst den Schalter einschalten.

**A3 Prüfen.** Im Browser `http://<NAS-IP>/nas_owl/status.json` öffnen (ohne Anmeldung). Die Datei beginnt mit
`{"schema":1,"app":{"name":"nas_owl","version":"1.0.4"}`. Per SSH genauer:
```text
cat /tmp/nas_owl.d/log
head -c 400 /var/www/nas_owl/status.json; echo
ls -la /etc/avahi/services/; ps | grep '[a]vahi'
```
Erwartung:
- `log`: „Geraete-ID angelegt“, „Sammler gestartet (PID …)“, „mDNS: _nas-owl._tcp angekuendigt“; mit Agent auch
  „Agent gestartet (PID …)“ und „status.json nach dem Agentstart aktualisiert“.
- Bei jeder Platte stehen `serial_hash` (16 Zeichen) und `serial_tail` (die letzten 4 Zeichen der Seriennummer).
  Die WD-Firmware hat kein `sha256sum`; die App rechnet den Hash dann mit `openssl` oder `python3`.
- Steht im Log „keine mDNS-Ankuendigung“: Avahi fehlt. Home Assistant findet die NAS dann per DHCP oder über die IP (Teil C).

**A4 Echter Neustart (empfohlen).** WD-Dashboard → Menü des Administratorkontos → Reboot. Nach 5–10 Minuten A3 wiederholen.
Die App und der Agent starten von selbst; im Log stehen nach dem Booten `init.sh`, `stop.sh` und `start.sh`.

## Teil B – Optional: SMART-Sniffer-Agent (Temperatur und SMART-Werte)

Ohne SMART Sniffer liefert die App eigene Grundwerte (Teil „Was die App tut“). Mit SMART Sniffer kommen die Plattenwerte
von dessen Agenten, und NAS Owl startet ihn beim Booten mit.

1. Den Agenten für ARM (`smartha-agent-linux-arm`) und eine `config.yaml` nach der Anleitung von
   [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) nach `/mnt/HD/HD_a2/.smartha/` legen (schreibt aufs Volume).
   Die Datei muss ausführbar sein. NAS Owl startet den Agenten, sobald beides da ist (beim nächsten Start der App).
2. In Home Assistant die Integration **SMART Sniffer** installieren und den Agenten (Port 9099) einrichten.
3. Danach den eigenen mDNS des Agenten abschalten, sonst verliert die NAS früher oder später ihren Namen im Netz
   (Teil H, „NAS heißt im Netz plötzlich `…-2.local`“).

Bei der Einrichtung von NAS Owl (Teil C) dann als Plattenquelle **SMART Sniffer** wählen. Die Integration ordnet die
SMART-Sniffer-Geräte den Platten zu: über den Hash der Seriennummer oder, wenn die NAS keinen Hash liefert,
über die letzten 4 Zeichen plus Modell (nur bei eindeutigem Treffer).

## Teil C – Integration in Home Assistant

**C1 Integration installieren.** Empfohlen: HACS, der Marketplace in Home Assistant. Einstellungen → Marketplace →
„Add from link“ → `https://github.com/how-deep-the-rabbit-hole-goes/nas-owl` → installieren, danach Home Assistant neu starten. Updates
der Integration bietet HACS dann selbst an.

Ohne HACS: den Ordner `custom_components/nas_owl` aus dem Quellcode-Archiv eines Releases nach
`/config/custom_components/nas_owl` kopieren (Samba-Freigabe, Add-on „Advanced SSH & Web Terminal“ oder
„Studio Code Server“), danach Home Assistant neu starten. Aus einem Git-Checkout erledigt das `tools/deploy_ha.sh` per SSH:
Es sichert die installierte Version, tauscht den Ordner, prüft die Konfiguration und startet nur mit `--restart` neu:
```bash
git fetch --tags && HA_SSH=<benutzer>@<ha-host> HA_SSH_KEY=<schlüssel> sh tools/deploy_ha.sh <tag> --restart
```

**C2 Einrichten.** Einstellungen → Geräte & Dienste:
- Steht dort „NAS Owl gefunden“ (mDNS oder DHCP): **Konfigurieren** → bestätigen.
- Sonst: **Integration hinzufügen** → „NAS Owl“ → IP-Adresse der NAS, Port 80.
- Antwortet die NAS, aber die App fehlt, zeigt der Dialog die Installationsanleitung und „Erneut prüfen“.
- Ist SMART Sniffer eingerichtet, fragt der Dialog nach der Quelle der Plattenwerte. Empfehlung: **SMART Sniffer**.
- Optional **HTTPS verwenden**: Home Assistant liest die Datei dann über Port 8543 von WDs Webserver und zeigt dessen Zertifikat.
  Prüfung wählen: **öffentliche CA und Zertifikatsname** (empfohlen; WDs Let's-Encrypt-Zertifikat für einen `remotewd.com`-Namen
  erneuert sich selbst), **dieses Zertifikat festhalten** (SHA-256; nach einem Zertifikatswechsel „Neu konfigurieren“) oder
  **eigene CA** (CA im PEM-Format einfügen). Schlägt die Prüfung später fehl, zeigt Home Assistant einen Reparaturhinweis und
  liest die NAS nicht mehr.

Die DHCP-Erkennung greift für WD-Geräte (MAC-Präfix `00:00:C0`) mit dem Standardnamen `MyCloud…` ohne Bindestrich
(z. B. `MyCloudEX2Ultra`) und fragt nur dort nach, wo die App antwortet. Eine My Cloud Home (`MyCloud-XXXXXX`) wird nicht angefragt.
Ändert sich die IP der NAS, zieht die Erkennung die Adresse in Home Assistant nach.

**C3 Was danach da ist** (Gerät mit dem Modellnamen der NAS):

| Entität | Bedeutung |
|---|---|
| RAID-Problem (Binärsensor) | an bei beeinträchtigtem, fehlendem oder inaktivem Array, Wiederaufbau, defekter Platte im Verbund, SMART FAILED |
| RAID md1 / RAID md0 | Zustand: In Ordnung, Beeinträchtigt, Wiederaufbau, Prüfung … (Attribute: Member, `[UU]`) |
| RAID md1 Fortschritt, … fertig um | nur während Wiederaufbau, Abgleich oder Prüfung |
| RAID md1 fehlende Platten | Zahl aus `md/degraded` |
| HD_a2 belegt / freier Platz / belegter Platz | Volume |
| sda / sdb zuletzt aktiv | letzter Plattenzugriff (aus den Zählern der NAS, Auflösung 5 Minuten) – hilft bei der Frage, wer die Platten weckt |
| Aktive Alarme | Anzahl, Liste im Attribut `alarms` |
| NAS-App erreichbar (Diagnose) | bleibt immer verfügbar; aus = keine Daten |
| NAS-App (Update) | zeigt eine neuere App-Version mit Link auf die Releases |
| SMART-Sniffer-Agent (Diagnose) | läuft der vom Autostart gestartete Agent? |

Abgeschaltet und bei Bedarf einschaltbar: Tempo, Abweichungen, Lese- und Schreibvorgänge je Platte.

## Teil D – Karte

Dashboard bearbeiten → Karte hinzufügen → „NAS Owl“ → NAS wählen. Optionen: System-Arrays (md0) zeigen, Volumes, Platten,
SMART-Sniffer-Geräte von Hand zuordnen (sonst automatisch, siehe Teil B). Mit SMART Sniffer zeigt die Karte den vollen
Plattennamen; Linux selbst liefert nur 16 Zeichen. YAML:
```yaml
type: custom:nas-owl-card
device_id: <Geräte-ID der NAS>
show_system: false
```

## Teil E – Alarme

Einstellungen → Geräte & Dienste → NAS Owl → Konfigurieren:

| Alarm | Stufe | Wann |
|---|---|---|
| RAID beeinträchtigt / inaktiv / fehlt | kritisch | sofort |
| Wiederaufbau läuft (mit Fortschritt und Restzeit) | Warnung | sofort; Fortschritt aktualisiert die Benachrichtigung ohne neuen Push |
| Platte im Verbund defekt | kritisch | sofort |
| Lesefehler / fehlerhafte Blöcke einer Platte im Verbund | Warnung | sofort |
| Abweichungen nach einer Prüfung | Warnung | sofort |
| Volume voll (Standard 90 %, ab 98 % kritisch) | Warnung | nach 2 Messungen |
| SMART FAILED / SMART-Warnwerte (nur Plattenquelle „App“) | kritisch / Warnung | sofort |
| Platte zu warm (Standard 55 °C, nur Plattenquelle „App“) | Warnung | nach 2 Messungen |
| SMART-Sniffer-Agent läuft nicht (nur mit Autostart) | Warnung | nach 2 Messungen |
| NAS-App nicht erreichbar (Standard 15 min) | kritisch | nach der eingestellten Zeit |
| NAS neu gestartet | Info | einmalig |

Jeder Alarm geht als Event `nas_owl_alarm` raus (`state` on/off, `alarm`, `severity`, `title`, `message`, `array`/`disk`/`volume`).
Zusätzlich, einstellbar: Benachrichtigung in Home Assistant (Standard an) und Push an Notify-Dienste oder Skripte,
z. B. `notify.mobile_app_<handy>`. Skripte bekommen `title`, `message`, `severity`, `alarm`, `state` und `nas`.
Behobene Alarme melden sich mit „… wieder in Ordnung“. Aktive Alarme überstehen einen Neustart von Home Assistant ohne neuen Push.

Eigene Automation auf das Event, Beispiel:
```yaml
triggers:
  - trigger: event
    event_type: nas_owl_alarm
    event_data: {severity: critical, state: "on"}
actions:
  - action: notify.notify
    data: {title: "{{ trigger.event.data.title }}", message: "{{ trigger.event.data.message }}"}
```

## Teil F – Updates

- **NAS-App:** Ist die App älter, als die Integration erwartet, zeigt die Entität „NAS-App“ (Einstellungen → Updates)
  ein Update mit Link auf die Releases. Dort die neue `.bin` laden und wie in A2 über **App manuell installieren** installieren.
  Die Paket-ID bleibt gleich, es ist also ein echtes Update: Geräte-ID und Agent-Ordner bleiben, App und Agent starten kurz neu.
  Danach A3.
- **Integration:** in HACS aktualisieren (Einstellungen → Updates) oder wie in C1 den Ordner ersetzen; danach Home Assistant neu starten.
- Integration und NAS-App haben eigene Versionen. Eine neue Integration braucht nicht immer eine neue App; welche App sie
  erwartet, steht in den Release-Notizen und in der Update-Entität.

## Teil G – Einstellungen, Schalter, Pfade, Protokolle auf der NAS

**Einstellungen auf der NAS-Seite.** WD-Dashboard → Apps → NAS Owl → **Konfigurieren** öffnet die Seite der App. Die Einstellungen
stehen unter dem Zustand:

| Einstellung | Auswahl | Voreinstellung | Hinweis |
|---|---|---|---|
| status.json schreiben alle | 1, 2, 5, 10, 15 min | 5 min | Home Assistant meldet einen Ausfall nach dem Dreifachen. Bei Wiederaufbau oder Prüfung bleibt es jede Minute. |
| SMART-Werte höchstens alle | 10, 15, 30, 60, 120 min | 30 min | Nur für die eigenen SMART-Werte (ohne SMART Sniffer). Eine schlafende Platte wird nie geweckt. |
| Im Netz ankündigen (mDNS) | an, aus | an | Aus: Home Assistant findet die NAS nur noch per DHCP (Standardname) oder über die IP. |

**Speichern** schreibt `/mnt/HD/HD_a2/.nas_owl/settings` (weckt die Platten einmal) und wirkt sofort, ohne Neustart der
App. Gespeichert wird über `settings.php`. Die Datei liegt nur unter `/apps/nas_owl/`; dorthin lässt die NAS nur Browser,
die im Dashboard angemeldet sind. Unter der offenen Adresse `/nas_owl/` gibt es sie nicht, dort zeigt die Seite keine
Einstellungen.

**Schalter.**

| Datei | Wirkung (beim nächsten Start der App) |
|---|---|
| `/mnt/HD/HD_a2/.nas_owl/no-agent-autostart` | Agent nicht starten und nicht beenden |
| `/mnt/HD/HD_a2/.nas_owl/no-smart` | keine eigenen SMART-Abfragen |

Anlegen oder löschen verändert das Datenvolume (das ist dann ein bewusster Schreibzugriff), z. B.
```text
touch /mnt/HD/HD_a2/.nas_owl/no-agent-autostart
```
danach im Dashboard den Schalter der App aus- und wieder einschalten.

| Pfad | Inhalt |
|---|---|
| `/mnt/HD/HD_a2/Nas_Prog/nas_owl` | App (vom Dashboard installiert) |
| `/mnt/HD/HD_a2/.nas_owl/id` | Geräte-ID (bleibt bei Neuinstallation, Home Assistant erkennt die NAS wieder) |
| `/mnt/HD/HD_a2/.nas_owl/settings` | Einstellungen der NAS-Seite (bleiben bei Neuinstallation; löschen = Voreinstellungen ab dem nächsten Start) |
| `/mnt/HD/HD_a2/.smartha/` | optionaler SMART-Sniffer-Agent mit `config.yaml` |
| `/tmp/nas_owl.d/log` | Protokoll der App (RAM, bei 64 KB nach `log.1`) |
| `/tmp/nas_owl.d/agent.log` | Ausgabe des SMART-Sniffer-Agenten (RAM, bei 256 KB gekürzt) |
| `/tmp/nas_owl.d/bin/` | RAM-Kopie des Sammlers |
| `/var/www/nas_owl/status.json` | die Daten für Home Assistant ([Datenformat](status-json.md)) |
| `/etc/avahi/services/nas_owl.service` | mDNS-Ankündigung |

Zum Prüfen von Hand (schreibt nichts):
```text
sh /mnt/HD/HD_a2/Nas_Prog/nas_owl/collect.sh --print
```

## Teil H – Fehlersuche

- **„NAS-App nicht erreichbar“, Fehler `app_not_found`**: App im Dashboard aus? Nach einem Firmware-Update entfernt?
  Dann A2 mit der aufgehobenen `.bin`. Ist das Datenvolume nicht eingehängt (RAID ausgefallen), läuft die App gar nicht –
  dann ist genau dieser Alarm das Warnsignal.
- **Fehler `stale`**: Die Datei wird nicht mehr erneuert. SSH: `cat /tmp/nas_owl.d/log; ps | grep '[c]ollect.sh'`,
  dann App aus- und einschalten.
- **Keine Erkennung in Home Assistant**: `ls /etc/avahi/services; ps | grep '[a]vahi'`. Ohne mDNS greift die DHCP-Erkennung
  (Standardname, siehe C2), sonst die IP von Hand eingeben.
- **NAS heißt im Netz plötzlich `…-2.local`** (z. B. zeigt `dns-sd -B _nas-owl._tcp local.` am Mac oder
  `avahi-browse -rt _nas-owl._tcp` unter Linux `MyCloudEX2Ultra-2.local`): Der SMART-Sniffer-Agent kündigt sich mit eigenem
  mDNS unter dem Namen der NAS an, Avahi benennt die NAS deshalb um (`-2`), um den Konflikt zu vermeiden.
  Home Assistant findet die NAS trotzdem, nur der Name stimmt nicht. Abhilfe: den mDNS des Agenten abschalten
  (Schlüssel `mdns` auf oberster Ebene). Der Befehl ersetzt eine vorhandene Zeile `mdns: true` oder hängt `mdns: false` an;
  er schreibt einmal aufs Volume und legt vorher eine Sicherung an:
  ```text
  cd /mnt/HD/HD_a2/.smartha && { [ -f config.yaml.vor-mdns ] || cp -p config.yaml config.yaml.vor-mdns; } && if grep -q '^mdns:' config.yaml; then sed -i 's/^mdns:.*/mdns: false/' config.yaml; else printf 'mdns: false\n' >> config.yaml; fi && grep -n -i mdns config.yaml
  ```
  Erwartung: Die letzte Zeile zeigt `mdns: false` ohne Einrückung. Danach im Dashboard die App aus- und wieder
  einschalten (startet den Agenten neu); den Namen gibt erst ein NAS-Neustart (A4) sicher frei.
  Prüfen am Mac: `dns-sd -B _smartha._tcp local.` darf nach spätestens einer Stunde (Cache) nichts mehr zeigen.
  Die SMART-Sniffer-Integration in Home Assistant bleibt eingerichtet; neue Agenten findet sie dann nicht mehr von selbst,
  und ändert sich die IP der NAS, muss sie dort von Hand angepasst werden.
  Geprüft am 09.11.2026 mit Agent 1.0.0 auf der EX2 Ultra.
  Startet der Agent nicht mehr (Log: „Agent laeuft 5 s nach dem Start nicht“), die Sicherung zurückkopieren und die App aus- und einschalten:
  ```text
  cd /mnt/HD/HD_a2/.smartha && cp -p config.yaml.vor-mdns config.yaml
  ```
- **`serial_hash` ist leer**: Die Firmware hat weder `sha256sum` noch `openssl` noch `python3`. Die Zuordnung zu SMART Sniffer
  läuft dann über die letzten 4 Zeichen und das Modell; bei zwei gleichen Endungen in der Karte von Hand zuordnen.
- **Agent startet nicht**: `tail -n 40 /tmp/nas_owl.d/agent.log`.
- **Vor Datenträger-Aktionen im Dashboard** (Volume erweitern, prüfen, formatieren): App ausschalten, `pidof smartha-agent-linux-arm`
  muss leer sein. Vor dem Formatieren die Ordner `.smartha` und `.nas_owl` sichern, z. B. vom Mac aus:
  ```text
  ssh sshd@<NAS-IP> 'tar cf - -C /mnt/HD/HD_a2 .smartha .nas_owl' > nas-ordner-sicherung.tar
  ```

## Teil I – Rückbau

1. Home Assistant: Integration NAS Owl löschen (entfernt auch die Karte aus den Ressourcen).
2. WD-Dashboard: Apps → NAS Owl → Deinstallieren. Dabei laufen `stop.sh` (Sammler und Agent aus), `clean.sh`, `remove.sh`.
3. SSH, prüfen:
```text
ls -ld /mnt/HD/HD_a2/Nas_Prog/nas_owl /var/www/nas_owl /etc/avahi/services/nas_owl.service 2>&1; echo "pidof: $(pidof smartha-agent-linux-arm)"
```
4. Optional (schreibt aufs Volume): `rm -rf /mnt/HD/HD_a2/.nas_owl` – dann bekommt die NAS bei einer Neuinstallation eine neue ID.
   Der Ordner `.smartha` des Agenten bleibt, bis du ihn selbst löschst.

## Teil J – Für Entwickler: Paket bauen und testen

Das WD-Bauwerkzeug `mksapkg-OS5` ist nicht Teil des Projekts und darf nicht weitergegeben werden; es gehört zu WDs
Werkzeugen für App-Entwickler, und `build.sh` prüft seine SHA-256 gegen die bekannte Fassung. Der Bau läuft in einem
Wegwerf-Container und lädt dort `libxml2` und `openssl` von archive.debian.org (rund 19 MB samt Paketlisten):
```bash
MKSAPKG=/pfad/zu/mksapkg-OS5 sh nas-app/build.sh
```
Ergebnis: `nas-app/dist/MyCloudEX2Ultra_nas_owl_<version>.bin` und daneben die `.sha256`. Für andere OS-5-Modelle
`MODEL=<Modell>` voranstellen (ungetestet). Tests: [tests/README.md](../tests/README.md), Mitarbeit: [CONTRIBUTING.md](../CONTRIBUTING.md).

## Restrisiken und Hinweise

- Auf der EX2 Ultra wecken die Abrufe über WDs Webserver die Platten nicht (gemessen mit Abrufen alle 5 Minuten). Andere Modelle sind nicht gemessen.
- Avahi und die mDNS-Ankündigung laufen auf der EX2 Ultra; andere Modelle sind nicht geprüft (Rückfall: DHCP oder IP von Hand).
- Ein echter NAS-Neustart wurde auf der EX2 Ultra geprüft: App und Agent liefen nach gut einer Minute von selbst wieder.
- `md0` ist auf der EX2 Ultra nicht in `/proc/swaps` und erscheint deshalb als „System“.
- Plattennamen (`sda`, `sdb`) können sich theoretisch ändern; die Entitäten hängen am Namen.
- Ein bewusst entferntes Array bleibt als „Fehlt“ stehen, bis seine Entität gelöscht und die Integration neu geladen ist.
- Firmware-Updates können Apps entfernen: `.bin` aufheben, danach A2 und A3.
- WD hat Updates für My Cloud OS 5 nur bis Ende 2026 zugesagt; spätere Firmware-Änderungen könnten die App betreffen.
- WD40EFAX sind SMR-Platten: Ein Wiederaufbau dauert deutlich länger als bei CMR-Platten.
- Port 9099 des Agenten antwortet im LAN ohne Passwort, sofern in seiner `config.yaml` kein Token gesetzt ist.
  `status.json` ist im LAN ohne Login lesbar, unverschlüsselt per HTTP, außer HTTPS ist eingerichtet (Port 8543, gesehen auf
  der EX2 Ultra mit Firmware 5.33.103). Die Datei enthält keine vollständigen Seriennummern (nur einen Hash und die letzten
  4 Zeichen), keine IP-Adressen und keine Benutzernamen.
