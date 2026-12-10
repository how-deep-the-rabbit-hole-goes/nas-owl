#!/bin/sh
# tools/deploy_ha.sh - installs the nas_owl integration from a git tag over SSH on Home Assistant OS.
# For development and test installs; regular users install through HACS.
#
#   HA_SSH=<user>@<ha-host> HA_SSH_KEY=<key> sh tools/deploy_ha.sh v2.0.0 [--restart] [--dry-run]
#
# Steps: check the tag -> back up the installed version -> swap the folder for the one from the tag -> "ha core check"
#        -> with --restart: "ha core restart". Without --restart Home Assistant keeps running untouched.
# Backup: $HA_BACKUP_DIR/custom_components/nas_owl-<installed version> (default: $HA_CONFIG/nas_owl_backup/<YYYYMMDD>-nas-owl).
# HA_CONFIG: configuration folder on the Home Assistant host (default /homeassistant).
# Prints no credentials. The SSH user needs sudo without a password (add-on "Advanced SSH & Web Terminal").
# SPDX-License-Identifier: MIT
set -eu

TAG=${1:-}
shift || true
RESTART=
DRY=
for arg in "$@"; do
    case $arg in
        --restart) RESTART=1 ;;
        --dry-run) DRY=1 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done
if [ -z "$TAG" ]; then
    echo "usage: HA_SSH=user@host HA_SSH_KEY=key sh tools/deploy_ha.sh <tag> [--restart] [--dry-run]" >&2
    exit 2
fi

cd "$(dirname "$0")/.."
git rev-parse --verify --quiet "$TAG^{commit}" >/dev/null || { echo "tag $TAG not found (git fetch --tags?)" >&2; exit 1; }
VERSION=$(git show "$TAG:custom_components/nas_owl/manifest.json" | sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p')
case $TAG in
    "v$VERSION"|"$VERSION") ;;
    *) echo "tag $TAG does not match version $VERSION in the manifest" >&2; exit 1 ;;
esac
FILES=$(git ls-tree -r --name-only "$TAG" custom_components/nas_owl | wc -l | tr -d ' ')
echo "tag $TAG: integration $VERSION, $FILES files"

if [ -n "$DRY" ]; then
    echo "dry run: nothing copied, nothing restarted."
    exit 0
fi

: "${HA_SSH:?HA_SSH fehlt, z. B. root@homeassistant.local}"
HA_CONFIG=${HA_CONFIG:-/homeassistant}
BACKUP_DIR=${HA_BACKUP_DIR:-$HA_CONFIG/nas_owl_backup/$(date +%Y%m%d)-nas-owl}
for p in "$HA_CONFIG" "$BACKUP_DIR"; do
    case $p in /*) ;; *) echo "path must be absolute: $p" >&2; exit 2 ;; esac
    case $p in *[!A-Za-z0-9/._-]*) echo "path contains characters that are not allowed: $p" >&2; exit 2 ;; esac
done
set -- -o BatchMode=yes -o ConnectTimeout=10
[ -n "${HA_SSH_KEY:-}" ] && set -- "$@" -i "$HA_SSH_KEY"

# 1) Back up the installed version, if any (an existing backup of the same version is kept)
# (the paths were checked for harmless characters above and are passed to the remote script as arguments)
ssh "$@" "$HA_SSH" "sudo sh -s -- '$HA_CONFIG' '$BACKUP_DIR'" <<'EOF'
set -e
B=$2
cd "$1/custom_components"
if [ -f nas_owl/manifest.json ]; then
    old=$(sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p' nas_owl/manifest.json)
    mkdir -p "$B/custom_components"
    if [ ! -e "$B/custom_components/nas_owl-$old" ]; then
        cp -a nas_owl "$B/custom_components/nas_owl-$old"
    fi
    echo "backup: $B/custom_components/nas_owl-$old"
else
    echo "not installed yet"
fi
EOF

# 2) Swap: unpack completely first, then rename
# (the archive comes through standard input, so the script is passed as an argument of sh -c)
git archive --prefix=nas_owl_neu/ "$TAG:custom_components/nas_owl" | ssh "$@" "$HA_SSH" "sudo sh -c 'set -e; cd \"\$1/custom_components\"; rm -rf nas_owl_neu nas_owl.alt; tar -xf -; test -f nas_owl_neu/manifest.json; if [ -d nas_owl ]; then mv nas_owl nas_owl.alt; fi; mv nas_owl_neu nas_owl; rm -rf nas_owl.alt' _ '$HA_CONFIG'"
ssh "$@" "$HA_SSH" "sed -n 's/^ *\"version\": *\"\\([^\"]*\\)\".*/installed: \\1/p' '$HA_CONFIG/custom_components/nas_owl/manifest.json'"

# 3) Configuration check, 4) restart only on request
ssh "$@" "$HA_SSH" "bash -lc 'ha core check'"
if [ -n "$RESTART" ]; then
    echo "restarting Home Assistant: $(date +%H:%M:%S)"
    ssh "$@" "$HA_SSH" "bash -lc 'ha core restart'"
else
    echo "No restart. The new version takes effect after the next restart of Home Assistant."
fi
