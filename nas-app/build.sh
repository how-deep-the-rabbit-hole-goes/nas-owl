#!/bin/sh
# Baut die NAS-App (.bin) mit WDs mksapkg-OS5 in einem Wegwerf-Container debian:bullseye (linux/amd64).
#
#   MKSAPKG=/pfad/zu/mksapkg-OS5 sh nas-app/build.sh                    (Modell MyCloudEX2Ultra)
#   MODEL=WDMyCloudEX4100 MKSAPKG=... sh nas-app/build.sh                (andere OS5-Modelle, ungetestet)
#
# - mksapkg-OS5 gehoert WD und liegt NICHT im Projekt (Lizenz ungeklaert). Pfad per MKSAPKG angeben.
#   Die bekannte Pruefsumme wird verglichen (MKSAPKG_SHA256 ueberschreibt sie).
# - ACHTUNG Download: Der Container laedt libxml2 und openssl per apt von archive.debian.org
#   (zusammen ca. 12 MB).
# - Ergebnis: nas-app/dist/<MODEL>_nas_owl_<version>.bin und .sha256
# SPDX-License-Identifier: MIT
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=${MODEL:-MyCloudEX2Ultra}
MKSAPKG=${MKSAPKG:?MKSAPKG=<Pfad zu mksapkg-OS5> setzen}
EXPECTED=${MKSAPKG_SHA256:-62340b1d0eb0433fffa7ceb1a5b6d4886e69b93e6e60297b2f984f5f3557e67a}
DOCKER=${DOCKER:-docker}
command -v "$DOCKER" >/dev/null 2>&1 || DOCKER=$HOME/.docker/bin/docker

[ -f "$MKSAPKG" ] || { echo "mksapkg-OS5 nicht gefunden: $MKSAPKG" >&2; exit 1; }
have=$(shasum -a 256 "$MKSAPKG" 2>/dev/null || sha256sum "$MKSAPKG")
have=${have%% *}
if [ "$have" != "$EXPECTED" ]; then
    echo "Pruefsumme von mksapkg-OS5 weicht ab: $have (erwartet $EXPECTED)" >&2
    exit 1
fi
VERSION=$(sed -n 's/^Version:[[:space:]]*//p' "$HERE/nas_owl/apkg.rc")
case $VERSION in ''|*[!0-9.]*) echo "Version in apkg.rc ungueltig" >&2; exit 1 ;; esac

STAGE=$(mktemp -d "${TMPDIR:-/tmp}/nas_owl_build.XXXXXX")
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/tool"
cp -R "$HERE/nas_owl" "$STAGE/nas_owl"
cp "$MKSAPKG" "$STAGE/tool/mksapkg-OS5"
cp "$HERE/build-in-docker.sh" "$STAGE/build-in-docker.sh"
mkdir -p "$HERE/dist"

"$DOCKER" run --rm --platform linux/amd64 -e MODEL="$MODEL" -e VERSION="$VERSION" \
    -v "$STAGE":/work debian:bullseye bash /work/build-in-docker.sh

OUT="$HERE/dist/${MODEL}_nas_owl_${VERSION}.bin"
cp "$STAGE/out.bin" "$OUT"
( cd "$HERE/dist" && { shasum -a 256 "${OUT##*/}" 2>/dev/null || sha256sum "${OUT##*/}"; } > "${OUT##*/}.sha256" )
ls -l "$OUT"
cat "$OUT.sha256"
