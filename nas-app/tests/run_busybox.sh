#!/bin/sh
# Fuehrt die Shell-Tests der NAS-App unter echtem BusyBox 1.30.1 (gleiche Version wie auf dem NAS) aus:
# Wegwerf-Container debian:bullseye (linux/amd64), OHNE Netz, awk entfernt.
# Braucht: Docker, das Image debian:bullseye und .cache/deb/busybox_1.30.1-6+deb11u1_amd64.deb.
# Ergebnis: .cache/test-out/busybox/ergebnis.txt (Exit-Status 0 = alles OK)
# SPDX-License-Identifier: MIT
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PROJ=$(cd "$HERE/../.." && pwd)
DOCKER=${DOCKER:-docker}
command -v "$DOCKER" >/dev/null 2>&1 || DOCKER=$HOME/.docker/bin/docker
OUT=${OUT:-$PROJ/.cache/test-out/busybox}
rm -rf "$OUT"
mkdir -p "$OUT"
set +e
"$DOCKER" run --rm --init --network none --platform linux/amd64 -e TEILE="${TEILE:-VGSL}" \
    -v "$PROJ/nas-app":/h:ro -v "$PROJ/tests/fixtures":/fx:ro -v "$PROJ/.cache/deb":/deb:ro -v "$OUT":/out \
    debian:bullseye bash /h/tests/entry.sh > "$OUT/ergebnis.txt" 2>&1
rc=$?
set -e
grep -E '^(Paket|BusyBox|Suchpfad|=====|ERGEBNIS)|FEHLER:' "$OUT/ergebnis.txt" || true
echo "Volles Protokoll: $OUT/ergebnis.txt"
exit $rc
