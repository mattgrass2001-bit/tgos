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
# from. Every difference in /etc counts, in the kind kind_of() gives it or as `other`, except what every PC writes there by
# itself and what starts or loads nothing: ignored() by name, own_writing() by name and content.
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
MAX_LIST=8192                                          # KiB for their list: find ends there, however many there are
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
        systemd/user/*.wants/*|systemd/user/*.requires/*|systemd/user/*.upholds/*|systemd/user-preset/*|\
        systemd/ntp-units.d/*|system-update|system-update/|initrd-release|initrd-release/|bootc-destructive-cleanup|\
        bootc-destructive-cleanup/)  kind=switches ;;
        systemd/system/*.d/*|systemd/user/*.d/*|systemd/system.control/*.d/*|containers/systemd/*.d/*)  kind=dropins ;;
        systemd/system/*|systemd/user/*)  kind=services; [ "$2" != l ] || kind=switches ;;
        systemd/system.control/*|systemd/user.control/*|systemd/system.attached/*|systemd/*-generators/*|xdg/systemd*|\
        containers/systemd/*|dbus-1/system-services/*|init.d/*|rc.d/*|rc[0-6].d/*|rc.local|xinetd.d/*)  kind=services ;;
        # shell code of root's programs, and settings that name a program for root to run
        systemd/zram-generator.conf*|sysconfig/network*|sysconfig/raid-check|sysconfig/btrfsmaintenance|\
        default/btrfsmaintenance|default/steamos-btrfs|default/cec-control|default/waydroid-launcher|uupd/*|distrobox/*|bees/*|\
        NetworkManager/dispatcher.d/*|NetworkManager/dnsmasq*|NetworkManager/VPN/*|ModemManager/*|ppp/*|request-key*|greenboot/*|\
        smartmontools/*|mcelog/*|mdadm.conf*|lvm/*|audit/*|logrotate*|shadow-maint/*|cron*|anacrontab|at.*|profile|\
        profile.d/*|bashrc|xdg/autostart/*|X11/*|plasmalogin/*|plasmalogin.conf*)  kind=scripts ;;
        default/grub|sysconfig/grub|grub.d/*|grub2*|tuned/bootcmdline|modprobe.d/*|modules-load.d/*|depmod.d/*|\
        rdma/modules/*|sysctl.conf|sysctl.d/*|binfmt.d/*|dracut.conf|dracut.conf.d/*|kernel/*|dkms/*|akmods/*|bpf*|ima/*|ipe/*|smack/*)  kind=kernel ;;
        tuned/*)  kind=scripts ;;
        udev/*|systemd/hwdb/*|udev-hid-bpf/*|usb_modeswitch*|firmware/hid/bpf/*)  kind=devices ;;
        firmware/*)  kind=kernel ;;
        # who may do what, who may log in, and where the next version may come from
        polkit-1/*|pam.d/*|pam.conf|security/*|sudoers|sudoers.d/*|sudo.conf|dbus-1/*|selinux/*|authselect/*|ssh/*|userdb/*|\
        systemd/home/*|sysusers.d/*|sssd/*|tgos/*|nsswitch.conf|login.defs|shells|verity.d/*|ostree/*|rpm-ostreed.conf*|pki/containers/*|\
        containers/policy.json|containers/registries*|containers/certs.d/*)  kind=rights ;;
        # which libraries and variables programs get
        ld.so.*|tunables.conf|environment|environment.d/*|pki/tls/*.cnf|pki/tls/openssl.d/*|ssl/openssl.cnf|crypto-policies/*|\
        pkcs11/*|pki/nssdb/*|gss/*|krb5.conf*|sasl2/*|reader.conf.d/*|opensc*|libblockdev/*|tpm2-tss/*|wpa_supplicant/*|vulkan/*|\
        glvnd/*|egl/*|OpenCL/*)  kind=loader ;;
        # what a start lays over the system, or writes into it, after this comparison
        extensions/*|extension-release.d/*|confexts/*|portables/*|systemd/portable/*|tmpfiles.d/*|credstore*|sysupdate*)
            kind=extensions ;;
        repart.d/*|fstab|crypttab|veritytab|integritytab|clonetab)  kind=mounts ;;
        # systemd's own settings, and the files with variables and options that services read
        systemd/*|sysconfig/*|default/*|rpcbind.conf|cpupower-service.conf)  kind=dropins ;;
        alternatives/*|alternatives-admindir/*)  kind=programs ;;
    esac
}

# Names under /etc that a PC writes by itself (seen on a PC straight from the installer, E-650), or in which the desktop keeps
# what a player sets up there, and that start or load nothing: the PC's name, clock, language and keyboard, its networks and
# printers, the lists that programs write again at each start, marks of steps that are done. /etc/passwd, /etc/group and
# /etc/fstab are looked at below. Passwords (/etc/shadow) are not looked at. $1 path, $2 file type. A link in the place of a file
# is not what a PC writes there, except for the names in the first case (accounts() below refuses a link for its three).
ignored() {
    if [ "$2" = l ]; then
        case "$1" in /localtime|/mtab|/resolv.conf|/printcap|/motd.d/boot-status|/issue.d/*|/passwd|/group|/machine-id) return 0 ;; esac
        return 1
    fi
    case "$1" in
        /machine-id|/hostname|/machine-info|/hosts|/localtime|/adjtime|/resolv.conf|/mtab|/printcap|\
        /passwd|/passwd-|/group|/group-|/shadow|/shadow-|/gshadow|/gshadow-|/subuid|/subuid-|/subgid|/subgid-|/fstab|/crypttab|\
        /.updated|/.pwd.lock|/.linuxbrew|/.fedora-kinoite-plasmalogin-workaround|/.rpm-ostree-shadow-mode-fixed*.stamp|/bazzite/*|\
        /NetworkManager/system-connections/*|/ssh/ssh_host_*_key|/ssh/ssh_host_*_key.pub|\
        /cups/printers.conf*|/cups/classes.conf*|/cups/subscriptions.conf*|/cups/lpoptions|/cups/ssl/*|/luks-keys/*|/filesystems|\
        /firewalld/firewalld.conf*|/firewalld/zones/*.xml|/firewalld/zones/*.xml.old|/firewalld/services/*.xml*|\
        /pki/ca-trust/extracted/java/cacerts|/audit/audit.rules|/audit/audit.rules.prev|/nvme/hostid|/nvme/hostnqn|/sysconfig/anaconda|\
        /lvm/devices/*|/lvm/archive/*|/lvm/backup/*|/lvm/cache/*|/tuned/active_profile|/tuned/profile_mode|\
        /tuned/ppd_base_profile|/tuned/post_loaded_profile|/cardwire/cardwire.toml|/fonts/local.conf|/motd.d/boot-status|\
        /issue.d/*|/selinux/targeted/active/commit_num)  return 0 ;;    # (the last one counts how often SELinux's policy was built)
    esac
    return 1
}

# Names of the same sort whose place could hold more: they are left out only while they say what the PC itself writes there.
# $1 path, $2 file type, mode, owner and size, $3 a link's target. Without comments and empty lines, each line must fit $only.
own_writing() {
    local only line word='"?[A-Za-z0-9_.,:@()+-]*"?' control='^/systemd/system\.control/(user\.slice|user-[0-9]+\.slice|user@[0-9]+\.service)\.d/50-(MemoryMin|MemoryLow|CPUWeight|IOWeight)\.conf$'
    case "$1" in
        /systemd/system/default.target)                # the installer's
            [ "${2%%:*}$3" = l/usr/lib/systemd/system/graphical.target ]; return ;;
        /pki/ca-trust/extracted/pem/directory-hash)    # the folder's mode, which update-ca-trust sets; what lies in it counts
            [ "$2" = d:555:0:0 ]; return ;;
        /cups)                                         # cupsd gives the folder to its group lp, which is 7 in every version
            [ "$2" = d:755:0:7 ]; return ;;
        # empty on every PC; the last one gets the commands that the drivers of old printers may run
        /modprobe.d/tuned.conf|/sysconfig/network|/foomatic/hashes.d/hashes.foomatic-opt-update)  only='^$' ;;
        # Bazzite's base up to 0.1.9 wrote it again at each start, without the comments, and the file stays after an update (E-652)
        /crypto-policies/config)  only='^DEFAULT$' ;;
        # the language and the keyboard: shells of root's read the first two as shell code (profile.d/lang.sh, unicode_start)
        /locale.conf)  only="^(LANG|LANGUAGE|LC_[A-Z]+)=$word\$" ;;
        /vconsole.conf)  only="^(KEYMAP|KEYMAP_TOGGLE|FONT|FONT_MAP|FONT_UNIMAP|XKB(LAYOUT|MODEL|VARIANT|OPTIONS))=$word\$" ;;
        /X11/xorg.conf.d/00-keyboard.conf)
            only='^(Section "InputClass"|EndSection|[[:blank:]]+(Identifier|MatchIsKeyboard|Option "Xkb(Layout|Model|Variant|Options)") "[A-Za-z0-9_.,:()+-]*")$' ;;
        /tuned/bootcmdline)  only='^TUNED_BOOT_(CMDLINE|INITRD_ADD)=("")?$' ;;
        /sysctl.d/50-kde-inotify-survey-max_user_*.conf)  only='^fs\.inotify\.max_user_(watches|instances) ?= ?[0-9]+$' ;;
        *)  [[ $1 =~ $control ]] || return 1           # uresourced's, for each account that logs in, the login screen's too
            only="^(\\[(Slice|Service)\\]|${BASH_REMATCH[2]}=[0-9]+)\$" ;;
    esac
    [[ $2 =~ ^f:[46][04][04]:0:0(:|$) ]] || return 1
    text_of "etc$1" 4096 || return 1
    while IFS= read -r line; do
        case "$line" in ""|[#\;]*) [[ $line =~ [^[:print:][:blank:]] ]] && return 1; continue ;; esac
        [[ $line =~ $only ]] || return 1
    done <<< "$text"
    return 0
}

# A small file of the system in $text. Not a link, which may lead elsewhere in the initrd, and not a file with a zero byte, which
# ends a line for some programs and not for this shell.
text_of() {                                            # path below the system's root, the most characters
    text=""
    [ ! -L "$SYSROOT/$1" ] && [ -f "$SYSROOT/$1" ] && [ -r "$SYSROOT/$1" ] && ! IFS= read -r -d '' -n "$2" text < "$SYSROOT/$1"
}

differs() {                                            # A or M, path below /etc, type:mode:owner..., a link's target
    ignored "$2" "${3%%:*}" || own_writing "$2" "$3" "$4" && return
    kind_of "/etc$2" "${3%%:*}"
    changed "$kind" "$1" "/etc$2"
}

# The names in a folder, each as "<type>:<mode>:<uid>:<gid>[:<size of a file>]/<path>" NUL "<link target>" NUL. find's own exit
# code says whether all of it could be read.
list_tree() { names_in "$1" "$2" -mindepth 1 '(' -type f -printf '%y:%m:%U:%G:%s/%P\0%l\0' -o -printf '%y:%m:%U:%G/%P\0%l\0' ')'; }
names_in() {                                           # folder, output file, find's options
    local folder=$1 out=$2
    shift 2
    { ( ulimit -f "$MAX_LIST" && exec find "$folder" "$@" ) > "$out"; } 2> /dev/null
}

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
    local -a a b
    local -A was=() is=()
    local line path pid n
    [ "$#" -gt 0 ] || return 0
    START=$SECONDS
    hash_files "$SYSROOT/usr/etc" tree.was "$@" &
    pid=$!
    ( hash_files "$SYSROOT/etc" tree.is "$@" )
    wait "$pid"
    mapfile -d '' -t a < tree.was
    mapfile -d '' -t b < tree.is
    if [ "${#a[@]}" = "$#" ] && [ "${#b[@]}" = "$#" ]; then            # all were read, so both lists have the same order
        for n in "${!a[@]}"; do
            [ "${a[n]}" = "${b[n]}" ] || was[${a[n]:66}]=1
        done
        for path in "${!was[@]}"; do differs M "${path#.}" f:600:0:0 ""; done      # (mode and owner are the version's own here)
        return
    fi
    for line in "${a[@]}"; do was[${line:66}]=${line:0:64}; done
    for line in "${b[@]}"; do is[${line:66}]=${line:0:64}; done
    for path in "$@"; do
        if [ -n "${was[$path]:-}" ] && [ -n "${is[$path]:-}" ]; then
            [ "${was[$path]}" = "${is[$path]}" ] || differs M "${path#.}" f:600:0:0 ""
        elif ! ignored "${path#.}" f; then
            kind_of "/etc${path#.}" f
            unread[$kind]=1                            # a read error, or the time is over
        fi
    done
}

# What is in both trees with the same properties and target needs no further look, except for a file's bytes. Bash is slow, so
# each of the thousands of names gets one test, and only what differs gets the others.
etc_differences() {
    local -a list both=()
    local -A was=() same=() before=() now=()
    local key target path type n
    list_tree "$SYSROOT/usr/etc" tree.was && list_tree "$SYSROOT/etc" tree.is && [ -s tree.was ] || unreadable
    mapfile -d '' -t list < tree.was
    [ "${#list[@]}" -le $((2 * MAX_ENTRIES)) ] || unreadable
    for ((n = 0; n < ${#list[@]}; n += 2)); do was[${list[n]}]=/${list[n + 1]}; done
    mapfile -d '' -t list < tree.is
    [ "${#list[@]}" -le $((2 * MAX_ENTRIES)) ] || unreadable
    for ((n = 0; n < ${#list[@]}; n += 2)); do
        key=${list[n]}
        if [ "${was[$key]:-}" = "/${list[n + 1]}" ]; then
            same[$key]=1
            [ "${key:0:1}" != f ] || both+=("./${key#*/}")
        else
            now[/${key#*/}]=${key%%/*}/${list[n + 1]}
        fi
    done
    for key in "${!was[@]}"; do
        [ -n "${same[$key]:-}" ] || before[/${key#*/}]=$key
    done
    for path in "${!now[@]}"; do
        key=${now[$path]%%/*}
        target=${now[$path]#*/}
        if [ -n "${before[$path]:-}" ]; then
            differs M "$path" "$key" "$target"
            continue
        elif [ "${key:0:1}" = d ]; then                                     # an added folder alone does nothing,
            case "$path" in                                                 # but of these names the existence is asked for
                /system-update|/initrd-release|/bootc-destructive-cleanup|/nologin) ;;
                *) continue ;;
            esac
        fi
        differs A "$path" "$key" "$target"
    done
    for path in "${!before[@]}"; do
        type=${before[$path]%%:*}
        # of a removed folder only its files count, which are in the list themselves
        if [ -n "${now[$path]:-}" ] || [ "$type" = d ] || ignored "$path" "$type"; then continue; fi
        kind_of "/etc$path" "$type"
        changed "$kind" D "/etc$path"
    done
    same_bytes ${both[@]+"${both[@]}"}
}

# /etc/passwd and /etc/group are every PC's own. A line counts when it gives another name root's number or one of the version's
# accounts, or an account of the version (/usr/lib/passwd) another number, group, home folder or shell: a line here comes before
# the version's own, and the login screen's programs are looked for in its account's home folder. In /etc/group one counts that
# puts an account of the version into a group or gives a group of the version another number. And a PC without an id of its own
# takes the start for its first and applies the presets.
accounts() {
    local name number group home shell members member file odd='[^][A-Za-z0-9_.@$-]'
    local -A own=() number_of=() group_of=()
    for file in usr/lib/passwd usr/etc/passwd; do
        text_of "$file" 262143 || unread[rights]=1
        while IFS=: read -r name _ number group _ home shell; do
            own[/$name]=$number:$group:$home:$shell number_of[/$number]=1
        done <<< "$text"
    done
    text_of etc/passwd 262143 || unread[rights]=1
    while IFS=: read -r name _ number group _ home shell; do
        [ -n "$name$number" ] || continue
        if [ -n "${own[/$name]:-}" ]; then
            [ "${own[/$name]}" = "$number:$group:$home:$shell" ] || changed rights M "/etc/passwd: $name"
        elif [[ -z $name || $name =~ $odd || ! $number =~ ^[1-9][0-9]*$ || -n ${number_of[/$number]:-} ]]; then
            changed rights A "/etc/passwd: $name"
        fi
    done <<< "$text"
    for file in usr/lib/group usr/etc/group; do
        text_of "$file" 262143 || unread[rights]=1
        while IFS=: read -r name _ number _; do group_of[/$name]=$number; done <<< "$text"
    done
    text_of etc/group 262143 || unread[rights]=1
    while IFS=: read -r name _ number members; do
        [ -n "$name$number" ] || continue
        if [[ -z $name || $name =~ $odd || ! $number =~ ^(0|[1-9][0-9]*)$ || ${group_of[/$name]:-$number} != "$number" ]]; then
            changed rights M "/etc/group: $name"
            continue
        fi
        for member in ${members//,/ }; do
            [ -n "${own[/$member]:-}" ] && [ "$member" != root ] && changed rights M "/etc/group: $name"
        done
    done <<< "$text"
    text_of etc/machine-id 64 || text=uninitialized
    case "$text" in uninitialized*) changed switches M /etc/machine-id ;; esac
}

# /etc/fstab is every PC's own. A line counts when it mounts something anywhere but where people keep their files, when its type
# is not one of the drives' (`mount` starts a program for the others, and some of those run a command that the line names), or
# when an option of systemd's asks for more than the mount, such as the start of a service. In $var_line: what it says about /var.
var_line=""
drives=()                                              # the folders of the lines that do not count
drive() {                                              # type, options
    local option
    [[ $1 =~ ^(btrfs|ext[234]|xfs|f2fs|vfat|exfat|ntfs|ntfs3|ntfs-3g|udf|iso9660|cifs|smb3|nfs|nfs4|tmpfs|swap|auto|none)$ ]] || return 1
    case "${2//\\040/}" in *\\*) return 1 ;; esac              # a character written as its number
    local IFS=, known='^(x-initrd\.mount|x-systemd\.(automount|growfs|rw-only|(device|idle|mount)-timeout=.*|(after|wants|requires)=network-online\.target))$'
    for option in $2; do
        if [[ $option == *x-systemd.* || $option == *x-initrd.* ]] && ! [[ $option =~ $known ]]; then return 1; fi
    done
}
mounts() {
    local what where type options
    [ -e "$SYSROOT/etc/fstab" ] || [ -L "$SYSROOT/etc/fstab" ] || return 0
    text_of etc/fstab 262143 || unread[mounts]=1       # a link, too: systemd reads what it leads to
    while read -r what where type options _; do
        case "$what" in ""|"#"*) continue ;; esac
        if [ "$where" = /var ] && [ -z "$var_line" ]; then
            var_line="$what $type $options"
            drive "$type" "$options" && continue
        fi
        case "${where//\\040/}" in
            */../*|*/..|*\\*) ;;                                             # a way out of the folders below, or a character as its number
            /|/boot|/boot/efi|/efi|/home|/var/home|/var/log|/var/tmp|/tmp|none|swap|\
            /home/*|/var/home/*|/mnt/*|/var/mnt/*|/media/*|/var/media/*|/run/media/*|/srv/*|/var/srv/*)
                drive "$type" "$options" && drives+=("$where") && continue ;;
        esac
        changed mounts A "/etc/fstab: $where"
    done <<< "$text"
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

# Is the path $1 below /var, or a folder on the way to it, a link? In the initrd it may lead elsewhere than on the running system.
link_below() {
    local IFS=/ part="" name
    for name in $1; do
        part=$part/$name
        [ ! -L "$VAR$part" ] || return 0
    done
    return 1
}

# A drive's folder that is a link: it is mounted where the link leads. /home, /mnt, /media and /srv are the version's own links
# into /var. A link in a person's own folders is not seen where /var/home is a file system of its own.
drives_on_links() {
    local where below
    for where in ${drives[@]+"${drives[@]}"}; do
        below=${where#/var}
        case "$where" in
            /home*|/mnt*|/media*|/srv*|/var/*) ! link_below "${below//\\040/ }" || changed mounts A "/etc/fstab: $where (a link)" ;;
        esac
    done
    return 0
}

# What lies at $3 below /var, which the running system knows as $2: every file and link there counts, in the kind $1, or in the
# one of its name where $1 is -. With $4 (find's options) only some of it.
place() {
    local kind type path n=0
    if link_below "$3"; then
        [ "$1" != - ] || set -- programs "$2"
        changed "$1" A "$2 (a link on the way)"
        return
    fi
    [ -e "$VAR/$3" ] || return 0
    names_in "$VAR/$3" tree.is ${4:-! -type d} -printf '%y/%P\0' || return 1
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
    place rights /var/lib/systemd/home lib/systemd/home "( -name *.identity -o -name *.public ) ! -name local.public" || bad=1
    place rights /root/.ssh roothome/.ssh "-name authorized_keys*" || bad=1
    place programs /root/.local/lib roothome/.local/lib || bad=1
    place scripts /root/.distroboxrc roothome/.distroboxrc || bad=1           # shell code for the daily update
    place scripts /root/.config/distrobox roothome/.config/distrobox || bad=1
    place rights /root/.config/containers roothome/.config/containers || bad=1
    place services /var/lib/waydroid/waydroid.cfg lib/waydroid/waydroid.cfg || bad=1
    place loader /var/lib/sss/pubconf/krb5.include.d lib/sss/pubconf/krb5.include.d || bad=1        # the version's krb5.conf.d includes it
    local home below
    for home in "/root roothome" "/var/lib/plasmalogin lib/plasmalogin"; do       # the accounts with programs before a login
        place services "${home% *}/.config/systemd" "${home#* }/.config/systemd" || bad=1
        place services "${home% *}/.local/share/systemd" "${home#* }/.local/share/systemd" || bad=1
        place loader "${home% *}/.config/environment.d" "${home#* }/.config/environment.d" || bad=1
        place scripts "${home% *}/.config/autostart" "${home#* }/.config/autostart" || bad=1
        # what the account's bus starts, and code of the desktop: the login screen's compositor sees the password being typed
        for below in dbus-1 kwin plasma kpackage; do
            place programs "${home% *}/.local/share/$below" "${home#* }/.local/share/$below" || bad=1
        done
    done
    return "$bad"
}

# Something mounted over a part of what is read here would hide it.
covered() {
    local fields etc=0
    while read -r -a fields; do
        case "${fields[4]:-}" in
            "$SYSROOT"/usr|"$SYSROOT"/usr/*|"$SYSROOT"/etc/*) return 0 ;;
            "$SYSROOT"/etc) etc=$((etc + 1)) ;;                              # ostree's own mount is one
        esac
    done <<< "$mounted_now"
    [ "$etc" -gt 1 ]
}

mounted=0
{ mounted_now=$(< /proc/self/mountinfo); } 2> /dev/null && ! covered || unreadable          # read whole first (E-370)
etc_differences
accounts
mounts
find_var && drives_on_links && places || for k in services dropins switches loader kernel devices rights scripts programs extensions; do unread[$k]=1; done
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
