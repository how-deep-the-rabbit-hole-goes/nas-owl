#!/bin/sh
# nas_owl/remove.sh - loescht nur den App-Ordner .../Nas_Prog/nas_owl
# ($1 laut WD-SDK; ohne Argument der Ordner dieses Skripts).
# Die Geraete-ID in .nas_owl und der Agent in .smartha bleiben: nach einer Neuinstallation
# erkennt Home Assistant dieselbe NAS wieder.
# SPDX-License-Identifier: MIT

APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"

log "aufgerufen ($*)"
rm -f "$LAUNCH_OUT"         # Stopp-Marke bleibt (RAM): ein evtl. noch wartender Start bricht ab
target=${1:-$APPDIR}
target=${target%/}
case "$target" in
    */Nas_Prog/nas_owl)
        cd / 2>/dev/null
        rm -rf "$target"
        ;;
    *)
        log "unerwarteter Pfad '$target' - nichts geloescht"
        ;;
esac
exit 0
