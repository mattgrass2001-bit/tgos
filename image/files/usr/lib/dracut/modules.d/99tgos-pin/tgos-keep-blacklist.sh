#!/bin/sh
# TGOS (KI-553, D-472): the kernel keeps only the last module_blacklist= of its command line (D-243). On a PC where somebody added one of their
# own, for a driver that freezes it for example, an update can put TGOS's word behind it, and that driver would load again. So the names that only
# the earlier words have go to modprobe, which udev and every other program here asks to load a driver. /run keeps the file for the real root.
# Its name puts it first: modprobe takes the first "install" line for a name, and the base has some of its own (nf_conntrack, snd_pcm).
# Without a way through modprobe (insmod) root could still load such a driver, which the kernel's own word would refuse.
set -u
set -f                       # no pathname expansion of command-line words
OUT=${1:-/run/modprobe.d}

IFS= read -r cmdline < "${2:-/proc/cmdline}" || :
last="" earlier=""
for w in $cmdline; do
    case "$w" in
        --) break ;;                                         # what follows is not the kernel's
        module[-_]blacklist=*) earlier="$earlier,$last" last="${w#*=}" ;;
    esac
done
IFS=,
names=""
for n in $earlier; do
    case ",$last,$names," in *",$n,"*) continue ;; esac
    case "$n" in "" | *[!A-Za-z0-9_]*) continue ;; esac      # the kernel compares the name inside the file, which has no other characters
    names="$names,$n"
done
[ -n "$names" ] || exit 0
mkdir -p "$OUT" || exit 1
for n in $names; do
    [ -z "$n" ] || printf 'blacklist %s\ninstall %s /usr/bin/false\n' "$n" "$n"        # blacklist: no device brings it; install: nor its name, nor a driver that needs it
done > "$OUT/00-tgos-module-blacklist.conf" || exit 1
echo "tgos-keep-blacklist: the kernel keeps only the last module_blacklist= of its command line, so modprobe refuses these drivers instead: ${names#,}"
