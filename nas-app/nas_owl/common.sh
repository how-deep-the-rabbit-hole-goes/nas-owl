# nas_owl/common.sh - gemeinsame Einstellungen und Hilfsfunktionen der App "nas_owl" (NAS Owl).
# Wird von den anderen Skripten mit "." eingelesen, nicht selbst ausgefuehrt.
# SPDX-License-Identifier: MIT
#
# Grundregel: Im Betrieb schreibt die App nur in den RAM (/tmp, /var/www, /etc/avahi).
# Auf das Datenvolume schreibt sie nur beim ersten Start die Geraete-ID ($STATE_DIR/id) und wenn jemand
# auf der NAS-Seite Einstellungen speichert ($STATE_DIR/settings).
# Die Schleife des Sammlers laeuft aus einer Kopie im RAM und liest nichts vom Datenvolume.
# Kein awk: auf dem NAS gibt es kein awk im Suchpfad.

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin${PATH:+:$PATH}
export PATH
umask 022                               # Rechte wie beim Start von Hand, unabhaengig vom App-Server

R=${NASOWL_TEST_ROOT:-}                  # leer auf dem NAS; Wurzel der Testumgebung in den Tests
APP=nas_owl
AGENT_BIN=smartha-agent-linux-arm       # SMART-Sniffer-Agent (DAB-LABS), wird nicht mitgeliefert

# Datenvolume = das Volume, auf dem die App liegt (.../Nas_Prog/nas_owl)
case ${APPDIR:-} in
    */Nas_Prog/nas_owl) VOL=${APPDIR%/Nas_Prog/nas_owl} ;;
    *)                 VOL=${NASOWL_VOL:-$R/mnt/HD/HD_a2} ;;
esac
STATE_DIR=$VOL/.nas_owl                  # dauerhaft: id (einmal geschrieben), Schalter-Dateien, Einstellungen
SETTINGS=$STATE_DIR/settings            # Einstellungen der NAS-Seite (nur beim Speichern geschrieben)
AGENT_DIR=$VOL/.smartha                 # Agent und config.yaml (bleiben unveraendert)
WEB_DIR=$R/var/www/$APP                 # vom WD-Webserver ohne Anmeldung ausgeliefert (RAM)
APPS_DIR=$R/var/www/apps/$APP           # nur nach Anmeldung im Dashboard erreichbar (prueft nasAdmin)
WEB_DIRS="$WEB_DIR $APPS_DIR"           # Seite und Icon: Pfad laut WD-SDK und OS5-Pfad
STATUS_JSON=$WEB_DIR/status.json
AVAHI_DIR=$R/etc/avahi/services         # mDNS-Ankuendigung ueber WDs Avahi (RAM)
AVAHI_FILE=$AVAHI_DIR/$APP.service
MDNS_TYPE=_nas-owl._tcp
RUN=$R/tmp/$APP.d                       # Laufzeitdaten, nur root (RAM)
LOG=$RUN/log                            # eigenes Protokoll (RAM, wird bei 64 KB nach log.1 gedreht)
APKG_LOG=$R/tmp/debug_apkg              # Sammelprotokoll des WD-App-Systems (RAM)
LOCK=$RUN/lock                          # Sperre: immer nur ein Start oder Stopp gleichzeitig
BREAK=$RUN/break                        # kurze Hilfssperre: nur einer raeumt eine verwaiste Sperre ab
STOPFLAG=$RUN/stop                      # vorhanden = gewuenschter Zustand AUS
LAUNCH_OUT=$RUN/out                     # Fehlerausgaben der Hintergrundprozesse
BIN=$RUN/bin                            # RAM-Kopie von collect.sh, common.sh und apkg.rc fuer die Schleife
COLLECT_PID=$RUN/collect.pid
AGENT_ON=$RUN/agent.on                  # vorhanden = Agent-Autostart aktiv (beim Start festgelegt)
SMART_ON=$RUN/smart.on                  # vorhanden = eigene Plattenwerte per smartctl aktiv
AGENT_LOG=$RUN/agent.log                # Ausgabe des Agenten: im RAM statt auf dem Datenvolume
DISK_STATE=$RUN/disks.state             # Zugriffszaehler der Platten vom letzten Lauf
SETTINGS_RAM=$RUN/settings              # RAM-Kopie der Einstellungen (liest die Schleife)
MOUNT_WAIT=${NASOWL_MOUNT_WAIT:-600}     # max. Wartezeit auf das Volume in s
NET_WAIT=${NASOWL_NET_WAIT:-120}         # max. Wartezeit auf das Netzwerk in s (nur fuer den Agenten)
LOCK_MAX=60                             # aeltere Sperre gilt als verwaist (gehalten wird sie nur kurz)
LOCK_WAIT=90                            # so lange wartet ein Start auf die Sperre
STOP_LOCK_WAIT=30                       # so lange wartet ein Stopp auf die Sperre
DEF_INTERVAL=${NASOWL_INTERVAL_IDLE:-300}    # status.json alle 5 Minuten neu schreiben (Einstellung interval_s)
INTERVAL_SYNC=${NASOWL_INTERVAL_SYNC:-60}    # waehrend Wiederaufbau oder Pruefung jede Minute
DEF_SMART_AGE=${NASOWL_SMART_MIN_AGE:-1800}  # eigene SMART-Abfrage hoechstens alle 30 Minuten (smart_min_age_s)
INTERVAL_IDLE=$DEF_INTERVAL             # gilt jeweils, gesetzt von settings_load
SMART_MIN_AGE=$DEF_SMART_AGE
MDNS=1                                  # mDNS-Ankuendigung an (Einstellung mdns)
LOG_MAX=65536
AGENT_LOG_MAX=262144
NL='
'

app_version() {
    # Version aus apkg.rc neben dem Skript; "?" wenn unlesbar
    _ver=
    while read -r _k _val _rest; do
        [ "$_k" = "Version:" ] && { _ver=$_val; break; }
    done 2>/dev/null < "$APPDIR/apkg.rc"
    case $_ver in ''|*[!0-9.]*) _ver='?' ;; esac
    echo "$_ver"
}

vol_mounted() {
    while read -r _dev _mnt _rest; do
        [ "$R$_mnt" = "$VOL" ] && return 0
    done 2>/dev/null < "$R/proc/mounts"
    return 1
}

net_ready() {
    # Default-Route vorhanden? (Destination 00000000 in /proc/net/route)
    while read -r _if _dst _rest; do
        [ "$_dst" = "00000000" ] && return 0
    done 2>/dev/null < "$R/proc/net/route"
    return 1
}

agent_pids() {
    pidof "$AGENT_BIN" 2>/dev/null
}

uptime_s() {
    _up=
    read -r _up _rest 2>/dev/null < "$R/proc/uptime"
    _up=${_up%%.*}
    case $_up in ''|*[!0-9]*) _up=0 ;; esac
    echo "$_up"
}

boot_id() {
    # nur Builtins: ein externes cat braeuchte unter $(...) einen zweiten fork - scheitert nur der,
    # kaeme eine leere Boot-ID heraus und eine frische Sperre gaelte als fremd
    _bid=
    read -r _bid 2>/dev/null < "$R/proc/sys/kernel/random/boot_id"
    echo "$_bid"
}

log() {
    # nur in den RAM: /tmp/debug_apkg (WD) und $LOG - nie auf das Datenvolume
    _line="$(date '+%Y-%m-%d %H:%M:%S') up=$(uptime_s)s $APP/${0##*/}[$$] $*"
    echo "$_line" 2>/dev/null >> "$APKG_LOG"
    [ -d "$RUN" ] && [ ! -L "$RUN" ] || return 0
    if [ -f "$LOG" ]; then
        _sz=$(wc -c < "$LOG" 2>/dev/null)
        _sz=${_sz##* }
        case $_sz in ''|*[!0-9]*) _sz=0 ;; esac
        [ "$_sz" -gt "$LOG_MAX" ] && mv -f "$LOG" "$LOG.1" 2>/dev/null
    fi
    echo "$_line" 2>/dev/null >> "$LOG"
    return 0
}

run_dir() {
    # eigener Ordner fuer Sperre, Stopp-Marke und Ausgabe: kein Symlink, gehoert uns, nur fuer uns
    mkdir -m 700 "$RUN" 2>/dev/null
    [ -d "$RUN" ] && [ ! -L "$RUN" ] || return 1
    [ -O "$RUN" ] 2>/dev/null
    case $? in
        0) return 0 ;;
        1) return 1 ;;
    esac
    return 0    # test kennt -O nicht: Besitz nicht pruefbar, Ordner trotzdem verwenden
}

# ---------- Sperre ----------

lock_seen() {
    # Was liegt jetzt in der Sperre? -> _cur: Inhalt von owner, sonst "ohne-owner <Inode>"
    # des Ordners, leer wenn keine Sperre da ist. Liest nur, aendert nichts.
    _cur=$(cat "$LOCK/owner" 2>/dev/null)
    if [ -z "$_cur" ] && [ -d "$LOCK" ]; then
        _ino=$(ls -di "$LOCK" 2>/dev/null)
        _ino=${_ino#"${_ino%%[! ]*}"}           # fuehrende Leerzeichen weg
        _ino=${_ino%% *}                        # nur die Inode-Nummer
        [ -n "$_ino" ] && _cur="ohne-owner $_ino"
    fi
    return 0
}

put_owner() {
    # Besitzer atomar eintragen: erst Hilfsdatei, dann umbenennen.
    # Zeile 1 "Boot-ID Laufzeit", Zeile 2 PID. _token = woran die eigene Sperre erkannt wird.
    _token="$_boot $_now$NL$$"
    if printf '%s\n' "$_token" 2>/dev/null > "$LOCK/owner.$$" &&
        mv -f "$LOCK/owner.$$" "$LOCK/owner" 2>/dev/null; then
        return 0
    fi
    rm -f "$LOCK/owner.$$" 2>/dev/null
    lock_seen                                   # owner nicht schreibbar (/tmp voll?): am Inode erkennen
    _token=$_cur
    return 1
}

lock_taken() {
    _held=1
    _nodir=0
    _noowner=0
    _nobreak=0
    put_owner && return 0
    log "WARNUNG: Besitzer der Sperre nicht eintragbar (/tmp voll?) - sie gilt nach ca. 20 s als verwaist"
    return 0
}

release_lock() {
    # EXIT-Trap: nur die eigene Sperre freigeben - nie eine, die inzwischen einem anderen gehoert
    [ -n "$_held" ] || return 0
    _held=
    [ -n "$_token" ] || return 0
    lock_seen
    [ "$_cur" = "$_token" ] && rm -rf "$LOCK"
    return 0
}

take_lock() {
    # Ein Versuch, die Sperre zu nehmen:
    # 0 = genommen (oder dauerhaft nicht anlegbar: dann ohne Sperre weiter)
    # 1 = belegt oder eben frei geworden - der naechste Versuch entscheidet
    _now=$(uptime_s)
    _boot=$(boot_id)
    _boot=${_boot:-unbekannt}
    _token=
    if mkdir "$LOCK" 2>/dev/null; then
        lock_taken
        return 0
    fi
    if [ ! -d "$LOCK" ]; then
        # eben freigegeben (dann klappt der naechste Versuch) oder eine Datei statt des Ordners;
        # nur wenn mkdir dauerhaft scheitert, geht es ohne Sperre weiter
        rm -f "$LOCK" 2>/dev/null
        _nodir=$((${_nodir:-0} + 1))
        [ "$_nodir" -lt 3 ] && return 1
        _nodir=0
        log "WARNUNG: Sperre $LOCK nicht anlegbar - weiter ohne Sperre"
        return 0
    fi
    _nodir=0
    lock_seen
    case "$_cur" in
        ''|ohne-owner*)
            # owner wird gerade geschrieben - oder der Vorgang ist abgestuerzt bzw. /tmp voll:
            # verwaist erst nach 20 Beobachtungen DERSELBEN Sperre ohne owner (> laengste Haltezeit ~17 s)
            if [ -n "$_cur" ] && [ "$_cur" = "$_seen" ]; then
                _noowner=$((${_noowner:-0} + 1))
            else
                _noowner=1
                _seen=$_cur
            fi
            [ "$_noowner" -lt 20 ] && return 1
            ;;
        *)
            _noowner=0
            _seen=$_cur
            _l1=${_cur%%"$NL"*}
            _lboot=${_l1%% *}
            _lnow=${_l1#* }
            _lnow=${_lnow%% *}
            case "$_lnow" in ''|*[!0-9]*) _lboot=ungueltig ;; esac
            if [ "$_lboot" = "$_boot" ] && [ $((_now - _lnow)) -lt "$LOCK_MAX" ]; then
                return 1
            fi
            ;;
    esac
    # verwaist: nur einer zur Zeit raeumt ab ($BREAK) - und nur, wenn es noch dieselbe Sperre ist
    if ! mkdir "$BREAK" 2>/dev/null; then
        # Rest eines abgestuerzten Vorgangs erst, wenn DIESELBE Hilfssperre (Inode) 10-mal in Folge da ist
        _b=$(ls -di "$BREAK" 2>/dev/null)
        _b=${_b#"${_b%%[! ]*}"}
        _b=${_b%% *}
        if [ -n "$_b" ] && [ "$_b" = "$_bseen" ]; then
            _nobreak=$((${_nobreak:-0} + 1))
        else
            _nobreak=1
            _bseen=$_b
        fi
        if [ "$_nobreak" -ge 10 ]; then
            rmdir "$BREAK" 2>/dev/null || rm -f "$BREAK" 2>/dev/null   # Rest eines abgestuerzten Vorgangs
            _nobreak=0
        fi
        return 1
    fi
    _nobreak=0
    _noowner=0
    _broke=
    lock_seen
    if [ -n "$_cur" ] && [ "$_cur" = "$_seen" ]; then
        rm -rf "$LOCK"
        _broke=1
    fi
    _rc=1
    if mkdir "$LOCK" 2>/dev/null; then
        lock_taken
        _rc=0
    fi
    rmdir "$BREAK" 2>/dev/null
    [ -n "$_broke" ] && log "verwaiste Sperre entfernt"
    return $_rc
}

# ---------- Geraete-ID und Schalter ----------

ensure_id() {
    # $RUN/id aus $STATE_DIR/id; fehlt sie, wird sie einmal erzeugt (einziger Schreibzugriff aufs Volume)
    _id=
    read -r _id 2>/dev/null < "$STATE_DIR/id"
    case $_id in *[!0-9a-f-]*) _id= ;; esac
    [ "${#_id}" -eq 36 ] || _id=
    if [ -z "$_id" ]; then
        read -r _id 2>/dev/null < "$R/proc/sys/kernel/random/uuid"
        case $_id in *[!0-9a-f-]*) _id= ;; esac
        if [ "${#_id}" -ne 36 ]; then
            log "FEHLER: keine Zufalls-ID aus /proc/sys/kernel/random/uuid"
            rm -f "$RUN/id"
            return 1
        fi
        mkdir -p "$STATE_DIR" 2>/dev/null
        if printf '%s\n' "$_id" 2>/dev/null > "$STATE_DIR/id.tmp.$$" &&
            mv -f "$STATE_DIR/id.tmp.$$" "$STATE_DIR/id" 2>/dev/null; then
            log "Geraete-ID angelegt ($STATE_DIR/id)"
        else
            rm -f "$STATE_DIR/id.tmp.$$" 2>/dev/null
            log "WARNUNG: Geraete-ID nicht speicherbar (Volume schreibgeschuetzt?) - gilt nur bis zum Neustart"
        fi
    fi
    printf '%s\n' "$_id" 2>/dev/null > "$RUN/id"
}

decide_features() {
    # Einmal beim Start festlegen (liest das Volume nur hier): Einstellungen, Agent-Autostart, eigene Plattenwerte.
    if [ -f "$SETTINGS" ]; then
        cp "$SETTINGS" "$SETTINGS_RAM.tmp.$$" 2>/dev/null && mv -f "$SETTINGS_RAM.tmp.$$" "$SETTINGS_RAM" 2>/dev/null ||
            rm -f "$SETTINGS_RAM.tmp.$$" 2>/dev/null
    else
        rm -f "$SETTINGS_RAM" 2>/dev/null
    fi
    settings_load
    [ -f "$SETTINGS_RAM" ] && log "Einstellungen: $(settings_text)"
    rm -f "$AGENT_ON" "$SMART_ON"
    _agent_files=
    [ -x "$AGENT_DIR/$AGENT_BIN" ] && [ -f "$AGENT_DIR/config.yaml" ] && _agent_files=1
    if [ -z "$_agent_files" ]; then
        :
    elif [ -e "$STATE_DIR/no-agent-autostart" ]; then
        log "Agent-Autostart abgeschaltet ($STATE_DIR/no-agent-autostart vorhanden)"
    else
        : > "$AGENT_ON"
    fi
    if [ -n "$_agent_files" ]; then
        log "eigene Plattenwerte aus: der SMART-Sniffer-Agent liefert sie"
    elif [ -e "$STATE_DIR/no-smart" ]; then
        log "eigene Plattenwerte abgeschaltet ($STATE_DIR/no-smart vorhanden)"
    elif command -v smartctl >/dev/null 2>&1; then
        : > "$SMART_ON"
    else
        log "eigene Plattenwerte aus: smartctl nicht gefunden"
    fi
    return 0
}

# ---------- Einstellungen der NAS-Seite (settings.php -> collect.sh --settings) ----------

settings_ok() {
    # $1 = Zeile "schluessel=wert": nur bekannte Schluessel mit den Werten, die die NAS-Seite anbietet
    case $1 in
        interval_s=60|interval_s=120|interval_s=300|interval_s=600|interval_s=900) return 0 ;;
        smart_min_age_s=600|smart_min_age_s=900|smart_min_age_s=1800|smart_min_age_s=3600|smart_min_age_s=7200) return 0 ;;
        mdns=0|mdns=1) return 0 ;;
    esac
    return 1
}

settings_load() {
    # Voreinstellungen, darueber die gueltigen Zeilen der RAM-Kopie (ungueltige werden uebergangen)
    INTERVAL_IDLE=$DEF_INTERVAL
    SMART_MIN_AGE=$DEF_SMART_AGE
    MDNS=1
    [ -f "$SETTINGS_RAM" ] || return 0
    while read -r _l || [ -n "$_l" ]; do
        settings_ok "$_l" || continue
        case $_l in
            interval_s=*)      INTERVAL_IDLE=${_l#*=} ;;
            smart_min_age_s=*) SMART_MIN_AGE=${_l#*=} ;;
            mdns=*)            MDNS=${_l#*=} ;;
        esac
    done 2>/dev/null < "$SETTINGS_RAM"
    return 0
}

settings_text() {
    echo "Intervall $INTERVAL_IDLE s, SMART hoechstens alle $SMART_MIN_AGE s, mDNS $MDNS"
}

settings_save() {
    # Neue Einstellungen von stdin: alle drei Schluessel, je einmal, nur erlaubte Werte - sonst bleibt alles.
    # Dann dauerhaft aufs Volume (weckt die Platten einmal), in den RAM und sofort anwenden, falls die App laeuft.
    run_dir || { log "FEHLER: Einstellungen: $RUN nicht nutzbar"; return 1; }
    _txt=
    _keys=' '
    _n=0
    while read -r _l || [ -n "$_l" ]; do
        [ -n "$_l" ] || continue
        if ! settings_ok "$_l"; then
            log "WARNUNG: Einstellungen abgelehnt (unbekannter Schluessel oder Wert)"
            return 1
        fi
        case $_keys in *" ${_l%%=*} "*)
            log "WARNUNG: Einstellungen abgelehnt (Schluessel doppelt)"
            return 1 ;;
        esac
        _keys="$_keys${_l%%=*} "
        _txt="$_txt$_l$NL"
        _n=$((_n + 1))
    done
    if [ "$_n" -ne 3 ]; then
        log "WARNUNG: Einstellungen abgelehnt (nicht alle drei Schluessel)"
        return 1
    fi
    if ! printf '%s' "$_txt" 2>/dev/null > "$SETTINGS_RAM.new.$$"; then
        rm -f "$SETTINGS_RAM.new.$$" 2>/dev/null
        log "FEHLER: Einstellungen nicht in $RUN schreibbar"
        return 1
    fi
    if vol_mounted && mkdir -p "$STATE_DIR" 2>/dev/null && cp "$SETTINGS_RAM.new.$$" "$SETTINGS.tmp.$$" 2>/dev/null &&
        mv -f "$SETTINGS.tmp.$$" "$SETTINGS" 2>/dev/null; then
        :
    else
        rm -f "$SETTINGS.tmp.$$" 2>/dev/null
        log "WARNUNG: Einstellungen nicht auf $SETTINGS speicherbar - gelten nur bis zum Neustart"
    fi
    mv -f "$SETTINGS_RAM.new.$$" "$SETTINGS_RAM" 2>/dev/null
    settings_load
    log "Einstellungen gespeichert: $(settings_text)"
    if [ ! -f "$STOPFLAG" ] && collector_pid; then
        if [ "$MDNS" = 1 ]; then
            [ -f "$AVAHI_FILE" ] || avahi_publish
        else
            avahi_withdraw
        fi
        kill -USR1 "$_cp" 2>/dev/null   # Sammler schreibt sofort neu und wartet danach im neuen Intervall
    fi
    return 0
}

# ---------- Sammler (status.json) ----------

collector_pid() {
    # _cp = PID des laufenden Sammlers; 1 = keiner laeuft (PID-Datei fehlt, Prozess weg oder fremd)
    _cp=
    read -r _cp 2>/dev/null < "$COLLECT_PID"
    case $_cp in ''|*[!0-9]*) _cp=; return 1 ;; esac
    if ! kill -0 "$_cp" 2>/dev/null; then
        _cp=
        return 1
    fi
    [ -d /proc/1 ] || return 0
    case "$(cat "/proc/$_cp/cmdline" 2>/dev/null)" in
        *collect.sh*) return 0 ;;
    esac
    _cp=                                  # PID inzwischen an einen anderen Prozess vergeben
    return 1
}

collector_start() {
    # Sammler starten, falls er nicht schon laeuft (der Aufrufer haelt die Sperre).
    # Er laeuft aus einer RAM-Kopie, damit die Schleife nichts vom Datenvolume liest.
    collector_pid && return 0
    mkdir -p "$WEB_DIR" 2>/dev/null
    if [ ! -d "$WEB_DIR" ]; then
        log "FEHLER: $WEB_DIR fehlt und ist nicht anlegbar - kein Sammler"
        return 1
    fi
    rm -rf "$BIN.new" 2>/dev/null
    if ! { mkdir "$BIN.new" && cp "$APPDIR/collect.sh" "$APPDIR/common.sh" "$APPDIR/apkg.rc" "$BIN.new/"; } 2>/dev/null; then
        rm -rf "$BIN.new" 2>/dev/null
        log "FEHLER: Kopie nach $BIN.new fehlgeschlagen (/tmp voll?) - kein Sammler"
        return 1
    fi
    rm -rf "$BIN" 2>/dev/null
    mv -f "$BIN.new" "$BIN" 2>/dev/null
    SETSID=
    command -v setsid >/dev/null 2>&1 && SETSID=setsid
    NASOWL_VOL=$VOL nohup $SETSID /bin/sh "$BIN/collect.sh" --loop </dev/null >>"$LAUNCH_OUT" 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- &
    _cp=$!
    printf '%s\n' "$_cp" 2>/dev/null > "$COLLECT_PID.$$" && mv -f "$COLLECT_PID.$$" "$COLLECT_PID" 2>/dev/null
    log "Sammler gestartet (PID $_cp)"
    return 0
}

collector_refresh() {
    # status.json sofort neu schreiben (z. B. direkt nach dem Agentstart), statt bis zum naechsten Intervall zu warten.
    # Laeuft aus der RAM-Kopie; schreibt wie die Schleife ueber eine eigene Hilfsdatei und benennt atomar um.
    collector_pid || return 0
    [ -f "$BIN/collect.sh" ] || return 0
    if NASOWL_VOL=$VOL /bin/sh "$BIN/collect.sh" --once </dev/null >/dev/null 2>&1; then
        log "status.json nach dem Agentstart aktualisiert"
        return 0
    fi
    log "WARNUNG: status.json nach dem Agentstart nicht aktualisiert"
    return 1
}

collector_stop() {
    # Sammler beenden und status.json entfernen, damit Home Assistant keine veralteten Werte zeigt
    if collector_pid; then
        kill "$_cp" 2>/dev/null
        _i=0
        while [ "$_i" -lt 3 ] && kill -0 "$_cp" 2>/dev/null; do
            sleep 1
            _i=$((_i + 1))
        done
        kill -0 "$_cp" 2>/dev/null && kill -9 "$_cp" 2>/dev/null
        log "Sammler beendet (PID $_cp)"
    fi
    rm -f "$COLLECT_PID" "$STATUS_JSON" "$WEB_DIR"/.status.json.* 2>/dev/null
}

# ---------- mDNS (Avahi der WD-Firmware) ----------

avahi_reload() {
    if command -v avahi-daemon >/dev/null 2>&1 && avahi-daemon -r >/dev/null 2>&1; then
        return 0
    fi
    _ap=$(pidof avahi-daemon 2>/dev/null)
    [ -n "$_ap" ] && kill -HUP $_ap 2>/dev/null
    return 0
}

avahi_publish() {
    # Dienst _nas-owl._tcp ankuendigen (Port 80, Pfad zu status.json); nur im RAM, bei jedem Start neu
    if [ ! -d "$AVAHI_DIR" ]; then
        log "Hinweis: $AVAHI_DIR fehlt - keine mDNS-Ankuendigung (in Home Assistant die IP eingeben)"
        return 0
    fi
    _aid=
    read -r _aid 2>/dev/null < "$RUN/id"
    case $_aid in *[!0-9a-f-]*) _aid= ;; esac
    _aver=$(app_version)
    if printf '%s\n' \
        '<?xml version="1.0" standalone="no"?>' \
        '<!DOCTYPE service-group SYSTEM "avahi-service.dtd">' \
        '<!-- NAS Owl (nas_owl): angelegt von start.sh, liegt nur im RAM -->' \
        '<service-group>' \
        '  <name replace-wildcards="yes">NAS Owl %h</name>' \
        '  <service>' \
        "    <type>$MDNS_TYPE</type>" \
        '    <port>80</port>' \
        "    <txt-record>path=/$APP/status.json</txt-record>" \
        "    <txt-record>id=$_aid</txt-record>" \
        "    <txt-record>version=$_aver</txt-record>" \
        '    <txt-record>schema=1</txt-record>' \
        '  </service>' \
        '</service-group>' 2>/dev/null > "$AVAHI_FILE.tmp.$$" &&
        mv -f "$AVAHI_FILE.tmp.$$" "$AVAHI_FILE" 2>/dev/null; then
        avahi_reload
        log "mDNS: $MDNS_TYPE angekuendigt ($AVAHI_FILE)"
    else
        rm -f "$AVAHI_FILE.tmp.$$" 2>/dev/null
        log "WARNUNG: mDNS: $AVAHI_FILE nicht schreibbar - keine Ankuendigung"
    fi
    return 0
}

avahi_withdraw() {
    if [ -f "$AVAHI_FILE" ]; then
        rm -f "$AVAHI_FILE" 2>/dev/null
        avahi_reload
        log "mDNS: Ankuendigung entfernt"
    fi
    rm -f "$AVAHI_FILE".tmp.* 2>/dev/null
    return 0
}

# ---------- SMART-Sniffer-Agent (optional) ----------

agent_start() {
    # nur wenn beim Start festgelegt ($AGENT_ON); der Aufrufer haelt die Sperre
    [ -f "$AGENT_ON" ] || return 0
    _pids=$(agent_pids)
    if [ -n "$_pids" ]; then
        log "Agent laeuft bereits (PID $_pids) - kein zweiter Start"
        return 0
    fi
    if ! cd "$AGENT_DIR" 2>/dev/null; then
        log "FEHLER: cd $AGENT_DIR fehlgeschlagen - Agent nicht gestartet"
        return 1
    fi
    [ -f "$AGENT_LOG" ] && mv -f "$AGENT_LOG" "$AGENT_LOG.1" 2>/dev/null
    # Ausgabe in den RAM (>> = O_APPEND, damit der Sammler die Datei kuerzen kann)
    nohup ./"$AGENT_BIN" --config ./config.yaml </dev/null >>"$AGENT_LOG" 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- &
    cd / 2>/dev/null
    sleep 5
    _pids=$(agent_pids)
    if [ -n "$_pids" ]; then
        log "Agent gestartet (PID $_pids)"
        return 0
    fi
    log "FEHLER: Agent laeuft 5 s nach dem Start nicht - siehe $AGENT_LOG"
    return 1
}

agent_stop() {
    [ -f "$AGENT_ON" ] || return 0
    _pids=$(agent_pids)
    if [ -z "$_pids" ]; then
        log "Agent laeuft nicht"
        return 0
    fi
    log "beende Agent (PID $_pids)"
    kill $_pids 2>/dev/null
    _i=0
    while [ "$_i" -lt 15 ] && [ -n "$(agent_pids)" ]; do
        sleep 1
        _i=$((_i + 1))
    done
    _pids=$(agent_pids)
    if [ -n "$_pids" ]; then
        kill -9 $_pids 2>/dev/null
        log "Agent nach 15 s hart beendet (PID $_pids)"
    else
        log "Agent beendet"
    fi
    return 0
}

trim_agent_log() {
    # Agent-Ausgabe im RAM begrenzen: letzte 64 KB nach agent.log.1, dann kuerzen
    [ -f "$AGENT_LOG" ] || return 0
    _sz=$(wc -c < "$AGENT_LOG" 2>/dev/null)
    _sz=${_sz##* }
    case $_sz in ''|*[!0-9]*) return 0 ;; esac
    [ "$_sz" -gt "$AGENT_LOG_MAX" ] || return 0
    tail -c 65536 "$AGENT_LOG" > "$AGENT_LOG.1" 2>/dev/null
    : > "$AGENT_LOG"
    return 0
}
