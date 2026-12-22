#!/bin/bash
# rehearse.sh WORKDIR PROGRAM: tgos-keep-version with the real ostree on a small system in WORKDIR (root, in a mount namespace of its own).
# No PC, no boot: "/" is a deployment's directory in a chroot, which is how ostree recognises the running version.
set -eu
W=${1:?}; PROG=$(realpath "${2:?}"); OSTREE=${OSTREE:-$(command -v ostree)}; LIBS=${LIBS:-}
[[ -n "${INNER:-}" ]] || exec unshare -m -p -f --mount-proc env INNER=1 CASE="${CASE:-}" OSTREE="$OSTREE" LIBS="$LIBS" bash "$0" "$W" "$PROG"
mount --make-rprivate /
mkdir -p "$W"; mount -t tmpfs -o size=20g tgos-rehearsal "$W"; mkdir -p "$W/run" "$W/tree"; S=$W/sysroot
o() { LD_LIBRARY_PATH=$LIBS "$OSTREE" "$@"; }
mkdir -p "$S"; o admin init-fs "$S"; o admin stateroot-init default --sysroot="$S" >/dev/null; o config --repo="$S/ostree/repo" set sysroot.bootloader none
R=$S/ostree/repo
[[ "${CASE:-}" != 8 ]] || mount -t tmpfs -o size=64m boot "$S/boot"
tree() {  # tree KERNEL NAME INITRAMFS: a root file system with a kernel
  rm -rf "$W/tree"; mkdir -p "$W/tree"/{usr/{etc,lib/modules/$1,bin},sysroot,boot,proc,dev,run,tmp,var,opt/keep}
  echo "kernel $1" >"$W/tree/usr/lib/modules/$1/vmlinuz"; echo "initramfs $1 $3" >"$W/tree/usr/lib/modules/$1/initramfs.img"
  printf "ID=tgos\nPRETTY_NAME=%s\nOSTREE_VERSION='45.1-tgos.%s'\n" "0.1.${2#v}" "0.1.${2#v}" >"$W/tree/usr/lib/os-release"; ln -s sysroot/ostree "$W/tree/ostree"
  for l in bin lib lib64 sbin; do ln -s "usr/$l" "$W/tree/$l"; done
}
dig() { printf 'sha256:%s' "$(printf '%s' "$1" | sha256sum | cut -d' ' -f1)"; }
image() { tree "$2" "$1" "$1"; o commit --repo="$R" -b "$1" --tree=dir="$W/tree" --add-metadata-string="ostree.manifest-digest=$(dig "$1")" >/dev/null; }
layered() {  # layered NAME BASE KERNEL [INITRAMFS]: as rpm-ostree makes it, a commit of its own whose parent is the image's; its metadata has no digest
  tree "$3" "$2" "${4:-$2}"; o commit --repo="$R" -b "$1" --parent="$(o rev-parse --repo="$R" "$2")" --tree=dir="$W/tree" --add-metadata=rpmostree.clientlayer=true >/dev/null
}
image v7 6.7; image v8 6.8; image v9 6.9; image v10 6.10; layered v8-vlc v8 6.8; layered v8-vlc-htop v8 6.8; layered v8-initramfs v8 6.8 own; layered v7-address v7 6.7
for i in v7 v8 v9 v10; do echo "$i = $(dig $i | cut -c1-19)"; done
D() { o admin status --sysroot="$S" --json | python3 -c '
import json,sys
names={}
for a in sys.argv[2:]:
    n,c=a.split("="); names[c]=n
print(sys.argv[1], " | ".join(names.get(d["checksum"],"?")+("*" if d["checksum"]+"."+str(d["serial"])==open(sys.argv[1]+".booted").read().strip() else "")+(" pinned" if d["pinned"] else "") for d in json.load(sys.stdin)["deployments"]))' "$W/menu" $(for i in v7 v8 v9 v10 v8-vlc v8-vlc-htop v8-initramfs v7-address; do echo "$i=$(o rev-parse --repo="$R" $i)"; done) | sed "s#^$W/menu#    menu:#"; }
boot() {  # boot INDEX: "start" that deployment
  BOOTED=$(o admin status --sysroot="$S" --json | python3 -c 'import json,sys; d=json.load(sys.stdin)["deployments"][int(sys.argv[1])]; print(d["checksum"]+"."+str(d["serial"]))' "$1")
  echo "$BOOTED" >"$W/menu.booted"; echo "  start of entry $1:"; D
}
in_pc() {  # in_pc COMMAND...: in the running version
  unshare -m bash -c '
    S=$1 B=$2 W=$3 PROG=$4 OSTREE=$5 LIBS=$6; shift 6
    d=$S/ostree/deploy/default/deploy/$B; mount --bind "$d" "$d"; cd "$d"
    mkdir -p "$W/run/ostree"; touch "$W/run/ostree-booted"
    mount --rbind /usr usr; mount -t proc proc proc; mount --rbind /dev dev; mount --bind "$W/run" run; mount -t tmpfs t tmp
    mount --bind "$S" sysroot; mount --bind "$S/boot" boot; mount --bind "$S/ostree/deploy/default/var" var
    mkdir -p tmp/x/bin tmp/x/lib; cp "$PROG" tmp/x/prog; cp "$OSTREE" tmp/x/bin/ostree; [ -z "$LIBS" ] || cp -a $LIBS/libostree-1.so* tmp/x/lib/
    shift; exec chroot . /usr/bin/env PATH=/tmp/x/bin:/usr/bin:/usr/sbin LD_LIBRARY_PATH=/tmp/x/lib "$@"' x "$S" "$BOOTED" "$W" "$PROG" "$OSTREE" "$LIBS" x "$@"
}
load() { echo "  loaded for the next start: $1"; in_pc ostree admin deploy --stage --os=default "$1" >/dev/null 2>"$W/err" || { cat "$W/err"; exit 1; }; }
down() {  # the shutdown: the unit's ExecStop=, then ostree's
  [[ "${KEEP:-yes}" == no ]] || in_pc /usr/bin/python3.12 -I /tmp/x/prog | sed 's/^/    journal: /'
  in_pc ostree admin finalize-staged 2>&1 | sed 's/^/    ostree: /'; rm -rf "$W/run/ostree"; echo "    note: $(cat "$S/ostree/deploy/default/var/lib/tgos/kept-version.json" 2>/dev/null || echo none)"
}
failed() {  # failed CHECKSUM: GRUB started another version than that one, and greenboot's check passed now: record, with stand-ins for all but ostree
  local prog=$PROG; mkdir -p "$W/run/bin"; cp "$(dirname "$0")/rpm-ostree-status.py" "$W/run/bin/rpm-ostree"
  printf '#!/bin/sh\necho "GRUB kernel fallback detected: expected deployment %s, booted x"\n' "$1" >"$W/run/bin/journalctl"
  printf '#!/bin/sh\necho boot_counter=-1; echo tgos_counted=%s\n' "$1" >"$W/run/bin/grub2-editenv"; chmod +x "$W/run/bin/"*
  PROG=${PROG%/*}/tgos-failed-updates; in_pc /usr/bin/env PATH=/run/bin:/tmp/x/bin:/usr/bin /usr/bin/python3.12 -I /tmp/x/prog record 2>&1 | sed 's/^/    journal: /'; PROG=$prog
  sed 's/^/    list: /' "$S/ostree/deploy/default/var/lib/tgos/failed-updates.json" 2>/dev/null || echo "    list: none"; echo "    desktop: $(cat "$W/run/tgos/update-notice.json")"
}
fresh() {  # an ordinary update from v7 to v8, and its restart
  echo; echo "== $1"; o admin deploy --sysroot="$S" --os=default v7 >/dev/null 2>&1; boot 0; load v8; down; boot 0
}
case ${CASE:?} in
1) fresh "1. an extra package, without tgos-keep-version"; KEEP=no; load v8-vlc; down; boot 0 ;;
2) fresh "2. an extra package, another one, then two updates"; load v8-vlc; down; boot 0; load v8-vlc-htop; down; boot 0
   load v9; down; boot 0; load v10; down; boot 0 ;;
3) fresh "3. a kernel parameter: the same commit once more"
   echo "  loaded for the next start: v8 with another parameter"; in_pc ostree admin deploy --stage --os=default --karg=x=1 v8 >/dev/null 2>&1; down; boot 0 ;;
4) fresh "4. v8 is left for v7 (as \`ujust tgos-updates back\` does), and v9 is loaded before the restart"
   in_pc ostree admin set-default 1 >/dev/null; mkdir -p "$S/ostree/deploy/default/var/lib/tgos"
   printf '{"format": "tgos-failed-updates/1", "entries": [{"digest": "%s", "by": "user"}]}' "$(dig v8)" >"$S/ostree/deploy/default/var/lib/tgos/failed-updates.json"
   D; load v9; down; boot 0; load v10; down; boot 0 ;;
5) fresh "5. the same without tgos-keep-version"; KEEP=no; in_pc ostree admin set-default 1 >/dev/null; D; load v9; down; boot 0 ;;
6) fresh "6. a version that somebody pinned by hand counts, and its pin stays"
   in_pc ostree admin pin 1 | sed 's/^/  /'; load v8-vlc; down; boot 0; load v9; down; boot 0 ;;
7) fresh "7. the loaded version is locked (kept out of the boot menu): nothing is pinned"
   load v8-vlc; in_pc ostree admin lock-finalization >/dev/null 2>&1; down; boot 0 ;;
8) fresh "8. /boot is too small for one more kernel: the older version is kept only as long as nothing new has to fit"; load v8-vlc; down; boot 0; load v8-initramfs; down; boot 0 ;;
9) fresh "9. v7 is started from the boot menu and held (its image once more, at another address): v8, which was left, is not kept"
   boot 1; load v7-address; down; boot 0 ;;
10) fresh "10. the disk gets full: with nothing loaded, the kept version is removed (the program's copy here takes less than 4096 GiB free for full)"
   load v8-vlc; down; boot 0; sed -i 's/^DISK = 10 << 30/DISK = 4096 << 31/' "$PROG"; down; D ;;
11) fresh "11. a person removes TGOS's pin and sets it again: then it is the person's"; load v8-vlc; down; boot 0
   in_pc ostree admin pin --unpin 2 | sed 's/^/  /'; in_pc ostree admin pin 2 | sed 's/^/  /'; load v9; down; boot 0 ;;
12) fresh "12. KI-192, with tgos-failed-updates record: three entries, the first one did not start, and rpm-ostree put the last one first"
   in_pc ostree admin pin 1 >/dev/null; load v9; down; boot 1
   in_pc ostree admin set-default 2 >/dev/null; echo "  rpm-ostree's way back from the second entry puts the third one first:"; D
   failed "$(o rev-parse --repo="$R" v9)"; D ;;
13) fresh "13. KI-192: the first extra package does not start, and bootc refuses to go back"; load v8-vlc; down; boot 1; failed "$(o rev-parse --repo="$R" v8-vlc)"; D ;;
esac
