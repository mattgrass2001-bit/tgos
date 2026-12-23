#!/bin/bash
# TGOS (D-335, E-650, TGOS-MB-5): say how many of the system's local settings differ from the ones the system came with.
# tgos-measure-deployment runs this on a Protected Gaming Mode start, after ostree-prepare-root has mounted the system and
# before anything of the system runs, and measures the one word printed here into PCR 11 (the verifier's check K-14):
#   tgos-settings:v1;services=<n>;dropins=<n>;switches=<n>;loader=<n>;kernel=<n>;devices=<n>;rights=<n>;scripts=<n>;
#                    programs=<n>;extensions=<n>;mounts=<n>;other=<n>                                (one word)
# <n> is 0 to 9, `many` for more, or `?` where something of that kind could not be read. Only the numbers are measured: no
# name, no content and no digest of a setting leaves the PC. The names stay in /run/tgos-settings/changed, readable by root
# only, for `tgos status` on the PC itself.
#
# What is compared: the system's /etc with /usr/etc, the copy it came with, which the deployment's digest covers (kind of
# file, mode, owner, a link's target, and a file's bytes); and the places in /var that the system starts or loads programs
# from. Every difference in /etc counts, in the kind kind_of() gives it or as `other`, except the names in ignored(), which
# every PC changes by itself or which decide nothing about what runs.
#
# It must never keep a PC from starting: whatever goes wrong here, the caller measures `tgos-settings:unreadable`, and the
# caller ends it after a time limit. The files' contents have a time limit of their own (READ_LIMIT): on a slow disk the
# kinds whose files were not all read say `?`.
set -u
set -f
export LC_ALL=C
SYSROOT=/sysroot
OUT=/run/tgos-settings
READ_LIMIT=20                                          # seconds for the files' contents
MAX_ENTRIES=20000                                      # names in one tree; a tree with more is not read
CHUNK=400                                              # files for one sha256sum
KINDS="services dropins switches loader kernel devices rights scripts programs extensions mounts other"

declare -A count=() unread=()
for k in $KINDS; do count[$k]=0; done

umask 077
mkdir -p "$OUT" && cd "$OUT" && : > changed || exit 1

changed() {                                            # kind, A (added) M (changed) D (removed), path
    count[$1]=$(( ${count[$1]} + 1 ))
    printf '%s %s %s\0' "$1" "$2" "$3" >> changed
}

# The kind of a difference at path $1 whose file type is $2, in $kind. systemd and its helpers read the same folder names below
# /etc, /usr/local/lib and /usr/local/share, so one table holds for all three. A folder itself is judged as what lies in it.
kind_of() {
    local name=${1#/etc/}
    [ "$2" != d ] || name=$name/
    kind=other
    case "$1" in
        /usr/local/lib/*|/usr/local/share/*)  name=${name#/usr/local/*/}; kind=programs ;;
        /usr/local/*)  kind=programs; return ;;
    esac
    case "$name" in
        # what starts a service without being one: a start link, an alias, a link to /dev/null (switched off), a preset
        systemd/system/*.wants/*|systemd/system/*.requires/*|systemd/system/*.upholds/*|systemd/system-preset/*|\
        systemd/user/*.wants/*|systemd/user/*.requires/*|systemd/user/*.upholds/*|systemd/user-preset/*)  kind=switches ;;
        systemd/system/*.d/*|systemd/user/*.d/*|containers/systemd/*.d/*)  kind=dropins ;;
        systemd/system/*|systemd/user/*)  kind=services; [ "$2" != l ] || kind=switches ;;
        systemd/system.control/*|systemd/user.control/*|systemd/system.attached/*|systemd/*-generators/*|\
        containers/systemd/*|init.d/*|rc.d/*|rc[0-6].d/*|rc.local|xinetd.d/*)  kind=services ;;
        # systemd's own settings, and the files with variables and options that services read
        systemd/*|sysconfig/*)  kind=dropins ;;
        default/grub)  kind=kernel ;;
        default/*)  kind=dropins ;;
        ld.so.*|tunables.conf|environment|environment.d/*)  kind=loader ;;
        modprobe.d/*|modules-load.d/*|depmod.d/*|sysctl.conf|sysctl.d/*|binfmt.d/*|dracut.conf|dracut.conf.d/*|kernel/*|\
        grub.d/*|dkms/*|akmods/*|bpf*|udev-hid-bpf/*|firmware/*)  kind=kernel ;;
        udev/*)  kind=devices ;;
        polkit-1/*|pam.d/*|pam.conf|security/*|sudoers|sudoers.d/*|sudo.conf|dbus-1/*|selinux/*|audit/*|authselect/*|ssh/*|\
        userdb/*|sssd/*|ima/*|ipe/*|tgos/*|nsswitch.conf)  kind=rights ;;
        NetworkManager/dispatcher.d/*|ModemManager/*|ppp/*|request-key*|greenboot/*|tuned/*|smartmontools/*|mcelog/*|logrotate*|\
        shadow-maint/*|cron*|anacrontab|at.*|profile|profile.d/*|bashrc|xdg/autostart/*|X11/*|plasmalogin/*|plasmalogin.conf*)
            kind=scripts ;;
        # what a start lays over the system, or writes into it, after this comparison
        extensions/*|confexts/*|portables/*|tmpfiles.d/*|sysusers.d/*|credstore*|repart.d/*|sysupdate*)  kind=extensions ;;
        alternatives/*|alternatives-admindir/*)  kind=programs ;;
    esac
}

# Names under /etc that every PC changes by itself, or that hold what the player sets up and that decide nothing about what
# runs. The accounts are looked at below (a second root account), and fstab's lines too.
ignored() {
    case "$1" in
        /machine-id|/hostname|/machine-info|/hosts|/localtime|/adjtime|/locale.conf|/vconsole.conf|/resolv.conf|/mtab|/.updated|\
        /.pwd.lock|/passwd|/passwd-|/group|/group-|/shadow|/shadow-|/gshadow|/gshadow-|/subuid|/subuid-|/subgid|/subgid-|\
        /fstab|/crypttab|/NetworkManager/system-connections/*|/ssh/ssh_host_*_key|/ssh/ssh_host_*_key.pub)  return 0 ;;
    esac
    return 1
}

# One tree's names, each as "<type>:<mode>:<uid>:<gid>:<size>/<path>" NUL "<link target>" NUL. find's own exit code says
# whether all of it could be read.
list_tree() { find "$1" -mindepth 1 -printf '%y:%m:%U:%G:%s/%P\0%l\0' > "$2" 2> /dev/null; }

unreadable() { echo "tgos-settings:unreadable"; rm -f changed tree.was tree.is; exit 0; }

# Tell apart files of the same size: the bytes of ./<path> under /etc and /usr/etc, both trees at the same time.
hash_files() {                                         # folder, output file, then the paths
    local dir=$1 out=$2 left
    shift 2
    cd "$dir" || return 1
    while [ "$#" -gt 0 ]; do
        left=$((READ_LIMIT - SECONDS + START))
        [ "$left" -gt 0 ] || return 1
        timeout -s KILL "$left" sha256sum -bz -- "${@:1:CHUNK}" 2> /dev/null
        shift $(( $# < CHUNK ? $# : CHUNK ))
    done > "$OUT/$out"
}
same_bytes() {
    local -A was=() is=()
    local line path pid
    [ "$#" -gt 0 ] || return 0
    START=$SECONDS
    hash_files "$SYSROOT/usr/etc" tree.was "$@" &
    pid=$!
    ( hash_files "$SYSROOT/etc" tree.is "$@" )
    wait "$pid"
    while IFS= read -r -d '' line; do was[${line:66}]=${line:0:64}; done < tree.was
    while IFS= read -r -d '' line; do is[${line:66}]=${line:0:64}; done < tree.is
    for path in "$@"; do
        [ -n "${was[$path]:-}" ] && [ "${was[$path]}" = "${is[$path]:-}" ] && continue
        kind_of "/etc/${path#./}" f
        if [ -n "${was[$path]:-}" ] && [ -n "${is[$path]:-}" ]; then
            changed "$kind" M "/etc/${path#./}"
        else
            unread[$kind]=1                            # a read error, or the time is over
        fi
    done
}

etc_differences() {
    local -A meta=() link=() seen=()
    local head target path type n=0
    local -a both=()
    list_tree "$SYSROOT/usr/etc" tree.was && list_tree "$SYSROOT/etc" tree.is && [ -s tree.was ] || unreadable
    while IFS= read -r -d '' head && IFS= read -r -d '' target; do
        [ $((n += 1)) -le "$MAX_ENTRIES" ] || unreadable
        path=/${head#*/}
        head=${head%%/*}
        case "$head" in f*) ;; *) head=${head%:*} ;; esac                   # a size says something for a file only
        meta[$path]=$head
        link[$path]=$target
    done < tree.was
    n=0
    while IFS= read -r -d '' head && IFS= read -r -d '' target; do
        [ $((n += 1)) -le "$MAX_ENTRIES" ] || unreadable
        path=/${head#*/}
        head=${head%%/*}
        type=${head%%:*}
        [ "$type" = f ] || head=${head%:*}
        seen[$path]=1
        ignored "$path" && continue
        if [ -z "${meta[$path]:-}" ]; then
            [ "$type" = d ] && continue                                     # an added folder alone does nothing
            kind_of "/etc$path" "$type"
            changed "$kind" A "/etc$path"
        elif [ "${meta[$path]}" != "$head" ] || [ "${link[$path]}" != "$target" ]; then
            kind_of "/etc$path" "$type"
            changed "$kind" M "/etc$path"
        elif [ "$type" = f ]; then
            both+=(".$path")
        fi
    done < tree.is
    for path in "${!meta[@]}"; do
        type=${meta[$path]%%:*}
        # of a removed folder only its files count, which are in the list themselves
        if [ -n "${seen[$path]:-}" ] || [ "$type" = d ] || ignored "$path"; then continue; fi
        kind_of "/etc$path" "$type"
        changed "$kind" D "/etc$path"
    done
    same_bytes ${both[@]+"${both[@]}"}
}

# A second account with root's number is a root account, whatever its name; /etc/passwd itself differs on every PC.
root_accounts() {
    local name number
    while IFS=: read -r name _ number _ || [ -n "$name" ]; do
        case "$number" in
            ""|0*|*[!0-9]*) [ "$name" = root ] || [ -z "$name$number" ] || changed rights A "/etc/passwd: $name" ;;
        esac
    done < "$SYSROOT/etc/passwd" || unread[rights]=1
}

# /etc/fstab is every PC's own. A line counts when it mounts something anywhere but where people keep their files, or when
# its type names a program to run. In $var_line: what the file says about /var.
var_line=""
mounts() {
    local what where type options
    [ -e "$SYSROOT/etc/fstab" ] || return 0
    while read -r what where type options _ || [ -n "$what" ]; do        # the last line may have no end
        case "$what" in ""|"#"*) continue ;; esac
        if [ "$where" = /var ] && [ -z "$var_line" ]; then
            var_line="$what $type $options"
            continue
        fi
        case "$where" in
            */../*|*/..|*\\05[67]*) ;;                                        # a way out of the folders below, also written as a number
            /|/boot|/boot/efi|/efi|/home|/var/home|/var/log|/var/tmp|/tmp|none|swap|\
            /home/*|/var/home/*|/mnt/*|/var/mnt/*|/media/*|/var/media/*|/run/media/*|/srv/*|/var/srv/*)
                case "$type" in *[!a-z0-9_.,-]*) ;; *) continue ;; esac ;;
        esac
        changed mounts A "/etc/fstab: $where"
    done < "$SYSROOT/etc/fstab" || unread[mounts]=1
}

# The system's /var, in $VAR. ostree mounts it later: it is the folder `var` beside the deployment's, unless /etc/fstab has a
# /var of its own. That one is read where it is a subvolume of the disk the system is on (Fedora's installer makes it so),
# mounted read-only for the reading; another one is not.
VAR=""
find_var() {
    local word deploy what type options dev root fields subvol=""
    if [ -z "$var_line" ]; then
        read -r word < /proc/cmdline
        for word in $word; do
            case "$word" in ostree=*) break ;; esac
        done
        deploy=$(readlink -e "$SYSROOT/sysroot${word#ostree=}") || return 1
        VAR=${deploy%/deploy/*}/var
        [ -d "$VAR" ] && ! [ -L "$VAR" ]
        return
    fi
    read -r what type options <<< "$var_line"
    [ "$type" = btrfs ] || return 1
    case "$what" in
        UUID=*[!0-9a-fA-F-]*) return 1 ;;
        UUID=*) dev=/dev/disk/by-uuid/${what#UUID=} ;;
        /dev/*) dev=$what ;;
        *) return 1 ;;
    esac
    while read -r -a fields; do
        [ "${fields[4]:-}" = "$SYSROOT/sysroot" ] && root=${fields[*]: -2:1}
    done <<< "$mounted_now"
    [ "$(readlink -e "$dev")" = "$(readlink -e "${root:-none}")" ] && [ -b "$dev" ] || return 1
    case ",$options," in
        *,subvol=*) subvol=${options##*subvol=}; subvol=subvol=${subvol%%,*} ;;
        *,subvolid=*) subvol=${options##*subvolid=}; subvol=subvolid=${subvol%%,*} ;;
        *) return 1 ;;
    esac
    mkdir -p var && mount -t btrfs -o "ro,nosuid,nodev,noexec,$subvol" "$dev" "$OUT/var" || return 1
    mounted=1
    VAR=$OUT/var
}

# What lies at $3 below /var, which the running system knows as $2: every file and link there counts, in the kind $1, or in the
# one of its name where $1 is -. With $4 (find's options) only some of it.
place() {
    local part="" rel kind type path n=0
    for rel in ${3//\// }; do
        part=$part/$rel
        if [ -L "$VAR$part" ]; then                    # in the initrd a link may lead elsewhere than on the running system
            [ "$1" != - ] || set -- programs "$2"
            changed "$1" A "$2 (a link on the way)"
            return
        fi
    done
    [ -e "$VAR$part" ] || return 0
    find "$VAR$part" ${4:-! -type d} -printf '%y/%P\0' > tree.is 2> /dev/null || return 1
    while IFS= read -r -d '' path; do
        [ $((n += 1)) -le "$MAX_ENTRIES" ] || return 1
        type=${path%%/*}
        path=${path#*/}
        path=$2${path:+/$path}
        case "$path" in /usr/local/share/fonts/*) continue ;; esac
        kind=$1
        [ "$kind" != - ] || kind_of "$path" "$type"
        changed "$kind" A "$path"
    done < tree.is
}
places() {
    local bad=0 top="-mindepth 1 -maxdepth 1"
    place - /usr/local usrlocal || bad=1
    place extensions /var/lib/extensions lib/extensions "$top" || bad=1
    place extensions /var/lib/extensions.mutable lib/extensions.mutable "$top" || bad=1
    place extensions /var/lib/confexts lib/confexts "$top" || bad=1
    place extensions /var/lib/portables lib/portables "$top" || bad=1
    place switches /var/lib/systemd/linger lib/systemd/linger || bad=1
    place rights /var/lib/systemd/home lib/systemd/home "-name *.identity" || bad=1
    place rights /root/.ssh roothome/.ssh "-name authorized_keys*" || bad=1
    place programs /root/.local/lib roothome/.local/lib || bad=1
    place services /var/lib/waydroid/waydroid.cfg lib/waydroid/waydroid.cfg || bad=1
    local home
    for home in "/root roothome" "/var/lib/plasmalogin lib/plasmalogin"; do       # the accounts with programs before a login
        place services "${home% *}/.config/systemd" "${home#* }/.config/systemd" || bad=1
        place services "${home% *}/.local/share/systemd" "${home#* }/.local/share/systemd" || bad=1
        place loader "${home% *}/.config/environment.d" "${home#* }/.config/environment.d" || bad=1
    done
    return "$bad"
}

# Something mounted over a part of what is read here would hide it.
covered() {
    local fields
    while read -r -a fields; do
        case "${fields[4]:-}" in "$SYSROOT"/usr|"$SYSROOT"/usr/*|"$SYSROOT"/etc/*) return 0 ;; esac
    done <<< "$mounted_now"
    return 1
}

mounted=0
{ mounted_now=$(< /proc/self/mountinfo); } 2> /dev/null && ! covered || unreadable          # read whole first (E-370)
etc_differences
root_accounts
mounts
find_var && places || for k in services dropins switches loader kernel devices rights scripts programs extensions; do unread[$k]=1; done
[ "$mounted" = 0 ] || umount "$OUT/var"
rm -f tree.was tree.is
word="tgos-settings:v1"
for k in $KINDS; do
    n=${count[$k]}
    [ "$n" -le 9 ] || n=many
    [ -z "${unread[$k]:-}" ] || n='?'
    word="$word;$k=$n"
done
echo "$word"
