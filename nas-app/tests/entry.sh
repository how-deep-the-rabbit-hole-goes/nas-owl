#!/bin/bash
# Laeuft im Wegwerf-Container debian:bullseye (linux/amd64) OHNE Netz:
# BusyBox 1.30.1 aus dem Zwischenspeicher installieren (/deb), /bin/sh = BusyBox, BusyBox-Werkzeuge vorn
# im Suchpfad der App (wie auf dem NAS), awk ENTFERNEN (auf dem NAS gibt es keins), Ersatzprogramme fuer
# df, smartctl und avahi-daemon anlegen, dann alle Tests zweimal: mit setsid und ohne setsid (wie auf dem NAS).
# SPDX-License-Identifier: MIT
set -eu
dpkg -i /deb/busybox_*.deb >/dev/null 2>&1
dpkg-query -W -f='Paket: ${Package} ${Version} (offline aus dem Zwischenspeicher)\n' busybox
mkdir -p /bb && /bin/busybox --install -s /bb
/bin/busybox --install -s /usr/local/sbin
ln -sf /bin/busybox /bin/sh
busybox | head -1

# awk entfernen und eine Falle aufstellen: jeder Aufruf wird protokolliert und scheitert
rm -f /bb/awk /usr/local/sbin/awk /usr/bin/awk /usr/bin/mawk /usr/bin/gawk /etc/alternatives/awk
cat > /usr/local/sbin/awk <<'EOF'
#!/bin/sh
echo "awk aufgerufen: $*" >> /out/awk-aufrufe.txt
exit 127
EOF
chmod 755 /usr/local/sbin/awk

# df-Ersatz: Werte aus $NASOWL_TEST_ROOT/df.txt ("<mountpunkt> <groesse> <belegt> <frei>"), Ausgabe wie df -P -k
rm -f /usr/local/sbin/df
cat > /usr/local/sbin/df <<'EOF'
#!/bin/sh
p=
for a do p=$a; done
r=${NASOWL_TEST_ROOT:-}
mp=${p#"$r"}
echo "Filesystem           1024-blocks    Used Available Capacity Mounted on"
if [ -n "$r" ] && [ -f "$r/df.txt" ]; then
    while read -r m s u f; do
        if [ "$m" = "$mp" ]; then
            echo "/dev/test $s $u $f 33% $p"
            exit 0
        fi
    done < "$r/df.txt"
fi
exit 1
EOF
chmod 755 /usr/local/sbin/df

# smartctl-Ersatz: Ausgabe aus $NASOWL_TEST_ROOT/smartctl/<platte>.out, Status aus <platte>.rc; Aufrufe protokollieren
cat > /usr/local/sbin/smartctl <<'EOF'
#!/bin/sh
r=${NASOWL_TEST_ROOT:-}
dev=
for a do dev=$a; done
d=${dev##*/}
echo "$*" >> "$r/smartctl.calls"
[ -f "$r/smartctl/$d.out" ] && cat "$r/smartctl/$d.out"
rc=0
[ -f "$r/smartctl/$d.rc" ] && read -r rc < "$r/smartctl/$d.rc"
exit "$rc"
EOF
chmod 755 /usr/local/sbin/smartctl

# avahi-daemon-Ersatz: nur "-r" (Dienste neu laden) protokollieren
cat > /usr/local/sbin/avahi-daemon <<'EOF'
#!/bin/sh
echo "avahi-daemon $*" >> "${NASOWL_TEST_ROOT:-}/avahi.calls"
exit 0
EOF
chmod 755 /usr/local/sbin/avahi-daemon

SP_PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
echo "Suchpfad der App: sh=$(readlink -f /bin/sh) pidof=$(readlink -f "$(PATH=$SP_PATH command -v pidof)") df=$(PATH=$SP_PATH command -v df) awk=$(PATH=$SP_PATH command -v awk) sha256sum=$(readlink -f "$(PATH=$SP_PATH command -v sha256sum)") tail=$(readlink -f "$(PATH=$SP_PATH command -v tail)")"
: > /out/awk-aufrufe.txt

rc=0
echo "===== Lauf 1: mit setsid"
mkdir -p /out/lauf1
W=/work/l1 JOUT=/out/lauf1 TEILE=${TEILE:-VGSL} sh /h/tests/run_tests.sh || rc=1
echo "===== Lauf 2: ohne setsid (wie auf dem NAS)"
rm -f /usr/local/sbin/setsid /bb/setsid /usr/bin/setsid /bin/setsid /sbin/setsid /usr/sbin/setsid
mkdir -p /out/lauf2
W=/work/l2 JOUT=/out/lauf2 TEILE=${TEILE:-VGSL} sh /h/tests/run_tests.sh || rc=1
echo "===== awk-Aufrufe insgesamt: $(wc -l < /out/awk-aufrufe.txt)"
if [ -s /out/awk-aufrufe.txt ]; then
    cat /out/awk-aufrufe.txt
    rc=1
fi
echo "===== Ende (rc=$rc)"
exit $rc
