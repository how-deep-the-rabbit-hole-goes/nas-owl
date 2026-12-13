#!/bin/sh
# Tests der NAS-App NAS Owl (nas_owl) unter BusyBox sh, ohne awk. Wird von entry.sh im Container aufgerufen.
#   G  Sammler gegen alle md-Fixtures: Ausgabe = tests/fixtures/md/<fall>/expected.json (generated_at genullt)
#   S  eigene Plattenwerte: smartctl nur nach fremden Zugriffen, hoechstens alle 30 min, immer -n standby
#   L  Lebenszyklus: Start, Stopp, Sperre, Agent-Autostart, mDNS, ID, nur RAM-Schreibzugriffe
# SPDX-License-Identifier: MIT

PKG=/h/nas_owl
FX=/fx/md
SMX=/fx/smartctl
DUM=/h/tests/dummies
W=${W:-/work}
JOUT=${JOUT:-/out}
UUID0=0f1e2d3c-4b5a-4987-8a6b-5c4d3e2f1a00
UUID1=11111111-2222-4333-8444-555555555555
UUID2=99999999-8888-4777-8666-555555555555
PASS=0
FAIL=0
export NASOWL_INTERVAL_IDLE=2 NASOWL_INTERVAL_SYNC=1
mkdir -p "$W" "$JOUT"
TEILE=${TEILE:-VGSL}
want() { case $TEILE in *"$1"*) return 0 ;; esac; return 1; }

ok()    { PASS=$((PASS + 1)); echo "  OK:     $1"; }
bad()   { FAIL=$((FAIL + 1)); echo "  FEHLER: $1"; }
check() { _d=$1; shift; if "$@"; then ok "$_d"; else bad "$_d"; fi; }
has()   { grep -qF -- "$2" "$1" 2>/dev/null; }
hasnt() { ! grep -qF -- "$2" "$1" 2>/dev/null; }
eq()    { [ "$1" = "$2" ]; }
waitfor() {
    # waitfor <sekunden> <befehl...>: bis zu <sekunden> warten, bis der Befehl gelingt
    _t=$1
    shift
    _i=0
    while [ "$_i" -lt "$_t" ]; do
        "$@" && return 0
        sleep 1
        _i=$((_i + 1))
    done
    "$@"
}
count_procs() {
    # $1 = Text in der Befehlszeile -> Anzahl laufender Prozesse
    _n=0
    for _p in /proc/[0-9]*; do
        _c=$(tr '\000' ' ' < "$_p/cmdline" 2>/dev/null)
        case $_c in *"$1"*) _n=$((_n + 1)) ;; esac
    done
    echo "$_n"
}
n_collectors() { count_procs "$RUND/bin/collect.sh --loop"; }
n_agents() { set -- $(pidof smartha-agent-linux-arm 2>/dev/null); echo $#; }
gen_of() { sed -n 's/.*"generated_at":\([0-9]*\).*/\1/p' "$1" 2>/dev/null; }
cleanup_procs() {
    for _p in /proc/[0-9]*; do
        _c=$(tr '\000' ' ' < "$_p/cmdline" 2>/dev/null)
        case $_c in *"$W/"*) kill -9 "${_p#/proc/}" 2>/dev/null ;; esac
    done
    for _p in $(pidof smartha-agent-linux-arm 2>/dev/null); do kill -9 "$_p" 2>/dev/null; done
    sleep 1
}
mkenv() {
    # nachgebildete NAS unter $W/e/<name>: App in Nas_Prog, Layout der EX2 Ultra (Fixture 10)
    cleanup_procs
    R=$W/e/$1
    rm -rf "$R"
    mkdir -p "$R/mnt/HD/HD_a2/Nas_Prog" "$R/proc/net" "$R/proc/sys/kernel/random" "$R/tmp" \
        "$R/var/www/apps" "$R/etc/avahi/services" "$R/usr/local/modules/files"
    cp -R "$PKG" "$R/mnt/HD/HD_a2/Nas_Prog/nas_owl"
    cp -R "$FX/10-ex2ultra/sys" "$R/sys"
    cp "$FX/10-ex2ultra/proc/mdstat" "$FX/10-ex2ultra/proc/swaps" "$R/proc/"
    cp "$FX/10-ex2ultra/df.txt" "$R/df.txt"
    echo "/dev/md1 /mnt/HD/HD_a2 ext4 rw,noatime 0 0" > "$R/proc/mounts"
    printf 'Iface\tDestination\tGateway\tFlags\nlo\t0000007F\t00000000\t0001\negiga0\t00000000\t0101A8C0\t0003\n' > "$R/proc/net/route"
    echo "100.50 200.00" > "$R/proc/uptime"
    echo "aaaa-boot" > "$R/proc/sys/kernel/random/boot_id"
    echo "$UUID1" > "$R/proc/sys/kernel/random/uuid"
    echo "MyCloudEX2Ultra" > "$R/usr/local/modules/files/model"
    NASOWL_TEST_ROOT=$R
    export NASOWL_TEST_ROOT
    A=$R/mnt/HD/HD_a2/Nas_Prog/nas_owl
    VOLD=$R/mnt/HD/HD_a2
    RUND=$R/tmp/nas_owl.d
    WEB=$R/var/www/nas_owl
    ST=$WEB/status.json
}
mkagent() {
    mkdir -p "$VOLD/.smartha"
    cp "$DUM/$1" "$VOLD/.smartha/smartha-agent-linux-arm"
    chmod 755 "$VOLD/.smartha/smartha-agent-linux-arm"
    echo "port: 9099" > "$VOLD/.smartha/config.yaml"
}
is_mode700() { case $(ls -ld "$1" 2>/dev/null) in drwx------*) return 0 ;; esac; return 1; }
rc0_quiet() { [ "$rc" -eq 0 ] && [ ! -s "$1" ]; }
no_new_files() { [ -z "$(find "$1" -newer "$2" 2>/dev/null)" ]; }

if want V; then
echo "V Syntax aller Skripte (BusyBox sh -n)"
for f in "$PKG"/*.sh; do
    check "${f##*/}" sh -n "$f"
done

fi

# ---------------------------------------------------------------------------------------------
if want G; then
echo "G Sammler gegen die md-Fixtures (Vergleich mit expected.json)"
mkdir -p "$JOUT/collect"
for fx in "$FX"/*/; do
    c=${fx%/}
    c=${c##*/}
    R=$W/c/$c
    rm -rf "$R"
    mkdir -p "$R"
    cp -R "$fx". "$R/"
    rm -f "$R/expected.json"
    mkdir -p "$R/proc" "$R/usr/local/modules/files" "$R/tmp/nas_owl.d"
    chmod 700 "$R/tmp/nas_owl.d"
    [ -f "$R/proc/uptime" ] || echo "12345.67 999.00" > "$R/proc/uptime"
    [ -f "$R/usr/local/modules/files/model" ] || echo "MyCloudEX2Ultra" > "$R/usr/local/modules/files/model"
    echo "$UUID0" > "$R/tmp/nas_owl.d/id"
    NASOWL_TEST_ROOT=$R NASOWL_INTERVAL_IDLE=300 NASOWL_INTERVAL_SYNC=60 sh "$PKG/collect.sh" --print > "$JOUT/collect/$c.raw" 2> "$JOUT/collect/$c.err"
    rc=$?
    sed 's/"generated_at":[0-9]*/"generated_at":0/' "$JOUT/collect/$c.raw" > "$JOUT/collect/$c.json"
    check "$c: Status 0, keine Fehlerausgabe" rc0_quiet "$JOUT/collect/$c.err"
    if [ ! -f "$fx/expected.json" ]; then
        bad "$c: expected.json fehlt - Ausgabe liegt in collect/$c.json"
    elif cmp -s "$fx/expected.json" "$JOUT/collect/$c.json"; then
        ok "$c: wie expected.json"
    else
        bad "$c: weicht von expected.json ab"
        diff "$fx/expected.json" "$JOUT/collect/$c.json" | head -n 6
    fi
done

fi

# ---------------------------------------------------------------------------------------------
if want S; then
echo "S Eigene Plattenwerte (smartctl nur nach fremden Zugriffen, hoechstens alle 30 min, -n standby)"
R=$W/s
rm -rf "$R"
mkdir -p "$R"
cp -R "$FX/10-ex2ultra/." "$R/"
rm -f "$R/expected.json"
mkdir -p "$R/tmp/nas_owl.d" "$R/usr/local/modules/files" "$R/smartctl"
chmod 700 "$R/tmp/nas_owl.d"
echo "$UUID0" > "$R/tmp/nas_owl.d/id"
echo "MyCloudEX2Ultra" > "$R/usr/local/modules/files/model"
: > "$R/tmp/nas_owl.d/smart.on"
cp "$SMX/wd40efax-active.txt" "$R/smartctl/sda.out"
cp "$SMX/failing.txt" "$R/smartctl/sdb.out"
echo 24 > "$R/smartctl/sdb.rc"
run_s() { echo "$1.00 1.00" > "$R/proc/uptime"; NASOWL_TEST_ROOT=$R sh "$PKG/collect.sh" --print > "$JOUT/s.$1.json" 2>>"$JOUT/s.err"; }
bump() { read -r _r _rest < "$R/sys/block/$1/stat"; echo "$((_r + $2)) $_rest" > "$R/sys/block/$1/stat"; }
calls() { if [ -f "$R/smartctl.calls" ]; then grep -c -- "/dev/$1" "$R/smartctl.calls"; else echo 0; fi; }
run_s 1000
check "1. Lauf ohne Vorwissen: keine Abfrage" eq "$(calls sd)" 0
check "1. Lauf: Platten sda und sdb gelistet" has "$JOUT/s.1000.json" '"name":"sdb","model":"WDC WD40EFAX-68J"'
check "1. Lauf: zuletzt aktiv unbekannt" has "$JOUT/s.1000.json" '"last_io_uptime_s":null,"smart":null'
run_s 1100
check "2. Lauf ohne Zugriffe: keine Abfrage" eq "$(calls sd)" 0
bump sda 55
run_s 1200
check "nach Zugriffen auf sda: genau eine Abfrage, nur sda" eq "$(calls sda)-$(calls sdb)" "1-0"
check "Aufruf mit -d sat -n standby,3" has "$R/smartctl.calls" "-d sat -n standby,3 -i -H -A /dev/sda"
check "sda: Temperatur 37, PASSED, SMR" has "$JOUT/s.1200.json" '"health":"passed","temperature":37,"power_on_hours":17865,"power_cycle_count":60,"reallocated_sector_count":0,"current_pending_sector_count":0,"reported_uncorrectable_errors":0,"model":"WDC WD40EFAX-68JH4N1","smr":true'
check "sda: zuletzt aktiv = 1200" has "$JOUT/s.1200.json" '"last_io_uptime_s":1200,"smart":{"state":"active","checked_uptime_s":1200'
h_sda=$(printf 'nas_owl:%s' WD-WX12D1234567 | sha256sum)
h_sda=${h_sda%% *}
h_sda=${h_sda%"${h_sda#????????????????}"}
check "sda: Seriennummer nur als Hash ($h_sda)" has "$JOUT/s.1200.json" "\"serial_hash\":\"$h_sda\""
check "sda: dazu die letzten 4 Zeichen" has "$JOUT/s.1200.json" "\"serial_hash\":\"$h_sda\",\"serial_tail\":\"4567\""
check "Seriennummer selbst nicht im JSON" hasnt "$JOUT/s.1200.json" "WX12D1234567"
bump sda 7
run_s 1300
check "erneute Zugriffe nach 100 s: keine neue Abfrage" eq "$(calls sda)" 1
check "zuletzt aktiv = 1300, alte Werte bleiben" has "$JOUT/s.1300.json" '"last_io_uptime_s":1300,"smart":{"state":"active","checked_uptime_s":1200'
bump sda 3
run_s 3000
check "nach 1800 s und Zugriffen: zweite Abfrage" eq "$(calls sda)" 2
bump sdb 9
run_s 3100
check "sdb: Abfrage nach Zugriffen" eq "$(calls sdb)" 1
check "sdb: FAILED erkannt (Status 24), Werte gelesen" has "$JOUT/s.3100.json" '"health":"failed","temperature":52,"power_on_hours":24042,"power_cycle_count":null,"reallocated_sector_count":2048,"current_pending_sector_count":8,"reported_uncorrectable_errors":3'
cp "$SMX/standby.txt" "$R/smartctl/sdb.out"
echo 3 > "$R/smartctl/sdb.rc"
bump sdb 2
run_s 5000
check "sdb schlaeft (Status 3): Abfrage, aber alte Werte bleiben" has "$JOUT/s.5000.json" '"health":"failed","temperature":52'
check "Log: Platte schlaeft" has "$R/tmp/nas_owl.d/log" "SMART sdb: Platte schlaeft"
rm -f "$R/tmp/nas_owl.d/smart.on"
bump sda 1
bump sdb 1
n_before=$(grep -c . "$R/smartctl.calls")
run_s 9000
check "eigene Plattenwerte aus: keine Abfrage mehr" eq "$(grep -c . "$R/smartctl.calls")" "$n_before"
check "eigene Plattenwerte aus: smart null, smart_source off" has "$JOUT/s.9000.json" '"smart_source":"off"'
check "keine Fehlerausgabe" [ ! -s "$JOUT/s.err" ]
echo "S2 ohne sha256sum, openssl und python3 (wie auf der WD-Firmware): kein Hash, aber die letzten 4 Zeichen"
mv /usr/local/sbin/sha256sum /usr/local/sbin/sha256sum.weg 2>/dev/null
printf '#!/bin/sh\nexit 127\n' > /usr/local/sbin/sha256sum
chmod 755 /usr/local/sbin/sha256sum
rm -f "$R"/tmp/nas_owl.d/serial.*
run_s 9100
check "sda: serial_hash null, serial_tail 4567" has "$JOUT/s.9100.json" '"name":"sda","model":"WDC WD40EFAX-68J","serial_hash":null,"serial_tail":"4567"'
check "sdb: serial_hash null, serial_tail 4321" has "$JOUT/s.9100.json" '"name":"sdb","model":"WDC WD40EFAX-68J","serial_hash":null,"serial_tail":"4321"'
check "Merkdatei im RAM: '- 4567'" has "$R/tmp/nas_owl.d/serial.sda" "- 4567"
rm -f /usr/local/sbin/sha256sum
mv /usr/local/sbin/sha256sum.weg /usr/local/sbin/sha256sum 2>/dev/null
echo "S3 Einstellung smart_min_age_s (RAM-Kopie): 600 s statt 30 min, ungueltiger Wert = Voreinstellung"
: > "$R/tmp/nas_owl.d/smart.on"
printf 'interval_s=300\nsmart_min_age_s=600\nmdns=1\n' > "$R/tmp/nas_owl.d/settings"
n0=$(calls sda)
bump sda 1
run_s 9200
check "Abfrage nach Zugriffen" eq "$(calls sda)" "$((n0 + 1))"
bump sda 1
run_s 9900
check "700 s spaeter: schon wieder eine Abfrage (Einstellung 600 s)" eq "$(calls sda)" "$((n0 + 2))"
check "status.json nennt die Einstellungen" has "$JOUT/s.9900.json" '"settings":{"interval_s":300,"smart_min_age_s":600,"mdns":true}'
printf 'smart_min_age_s=5\nmdns=1\ninterval_s=600' > "$R/tmp/nas_owl.d/settings"
bump sda 1
run_s 10600
check "ungueltiger Wert uebergangen: 700 s reichen nicht (30 min)" eq "$(calls sda)" "$((n0 + 2))"
check "status.json: smart_min_age_s 1800, letzte Zeile ohne Zeilenende gelesen" has "$JOUT/s.10600.json" '"settings":{"interval_s":600,"smart_min_age_s":1800,"mdns":true}'
rm -f "$R/tmp/nas_owl.d/settings"
check "keine Fehlerausgabe" [ ! -s "$JOUT/s.err" ]

fi

# ---------------------------------------------------------------------------------------------
if want L; then
echo "L1 Start (ohne Agent): status.json, Geraete-ID, mDNS, Links, RAM-Kopie"
mkenv l1
sh "$A/init.sh" "$A"
t0=$(date +%s)
sh "$A/start.sh" "$A"
t1=$(date +%s)
check "start.sh kehrt sofort zurueck ($((t1 - t0)) s)" [ $((t1 - t0)) -le 2 ]
waitfor 15 [ -f "$ST" ]
check "status.json im RAM" [ -f "$ST" ]
check "Geraete-ID einmal auf dem Volume angelegt" has "$VOLD/.nas_owl/id" "$UUID1"
check "ID in status.json" has "$ST" "\"id\":\"$UUID1\",\"model\":\"MyCloudEX2Ultra\""
check "genau 1 Sammler" eq "$(n_collectors)" 1
check "Sammler laeuft aus der RAM-Kopie" [ -f "$RUND/bin/collect.sh" ]
check "Laufzeitordner nur fuer root" is_mode700 "$RUND"
check "mDNS-Datei mit Diensttyp und ID" has "$R/etc/avahi/services/nas_owl.service" "id=$UUID1"
check "mDNS-Datei mit Pfad" has "$R/etc/avahi/services/nas_owl.service" "<type>_nas-owl._tcp</type>"
check "Avahi neu geladen" has "$R/avahi.calls" "avahi-daemon -r"
check "Seite verlinkt (beide Ordner)" [ -L "$WEB/index.html" ]
check "Icon verlinkt (apps)" [ -L "$R/var/www/apps/nas_owl/nas_owl.png" ]
check "settings.php nur hinter der Anmeldung (apps)" [ -L "$R/var/www/apps/nas_owl/settings.php" ]
check "settings.php nicht im offenen Ordner" [ ! -e "$WEB/settings.php" ]
check "status.json: Einstellungen = Voreinstellung" has "$ST" '"settings":{"interval_s":2,"smart_min_age_s":1800,"mdns":true}'
check "eigene Plattenwerte an (smartctl da, kein Agent)" [ -f "$RUND/smart.on" ]
check "smart_source app, Agent aus" has "$ST" '"smart_source":"app","agent":{"autostart":false,"running":false}'
check "Log im RAM" has "$RUND/log" "Sammler gestartet"
check "debug_apkg (WD, RAM)" has "$R/tmp/debug_apkg" "nas_owl/start.sh"

echo "L2 zweiter Start, Sammler laeuft schon"
sh "$A/start.sh" test
sleep 3
check "weiterhin genau 1 Sammler" eq "$(n_collectors)" 1
check "einmal 'Sammler gestartet' im Log" eq "$(grep -c 'Sammler gestartet' "$RUND/log")" 1

echo "L3 Schleife: schreibt neu, liest und schreibt nichts auf dem Volume"
touch "$W/marker.l3"
sleep 1
g1=$(gen_of "$ST")
sleep 4
g2=$(gen_of "$ST")
check "status.json neu geschrieben ($g1 -> $g2)" [ "${g2:-0}" -gt "${g1:-0}" ]
mv "$VOLD" "$VOLD.weg"
sleep 4
g3=$(gen_of "$ST")
check "schreibt weiter, waehrend das Volume weg ist ($g2 -> $g3)" [ "${g3:-0}" -gt "${g2:-0}" ]
mv "$VOLD.weg" "$VOLD"
check "keine neue oder geaenderte Datei auf dem Volume" no_new_files "$VOLD" "$W/marker.l3"

echo "L4 Stopp"
n_av=$(grep -c 'avahi-daemon -r' "$R/avahi.calls")
sh "$A/stop.sh" "$A"
check "Sammler beendet" eq "$(n_collectors)" 0
check "status.json entfernt" [ ! -f "$ST" ]
check "mDNS-Datei entfernt" [ ! -f "$R/etc/avahi/services/nas_owl.service" ]
check "Avahi erneut geladen" eq "$(grep -c 'avahi-daemon -r' "$R/avahi.calls")" "$((n_av + 1))"
check "Stopp-Marke gesetzt" [ -f "$RUND/stop" ]
check "Sperre frei" [ ! -d "$RUND/lock" ]
check "zweites stop.sh harmlos" sh "$A/stop.sh" test

echo "L5 drei Starts gleichzeitig"
mkenv l5
sh "$A/init.sh" "$A"
sh "$A/start.sh" t &
sh "$A/start.sh" t &
sh "$A/start.sh" t &
wait
waitfor 20 [ -f "$ST" ]
sleep 3
check "genau 1 Sammler" eq "$(n_collectors)" 1
check "genau einmal 'Sammler gestartet'" eq "$(grep -c 'Sammler gestartet' "$RUND/log")" 1

echo "L6 EIN-AUS-EIN innerhalb von 2 s"
mkenv l6
sh "$A/init.sh" "$A"
sh "$A/start.sh" t
sleep 1
sh "$A/stop.sh" t
sh "$A/start.sh" t
waitfor 20 [ -f "$ST" ]
sleep 3
check "genau 1 Sammler" eq "$(n_collectors)" 1
check "status.json da" [ -f "$ST" ]

echo "L7 Agent-Autostart (Agent-Dateien in .smartha)"
mkenv l7
mkagent normal
sh "$A/init.sh" "$A"
sh "$A/start.sh" "$A"
waitfor 20 eq "$(n_agents)" 1
check "genau 1 Agent" eq "$(n_agents)" 1
check "Autostart festgelegt" [ -f "$RUND/agent.on" ]
check "eigene Plattenwerte aus (Agent liefert sie)" [ ! -f "$RUND/smart.on" ]
waitfor 10 has "$ST" '"agent":{"autostart":true,"running":true}'
check "status.json: Agent laeuft, smart_source off" has "$ST" '"smart_source":"off","agent":{"autostart":true,"running":true}'
check "Agent-Ausgabe im RAM" has "$RUND/agent.log" "dummy agent gestartet"
check "kein agent.log auf dem Volume" [ ! -e "$VOLD/.smartha/agent.log" ]
check "Log: Agent gestartet" has "$RUND/log" "Agent gestartet (PID"
sh "$A/stop.sh" "$A"
check "Agent beendet" eq "$(n_agents)" 0
check "Log: Agent beendet" has "$RUND/log" "Agent beendet"

echo "L7b Agentstart aktualisiert status.json sofort (Intervall 300 s wie auf der NAS)"
mkenv l7b
mkagent normal
NASOWL_INTERVAL_IDLE=300 sh "$A/start.sh" "$A"
waitfor 20 eq "$(n_agents)" 1
waitfor 15 has "$ST" '"agent":{"autostart":true,"running":true}'
check "status.json zeigt den laufenden Agenten ohne 5 min Wartezeit" has "$ST" '"agent":{"autostart":true,"running":true}'
check "Log: nach dem Agentstart aktualisiert" has "$RUND/log" "status.json nach dem Agentstart aktualisiert"
check "genau 1 Sammler" eq "$(n_collectors)" 1
n_tmp=0
for f in "$(dirname "$ST")"/.status.json.*; do [ -e "$f" ] && n_tmp=$((n_tmp + 1)); done
check "keine Hilfsdatei liegen geblieben" eq "$n_tmp" 0
sh "$A/stop.sh" "$A"
check "Agent beendet" eq "$(n_agents)" 0

echo "L8 Agent laeuft schon (von Hand gestartet)"
mkenv l8
mkagent normal
( cd "$VOLD/.smartha" && ./smartha-agent-linux-arm --config ./config.yaml >/dev/null 2>&1 & )
sleep 1
sh "$A/start.sh" "$A"
waitfor 15 has "$RUND/log" "Agent laeuft bereits"
check "kein zweiter Agent" eq "$(n_agents)" 1
check "Log: laeuft bereits" has "$RUND/log" "Agent laeuft bereits"

echo "L9 Agent-Autostart abgeschaltet (.nas_owl/no-agent-autostart)"
mkenv l9
mkagent normal
mkdir -p "$VOLD/.nas_owl"
: > "$VOLD/.nas_owl/no-agent-autostart"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
sleep 2
check "kein Agent gestartet" eq "$(n_agents)" 0
check "Log: abgeschaltet" has "$RUND/log" "Agent-Autostart abgeschaltet"
check "status.json: autostart false, smart_source off" has "$ST" '"smart_source":"off","agent":{"autostart":false,"running":false}'

echo "L11 Volume kommt spaeter"
mkenv l11
: > "$R/proc/mounts"
NASOWL_MOUNT_WAIT=40 sh "$A/start.sh" "$A"
sleep 3
check "noch kein status.json" [ ! -f "$ST" ]
check "Log: warte auf Volume" has "$RUND/log" "warte auf $VOLD"
echo "/dev/md1 /mnt/HD/HD_a2 ext4 rw,noatime 0 0" > "$R/proc/mounts"
waitfor 15 [ -f "$ST" ]
check "status.json, sobald das Volume da ist" [ -f "$ST" ]

echo "L12 Volume kommt nie"
mkenv l12
: > "$R/proc/mounts"
NASOWL_MOUNT_WAIT=5 sh "$A/start.sh" "$A"
sleep 9
check "kein Sammler" eq "$(n_collectors)" 0
check "Log: FEHLER Volume" has "$RUND/log" "nicht eingehaengt - kein Start"
check "Sperre frei" [ ! -d "$RUND/lock" ]

echo "L13 Sperre aus frueherem Boot"
mkenv l13
mkdir -m 700 "$RUND"
mkdir "$RUND/lock"
printf 'alter-boot 100\n4711\n' > "$RUND/lock/owner"
sh "$A/start.sh" "$A"
waitfor 20 [ -f "$ST" ]
check "Start trotz alter Sperre" [ -f "$ST" ]
check "Log: verwaiste Sperre" has "$RUND/log" "verwaiste Sperre entfernt"

echo "L14 frische Sperre im selben Boot: Start wartet"
mkenv l14
mkdir -m 700 "$RUND"
mkdir "$RUND/lock"
printf 'aaaa-boot 100\n4711\n' > "$RUND/lock/owner"
sh "$A/start.sh" "$A"
sleep 4
check "wartet (noch kein status.json)" [ ! -f "$ST" ]
check "Log: warte" has "$RUND/log" "warte auf laufenden Start oder Stopp"
rm -rf "$RUND/lock"
waitfor 10 [ -f "$ST" ]
check "startet nach Freigabe" [ -f "$ST" ]

echo "L15 init.sh und clean.sh"
mkenv l15
sh "$A/init.sh" "$A"
: > "$WEB/fremd.txt"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
sh "$A/stop.sh" "$A"
sh "$A/clean.sh" "$A"
check "Links entfernt" [ ! -e "$WEB/index.html" ]
check "Links entfernt (apps)" [ ! -e "$R/var/www/apps/nas_owl" ]
check "fremde Datei bleibt" [ -f "$WEB/fremd.txt" ]
check "mDNS-Datei weg" [ ! -f "$R/etc/avahi/services/nas_owl.service" ]

echo "L16 install.sh und remove.sh"
mkenv l16
mkdir -p "$VOLD/Nas_Prog/_install" "$VOLD/.nas_owl"
echo "$UUID1" > "$VOLD/.nas_owl/id"
cp -R "$PKG" "$VOLD/Nas_Prog/_install/nas_owl"
rm -rf "$A"
sh "$VOLD/Nas_Prog/_install/nas_owl/install.sh" "$VOLD/Nas_Prog/_install/nas_owl" "$VOLD/Nas_Prog"
check "nach Nas_Prog/nas_owl verschoben" [ -f "$A/apkg.rc" ]
check "_install leer" [ ! -d "$VOLD/Nas_Prog/_install/nas_owl" ]
sh "$A/remove.sh" "$W/irgendwo"
check "unerwarteter Pfad: nichts geloescht" [ -d "$A" ]
sh "$A/remove.sh"
check "remove.sh loescht den App-Ordner" [ ! -d "$A" ]
check "Geraete-ID bleibt" has "$VOLD/.nas_owl/id" "$UUID1"

echo "L17 Geraete-ID: kaputte ersetzt, vorhandene bleibt"
mkenv l17
mkdir -p "$VOLD/.nas_owl"
echo "kaputt" > "$VOLD/.nas_owl/id"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "kaputte ID ersetzt" has "$VOLD/.nas_owl/id" "$UUID1"
sh "$A/stop.sh" "$A"
echo "$UUID2" > "$R/proc/sys/kernel/random/uuid"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "vorhandene ID bleibt" has "$ST" "\"id\":\"$UUID1\""

echo "L18 Sammler endet bei Stopp-Marke"
mkenv l18
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
: > "$RUND/stop"
sleep 4
check "Sammler beendet sich selbst" eq "$(n_collectors)" 0

echo "L19 ohne Avahi"
mkenv l19
rm -rf "$R/etc/avahi"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "status.json trotzdem" [ -f "$ST" ]
check "Log: Hinweis mDNS" has "$RUND/log" "keine mDNS-Ankuendigung"

echo "L20 Wiederaufbau: Sammler schreibt jede Minute (hier: NASOWL_INTERVAL_SYNC=1)"
mkenv l20
cp "$FX/03-recovery-delayed/proc/mdstat" "$R/proc/mdstat"
rm -rf "$R/sys/block/md0" "$R/sys/block/md1"
cp -R "$FX/03-recovery-delayed/sys/block/md0" "$FX/03-recovery-delayed/sys/block/md1" "$R/sys/block/"
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "interval_s = 1 waehrend des Wiederaufbaus" has "$ST" '"interval_s":1,'
check "md1 rebuilding, 17.3 %" has "$ST" '"progress_pct":17.3,'

echo "L22 Einstellungen speichern wie settings.php (Intervall 300 s wie auf der NAS)"
mkenv l22
sh "$A/init.sh" "$A"
export NASOWL_INTERVAL_IDLE=300
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "mDNS an (Voreinstellung)" [ -f "$R/etc/avahi/services/nas_owl.service" ]
printf 'interval_s=600\nsmart_min_age_s=900\nmdns=0\n' | sh "$A/collect.sh" --settings
check "--settings: Status 0" eq "$?" 0
check "auf dem Volume gespeichert" has "$VOLD/.nas_owl/settings" "smart_min_age_s=900"
check "RAM-Kopie" has "$RUND/settings" "mdns=0"
check "mDNS sofort zurueckgezogen" [ ! -f "$R/etc/avahi/services/nas_owl.service" ]
waitfor 10 has "$ST" '"mdns":false'
check "Sammler schreibt sofort neu (USR1), nicht erst nach 300 s" has "$ST" '"interval_s":600,"smart_source":"app","agent":{"autostart":false,"running":false},"settings":{"interval_s":600,"smart_min_age_s":900,"mdns":false}'
check "weiterhin genau 1 Sammler" eq "$(n_collectors)" 1
check "Log: gespeichert" has "$RUND/log" "Einstellungen gespeichert: Intervall 600 s, SMART hoechstens alle 900 s, mDNS 0"
cp "$VOLD/.nas_owl/settings" "$W/l22.vorher"
for f in 'interval_s=5|smart_min_age_s=900|mdns=0' 'interval_s=600|smart_min_age_s=900' 'interval_s=600|interval_s=600|mdns=0' \
    'interval_s=600|smart_min_age_s=900|mdns=0|foo=1' 'interval_s=600;reboot|smart_min_age_s=900|mdns=0' \
    'interval_s=0600|smart_min_age_s=900|mdns=0' 'INTERVAL_S=600|smart_min_age_s=900|mdns=0'; do
    printf '%s\n' "$f" | tr '|' '\n' | sh "$A/collect.sh" --settings
    rc=$?
    check "abgelehnt: $f" [ "$rc" -ne 0 ]
done
check "nach Ablehnungen unveraendert (Volume)" cmp -s "$W/l22.vorher" "$VOLD/.nas_owl/settings"
check "nach Ablehnungen unveraendert (RAM)" cmp -s "$W/l22.vorher" "$RUND/settings"
check "Log: abgelehnt" has "$RUND/log" "Einstellungen abgelehnt"
printf 'mdns=1\nsmart_min_age_s=1800\ninterval_s=300' | sh "$A/collect.sh" --settings
check "Reihenfolge egal, letzte Zeile ohne Zeilenende: gespeichert" has "$RUND/settings" "interval_s=300"
check "mDNS wieder angekuendigt" [ -f "$R/etc/avahi/services/nas_owl.service" ]
waitfor 10 has "$ST" '"mdns":true'
check "status.json: zurueck auf 300 s" has "$ST" '"settings":{"interval_s":300,"smart_min_age_s":1800,"mdns":true}'
printf 'interval_s=120\nsmart_min_age_s=1800\nmdns=0\n' | sh "$A/collect.sh" --settings
sh "$A/stop.sh" "$A"
rm -f "$RUND/settings"                  # RAM leer wie nach einem Neustart der NAS
sh "$A/start.sh" "$A"
waitfor 15 [ -f "$ST" ]
check "nach Neustart: Einstellungen vom Volume" has "$RUND/settings" "interval_s=120"
check "nach Neustart: keine mDNS-Datei" [ ! -f "$R/etc/avahi/services/nas_owl.service" ]
check "Log: mDNS aus (Einstellung)" has "$RUND/log" "mDNS aus (Einstellung)"
check "status.json: Intervall 120 s" has "$ST" '"settings":{"interval_s":120,"smart_min_age_s":1800,"mdns":false}'
sh "$A/stop.sh" "$A"
printf 'interval_s=900\nsmart_min_age_s=1800\nmdns=1\n' | sh "$A/collect.sh" --settings
check "App aus: trotzdem gespeichert" has "$VOLD/.nas_owl/settings" "interval_s=900"
check "App aus: keine mDNS-Datei" [ ! -f "$R/etc/avahi/services/nas_owl.service" ]
check "App aus: kein Sammler gestartet" eq "$(n_collectors)" 0
export NASOWL_INTERVAL_IDLE=2

echo "L21 Protokolle nur im RAM"
cleanup_procs
check "keine Log-Datei auf den Test-Volumes" eq "$(find "$W/e" -path '*/mnt/HD/*' -name '*log*' 2>/dev/null | grep -c .)" 0

fi

cleanup_procs
echo "ERGEBNIS: $PASS OK, $FAIL FEHLER"
[ "$FAIL" -eq 0 ]
