#!/bin/sh
# nas_owl/before_apkg.sh - liefern die OS5-Community-Apps mit ("DO NOT REMOVE"),
# im WD-SDK nicht beschrieben. Nichts zu tun, nur protokollieren.
# SPDX-License-Identifier: MIT
echo "$(date '+%Y-%m-%d %H:%M:%S') nas_owl/before_apkg.sh aufgerufen ($*)" >> "${NASOWL_TEST_ROOT:-}/tmp/debug_apkg"
exit 0
