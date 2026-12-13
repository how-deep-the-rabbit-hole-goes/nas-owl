#!/bin/sh
# nas_owl/collect.sh - Sammler: schreibt den Zustand der md-RAID-Verbuende, Volumes und Platten als JSON
# in den RAM ($STATUS_JSON). Der WD-Webserver liefert die Datei ohne Anmeldung unter /nas_owl/status.json aus.
# SPDX-License-Identifier: MIT
#
#   collect.sh --loop    von start.sh gestartet (aus der RAM-Kopie in $BIN): schreibt alle 300 s,
#                        waehrend Wiederaufbau, Abgleich oder Pruefung jede Minute; endet bei TERM oder Stopp-Marke
#   collect.sh --once    einmal schreiben (zum Pruefen)
#   collect.sh --print   JSON nur ausgeben, nichts schreiben
#   collect.sh --settings  neue Einstellungen von stdin (von settings.php): pruefen, speichern, sofort anwenden
#                        (Intervall und SMART-Abstand gelten ab dem naechsten Lauf, den USR1 sofort ausloest)
#
# Liest nur Kernel-RAM (/proc/mdstat, /proc/mounts, /proc/swaps, /sys/block) und die Belegungszaehler der
# Volumes (df = statfs, liest nur Zaehler im Speicher). Kein mdadm (liest Superbloecke von den Platten), kein awk.
# smartctl nur, wenn eigene Plattenwerte aktiv sind ($SMART_ON), die Platte seit der letzten Abfrage ohnehin
# Zugriffe hatte (Zaehler in /sys/block/sdX/stat) und die letzte Abfrage mindestens $SMART_MIN_AGE s her ist.
# Dann immer mit "-n standby": smartctl bricht bei schlafender Platte ab, ohne sie zu wecken.

trap '' HUP                             # BusyBox ash setzt SIGHUP beim Start zurueck - nohup allein schuetzt nicht
APPDIR=$(cd "$(dirname "$0")" && pwd) || exit 1
. "$APPDIR/common.sh"
cd / 2>/dev/null                        # Arbeitsordner nicht auf dem Datenvolume (sonst blockiert er das Aushaengen)
APP_VERSION=$(app_version)
settings_load

# ---------- kleine Helfer: Werte lesen und sicher als JSON ausgeben ----------

rd() {
    # _v = erste Zeile einer Datei (Kernel-Datei), leer wenn nicht lesbar
    _v=
    read -r _v 2>/dev/null < "$1"
}

jstr() {
    # _j = JSON-String; null wenn leer; "?" bei unerwarteten Zeichen (nie Anfuehrungszeichen oder \ ausgeben)
    case $1 in
        '') _j=null ;;
        *[!A-Za-z0-9_./,:+@=" "-]*) _j='"?"' ;;
        *) _j="\"$1\"" ;;
    esac
}

jnum() {
    # _j = nicht-negative Ganzzahl (fuehrende Nullen weg) oder null. Bleibt Text: kein Ueberlauf bei > 2^31.
    _n=$1
    case $_n in ''|*[!0-9]*) _j=null; return 0 ;; esac
    while :; do
        case $_n in 0[0-9]*) _n=${_n#0} ;; *) break ;; esac
    done
    _j=$_n
}

jdec() {
    # _j = Dezimalzahl wie 17.3 oder null
    case $1 in
        *.*) case $1 in *[!0-9.]*|.*|*.|*.*.*) _j=null ;; *) jnum "${1%%.*}"; [ "$_j" = null ] || _j="$_j.${1#*.}" ;; esac ;;
        *) jnum "$1" ;;
    esac
}

cnt_bb() {
    # _c = Anzahl der Eintraege in einer bad_blocks-Datei ("<sektor> <laenge>" je Zeile); leer wenn unlesbar
    _c=
    [ -r "$1" ] || return 0
    _c=0
    while read -r _x _y; do
        case $_x in [0-9]*) _c=$((_c + 1)) ;; esac
    done 2>/dev/null < "$1"
}

member_flags() {
    # Marker aus /proc/mdstat wie "(F)(S)" -> Buchstaben "FS"
    _f=
    case $1 in *'(F)'*) _f=${_f}F ;; esac
    case $1 in *'(S)'*) _f=${_f}S ;; esac
    case $1 in *'(W)'*) _f=${_f}W ;; esac
    case $1 in *'(J)'*) _f=${_f}J ;; esac
    case $1 in *'(R)'*) _f=${_f}R ;; esac
}

# ---------- Eingaben lesen ----------

read_model() {
    _model=
    read -r _model 2>/dev/null < "$R/usr/local/modules/files/model"
    if [ -z "$_model" ]; then
        while IFS='=' read -r _k _val; do
            [ "$_k" = modelName ] && { _model=${_val#\"}; _model=${_model%\"}; break; }
        done 2>/dev/null < "$R/etc/system.conf"
    fi
    case $_model in *[!A-Za-z0-9_.-]*) _model= ;; esac
}

read_mounts() {
    # Volumes = Mounts unter /mnt/HD/ (WD: HD_a2, HD_b2 ...); _nv = Anzahl, _v<i>_dev/_mp/_fs
    _nv=0
    while read -r _dev _mp _fs _rest; do
        case $_mp in /mnt/HD/?*) ;; *) continue ;; esac
        _nv=$((_nv + 1))
        eval "_v${_nv}_dev=\$_dev; _v${_nv}_mp=\$_mp; _v${_nv}_fs=\$_fs"
    done 2>/dev/null < "$R/proc/mounts"
}

read_dm() {
    # device-mapper (z. B. verschluesseltes Volume) -> darunterliegendes md: _dmmap=";dm-0=md1;mapper/vol1=md1;"
    _dmmap=';'
    for _s in "$R"/sys/block/dm-*/slaves/*; do
        [ -e "$_s" ] || continue
        _dm=${_s#"$R"/sys/block/}
        _dm=${_dm%%/*}
        _sl=${_s##*/}
        case $_sl in md[0-9]*) ;; *) continue ;; esac
        case $_dm in *[!a-z0-9-]*) continue ;; esac
        case $_sl in *[!a-z0-9]*) continue ;; esac
        _dmmap="$_dmmap$_dm=$_sl;"
        rd "$R/sys/block/$_dm/dm/name"
        case $_v in ''|*[!A-Za-z0-9_.-]*) ;; *) _dmmap="${_dmmap}mapper/$_v=$_sl;" ;; esac
    done
}

map_md() {
    # $1 = Geraet aus /proc/mounts -> _md = mdN oder leer
    _k=${1#/dev/}
    _md=
    case $_k in
        md[0-9]*) case $_k in *[!a-z0-9]*) ;; *) _md=$_k ;; esac ;;
        *) case $_dmmap in *";$_k="*) _md=${_dmmap#*";$_k="}; _md=${_md%%;*} ;; esac ;;
    esac
}

read_swaps() {
    _swaps=' '
    while read -r _f _rest; do
        case $_f in /dev/md[0-9]*) _swaps="$_swaps${_f#/dev/} " ;; esac
    done 2>/dev/null < "$R/proc/swaps"
}

parse_mdstat() {
    # /proc/mdstat zeilenweise: Kopfzeile "md1 : active raid1 sda2[0] sdb2[1](F)", danach eingerueckte
    # Fortsetzungszeilen (Bloecke, [UU], Fortschritt, resync=DELAYED/PENDING, bitmap).
    # Ergebnis: _na = Anzahl, je Array _a<i>_* (Name, aktiv, Level, Member, Fortschritt ...)
    _na=0
    _cur=0
    [ -r "$R/proc/mdstat" ] || return 0
    set -f                              # "[UU]" ist auch ein Glob-Muster: nie expandieren
    while IFS= read -r _l || [ -n "$_l" ]; do
        case $_l in
            md*' : '*)
                set -- $_l
                if [ $# -lt 3 ]; then _cur=0; continue; fi    # shift 3 wuerde die Shell beenden
                case $1 in *[!a-z0-9_]*) _cur=0; continue ;; esac
                _na=$((_na + 1))
                _cur=$_na
                eval "_a${_cur}_name=\$1; _a${_cur}_act=\$3; _a${_cur}_ro=; _a${_cur}_lvl=; _a${_cur}_us=; _a${_cur}_blk=; _a${_cur}_dly=; _a${_cur}_pnd=; _a${_cur}_lab=; _a${_cur}_pct=; _a${_cur}_pd=; _a${_cur}_pt=; _a${_cur}_fin=; _a${_cur}_spd=; _a${_cur}_nm=0"
                _act=$3
                shift 3
                case ${1:-} in '('*')') eval "_a${_cur}_ro=\$1"; shift ;; esac
                if [ "$_act" = active ] && [ $# -gt 0 ]; then
                    case $1 in *'['*) ;; *) eval "_a${_cur}_lvl=\$1"; shift ;; esac
                fi
                _mc=0
                for _t do
                    case $_t in *'['*']'*) ;; *) continue ;; esac
                    _dev=${_t%%\[*}
                    _rest=${_t#*\[}
                    _desc=${_rest%%\]*}
                    member_flags "${_rest#*\]}"
                    case $_dev in ''|*[!a-z0-9_!-]*) continue ;; esac
                    _mc=$((_mc + 1))
                    eval "_a${_cur}_m${_mc}_dev=\$_dev; _a${_cur}_m${_mc}_desc=\$_desc; _a${_cur}_m${_mc}_fl=\$_f"
                done
                eval "_a${_cur}_nm=\$_mc"
                ;;
            ' '*|'	'*)
                [ "$_cur" -gt 0 ] || continue
                set -- $_l
                [ $# -gt 0 ] || continue
                [ "$2" = blocks ] && eval "_a${_cur}_blk=\$1"
                _want=
                for _t do
                    case $_t in
                        '['*']')
                            _in=${_t#\[}
                            _in=${_in%\]}
                            case $_in in ''|*[!U_]*) ;; *) eval "_a${_cur}_us=\$_in" ;; esac
                            ;;
                        resync=DELAYED) eval "_a${_cur}_dly=1" ;;
                        resync=PENDING) eval "_a${_cur}_pnd=1" ;;
                        recovery|resync|check|reshape)
                            eval "_a${_cur}_lab=\$_t"
                            _want=1
                            ;;
                        '=') ;;
                        *%)
                            # " recovery = 17.3%" bzw. "check =  8.6%" bzw. "resync =100.0%"
                            if [ -n "$_want" ]; then
                                _p=${_t#=}
                                _p=${_p%\%}
                                eval "_a${_cur}_pct=\$_p"
                                _want=
                            fi
                            ;;
                        '('*/*')')
                            _p=${_t#\(}
                            _p=${_p%\)}
                            eval "_a${_cur}_pd=\${_p%%/*}; _a${_cur}_pt=\${_p#*/}"
                            ;;
                        finish=*min)
                            _p=${_t#finish=}
                            eval "_a${_cur}_fin=\${_p%min}"
                            ;;
                        speed=*K/sec)
                            _p=${_t#speed=}
                            eval "_a${_cur}_spd=\${_p%%K*}"
                            ;;
                    esac
                done
                ;;
            *)
                _cur=0                  # "Personalities", "unused devices", Leerzeile
                ;;
        esac
    done < "$R/proc/mdstat"
    set +f
}

derive_status() {
    # Status eines Arrays aus sysfs (bevorzugt) bzw. /proc/mdstat; Regeln von oben nach unten
    _delayed=
    { [ "$_dly" = 1 ] || [ "$_sc" = delayed ]; } && _delayed=1
    _s_as=$_as
    _s_sa=$_sa
    _s_deg=$_deg
    if [ -z "$_s_as" ]; then
        # sysfs nicht lesbar: nur /proc/mdstat
        case $_act in inactive) _s_as=inactive ;; active) _s_as=active ;; esac
        if [ -z "$_s_sa" ]; then
            case $_lab in recovery) _s_sa=recover ;; resync|check|reshape) _s_sa=$_lab ;; esac
        fi
        if [ -z "$_s_deg" ]; then
            case $_us in *_*) _s_deg=1 ;; esac
        fi
    fi
    case $_s_as in
        inactive|clear) _st=inactive; return 0 ;;
        broken)         _st=failed; return 0 ;;
    esac
    case $_s_sa in
        recover) if [ -n "$_delayed" ]; then _st=rebuild_delayed; else _st=rebuilding; fi; return 0 ;;
        resync)
            if [ -n "$_delayed" ]; then _st=resync_delayed
            elif [ "$_pnd" = 1 ] && [ -z "$_pct" ]; then _st=resync_pending
            else _st=resyncing
            fi
            return 0
            ;;
        check)   _st=checking; return 0 ;;
        repair)  _st=repairing; return 0 ;;
        reshape) _st=reshaping; return 0 ;;
    esac
    case $_s_deg in [1-9]*) _st=degraded; return 0 ;; esac
    [ "$_s_sa" = frozen ] && { _st=frozen; return 0; }
    [ "$_pnd" = 1 ] && { _st=resync_pending; return 0; }
    if [ -z "$_s_as" ]; then _st=unknown; else _st=ok; fi
    return 0
}

array_json() {
    # $1 = Index -> _aj (JSON-Objekt eines Arrays); merkt sich die Platten der Member in _disks_used
    eval "_nm=\$_a${1}_name; _act=\$_a${1}_act; _ro=\$_a${1}_ro; _lv=\$_a${1}_lvl; _us=\$_a${1}_us; _blk=\$_a${1}_blk; _dly=\$_a${1}_dly; _pnd=\$_a${1}_pnd; _lab=\$_a${1}_lab; _pct=\$_a${1}_pct; _pd=\$_a${1}_pd; _pt=\$_a${1}_pt; _fin=\$_a${1}_fin; _spd=\$_a${1}_spd; _nmem=\$_a${1}_nm"
    _b=$R/sys/block/$_nm/md
    rd "$_b/array_state";      _as=$_v
    rd "$_b/level";            _lvs=$_v; [ -n "$_lvs" ] || _lvs=$_lv
    rd "$_b/raid_disks";       _rdk=${_v%% *}          # "4 (3)" waehrend eines Umbaus
    rd "$_b/degraded";         _deg=$_v
    rd "$_b/sync_action";      _sa=$_v
    rd "$_b/last_sync_action"; _lsa=$_v
    rd "$_b/sync_completed";   _sc=$_v
    rd "$_b/sync_speed";       _ssp=$_v
    rd "$_b/mismatch_cnt";     _mm=$_v
    rd "$_b/metadata_version"; _meta=$_v
    rd "$_b/component_size";   _csz=$_v
    derive_status

    # Rolle: Daten (unter /mnt/HD eingehaengt, auch ueber device-mapper), Swap, sonst System
    _mount=
    case $_mdmount in *";$_nm="*) _mount=${_mdmount#*";$_nm="}; _mount=${_mount%%;*} ;; esac
    _fstype=
    case $_mdfs in *";$_nm="*) _fstype=${_mdfs#*";$_nm="}; _fstype=${_fstype%%;*} ;; esac
    if [ -n "$_mount" ]; then _role=data
    else case $_swaps in *" $_nm "*) _role=swap ;; *) _role=system ;; esac
    fi

    if [ -e "$_b/degraded" ]; then _red=true
    else case $_lvs in raid0|linear) _red=false ;; *) _red=null ;; esac
    fi
    _rdonly=false
    [ -n "$_ro" ] && _rdonly=true
    case $_as in readonly|read-auto) _rdonly=true ;; esac
    _delj=false; [ -n "$_delayed" ] && _delj=true
    _pndj=false; [ "$_pnd" = 1 ] && _pndj=true

    # Fortschritt: live aus /proc/mdstat (sync_completed in sysfs hinkt bis zu 5 Minuten nach)
    _src=
    _eta=
    if [ -n "$_pct" ]; then
        _src=mdstat
        case $_fin in
            *.*) _fi=${_fin%%.*}; _ff=${_fin#*.} ;;
            *)   _fi=$_fin; _ff=0 ;;
        esac
        case $_fi$_ff in ''|*[!0-9]*) ;; *) _eta=$((_fi * 60 + _ff * 6)) ;; esac
    else
        case $_sc in *' / '*) _src=sysfs ;; esac
    fi

    # sync_completed: "none", "delayed" oder "<fertig> / <gesamt>" (Sektoren) - unveraendert weitergeben
    case $_sc in
        *' / '*) _scn=${_sc%% / *}; _sct=${_sc##* / }; case $_scn$_sct in ''|*[!0-9]*) _scj=null ;; *) _scj="\"$_scn / $_sct\"" ;; esac ;;
        *) jstr "$_sc"; _scj=$_j ;;
    esac

    jstr "$_nm";    _aj="{\"name\":$_j"
    jstr "$_lvs";   _aj="$_aj,\"level\":$_j,\"role\":\"$_role\""
    jstr "$_mount"; _aj="$_aj,\"mount\":$_j"
    jstr "$_fstype"; _aj="$_aj,\"fstype\":$_j"
    jstr "${_as:-unknown}"; _aj="$_aj,\"array_state\":$_j,\"read_only\":$_rdonly,\"redundant\":$_red"
    jstr "$_meta";  _aj="$_aj,\"metadata\":$_j"
    jnum "$_rdk";   _aj="$_aj,\"raid_disks\":$_j"
    jnum "$_deg";   _aj="$_aj,\"degraded\":$_j"
    jstr "$_us";    _aj="$_aj,\"mdstat_status\":$_j"
    jnum "$_blk";   _aj="$_aj,\"size_kib\":$_j"
    jnum "$_csz";   _aj="$_aj,\"component_kib\":$_j"
    jstr "$_sa";    _aj="$_aj,\"sync_action\":$_j"
    jstr "$_lsa";   _aj="$_aj,\"last_sync_action\":$_j"
    _aj="$_aj,\"sync_completed\":$_scj"
    jnum "$_ssp";   _aj="$_aj,\"sync_speed_kib_s\":$_j,\"delayed\":$_delj,\"pending\":$_pndj"
    jstr "$_lab";   _aj="$_aj,\"progress_label\":$_j"
    jdec "$_pct";   _aj="$_aj,\"progress_pct\":$_j"
    jnum "$_pd";    _aj="$_aj,\"progress_done_kib\":$_j"
    jnum "$_pt";    _aj="$_aj,\"progress_total_kib\":$_j"
    jstr "$_src";   _aj="$_aj,\"progress_source\":$_j"
    jnum "$_spd";   _aj="$_aj,\"speed_kib_s\":$_j"
    jnum "$_eta";   _aj="$_aj,\"eta_s\":$_j"
    jnum "$_mm";    _aj="$_aj,\"mismatch_cnt\":$_j,\"status\":\"$_st\",\"members\":["

    _m=1
    while [ "$_m" -le "$_nmem" ]; do
        eval "_dev=\$_a${1}_m${_m}_dev; _desc=\$_a${1}_m${_m}_desc; _fl=\$_a${1}_m${_m}_fl"
        _d=$_b/dev-$_dev
        rd "$_d/state";          _mst=$_v
        rd "$_d/slot";           _slot=$_v
        rd "$_d/errors";         _err=$_v
        rd "$_d/recovery_start"; _rst=$_v
        cnt_bb "$_d/bad_blocks";                _bb=$_c
        cnt_bb "$_d/unacknowledged_bad_blocks"; _ubb=$_c
        _disk=
        case $_dev in sd[a-z]*) _disk=${_dev%%[0-9]*} ;; esac
        case $_disk in *[!a-z]*) _disk= ;; esac
        if [ -n "$_disk" ]; then
            case $_disks_used in *" $_disk "*) ;; *) _disks_used="$_disks_used$_disk " ;; esac
        fi
        [ "$_m" -gt 1 ] && _aj="$_aj,"
        jstr "$_dev";  _aj="$_aj{\"dev\":$_j"
        jstr "$_disk"; _aj="$_aj,\"disk\":$_j"
        jnum "$_desc"; _aj="$_aj,\"desc_nr\":$_j"
        jstr "$_fl";   _aj="$_aj,\"flags\":$_j"
        jstr "$_mst";  _aj="$_aj,\"state\":$_j"
        jstr "$_slot"; _aj="$_aj,\"slot\":$_j"
        jnum "$_err";  _aj="$_aj,\"errors\":$_j"
        jstr "$_rst";  _aj="$_aj,\"recovery_start\":$_j"
        jnum "$_bb";   _aj="$_aj,\"bad_blocks\":$_j"
        jnum "$_ubb";  _aj="$_aj,\"unacked_bad_blocks\":$_j}"
        _m=$((_m + 1))
    done
    _aj="$_aj]}"

    # schneller schreiben, solange etwas laeuft oder wartet (nicht bei dauerhaft ausstehendem Abgleich)
    case $_st in rebuilding|rebuild_delayed|resyncing|resync_delayed|checking|repairing|reshaping) _busy=1 ;; esac
}

volumes_json() {
    # _vj = Volumes mit Belegung (statfs ueber df -P -k: bricht nie um, liest nur Zaehler im Speicher)
    _vj=
    _i=1
    while [ "$_i" -le "$_nv" ]; do
        eval "_dev=\$_v${_i}_dev; _mp=\$_v${_i}_mp; _fs=\$_v${_i}_fs"
        map_md "$_dev"
        _size=; _used=; _avail=
        _ln=0
        while read -r _x1 _x2 _x3 _x4 _rest; do
            _ln=$((_ln + 1))
            [ "$_ln" -eq 2 ] || continue
            _size=$_x2; _used=$_x3; _avail=$_x4
        done <<EOF
$(df -P -k "$R$_mp" 2>/dev/null)
EOF
        if [ -z "$_md" ]; then
            case $_dev in /dev/sd[a-z]*)
                _disk=${_dev#/dev/}
                _disk=${_disk%%[0-9]*}
                case $_disks_used in *" $_disk "*) ;; *) _disks_used="$_disks_used$_disk " ;; esac
                ;;
            esac
        fi
        [ "$_i" -gt 1 ] && _vj="$_vj,"
        jstr "$_mp";    _vj="$_vj{\"mount\":$_j"
        jstr "$_dev";   _vj="$_vj,\"device\":$_j"
        jstr "$_md";    _vj="$_vj,\"md\":$_j"
        jstr "$_fs";    _vj="$_vj,\"fstype\":$_j"
        jnum "$_size";  _vj="$_vj,\"size_kib\":$_j"
        jnum "$_used";  _vj="$_vj,\"used_kib\":$_j"
        jnum "$_avail"; _vj="$_vj,\"avail_kib\":$_j}"
        _i=$((_i + 1))
    done
}

# ---------- Platten: Zugriffszaehler (RAM) und optional eigene SMART-Werte ----------

load_disk_state() {
    # $DISK_STATE: je Zeile "<platte> <reads> <writes> <zuletzt-aktiv-uptime> <letzte-smart-uptime>"
    _known=' '
    while read -r _dn _r _w _la _ls _rest; do
        case $_dn in ''|*[!a-z]*) continue ;; esac
        case $_r in *[!0-9]*) _r= ;; esac       # "-" = unbekannt
        case $_w in *[!0-9]*) _w= ;; esac
        case $_la in *[!0-9]*) _la= ;; esac
        case $_ls in *[!0-9]*) _ls= ;; esac
        eval "_ds_${_dn}_r=\$_r; _ds_${_dn}_w=\$_w; _ds_${_dn}_la=\$_la; _ds_${_dn}_ls=\$_ls"
        _known="$_known$_dn "
    done 2>/dev/null < "$DISK_STATE"
}

disk_counters() {
    # $1 = Platte -> _io_r/_io_w (abgeschlossene Lese-/Schreibvorgaenge, Felder 1 und 5 von stat)
    _io_r=; _io_w=
    read -r _io_r _x2 _x3 _x4 _io_w _rest 2>/dev/null < "$R/sys/block/$1/stat"
    case $_io_r in *[!0-9]*) _io_r= ;; esac
    case $_io_w in *[!0-9]*) _io_w= ;; esac
}

hash_serial() {
    # $1 = Seriennummer -> _hs = erste 16 Hexzeichen von sha256("nas_owl:<nr>"), leer ohne Werkzeug.
    # Die Nummer selbst steht nie im JSON; Home Assistant ordnet damit SMART-Sniffer-Geraete zu.
    # Probiert sha256sum, openssl und python3 (die WD-Firmware hat kein sha256sum); alle liegen im RAM-Rootfs.
    _hs=
    [ -n "$1" ] || return 0
    if command -v sha256sum >/dev/null 2>&1; then
        _hs=$(printf 'nas_owl:%s' "$1" | sha256sum 2>/dev/null)
        hex16
    fi
    if [ -z "$_hs" ] && command -v openssl >/dev/null 2>&1; then
        _hs=$(printf 'nas_owl:%s' "$1" | openssl dgst -sha256 -r 2>/dev/null)
        hex16
    fi
    if [ -z "$_hs" ] && command -v python3 >/dev/null 2>&1; then
        _hs=$(python3 -c 'import hashlib, sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())' "nas_owl:$1" 2>/dev/null)
        hex16
    fi
    return 0
}

hex16() {
    # _hs (Ausgabe von sha256sum, openssl oder python3) auf die ersten 16 Hexzeichen kuerzen, sonst leer
    case $_hs in *'= '*) _hs=${_hs##*= } ;; esac     # aelteres openssl: "SHA256(stdin)= <hex>"
    _hs=${_hs%% *}
    _hs=${_hs%"${_hs#????????????????}"}
    case $_hs in *[!0-9a-f]*) _hs= ;; esac
    [ "${#_hs}" -eq 16 ] || _hs=
}

serial_tail() {
    # $1 = Seriennummer -> _tl = die letzten 4 Zeichen (nur Buchstaben und Ziffern), sonst leer.
    # Reicht zusammen mit dem Modell, um die Platte einem SMART-Sniffer-Geraet eindeutig zuzuordnen.
    _tl=${1#"${1%????}"}
    case $_tl in *[!A-Za-z0-9]*) _tl= ;; esac
    [ "${#_tl}" -eq 4 ] || _tl=
}

vpd_serial() {
    # $1 = Platte -> _sn aus /sys/block/<platte>/device/vpd_pg80 (beim Booten gelesen, liegt im RAM)
    _sn=
    _vf=$R/sys/block/$1/device/vpd_pg80
    [ -r "$_vf" ] || return 0
    _sn=$(tail -c +5 "$_vf" 2>/dev/null | tr -d '\000')
    set -f
    set -- $_sn
    set +f
    _sn=$*
    case $_sn in *[!A-Za-z0-9_.-]*) _sn= ;; esac
}

smart_query() {
    # $1 = Platte. Nur aufrufen, wenn die Platte ohnehin aktiv war. -n standby,3: schlaeft sie, bricht smartctl
    # mit Status 3 ab, ohne sie zu wecken. -d sat: keine Typerkennung (die kann die Platte hochdrehen).
    # Ergebnis: $RUN/smart.<platte>.json (eine Zeile) - bei Schlaf oder Fehler bleibt der alte Wert stehen.
    _sd=$1                              # $1 wird unten von "set --" ueberschrieben
    _sf=$RUN/smart.$_sd.txt
    smartctl -d sat -n standby,3 -i -H -A "/dev/$_sd" > "$_sf" 2>&1
    _src_rc=$?
    if [ "$_src_rc" -eq 3 ]; then
        log "SMART $_sd: Platte schlaeft - keine Abfrage"
        rm -f "$_sf"
        return 1
    fi
    if [ $((_src_rc & 6)) -ne 0 ]; then
        log "WARNUNG: SMART $_sd: smartctl Status $_src_rc - Werte nicht aktualisiert"
        rm -f "$_sf"
        return 1
    fi
    _h=; _mo=; _ser=; _smr=false; _tmp=; _t190=; _poh=; _pcc=; _rea=; _pen=; _unc=; _r187=
    set -f
    while IFS= read -r _l; do
        case $_l in
            'Device Model:'*)  set -- ${_l#Device Model:}; _mo=$* ;;
            'Serial Number:'*) set -- ${_l#Serial Number:}; _ser=$* ;;
            'Model Family:'*'(SMR)'*) _smr=true ;;
            *'self-assessment test result: PASSED'*|*'SMART Health Status: OK'*) _h=passed ;;
            *'self-assessment test result: FAILED'*) _h=failed ;;
            *)
                set -- $_l
                [ $# -ge 10 ] || continue
                case $1 in ''|*[!0-9]*) continue ;; esac
                _raw=${10%%[!0-9]*}
                case $1 in
                    5)   _rea=$_raw ;;
                    9)   _poh=$_raw ;;
                    12)  _pcc=$_raw ;;
                    187) _r187=$_raw ;;
                    190) _t190=$_raw ;;
                    194) _tmp=$_raw ;;
                    197) _pen=$_raw ;;
                    198) _unc=$_raw ;;
                esac
                ;;
        esac
    done < "$_sf"
    set +f
    rm -f "$_sf"
    [ -n "$_tmp" ] || _tmp=$_t190
    [ -n "$_r187" ] && _unc=$_r187
    if [ -n "$_ser" ]; then
        [ -n "$_hs" ] || hash_serial "$_ser"
        [ -n "$_tl" ] || serial_tail "$_ser"
    fi
    jstr "$_h";   _sj="{\"state\":\"active\",\"checked_uptime_s\":$_up,\"health\":$_j"
    jnum "$_tmp"; _sj="$_sj,\"temperature\":$_j"
    jnum "$_poh"; _sj="$_sj,\"power_on_hours\":$_j"
    jnum "$_pcc"; _sj="$_sj,\"power_cycle_count\":$_j"
    jnum "$_rea"; _sj="$_sj,\"reallocated_sector_count\":$_j"
    jnum "$_pen"; _sj="$_sj,\"current_pending_sector_count\":$_j"
    jnum "$_unc"; _sj="$_sj,\"reported_uncorrectable_errors\":$_j"
    jstr "$_mo";  _sj="$_sj,\"model\":$_j,\"smr\":$_smr,\"exit_status\":$_src_rc}"
    printf '%s\n' "$_sj" 2>/dev/null > "$RUN/smart.$_sd.json.$$" && mv -f "$RUN/smart.$_sd.json.$$" "$RUN/smart.$_sd.json" 2>/dev/null
    [ -n "$_hs$_tl" ] && printf '%s %s\n' "${_hs:--}" "${_tl:--}" 2>/dev/null > "$RUN/serial.$_sd"
    return 0
}

disks_json() {
    # _dj = Platten der Arrays und Volumes, in der Reihenfolge von /sys/block
    _dj=
    _first=1
    _newstate=
    _state_ok=
    [ -d "$RUN" ] && [ ! -L "$RUN" ] && _state_ok=1
    _smart=
    [ -n "$_state_ok" ] && [ -f "$SMART_ON" ] && _smart=1
    [ -n "$_state_ok" ] && load_disk_state
    for _p in "$R"/sys/block/sd*; do
        [ -d "$_p" ] || continue
        _dn=${_p##*/}
        case $_dn in ''|*[!a-z]*) continue ;; esac
        case $_disks_used in *" $_dn "*) ;; *) continue ;; esac
        rd "$_p/device/model"; _dmo=$_v
        disk_counters "$_dn"
        _la=; _ls=; _pr=; _pw=
        case $_known in *" $_dn "*) eval "_pr=\$_ds_${_dn}_r; _pw=\$_ds_${_dn}_w; _la=\$_ds_${_dn}_la; _ls=\$_ds_${_dn}_ls" ;; esac
        _chg=
        if [ -n "$_pr" ] && [ -n "$_io_r" ]; then
            if [ "$_io_r" != "$_pr" ] || [ "$_io_w" != "$_pw" ]; then
                _chg=1
                _la=$_up
            fi
        fi
        # Seriennummer: aus dem RAM (vpd_pg80) oder von der letzten eigenen SMART-Abfrage
        _hs=; _tl=
        read -r _hs _tl 2>/dev/null < "$RUN/serial.$_dn"
        case $_hs in *[!0-9a-f]*) _hs= ;; esac        # "-" = keins
        case $_tl in *[!A-Za-z0-9]*) _tl= ;; esac
        if [ -z "$_hs$_tl" ]; then
            vpd_serial "$_dn"
            hash_serial "$_sn"
            serial_tail "$_sn"
            if [ -n "$_hs$_tl" ] && [ -n "$_state_ok" ]; then
                printf '%s %s\n' "${_hs:--}" "${_tl:--}" 2>/dev/null > "$RUN/serial.$_dn"
            fi
        fi
        # eigene SMART-Abfrage: nur nach fremden Zugriffen und hoechstens alle $SMART_MIN_AGE s
        if [ -n "$_smart" ] && [ -n "$_chg" ]; then
            _age_ok=1
            case $_ls in ''|*[!0-9]*) ;; *) [ $((_up - _ls)) -ge "$SMART_MIN_AGE" ] || _age_ok= ;; esac
            if [ -n "$_age_ok" ]; then
                _ls=$_up
                smart_query "$_dn"
                disk_counters "$_dn"    # eigene Abfrage nicht als fremden Zugriff zaehlen
            fi
        fi
        _sjson=null
        if [ -n "$_smart" ]; then
            _sl=
            read -r _sl 2>/dev/null < "$RUN/smart.$_dn.json"
            case $_sl in '{'*'}') _sjson=$_sl ;; esac
        fi
        [ -n "$_first" ] || _dj="$_dj,"
        _first=
        jstr "$_dn";   _dj="$_dj{\"name\":$_j"
        jstr "$_dmo";  _dj="$_dj,\"model\":$_j"
        jstr "$_hs";   _dj="$_dj,\"serial_hash\":$_j"
        jstr "$_tl";   _dj="$_dj,\"serial_tail\":$_j"
        jnum "$_io_r"; _dj="$_dj,\"reads\":$_j"
        jnum "$_io_w"; _dj="$_dj,\"writes\":$_j"
        jnum "$_la";   _dj="$_dj,\"last_io_uptime_s\":$_j,\"smart\":$_sjson}"
        _newstate="$_newstate$_dn ${_io_r:--} ${_io_w:--} ${_la:--} ${_ls:--}$NL"
    done
    if [ -n "$_state_ok" ]; then
        printf '%s' "$_newstate" 2>/dev/null > "$DISK_STATE.$$" && mv -f "$DISK_STATE.$$" "$DISK_STATE" 2>/dev/null
    fi
}

# ---------- alles zusammen ----------

collect() {
    _now=$(date +%s)
    _up=$(uptime_s)
    read_model
    read_mounts
    read_dm
    read_swaps
    # Mountpunkt und Dateisystem je md: _mdmount=";md1=/mnt/HD/HD_a2;", _mdfs=";md1=ext4;"
    _mdmount=';'
    _mdfs=';'
    _i=1
    while [ "$_i" -le "$_nv" ]; do
        eval "_dev=\$_v${_i}_dev; _mp=\$_v${_i}_mp; _fs=\$_v${_i}_fs"
        map_md "$_dev"
        if [ -n "$_md" ]; then
            _mdmount="$_mdmount$_md=$_mp;"
            _mdfs="$_mdfs$_md=$_fs;"
        fi
        _i=$((_i + 1))
    done
    parse_mdstat
    _disks_used=' '
    _busy=
    _arr=
    _i=1
    while [ "$_i" -le "$_na" ]; do
        array_json "$_i"
        [ "$_i" -gt 1 ] && _arr="$_arr,"
        _arr="$_arr$_aj"
        _i=$((_i + 1))
    done
    volumes_json
    disks_json
    _iv=$INTERVAL_IDLE
    [ -n "$_busy" ] && _iv=$INTERVAL_SYNC
    _id=
    read -r _id 2>/dev/null < "$RUN/id"
    case $_id in *[!0-9a-f-]*) _id= ;; esac
    _ss=off
    [ -f "$SMART_ON" ] && _ss=app
    _ar=false
    [ -n "$(agent_pids)" ] && _ar=true
    _aa=false
    [ -f "$AGENT_ON" ] && _aa=true
    _md=false
    [ "$MDNS" = 1 ] && _md=true
    jstr "$APP_VERSION"; _out="{\"schema\":1,\"app\":{\"name\":\"$APP\",\"version\":$_j}"
    jstr "$_id";    _out="$_out,\"id\":$_j"
    jstr "$_model"; _out="$_out,\"model\":$_j"
    jnum "$_now";   _out="$_out,\"generated_at\":$_j,\"uptime_s\":$_up,\"interval_s\":$_iv"
    _out="$_out,\"smart_source\":\"$_ss\",\"agent\":{\"autostart\":$_aa,\"running\":$_ar}"
    _out="$_out,\"settings\":{\"interval_s\":$INTERVAL_IDLE,\"smart_min_age_s\":$SMART_MIN_AGE,\"mdns\":$_md}"
    _out="$_out,\"arrays\":[$_arr],\"volumes\":[$_vj],\"disks\":[$_dj]}"
    return 0
}

write_status() {
    # JSON erst in eine Hilfsdatei im selben RAM-Ordner, dann atomar umbenennen
    collect || return 1
    [ -d "$WEB_DIR" ] || return 1
    [ -f "$STOPFLAG" ] && return 0      # inzwischen AUS: keine Datei mehr anlegen, stop.sh hat sie entfernt
    if printf '%s\n' "$_out" 2>/dev/null > "$WEB_DIR/.status.json.$$" &&
        mv -f "$WEB_DIR/.status.json.$$" "$STATUS_JSON" 2>/dev/null; then
        return 0
    fi
    rm -f "$WEB_DIR/.status.json.$$" 2>/dev/null
    return 1
}

case $1 in
    --once)  write_status; exit $? ;;
    --print) collect && printf '%s\n' "$_out"; exit $? ;;
    --settings) settings_save; exit $? ;;
    --loop)  ;;
    *) echo "Aufruf: collect.sh --loop | --once | --print | --settings" >&2; exit 2 ;;
esac

_sp=
trap '[ -n "$_sp" ] && kill "$_sp" 2>/dev/null; exit 0' TERM INT
trap '[ -n "$_sp" ] && kill "$_sp" 2>/dev/null' USR1    # neue Einstellungen: Warten abbrechen, sofort neu schreiben
_ok=1
while :; do
    [ -f "$STOPFLAG" ] && exit 0        # gewuenschter Zustand AUS: Sammler endet von selbst
    settings_load                       # RAM-Kopie, liest nichts vom Volume
    if write_status; then
        [ -n "$_ok" ] || log "status.json wieder geschrieben"
        _ok=1
    else
        [ -z "$_ok" ] || log "WARNUNG: $STATUS_JSON nicht schreibbar"
        _ok=
        _iv=$INTERVAL_IDLE
    fi
    trim_agent_log
    sleep "${_iv:-$INTERVAL_IDLE}" &
    _sp=$!
    wait "$_sp"
    _sp=
done
