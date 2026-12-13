#!/bin/sh
# nas_owl/start.sh - startet den Sammler (status.json fuer Home Assistant), kuendigt ihn per mDNS an und
# startet - falls eingerichtet - den SMART-Sniffer-Agenten.
# Der WD-App-Server ruft es nach der Installation, beim Einschalten der App und beim Booten auf.
# Gewartet wird in einem Hintergrundprozess, damit App-Server und Dashboard nicht blockieren.
# Es gilt immer die letzte Anforderung (Start oder Stopp).
# SPDX-License-Identifier: MIT

trap '' HUP                             # BusyBox ash setzt SIGHUP beim Start zurueck - nohup allein schuetzt nicht
APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"

if [ "$1" != "--launch" ]; then
    log "aufgerufen ($*)"
    if ! run_dir; then
        log "FEHLER: $RUN ist kein eigener Ordner (Symlink oder fremd) - kein Start"
        exit 1
    fi
    rm -f "$STOPFLAG"                   # gewuenschter Zustand: EIN
    SETSID=
    command -v setsid >/dev/null 2>&1 && SETSID=setsid
    nohup $SETSID /bin/sh "$APPDIR/start.sh" --launch </dev/null >>"$LAUNCH_OUT" 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- &
    exit 0
fi

# ---------- ab hier Hintergrundprozess ----------
cd / 2>/dev/null

stop_requested() {
    if [ -f "$STOPFLAG" ]; then
        log "Stopp angefordert - Start abgebrochen"
        return 0
    fi
    return 1
}

# 1) warten, bis das Datenvolume eingehaengt ist (Geraete-ID, Agent)
waited=0
until vol_mounted; do
    stop_requested && exit 0
    if [ "$waited" -ge "$MOUNT_WAIT" ]; then
        log "FEHLER: $VOL nach $MOUNT_WAIT s nicht eingehaengt - kein Start"
        exit 1
    fi
    [ "$waited" -eq 0 ] && log "warte auf $VOL"
    sleep 5
    waited=$((waited + 5))
done

# 2) festlegen, was laeuft (liest die Schalter-Dateien auf dem Volume nur hier)
decide_features

# 3) fuer den Agenten kurz auf das Netzwerk warten (Default-Route), danach trotzdem starten
if [ -f "$AGENT_ON" ]; then
    waited=0
    until net_ready; do
        stop_requested && exit 0
        if [ "$waited" -ge "$NET_WAIT" ]; then
            log "WARNUNG: nach $NET_WAIT s keine Default-Route - starte trotzdem"
            break
        fi
        [ "$waited" -eq 0 ] && log "warte auf Netzwerk (Default-Route)"
        sleep 5
        waited=$((waited + 5))
    done
fi

# 4) Sperre nehmen; ein laufender Start oder Stopp wird abgewartet
trap 'release_lock' EXIT                # gibt beim Ende nur die eigene Sperre frei
trap 'exit 1' INT TERM
waited=0
until take_lock; do
    stop_requested && exit 0
    if [ "$waited" -ge "$LOCK_WAIT" ]; then
        log "FEHLER: Sperre $LOCK bleibt belegt (nach $LOCK_WAIT s) - kein Start"
        exit 1
    fi
    [ "$waited" -eq 0 ] && log "warte auf laufenden Start oder Stopp"
    sleep 1
    waited=$((waited + 1))
done
stop_requested && exit 0

# 5) Geraete-ID, Sammler, mDNS, Agent
ensure_id
collector_start
if [ "$MDNS" = 1 ]; then
    avahi_publish
else
    avahi_withdraw                      # Einstellung der NAS-Seite: nicht im Netz ankuendigen
    log "mDNS aus (Einstellung)"
fi
if [ -f "$AGENT_ON" ] && agent_start; then
    collector_refresh                   # der erste status.json entstand vor dem Agentstart ("running":false)
fi
exit 0
