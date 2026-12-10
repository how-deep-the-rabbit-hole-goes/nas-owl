#!/bin/bash
# Laeuft im Container debian:bullseye (linux/amd64): baut das WD-App-Paket "nas_owl" mit mksapkg-OS5.
# Aufruf nur ueber build.sh. Laedt libxml2 und openssl per apt (archive.debian.org).
# SPDX-License-Identifier: MIT
set -euo pipefail
: "${MODEL:?}" "${VERSION:?}"
printf 'deb http://archive.debian.org/debian bullseye main\ndeb http://archive.debian.org/debian-security bullseye-security main\n' > /etc/apt/sources.list
rm -f /etc/apt/sources.list.d/*
apt-get update
apt-get install -y --no-install-recommends libxml2 openssl
install -m 755 /work/tool/mksapkg-OS5 /usr/local/bin/mksapkg-OS5
rm -rf /tmp/stage && mkdir -p /tmp/stage
cp -R /work/nas_owl /tmp/stage/nas_owl
cd /tmp/stage/nas_owl
find . \( -name '._*' -o -name '.DS_Store' \) -delete
find . -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +
chmod 755 ./*.sh apkg.rc
chown -R 0:0 .
mksapkg-OS5 -E -s -m "$MODEL"
ls -l /tmp/stage
cp /tmp/stage/"${MODEL}"_nas_owl_"${VERSION}".bin* /work/out.bin
echo "Fertig: ${MODEL}_nas_owl_${VERSION}.bin"
