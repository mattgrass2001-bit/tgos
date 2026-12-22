# greenboot's own program at a shutdown with a loaded update, and at the next start, with stand-ins for the programs around it (E-334).
# The kernel's start and GRUB's choice are not run: the script writes down the state that they would leave.
# usage, as root on a throwaway Linux machine: unshare -m bash matrix.sh GREENBOOT EDITENV
#   GREENBOOT  the program to try; EDITENV  GRUB's grub2-editenv (called grub-editenv on Debian and Ubuntu)
# Real: greenboot, grub2-editenv, an ext4 /boot (a loop file). Stand-ins: bootc and rpm-ostree (they print a prepared status; `rpm-ostree status`
# fails when its service "has ended"; `bootc rollback` refuses a version without an image, as bootc's source does), systemctl, journalctl,
# systemd-detect-virt (greenboot does nothing in a container). Nothing is restarted.
set -u
GB=$(realpath "$1"); ED=$(realpath "$2"); W=$(mktemp -d); export W; mount --make-rprivate /; mkdir "$W/bin"
truncate -s 16M "$W/boot.img"; mkfs.ext4 -q "$W/boot.img"; mount -o loop "$W/boot.img" /boot; mkdir -p /boot/grub2
cp "$ED" "$W/bin/grub2-editenv"                                    # before /run is covered
mount -t tmpfs t /run; mkdir -p /run/ostree /etc/motd.d; : > /run/ostree-booted
mount -t tmpfs t /etc/motd.d; for d in /etc/greenboot /usr/lib/greenboot; do mkdir -p $d; mount -t tmpfs t $d; mkdir -p $d/check/required.d; done
printf 'exit $(cat %s/check)\n' "$W" > /etc/greenboot/check/required.d/01-check.sh
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$W/bin/$1"; chmod +x "$W/bin/$1"; }
stub systemd-detect-virt 'echo none; exit 1'
stub journalctl 'exit 0'
stub systemctl 'echo "CALLED systemctl $*" >> $W/calls'
stub bootc 'case "$1" in
status) [ -e $W/bootc-broken ] && { echo "error: Loading sysroot" >&2; exit 1; }; cat $W/bootc.json ;;
rollback) echo "CALLED bootc rollback" >> $W/calls; [ -e $W/other-has-image ] || { echo "error: Rollback is not container image based" >&2; exit 1; } ;;
esac'
stub rpm-ostree 'case "$1" in
status) [ -e $W/service-ended ] && { echo "error: the service cannot be started" >&2; exit 1; }; cat $W/rpmostree.json ;;
rollback) echo "CALLED rpm-ostree rollback" >> $W/calls ;;
esac'
export PATH="$W/bin:$PATH"
image()   { echo "{\"image\":{\"imageDigest\":\"sha256:digest-$1\"},\"ostree\":{\"checksum\":\"checksum-$1\"}}"; }
layered() { echo "{\"image\":null,\"ostree\":{\"checksum\":\"checksum-$1\"}}"; }
var() { grub2-editenv /boot/grub2/grubenv list | sed -n "s/^$1=//p"; }
say() { sed 's/\x1b\[[0-9;]*m//g' "$W/log" | grep -E "WARN|ERROR|^Error|^    .bootc status|No staged|never finalized|Rollback .*successful" | grep -vE "is not a dir|Rollback trigger set" | sed 's/^ */      /'; }

shutdown() { # OLD NEW: kinds of the running version and of the loaded one ("none": nothing loaded)
    local staged=null rpm=""; rm -f "$W/calls"
    [ "$2" = none ] || { staged=$($2 new); rpm='{"staged":true,"booted":false,"checksum":"checksum-new"},'; }
    echo "{\"status\":{\"booted\":$($1 old),\"staged\":$staged,\"rollback\":null,\"rollbackQueued\":false}}" > "$W/bootc.json"
    [ -e "$W/empty" ] && echo '{"status":{"booted":null,"staged":null}}' > "$W/bootc.json"
    echo "{\"deployments\":[$rpm{\"staged\":false,\"booted\":true,\"checksum\":\"checksum-old\"}]}" > "$W/rpmostree.json"
    grub2-editenv /boot/grub2/grubenv create; grub2-editenv /boot/grub2/grubenv set boot_success=1
    "$GB" set-rollback-trigger > "$W/log" 2>&1; local rc=$?
    echo "  shutdown: exit $rc, trigger '$(var greenboot_next_deployment_id)', fallback '$(var fallback)'"; say
}
health() { # TITLE: what greenboot does with this start; the other version's kind is in $other
    rm -f "$W/service-ended" "$W/calls" /etc/motd.d/boot-status; [ "$other" = image ] && : > "$W/other-has-image" || rm -f "$W/other-has-image"
    "$GB" health-check > "$W/log" 2>&1; local rc=$?
    echo "  $1: exit $rc, trigger '$(var greenboot_next_deployment_id)', fallback '$(var fallback)'"; say
    [ -e "$W/calls" ] && sed 's/^/      /' "$W/calls"; [ -e /etc/motd.d/boot-status ] && sed 's/^/      login message: /' /etc/motd.d/boot-status; echo
}
updated() { # OLD NEW: the update runs and is the boot menu's first entry
    echo "{\"status\":{\"booted\":$($2 new),\"staged\":null,\"rollback\":$($1 old),\"rollbackQueued\":false}}" > "$W/bootc.json"
    echo '{"deployments":[{"staged":false,"booted":true,"checksum":"checksum-new"},{"staged":false,"booted":false,"checksum":"checksum-old"}]}' > "$W/rpmostree.json"
    other=$1
}
after() { # OLD NEW: three ways the next start can go, each from the same GRUB environment
    cp /boot/grub2/grubenv "$W/env"
    updated $1 $2; echo 0 > "$W/check"; health "the update runs and is healthy"
    cp "$W/env" /boot/grub2/grubenv; grub2-editenv /boot/grub2/grubenv set boot_counter=0
    updated $1 $2; echo 1 > "$W/check"; health "the update runs, its check fails, the last try"
    [ "$(sed -n 's/^fallback=//p' "$W/env")" = 1 ] || { echo "  the update's kernel does not start: GRUB has no fallback, the PC stays there"; return; }
    cp "$W/env" /boot/grub2/grubenv; echo 0 > "$W/check"; other=$2
    echo "{\"status\":{\"booted\":$($1 old),\"staged\":null,\"rollback\":$($2 new),\"rollbackQueued\":true}}" > "$W/bootc.json"
    echo '{"deployments":[{"staged":false,"booted":false,"checksum":"checksum-new"},{"staged":false,"booted":true,"checksum":"checksum-old"}]}' > "$W/rpmostree.json"
    health "the update's kernel does not start, GRUB started the old version"
}
kind() { [ "$1" = image ] && echo "an image" || echo "with added packages"; }
"$GB" --version
for c in "layered layered" "image layered" "layered image" "image image"; do set -- $c
    for s in runs "has ended"; do
        echo "== running: $(kind $1); update: $(kind $2); rpm-ostree's service $s"
        [ "$s" = runs ] && rm -f "$W/service-ended" || : > "$W/service-ended"
        shutdown $1 $2; after $1 $2
    done
done
rm -f "$W/service-ended"
echo "== nothing loaded";               shutdown layered none
echo "== bootc cannot answer";          : > "$W/bootc-broken"; shutdown layered layered; rm "$W/bootc-broken"
echo "== bootc answers with an empty status"; : > "$W/empty"; shutdown image image; rm "$W/empty"
umount /boot
