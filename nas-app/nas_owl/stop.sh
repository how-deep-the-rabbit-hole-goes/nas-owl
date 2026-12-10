#!/bin/sh
# nas_owl/stop.sh - beendet Sammler und (falls von der App gestartet) den SMART-Sniffer-Agenten.
# Aufrufe: App ausschalten, deinstallieren, herunterfahren, und beim Booten vor start.sh.
# Es gilt immer die letzte Anforderung: Kam nach diesem Stopp schon ein neuer Start, bleibt alles an.
# SPDX-License-Identifier: MIT

trap '' HUP                             # BusyBox ash setzt SIGHUP beim Start zurueck - nohup allein schuetzt nicht
APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"
cd / 2>/dev/null

log "aufgerufen ($*)"
if ! run_dir; then
    log "WARNUNG: $RUN ist kein eigener Ordner (Symlink oder fremd) - stoppe ohne Sperre"
elif ! true 2>/dev/null > "$STOPFLAG"; then  # gewuenschter Zustand: AUS (wartende Starts brechen ab)
    log "WARNUNG: Stopp-Marke $STOPFLAG nicht anlegbar - stoppe ohne Sperre"
else
    trap 'release_lock' EXIT            # gibt beim Ende nur die eigene Sperre frei
    trap 'exit 1' INT TERM
    waited=0
    until take_lock; do
        if [ "$waited" -ge "$STOP_LOCK_WAIT" ]; then
            log "WARNUNG: Sperre $LOCK bleibt belegt (nach $STOP_LOCK_WAIT s) - stoppe trotzdem"
            break
        fi
        [ "$waited" -eq 0 ] && log "warte auf laufenden Start oder Stopp"
        sleep 1
        waited=$((waited + 1))
    done
    if [ ! -f "$STOPFLAG" ]; then
        log "inzwischen neuer Start angefordert - bleibt an"
        exit 0
    fi
fi
collector_stop                          # Sammler beenden, status.json entfernen
avahi_withdraw
agent_stop                              # nur, wenn die App den Agenten verwaltet ($AGENT_ON)
exit 0
