#!/bin/bash
# `ujust tgos-updates repair` (KI-609, E-995): an update system whose store lost a piece, and the program that brings it back, with the base's own ostree, bootc and skopeo. As root, in the
# repository: update-store.sh BASE, the base's files unpacked (tools/unpack-base.py). A 2 GB file is the PC's disk, with two small versions from a small registry on this machine.
# Stand-ins: rpm-ostree (it needs the system's bus) and systemctl. That rpm-ostree stops at the same record and answers again is a case of the lab in a whole VM.
set -e
if [[ ${2-} != inside ]]; then exec unshare -m --propagation private "$0" "$1" inside; fi
base=$1 at=$(mktemp -d); mkdir "$at"/{layer,pc,runs,run}
mount -t tmpfs none "$at/layer"; mkdir "$at"/layer/{up,work}
mount -t overlay none -o "lowerdir=$base,upperdir=$at/layer/up,workdir=$at/layer/work" "$at/pc"; pc=$at/pc; mount -t proc none "$pc/proc"; mount --bind /dev "$pc/dev"
python3 -I evidence/recovery-round-13/small-registry.py "$pc/images" & server=$!
trap 'kill $server; umount -lR "$at/runs" "$at/pc" "$at/layer" 2>/dev/null; rm -rf "$at"' EXIT
rm -rf "$pc/etc/containers"; mkdir -p "$pc"/{images,sys2,etc/containers}; echo '{"default":[{"type":"insecureAcceptAnything"}]}' >"$pc/etc/containers/policy.json"
printf '[[registry]]\nlocation = "127.0.0.1:5055"\ninsecure = true\n' >"$pc/etc/containers/registries.conf"

# Four versions, each a small system with TGOS's program in it
small() {
  local r=$pc/tmp/root-$1; mkdir -p "$r"/{usr/{bin,sbin,libexec,etc/containers,share/{tgos,all},lib64,lib/{modules/6.0.0,ostree}},sysroot,var,boot,proc,dev,sys,run,tmp,home,root}
  ln -s usr/bin "$r/bin"; ln -s usr/lib "$r/lib"; ln -s usr/lib64 "$r/lib64"; ln -s usr/sbin "$r/sbin"; ln -s sysroot/ostree "$r/ostree"
  echo kernel >"$r/usr/lib/modules/6.0.0/vmlinuz"; echo initrd >"$r/usr/lib/modules/6.0.0/initramfs.img"; printf 'NAME=TGOS\nID=fedora\nVERSION_ID=45\nOSTREE_VERSION=45.1-tgos.%s\n' $1 >"$r/usr/lib/os-release"
  printf '[composefs]\nenabled = no\n' >"$r/usr/lib/ostree/prepare-root.conf"; echo 'root:x:0:0::/root:/bin/bash' >"$r/usr/etc/passwd"; cp "$pc"/etc/containers/* "$r/usr/etc/containers/"
  echo "{\"tgos_version\": \"$1\"}" >"$r/usr/share/tgos/image-info.json"; head -c 20000 /dev/urandom >"$r/usr/share/tgos/a-file"; echo a >"$r/usr/share/all/a"; echo b >"$r/usr/share/all/b"
  chroot "$pc" bash -c "cd /tmp; [[ -d repo ]] || ostree init --mode=bare-user --repo=repo; ostree commit --repo=repo -b v$1 --owner-uid=0 --owner-gid=0 --add-metadata-string=version=$1 --bootable root-$1
    ostree container encapsulate --repo=repo --label ostree.bootable=true --label containers.bootc=1 --label org.opencontainers.image.version=$1 v$1 oci:/images/$1" >/dev/null 2>&1
}
for v in 0.7.0 0.8.0 0.9.0 0.9.1; do small $v; done
address=127.0.0.1:5055/tgos

disk() {                                                    # a new disk, on which 0.8.0 came first and 0.9.0 runs. The address (`stable`) names 0.9.1 by now. $1: a version that is kept (pinned) besides
  while mountpoint -q "$at/runs"; do umount -lR "$at/runs"; done; while mountpoint -q "$pc/sys2"; do umount -l "$pc/sys2"; done
  rm -rf "$at"/run/* "$at/disk"; truncate -s 2G "$at/disk"; mkfs.ext4 -qF "$at/disk"; mount -o loop "$at/disk" "$pc/sys2"
  chroot "$pc" bash -c "ostree admin init-fs --epoch=1 /sys2; ostree admin --sysroot=/sys2 os-init default; ostree config --repo=/sys2/ostree/repo set sysroot.bootloader none
    for v in ${1-} 0.8.0 0.9.0; do ostree container image deploy --sysroot /sys2 --stateroot default --imgref ostree-unverified-image:docker://$address:\$v --target-imgref ostree-unverified-image:docker://$address:stable; [[ \$v != 0.7.0 ]] || ostree admin --sysroot=/sys2 pin 0; done" >/dev/null 2>&1
  kept=$([[ $# == 0 ]] || grep -lr 0.7.0 "$pc"/sys2/ostree/deploy/default/deploy/*.0/usr/share/tgos/image-info.json | grep -oE '[0-9a-f]{64}')
  local entry; entry=$(grep -l "^version $(($# + 2))" "$pc"/sys2/boot/loader/entries/*.conf); link=$(grep -oE '/ostree/boot\S+' "$entry"); folder=$(readlink -f "$pc/sys2$link")
  runs=$(basename "$folder"); runs=${runs%.*}; other=$(ls "$pc/sys2/ostree/deploy/default/deploy" | grep -oE '^[0-9a-f]{64}' | grep -vE "$runs|${kept:-@}" | head -n 1)
  mount --bind "$folder" "$at/runs"; mount --bind "$pc/sys2" "$at/runs/sysroot"; mount --bind "$base/usr/bin" "$at/runs/usr/bin"; mount --bind "$base/usr/sbin" "$at/runs/usr/sbin"
  mount --bind "$base/usr/lib64" "$at/runs/usr/lib64"; mount --bind "$base/usr/libexec" "$at/runs/usr/libexec"; mount --rbind /dev "$at/runs/dev"; mount -t sysfs none "$at/runs/sys"; mount -t cgroup2 none "$at/runs/sys/fs/cgroup"
  mount --bind "$at/run" "$at/runs/run"; touch "$at/runs/run/ostree-booted"; mount --bind "$pc/sys2/ostree/deploy/default/var" "$at/runs/var"; mount --bind "$pc/sys2/boot" "$at/runs/boot"
  mkdir -p "$at"/runs/var/{tmp,lib/tgos,lib/containers}; echo "rw ostree=$link quiet" >"$at/run/cmdline"
  digest=$(chroot "$pc" skopeo inspect --no-tags --format '{{.Digest}}' docker://$address:0.9.0); echo "{\"digest\": \"$digest\", \"version\": \"45.1-tgos.0.9.0\"}" >"$at/runs/var/lib/tgos/last-start.json"
  mkdir -p "$at/run/tools"; printf '#!/bin/bash\n[[ $1 != is-active ]] || { [[ $2 == -q ]] || echo inactive; exit 3; }\n' >"$at/run/tools/systemctl"; printf '#!/bin/bash\nexec bootc status >/dev/null\n' >"$at/run/tools/rpm-ostree"
  cp image/files/usr/libexec/tgos/tgos-repair-updates "$at/run/tools/repair"; chmod +x "$at"/run/tools/*
  mount -o remount,bind,ro "$at/runs/sysroot"
}
as() { unshare -m -p --fork chroot "$at/runs" env PATH=/run/tools:/usr/bin:/usr/sbin bash -c "mount -t proc none /proc; mount --bind /run/cmdline /proc/cmdline; $1" 2>&1 | sed "s,$runs,<the running version>,g; s,$other,<the other version>,g; s,${kept:-@},<the kept version>,g; s,^,  ," || true; }
record() { echo "$pc/sys2/ostree/repo/objects/${1:0:2}/${1:2}"; }
asks() {                                                    # whether bootc answers, and whether it loads the next version
  as 'for what in "bootc status" "bootc switch --transport registry '$address:0.9.1'"; do $what >/dev/null 2>/run/said && echo "$what: works" || { echo "$what:"; grep -m 1 "^error" /run/said; }; done'
}

for damage in "the other version's record is gone" "the running version's record is gone" "the running version's record is damaged" "a list of a folder of the running version is gone" \
    "a file of the running version is gone" "a list of a folder of the other version is gone" "a list of a folder of the other version is gone, and a third version is kept" \
    "a list of a folder that all versions share is empty" "the records of both versions and of a layer are gone, and the load breaks off" "nothing is damaged, but rpm-ostree stops"; do
  if [[ $damage == *kept ]]; then disk 0.7.0; else disk; fi; echo; echo "== $damage =="
  of=$runs; [[ $damage != *other* ]] || of=$other
  at_() { record "$(chroot "$pc" ostree --repo=/sys2/ostree/repo ls "$@" | awk '{print $5}')"; }
  files=$(chroot "$pc" ostree --repo=/sys2/ostree/repo ls -R -C "$runs" / | awk '$1 ~ /^-/ {print $5}')
  case $damage in
  *"breaks off")
    layer=$(jq -r '.layers | max_by(.size).digest' "$pc/images/0.9.0/blobs/sha256/${digest#*:}"); echo "$layer" >"$pc/images/missing"
    rm "$(record "$(chroot "$pc" ostree --repo=/sys2/ostree/repo rev-parse "ostree/container/blob/${layer/:/_3A_}")").commit" "$(record "$runs").commit" "$(record "$other").commit" ;;
  *stops) printf '#!/bin/bash\necho "error: a fatal signal was delivered" >&2; exit 1\n' >"$at/run/tools/rpm-ostree" ;;
  *"record is gone") rm "$(record "$of").commit" ;;
  *"is damaged") rm "$(record "$of").commit"; echo junk >"$(record "$of").commit" ;;
  *empty) : >"$(at_ -d -C "$of" /usr/share/all).dirtree" ;;
  "a list"*) rm "$(at_ -d -C "$of" /usr/share/tgos).dirtree" ;;
  "a file"*) rm "$(at_ -C "$of" /usr/share/tgos/a-file).file" ;;
  esac
  asks
  as "ostree admin undeploy 0 2>&1 | grep -m 1 pending; true" >/dev/null       # what the switch loaded, where it worked
  echo '$ ujust tgos-updates repair'
  as "echo y | repair" | grep -vE '^  (Wrote:|layers already)' || true
  if [[ $damage == *"breaks off" ]]; then
    count() { local f n=0; for f in $files; do [[ ! -e $(record "$f").file ]] || n=$((n + 1)); done; echo "  files of the running version in the store: $n of $(wc -w <<<"$files")"; }
    count; rm "$pc/images/missing"; echo '$ ujust tgos-updates repair        (the server is back)'; as "echo y | repair" | grep -vE '^  (Wrote:|layers already)' || true; count
  fi
  asks
  [[ $damage != *empty ]] || for v in "$pc"/sys2/ostree/deploy/default/deploy/*.0; do echo "  $(jq -r .tgos_version "$v/usr/share/tgos/image-info.json"): $(ls "$v/usr/share/all" | wc -l) of 2 files in that folder"; done
  as "ostree admin status | grep -E '\.[0-9]+( |$)'; ostree fsck --quiet 2>&1 | tail -n 1"
done
