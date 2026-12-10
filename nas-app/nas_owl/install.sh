#!/bin/sh
# nas_owl/install.sh - vom WD-App-Server bei der Installation aufgerufen:
#   $1 = entpacktes Paket (.../Nas_Prog/_install/nas_owl)
#   $2 = Ordner der Apps (.../Nas_Prog); laut WD-SDK evtl. der Zielordner .../Nas_Prog/nas_owl
# SPDX-License-Identifier: MIT
echo "$(date '+%Y-%m-%d %H:%M:%S') nas_owl/install.sh aufgerufen ($*)" >> "${NASOWL_TEST_ROOT:-}/tmp/debug_apkg"
src=${1%/}
dest=${2%/}
[ -n "$src" ] && [ -f "$src/apkg.rc" ] || exit 1
case "$dest" in
    */Nas_Prog)        dest=$dest/nas_owl ;;
    */Nas_Prog/nas_owl) ;;
    *)                 exit 1 ;;
esac
[ "$src" = "$dest" ] && exit 0
rm -rf "$dest"
mv -f "$src" "$dest"
