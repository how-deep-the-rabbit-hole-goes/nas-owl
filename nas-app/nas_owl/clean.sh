#!/bin/sh
# nas_owl/clean.sh - macht init.sh rueckgaengig (vor Deinstallation, Neuinstallation und beim Herunterfahren).
# Entfernt nur die eigenen Links, status.json und die mDNS-Datei, danach die leeren Ordner.
# SPDX-License-Identifier: MIT

APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"

log "aufgerufen ($*)"
for d in $WEB_DIRS; do
    for f in "$APPDIR"/web/*; do
        rm -f "$d/${f##*/}"
    done
    rm -f "$d/status.json" "$d"/.status.json.* 2>/dev/null   # vom Sammler (nur im RAM)
    rmdir "$d" 2>/dev/null
done
avahi_withdraw
exit 0
