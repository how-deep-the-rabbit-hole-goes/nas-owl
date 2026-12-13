<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Logo von NAS Owl: eine Eule, deren Augen Festplatten sind" width="128" height="128">
  </picture>
</p>

<h1 align="center">NAS Owl</h1>

<p align="center">
  <b>Behält deine WD My Cloud im Blick.</b><br>
  Zustand von RAID, Volumes und Platten einer WD My Cloud mit My Cloud OS 5 in Home Assistant,<br>
  mit Dashboard-Karte und Alarmen. Nur lokal: keine NAS-Anmeldung, kein SSH, keine Cloud.
</p>

<p align="center">
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/validate.yaml"><img src="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/validate.yaml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/tests.yaml"><img src="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/tests.yaml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/latest"><img src="https://img.shields.io/github/v/release/how-deep-the-rabbit-hole-goes/nas-owl" alt="Neuestes Release"></a>
  <a href="https://hacs.xyz/docs/faq/custom_repositories/"><img src="https://img.shields.io/badge/HACS-custom-41BDF5.svg" alt="HACS: benutzerdefiniertes Repository"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2.svg" alt="Home Assistant 2026.11 oder neuer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Lizenz-MIT-blue.svg" alt="Lizenz: MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · Deutsch</p>

**Version:** Integration 2.0.1, NAS-App 1.0.4

> Inoffizielles Community-Projekt, nicht mit Western Digital verbunden und nicht von WD unterstützt.
> WD, Western Digital und My Cloud sind Marken der Western Digital Corporation oder ihrer Tochterfirmen.
> SMART Sniffer ist ein Projekt von DAB-LABS, Home Assistant ein Projekt der Open Home Foundation.
> Ohne Gewähr. NAS Owl meldet, wenn etwas schiefgeht; ein Backup ersetzt es nicht.

![Die NAS-Owl-Karte in vier nachgebildeten Zuständen: in Ordnung, Wiederaufbau, beeinträchtigt mit defekter Platte, NAS-App nicht erreichbar](docs/images/card-de.png)

## Inhalt

- [Warum NAS Owl?](#warum-nas-owl)
- [Funktionen](#funktionen)
- [So funktioniert es](#so-funktioniert-es)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Konfiguration](#konfiguration)
- [Entitäten](#entitäten)
- [Alarme](#alarme)
- [Häufige Fragen](#häufige-fragen)
- [Grenzen](#grenzen)
- [Datenschutz und Sicherheit](#datenschutz-und-sicherheit)
- [Dokumentation](#dokumentation)
- [Mitmachen](#mitmachen)
- [Dank](#dank)
- [Lizenz](#lizenz)

## Warum NAS Owl?

Eine WD My Cloud zeigt ihren RAID-Zustand nur im eigenen Dashboard, hinter einer Admin-Anmeldung. Fällt eine Platte aus, läuft
ein RAID 1 still weiter, bis auch die zweite ausfällt. NAS Owl holt diesen Zustand nach Home Assistant: Du siehst ihn auf einer
Dashboard-Karte und bekommst einen Alarm, wenn ein RAID beeinträchtigt ist, ein Wiederaufbau läuft, ein Volume vollläuft oder
die NAS nicht mehr antwortet.

Dafür speichert NAS Owl kein NAS-Passwort, nutzt kein SSH und weckt keine schlafenden Platten. Eine kleine App auf der NAS liest
die Sicht des Kernels auf das RAID und stellt sie als Datei im lokalen Netz bereit. Home Assistant liest diese Datei.

## Funktionen

- **RAID (md):** Zustand jedes Verbunds, Member wie `[UU]`, Fortschritt von Wiederaufbau und Prüfung mit Endzeit, fehlende und
  defekte Platten, Lesefehler, Abweichungen nach einer Prüfung.
- **Volumes:** belegter, freier und gesamter Platz; Alarm bei vollem Volume.
- **Platten:** letzte Aktivität, dazu Temperatur und SMART-Werte aus [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer)
  oder Grundwerte aus der NAS-App. Schlafende Platten werden nie geweckt.
- **Alarme:** Event `nas_owl_alarm`, Benachrichtigung in Home Assistant, optional Push an Notify-Dienste oder Skripte. Aktive
  Alarme überstehen einen Neustart von Home Assistant ohne zweiten Push; erledigte Alarme melden „wieder in Ordnung“.
- **Karte** `custom:nas-owl-card`, von der Integration registriert, mit grafischem Editor. Zeigt RAID, Volumes und Platten auf
  einen Blick.
- **Einrichtung:** Erkennung per mDNS oder DHCP, Einrichtung per Adresse, optional HTTPS mit Zertifikatsprüfung,
  Neukonfiguration, Diagnose, Update-Entität für die NAS-App und ein Reparaturhinweis, wenn die NAS-App neuer ist als die
  Integration.
- **NAS-App-Seite** im WD-Dashboard: Zustand auf einen Blick, dazu Einstellungen hinter der Dashboard-Anmeldung
  (Schreibintervall, SMART-Abstand, mDNS-Ankündigung).
- **Sprachen:** Deutsch und Englisch.

## So funktioniert es

```
NAS (My Cloud OS 5)                                  Home Assistant
┌───────────────────────────────────────┐            ┌──────────────────────────────────────┐
│ App nas_owl (über das Dashboard)      │ HTTP/HTTPS │ Integration nas_owl (lokale Abfrage) │
│  /proc/mdstat, /sys/block/md*, df     │ ─────────▶ │  Sensoren, Binärsensoren, Update     │
│  → /var/www/nas_owl/status.json (RAM) │  GET 1/min │  Alarme (Event, Meldung, Push)       │
│  mDNS _nas-owl._tcp über WDs Avahi    │            │  Karte custom:nas-owl-card           │
│  optional: startet den Agenten von    │            └──────────────────────────────────────┘
│  SMART Sniffer                        │
└───────────────────────────────────────┘
```

Die NAS-App ist eine kleine POSIX-Shell-App für WDs BusyBox. Sie liest nur Kernel-Speicher (`/proc`, `/sys`), schreibt im
Betrieb nur in den RAM (außer beim Speichern ihrer Einstellungen) und liefert `status.json` über WDs eigenen Webserver aus. Die Integration liest diese Datei einmal pro
Minute. Das Datenformat steht in [docs/status-json.md](docs/status-json.md).

## Voraussetzungen

- WD My Cloud mit **My Cloud OS 5**. Das fertige Paket der NAS-App gibt es für die **My Cloud EX2 Ultra** (getestet mit Firmware
  5.33.102 und 5.33.103, 2 × WD40EFAX im RAID 1). Andere OS-5-Modelle brauchen ein eigenes Paket und sind ungetestet.
- **Home Assistant 2026.11** oder neuer, das WDs Webserver im lokalen Netz erreicht: Port 80, mit HTTPS Port 8543.
- Optional: [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) für Plattentemperatur und vollständige SMART-Werte. Die
  NAS-App kann dessen Agenten auf der NAS starten.

## Installation

1. **NAS-App:** `MyCloudEX2Ultra_nas_owl_<version>.bin` und die zugehörige `.sha256` aus dem
   [neuesten Release](https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/latest) laden und die Prüfsumme vergleichen. Dann
   WD-Dashboard → Apps → **App manuell installieren**. Prüfen: `http://<NAS-IP>/nas_owl/status.json` zeigt eine JSON-Datei.
2. **Integration:** Einstellungen → Marketplace (HACS) → „Add from link“ → `https://github.com/how-deep-the-rabbit-hole-goes/nas-owl` →
   installieren, danach Home Assistant neu starten. Ohne HACS den Ordner `custom_components/nas_owl` nach
   `/config/custom_components/` kopieren und neu starten.
3. **Einrichten:** Einstellungen → Geräte & Dienste → „NAS Owl gefunden“ → Konfigurieren. Oder per Adresse hinzufügen:

   [![Home Assistant öffnen und NAS Owl einrichten.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nas_owl)
4. **Karte:** Dashboard bearbeiten → Karte hinzufügen → „NAS Owl“.

Die [Installationsanleitung](docs/INSTALLATION.de.md) ([English](docs/INSTALLATION.en.md)) beschreibt die Prüfungen auf der NAS,
SMART Sniffer, alle Alarme, Updates, Fehlersuche und Rückbau.

## Konfiguration

Die Einrichtung fragt nach der Adresse der NAS (Standard Port 80) und, wenn SMART Sniffer eingerichtet ist, nach der Quelle der
Plattenwerte.

**HTTPS (optional):** Mit **HTTPS verwenden** verbindet sich NAS Owl mit Port 8543 von WDs Webserver und fragt, wie das
Zertifikat bei jedem Abruf geprüft wird:

| Prüfung | Wann |
|---|---|
| Öffentliche CAs und Zertifikatsname | empfohlen; WD erneuert sein Let's-Encrypt-Zertifikat selbst |
| Festgehaltener SHA-256-Fingerabdruck | selbst signierte Zertifikate; nach einem Zertifikatswechsel neu konfigurieren |
| Eigene CA | Zertifikate einer eigenen Zertifizierungsstelle |

Einstellungen → Geräte & Dienste → NAS Owl → **Konfigurieren**:

| Option | Standard | Bedeutung |
|---|---|---|
| Quelle der Plattenwerte | SMART Sniffer, wenn eingerichtet | Geräte von SMART Sniffer oder Grundwerte der NAS-App |
| Alarme als Home-Assistant-Benachrichtigung zeigen | an | dauerhafte Benachrichtigung in Home Assistant |
| Benachrichtigen ab Stufe | Warnung | „Info“ meldet auch NAS-Neustarts, „Kritisch“ nur Ausfälle |
| Zusätzlich senden an (Notify-Dienste oder Skripte) | – | Notify-Dienste oder Skripte mit Komma getrennt, z. B. `notify.mobile_app_mein_handy` |
| Volume voll ab | 90 % | kritisch ab 98 % |
| Platte zu warm ab | 55 °C | nur mit der NAS-App als Quelle der Plattenwerte |
| NAS-App nicht erreichbar nach | 15 min | |

## Entitäten

NAS Owl legt je NAS ein Gerät an. Die Namen folgen der NAS, dem Verbund, dem Volume oder der Platte, zum Beispiel
`sensor.mycloudex2ultra_raid_md1` oder `sensor.mycloudex2ultra_sda_zuletzt_aktiv`.

| Gruppe | Entitäten | Hinweise |
|---|---|---|
| NAS | RAID-Problem, NAS-App erreichbar, aktive Alarme, letzte Aktualisierung, NAS-App (Update) | SMART-Sniffer-Agent, wenn die NAS-App ihn startet |
| Je RAID-Verbund | Zustand, fehlende Platten, Fortschritt, fertig um, Sync-Aktion | Tempo und Abweichungen sind standardmäßig aus |
| Je Volume | belegt (%), belegter Platz, freier Platz, Größe | |
| Je Platte | zuletzt aktiv | Lese- und Schreibvorgänge sind standardmäßig aus |
| Je Platte, NAS-App als Quelle | Temperatur, Betriebsstunden, umgelagerte Sektoren, schwebende Sektoren, nicht korrigierbare Fehler, SMART | mit SMART Sniffer kommen diese Werte aus dessen eigenen Entitäten |

## Alarme

| Alarm | Stufe |
|---|---|
| RAID beeinträchtigt, inaktiv oder fehlend | kritisch |
| Wiederaufbau läuft, mit Fortschritt und Endzeit | Warnung |
| Member-Platte defekt | kritisch |
| Lesefehler oder defekte Blöcke einer Member-Platte | Warnung |
| Abweichungen nach einer Prüfung | Warnung |
| Volume voll (Standard 90 %, kritisch ab 98 %) | Warnung |
| SMART fehlgeschlagen oder SMART-Warnungen (NAS-App als Quelle) | kritisch / Warnung |
| Platte zu warm (Standard 55 °C, NAS-App als Quelle) | Warnung |
| SMART-Sniffer-Agent läuft nicht (nur wenn die NAS-App ihn startet) | Warnung |
| NAS-App nicht erreichbar (Standard 15 min) | kritisch |
| NAS neu gestartet | Info |

Jeder Alarm kommt außerdem als Event `nas_owl_alarm` (`state`, `alarm`, `severity`, `title`, `message`, `array`, `disk`,
`volume`). Beispiel-Automation:

```yaml
triggers:
  - trigger: event
    event_type: nas_owl_alarm
    event_data: {severity: critical, state: "on"}
actions:
  - action: notify.notify
    data: {title: "{{ trigger.event.data.title }}", message: "{{ trigger.event.data.message }}"}
```

Wann welcher Alarm auslöst und wie er endet, steht in der [Installationsanleitung](docs/INSTALLATION.de.md).

## Häufige Fragen

**Weckt NAS Owl schlafende Platten?**
Nein. Die NAS-App liest nur Kernel-Speicher (`/proc`, `/sys`) und schreibt nur in den RAM. Plattenwerte werden nur aufgefrischt,
solange eine Platte ohnehin wach ist. Nur das Speichern der Einstellungen auf der NAS-App-Seite schreibt einmal auf die Platten.

**Warum eine App auf der NAS statt SSH oder WDs API?**
My Cloud OS 5 hat keine dokumentierte lokale Schnittstelle für den RAID-Zustand, und SSH hieße, ein Root-Passwort in Home
Assistant zu speichern. Die App braucht gar keine Anmeldung: Sie stellt eine Datei zum Lesen bereit, und Home Assistant greift
nie in die NAS ein.

**Brauche ich SMART Sniffer?**
Nein. Ohne SMART Sniffer liest die NAS-App SMART-Grundwerte und die Temperatur selbst. Mit SMART Sniffer gibt es die vollständigen
SMART-Daten, und NAS Owl verknüpft seine Platten mit den Geräten von SMART Sniffer.

**HTTP oder HTTPS?**
Beides funktioniert im lokalen Netz. HTTPS (Port 8543) schützt vor einem Gerät, das sich als NAS ausgibt; mit WDs eigenem
Zertifikat braucht die Prüfung keine Pflege.

**Was passiert nach einem WD-Firmware-Update?**
Firmware-Updates können Apps entfernen. NAS Owl meldet dann den Alarm „NAS-App nicht erreichbar“; installiere die aufgehobene
`.bin` neu.

**Funktioniert es mit anderen Modellen?**
Die NAS-App ist reines POSIX-Shell und sollte auf anderen My-Cloud-OS-5-Modellen laufen, aber jedes Modell braucht ein eigenes
Paket, und getestet ist noch keines. My Cloud Home und Geräte mit OS 3 werden nicht unterstützt. Erfahrungsberichte sind
willkommen.

## Grenzen

- Nur My Cloud OS 5. My Cloud Home und Geräte mit OS 3 werden nicht unterstützt.
- Die NAS-App wird von Hand aus einer `.bin` installiert. WD-Firmware-Updates können Apps entfernen: Datei aufheben und neu
  installieren.
- `status.json` ist im lokalen Netz ohne Anmeldung lesbar, mit und ohne HTTPS. Die Datei enthält keine vollständigen
  Seriennummern (nur einen Hash und die letzten 4 Zeichen), keine IP-Adressen und keine Benutzernamen.
- HTTPS nutzt WDs Webserver auf Port 8543, gesehen auf einer EX2 Ultra mit Firmware 5.33.103. Andere Modelle und Einstellungen
  sind ungetestet.
- Die NAS-App schreibt ihre Datei standardmäßig alle 5 Minuten (auf der NAS-App-Seite 1 bis 15 Minuten, bei einem
  Wiederaufbau jede Minute); ein Alarm kann also bis zu etwa so lange brauchen.
- Plattenwerte werden nur aufgefrischt, solange eine Platte wach ist. Ohne SMART Sniffer liest die App nur SMART-Grundwerte.
- Die Entitäten hängen an den Kernel-Namen der Platten (`sda`, `sdb`).
- WD hat Updates für My Cloud OS 5 nur bis Ende 2026 zugesagt; spätere Firmware-Änderungen könnten die App betreffen.

## Datenschutz und Sicherheit

Alles bleibt lokal: Home Assistant liest eine JSON-Datei von der NAS, auf Wunsch per HTTPS mit Zertifikatsprüfung. Es gibt
keinen Cloud-Dienst, kein Konto und keine Telemetrie, und es werden keine Zugangsdaten gespeichert. Wie NAS Owl mit fremden
Eingaben umgeht und wie du eine Sicherheitslücke meldest, steht in [SECURITY.md](SECURITY.md) (englisch).

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [docs/INSTALLATION.de.md](docs/INSTALLATION.de.md) · [English](docs/INSTALLATION.en.md) | Installation, Karte, Alarme, Updates, Fehlersuche, Rückbau |
| [docs/status-json.md](docs/status-json.md) | Datenformat von `status.json` (englisch) |
| [CHANGELOG.md](CHANGELOG.md) | Änderungen je Version (englisch) |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Entwicklung, Tests, Releases (englisch) |
| [SECURITY.md](SECURITY.md) | Sicherheitsmodell und Melden von Lücken (englisch) |

## Mitmachen

Fehlerberichte, Erfahrungen mit anderen My-Cloud-Modellen und Pull Requests sind willkommen. Bitte zuerst
[CONTRIBUTING.md](CONTRIBUTING.md) lesen; dort stehen Aufbau des Projekts, Tests und der Bau der NAS-App.

## Dank

- Die Idee zu NAS Owl stammt von Thomas. Danke!
- [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) von DAB-LABS liefert die vollständigen SMART-Daten.
- [Home Assistant](https://www.home-assistant.io/) und seine Community machen Integrationen wie diese möglich.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Das gilt auch für das Logo.
