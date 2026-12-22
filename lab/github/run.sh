#!/usr/bin/env bash
# The lab's cases on one of GitHub's machines (.github/workflows/lab.yml): Ubuntu 24.04 with /dev/kvm. LAB ONLY, runs as root, changes this machine.
#
#   lab/github/run.sh machine              packages, room on the disk, KVM
#   lab/github/run.sh pc TAG               a TGOS PC in a VM (tgos-dev) with the published image tgos-dev:TAG or tgos:TAG
#   lab/github/run.sh installer TAG        TGOS's installer: made from tgos-dev:latest, or the published one of a version
#   lab/github/run.sh ready TAG CASE...    what these cases need: pc or installer
#   lab/github/run.sh cases CASE...        lab/edge-cases.py run --installed on the PC. With the word "updates" in front: the cases that load updates, which are made
#                                          from the image and served by a registry on this machine. With "installs" in front: lab/install-cases.py with the installer;
#                                          with "installs-0.1.8", with the published installer of that version. "on-0.1.8" in front: on a PC with that version;
#                                          "on-dev-COMMIT": with the developer build of that commit ("g" and 7 digits); "on-this-checkout": with today's developer
#                                          build and this checkout's files over it (lab/github/this-checkout.sh), for a change that has no build yet;
#                                          "keys": lab/key-cases.py, on a PC whose update keys were made here. "from-0.1.6" in front: the cases that begin with
#                                          an older version (that one) and update it to today's developer build; "from-nvidia": the same with the NVIDIA edition.
#                                          "published-0.1.8" alone: a PC with that version gets this checkout's version from GitHub's real registry, as a user's PC
#                                          does (lab/github-update-test.sh), and then the NVIDIA edition and the desktop edition again (lab/github-nvidia-test.sh)
#   lab/github/run.sh part KEPT KIND HOURS ALL_HOURS [MINUTES]    one part of a run that is longer than a job may be (.github/workflows/lab-long.yml). KIND: "pc", a PC
#                                          that is not restarted (lab/long-run.py), or "prompt", the disk's password prompt that nobody answers. What the next part
#                                          needs is left in the folder KEPT: kept.tar, and from the first part of "pc" base.tar.zst, the disk as installed
#
# The PC is made by lab/cloud/install-disk.sh, as on a cloud machine; its first starts are here. Nothing is uploaded, signed or published, and no secret is used.
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
# the bigger one of the machine's two disks, chosen once
if [[ -d /var/tgos ]]; then W=/var/tgos; elif [[ -d /mnt/tgos || $(df --output=avail /mnt | tail -1) -gt $(df --output=avail / | tail -1) ]]; then W=/mnt/tgos; else W=/var/tgos; fi
export LAB_ROOT=$W/lab OVMF_DIR=$W/ovmf
STORE=$W/store
step() { echo; echo "=== [$(date -u +%T)] $*"; }

machine() {
  step "the machine"
  uname -r; nproc; sed -n 's/^model name[^:]*: //p' /proc/cpuinfo | sort -u; free -m | sed -n 2p; ls -l /dev/kvm; grep -c -E 'vmx|svm' /proc/cpuinfo || true
  df -h / /mnt; (( $(df --output=avail -BG "$(dirname "$W")" | tail -1 | tr -dc 0-9) > 70 )) || bash "$REPO/.github/scripts/make-room.sh" | tail -4
  # podman's store lies on the bigger disk, under its usual name: the installer's builder uses it from inside a container and takes no other
  mkdir -p "$W/podman" /var/lib/containers/storage; mount --bind "$W/podman" /var/lib/containers/storage
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends qemu-system-x86 qemu-utils ovmf swtpm swtpm-tools podman netavark aardvark-dns skopeo gdisk mtools btrfs-progs \
    xorriso isomd5sum squashfs-tools cpio dosfstools ntfs-3g socat openssl openssh-client zstd cryptsetup-bin >/dev/null
  pip3 install -q --break-system-packages --ignore-installed "cryptography>=43" virt-firmware==26.12.1      # Ubuntu's own is too old for the verifier
  # Ubuntu's AppArmor profile keeps swtpm in libvirt's folders
  [[ ! -e /etc/apparmor.d/usr.bin.swtpm ]] || apparmor_parser -R /etc/apparmor.d/usr.bin.swtpm || true
  mkdir -p "$LAB_ROOT" "$OVMF_DIR" "$STORE/ca" "$STORE/oci"
  df -h "$W" | tail -1
}

unpacked() {  # unpacked NAME: the image as localhost/tgos:NAME; prints where its files are
  local d=$W/$1-oci digest
  digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$STORE/names.json" "$1")
  mkdir -p "$d/blobs"; ln -sfn "$STORE/blobs/sha256" "$d/blobs/sha256"; echo '{"imageLayoutVersion": "1.0.0"}' >"$d/oci-layout"
  printf '{"schemaVersion":2,"manifests":[{"mediaType":"application/vnd.oci.image.manifest.v1+json","digest":"%s","size":%s,"annotations":{"org.opencontainers.image.ref.name":"x"}}]}' \
    "$digest" "$(stat -c %s "$STORE/blobs/sha256/${digest#sha256:}")" >"$d/index.json"
  podman tag "$(podman pull -q "oci:$d:x")" "localhost/tgos:$1"
  podman image mount "localhost/tgos:$1"
}

wait_for() {  # wait_for SECONDS COMMAND: in the PC, until it says yes
  local end=$((SECONDS + $1)); shift
  until "$REPO/lab/vm-ssh.sh" tgos-dev "$@" >/dev/null 2>&1; do
    (( SECONDS < end )) || { echo "not within its time: $*"; tail -c 3000 "$LAB_ROOT/vms/tgos-dev/logs/serial.log" | tr -d '\r'; return 1; }
    sleep 5
  done
}

image() {  # image TAG: $root is where its files are
  local tag=${1:?TAG} repo=tgos
  case $tag in latest) repo=tgos-dev ;; nvidia) repo=tgos-nvidia-dev; tag=latest ;; dev-*) repo=tgos-dev; tag=${tag#dev-} ;; esac
  step "the image $repo:$tag"
  if [[ $tag == this-checkout ]]; then
    python3 "$REPO/lab/cloud/images.py" "$STORE" pull parent tgos-dev:latest
    unpacked parent >/dev/null; podman image unmount --all >/dev/null
    "$REPO/lab/github/this-checkout.sh" localhost/tgos:parent localhost/tgos:here
    python3 "$REPO/lab/cloud/images.py" "$STORE" built pc localhost/tgos:here parent
  else
    python3 "$REPO/lab/cloud/images.py" "$STORE" pull pc "$repo:$tag"
  fi
  root=$(unpacked pc); grep -E '^(OSTREE_VERSION|BUILD_ID)=' "$root/usr/lib/os-release"
  step "keys that exist on this machine only"
  mkdir -p "$LAB_ROOT/keys"; chmod 700 "$LAB_ROOT/keys"
  ssh-keygen -q -t ed25519 -N '' -C tgos-lab -f "$LAB_ROOT/keys/lab_ed25519"
  ( cd "$STORE/ca"; openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=TGOS lab" -keyout ca.key -out ca.crt
    openssl req -newkey rsa:2048 -nodes -subj "/CN=ghcr.io" -keyout srv.key -out srv.csr
    openssl x509 -req -in srv.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -extfile <(echo "subjectAltName=DNS:ghcr.io,DNS:registry.tgos.lab") -out srv.crt ) 2>/dev/null
  step "a firmware with Secure Boot and Microsoft's keys, and the kernel's key enrolled"
  cp /usr/share/OVMF/OVMF_CODE_4M.secboot.fd /usr/share/OVMF/OVMF_VARS_4M.fd "$OVMF_DIR/"
  virt-fw-vars --input /usr/share/OVMF/OVMF_VARS_4M.ms.fd --output "$OVMF_DIR/OVMF_VARS_4M.secboot.fd" \
    --add-mok 605dab50-e046-4300-abb6-3dd810dd8b23 "$root/etc/pki/akmods/certs/akmods-ublue.der"
}

pc() {  # pc TAG [keys]: with "keys", version "one" of lab/key-cases.py, whose keys were made here
  local root name=pc; image "$1"
  if [[ ${2:-} == keys ]]; then step "versions with other keys"; name=one; python3 "$REPO/lab/key-cases.py" make "$STORE" "$root"; fi
  step "the installation"
  LAB_SLOWER=1 "$REPO/lab/cloud/install-disk.sh" "$STORE" "$name" "$root" "$W/pc.raw"
  podman image unmount --all >/dev/null
  "$REPO/lab/vm-create.sh" tgos-dev --base "$W/pc.raw" --size 44G
  step "its first starts"
  "$REPO/lab/vm-start.sh" tgos-dev --sb on --tpm on --iommu on
  wait_for 900 "timeout 300 systemctl is-system-running --wait; systemctl is-active -q greenboot-success.target"
  "$REPO/lab/vm-ssh.sh" tgos-dev "sudo systemctl reboot" || true; sleep 20
  wait_for 600 "timeout 300 systemctl is-system-running --wait; systemctl is-active -q greenboot-success.target"
  "$REPO/lab/vm-ssh.sh" tgos-dev "systemd-analyze; systemctl --failed --no-legend; systemd-detect-virt; sudo tgos status; echo exit \$?" | tail -40
  "$REPO/lab/vm-stop.sh" tgos-dev
  "$REPO/lab/vm-snapshot.sh" tgos-dev create installed
}

installer() {
  local root name part tools=$W/tools; image "$1"
  if [[ $1 != latest ]]; then
    step "the published installer of $1"
    name=$(cd "$REPO/release"; ls tgos-*-tgos."$1"-x86_64-installer.iso.sha256); mkdir -p "$LAB_ROOT/images/tgos"
    for part in 1 2 3; do curl -fsSL --retry 5 "https://github.com/mattgrass2001-bit/tgos/releases/download/v$1/${name%.sha256}.part$part"; done >"$LAB_ROOT/images/tgos/${name%.sha256}"
    (cd "$LAB_ROOT/images/tgos"; sha256sum -c "$REPO/release/$name")
    return
  fi
  step "what lab/image-iso.sh needs"
  # It checks every package of the installer with rpmkeys and reads what a new version of it says. Ubuntu's is too old: TGOS's own runs in TGOS's files.
  mkdir -p "$tools" "$W/tools-changes/upper" "$W/tools-changes/work" /usr/share/pki/rpm-gpg
  mount -t overlay overlay -o "lowerdir=$root,upperdir=$W/tools-changes/upper,workdir=$W/tools-changes/work" "$tools"
  mkdir -p "$tools$W"; mount --bind "$W" "$tools$W"; mount --bind /dev "$tools/dev"; mount -t proc proc "$tools/proc"
  for name in rpm rpmkeys; do printf '#!/bin/sh\nexec chroot "%s" %s "$@"\n' "$tools" "$name" >"/usr/local/bin/$name"; chmod 755 "/usr/local/bin/$name"; done
  cp "$tools/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary" /usr/share/pki/rpm-gpg/
  rpm --version
  step "the installer"
  local bib try; bib=$(sed -n 's/^BIB=//p' "$REPO/lab/image-iso.sh")
  for try in 1 2 3 4; do podman pull -q "$bib" && break; sleep $((try * 20)); done      # quay.io breaks off now and then; without it lab/image-iso.sh says so
  BIB_CPUS=0-$(($(nproc) - 1)) TMPDIR=$W/podman "$REPO/lab/image-iso.sh" --iso --image localhost/tgos:pc
  ls -l "$LAB_ROOT/images/tgos"; df -h "$W" | tail -1
}

ready() {
  case "$2" in
    from-*)
      pc "${2#from-}"
      step "the version that it gets: tgos-dev:$1"
      python3 "$REPO/lab/cloud/images.py" "$STORE" pull new "tgos-dev:$1"
      unpacked new >/dev/null; podman image unmount --all >/dev/null ;;
    published-*) pc "${2#published-}" ;;
    installs) installer "$1" ;;
    installs-*) installer "${2#installs-}" ;;
    on-*) pc "${2#on-}" ;;
    keys) pc "$1" keys ;;
    *) pc "$1" ;;
  esac
}

published() {
  local said rc=0 ssh=("$REPO/lab/vm-ssh.sh" tgos-dev)
  step "the PC forgets the lab's registry: from now on ghcr.io is GitHub's"
  "$REPO/lab/vm-start.sh" tgos-dev --sb on --tpm on --iommu on --wait-ssh 600
  "${ssh[@]}" "sudo sed -i /registry.tgos.lab/d /etc/hosts; sudo rm /etc/pki/ca-trust/source/anchors/tgos-lab.crt; sudo update-ca-trust; sudo restorecon /etc/hosts"
  said=$("${ssh[@]}" "getent ahosts ghcr.io; trust list --filter=ca-anchors | grep -c 'TGOS lab'; true"); echo "$said"
  # a test that still asked the lab's registry, or trusted its certificate, would show nothing about GitHub
  [[ $said != *10.0.2.2* && $said =~ [0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ && $said == *$'\n'0 ]] || { echo "+++ FAILED: the PC still uses the lab's registry, or finds none"; return 1; }
  timeout 300 "$REPO/lab/vm-stop.sh" tgos-dev
  "$REPO/lab/verifier-start.sh" 8080
  step "the update from GitHub"
  "$REPO/lab/github-update-test.sh" --installed tgos-dev --by-itself || rc=1
  step "the other edition from GitHub, and back"
  "$REPO/lab/github-nvidia-test.sh" tgos-dev || rc=1
  return "$rc"
}

cases() {
  if [[ $1 == installs* ]]; then
    shift; step "installations: $*"
    python3 "$REPO/lab/install-cases.py" run "$@"
    return
  fi
  if [[ $1 == keys ]]; then
    shift; step "changes of keys: $*"
    python3 "$REPO/lab/key-cases.py" run "$STORE" "$@"
    return
  fi
  if [[ $1 == published-* ]]; then published; return; fi
  [[ $1 != on-* ]] || shift
  local from=(--image localhost/tgos:pc)
  [[ $1 != from-* ]] || from=(--image localhost/tgos:new --before localhost/tgos:pc)
  if [[ $1 != updates && $1 != from-* ]]; then
    step "cases: $*"
    python3 "$REPO/lab/edge-cases.py" run --installed --from installed "$@"
    return
  fi
  shift; step "the registry, and cases with updates: $*"
  podman pull -q mirror.gcr.io/library/registry:2 >/dev/null; podman tag mirror.gcr.io/library/registry:2 docker.io/library/registry:2      # Docker Hub refuses GitHub's machines
  python3 "$REPO/lab/edge-cases.py" run "${from[@]}" --from installed "$@"
}

part() {
  local kept=$1 kind=$2 hours=$3 all=$4 every=${5:-60} rc=0 d=$W/part root; mkdir -p "$kept" "$d"
  [[ $W == /var/tgos ]] || { echo "the VM's files name /var/tgos: make that folder first"; return 2; }        # a later machine must find them under the same name
  machine
  if [[ -e $kept/kept.tar ]]; then
    step "what the last part kept"
    [[ ! -e $kept/base.tar.zst ]] || { zstd -dc "$kept/base.tar.zst" | tar -C "$W" -xSf -; rm "$kept/base.tar.zst"; }
    tar -C / -xSf "$kept/kept.tar"; rm "$kept/kept.tar"
  elif [[ $kind == prompt ]]; then
    image latest
    cp "$root"/usr/lib/modules/*/vmlinuz "$W/vmlinuz"; cp "$root"/usr/lib/modules/*/initramfs.img "$W/initramfs"
    podman image unmount --all >/dev/null
  else
    pc latest
    step "the disk as installed, for the later parts"
    tar -C "$W" -cSf - pc.raw | zstd -q -T0 -3 -o "$kept/base.tar.zst"
  fi
  step "$kind: $hours of $all hours"
  case $kind in
    prompt) python3 "$REPO/evidence/edge-cases-1.0/tools/password_prompt.py" --part "$d" "$hours" "$all" "$W/vmlinuz" "$W/initramfs" tgos.mode=protected || rc=$?
      [[ $rc == 2 || ! -e $d/kept.json ]] || tar -C / --exclude="${d#/}/in" --exclude="${d#/}/inner.img" -cSf "$kept/kept.tar" "${d#/}" ;;
    pc) "$REPO/lab/long-run.py" part "$d" "$hours" "$all" --every "$every" || rc=$?
      [[ $rc == 2 || ! -e $d/state.json ]] || tar -C / -cSf "$kept/kept.tar" "${d#/}" "${LAB_ROOT#/}" "${OVMF_DIR#/}" ;;
  esac
  ls -l "$kept"; df -h "$W" | tail -1
  return "$rc"
}

"$@"
