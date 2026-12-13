#!/bin/sh
# nas_owl/init.sh - nach der Installation und bei jedem Booten: Ordner fuer status.json anlegen und
# Seite und Icon fuers Dashboard verlinken (alles im RAM), unter /var/www/nas_owl (laut WD-SDK,
# ohne Anmeldung erreichbar) und /var/www/apps/nas_owl (OS5-Apps mit eingebetteter Seite).
# SPDX-License-Identifier: MIT

APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"

log "aufgerufen ($*)"
for d in $WEB_DIRS; do
    mkdir -p "$d" && ln -sf "$APPDIR/web/index.html" "$APPDIR/web/nas_owl.png" "$d"/
done
# Einstellungen speichern geht nur hinter der Dashboard-Anmeldung, nie unter dem offenen /nas_owl
[ -d "$APPS_DIR" ] && ln -sf "$APPDIR/web/settings.php" "$APPS_DIR"/
exit 0
