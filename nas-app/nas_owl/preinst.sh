#!/bin/sh
# nas_owl/preinst.sh - vor einer Neuinstallation. Nichts zu sichern: die Geraete-ID liegt
# ausserhalb der App in .nas_owl auf dem Datenvolume.
# SPDX-License-Identifier: MIT
echo "$(date '+%Y-%m-%d %H:%M:%S') nas_owl/preinst.sh aufgerufen ($*)" >> "${NASOWL_TEST_ROOT:-}/tmp/debug_apkg"
exit 0
