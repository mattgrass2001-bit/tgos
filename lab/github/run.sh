#!/usr/bin/env bash
# The lab's cases on one of GitHub's machines (.github/workflows/lab.yml): Ubuntu 24.04 with /dev/kvm. LAB ONLY, runs as root, changes this machine.
#
#   lab/github/run.sh machine              packages, room on the disk, KVM
#   lab/github/run.sh pc TAG               a TGOS PC in a VM (tgos-dev) with the published image tgos-dev:TAG or tgos:TAG
#   lab/github/run.sh installer TAG        TGOS's installer: made from tgos-dev:latest, with "this-build" from the image built here, or the published one of a version
#   lab/github/run.sh ready TAG CASE...    what these cases need: pc or installer
#   lab/github/run.sh cases CASE...        lab/edge-cases.py run --installed on the PC. With the word "updates" in front: the cases that load updates, which are made
#                                          from the image and served by a registry on this machine. With "installs" in front: lab/install-cases.py with the installer;
#                                          with "installs-on-this-build", with an installer made from the whole image built here;
#                                          with "installs-0.1.8", with the published installer of that version, or with "installs-0.1.10-of-run-ID", before it is published, with
#                                          the one that release run ID made (needs $GH_TOKEN). "on-0.1.8" in front: on a PC with that version;
#                                          "on-dev-COMMIT": with the developer build of that commit ("g" and 7 digits); "on-this-checkout": with today's developer
#                                          build and this checkout's files over it (lab/github/this-checkout.sh), for a change that has no build yet;
#                                          "on-this-build": with the whole image built here on the Bazzite base of lab/bases.sh, for a new base;
#                                          "to-this-build": the cases that begin with an older version, from today's developer build to that image,
#                                          and "to-this-build-from-0.1.8" from that published version;
#                                          "keys": lab/key-cases.py, on a PC whose update keys were made here ("keys-on-this-checkout": with this checkout's files). "from-0.1.6" in front: the cases that begin with
#                                          an older version (that one) and update it to today's developer build; "from-nvidia": the same with the NVIDIA edition.
#                                          "published-0.1.8" alone: a PC with that version gets this checkout's version from GitHub's real registry, as a user's PC
#                                          does (lab/github-update-test.sh), and then the NVIDIA edition and the desktop edition again (lab/github-nvidia-test.sh)
#                                          "developer-0.1.10 [PACKAGE [BUILD [FIRST]]]" alone: a PC with that version goes to the newest developer build on GitHub and back (lab/github-dev-test.sh),
#                                          with PACKAGE added to it before
#                                          "next-0.1.10 FIRST PACKAGE|none NOT..." alone: a PC gets as far as build FIRST and waits for a build that GitHub still makes, which it then loads and
#                                          starts, up to the desktop (lab/github-next-test.sh)
#                                          "sweep DIGEST intel|amd I N": part I of N of the kernel's parameter sweep (D-127) for the kernel of the Bazzite base
#                                          with that sha256 digest; there is no TGOS PC then, and the result is in the log, packed
#                                          "compare-bases VERSION": the Bazzite bases of that version against those of this checkout (lab/compare-bases/), packed in the log too
#                                          "memory SCENARIO.SETTING...": a small VM with the base's kernel that runs out of memory while a game's stand-in plays
#                                          (bench/memshort/run.py); no TGOS PC either
#                                          "kernel-layer [ROUNDS]": a small VM with the base's kernel whose code is sealed from outside while a stand-in for a broken-into kernel tries to
#                                          change it (lab/kernel-layer/run.py); "kernel-layer-whole [audit] [seal] [check]": the same seal under the TGOS PC (lab/kernel-layer/whole.py)
#                                          "release-stages OLD STAGE...": stages of the release test (lab/release-test.sh) from the published version OLD to this checkout's own images, in the
#                                          lab's container as in a release run, and "release-tests": what step 1 checks before it builds (lab/github/release-run.sh, rehearse and tests).
#                                          For a change to those scripts; it takes no TGOS PC of this script
#   lab/github/run.sh part KEPT KIND HOURS ALL_HOURS [MINUTES]    one part of a run that is longer than a job may be (.github/workflows/lab-long.yml). KIND: "pc", a PC
#                                          that is not restarted (lab/long-run.py), or "prompt", the disk's password prompt that nobody answers. What the next part
#                                          needs is left in the folder KEPT: kept.tar, and from the first part of "pc" base.tar.zst, the disk as installed
#
# The PC is made by lab/cloud/install-disk.sh, as on a cloud machine; its first starts are here. Nothing is uploaded, signed or published, and no secret is used but the job's own token, which can only read ($GH_TOKEN, above).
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
    xorriso isomd5sum squashfs-tools cpio dosfstools exfatprogs ntfs-3g socat openssl openssh-client zstd cryptsetup-bin >/dev/null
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

this_build() {  # this_build NAME: the whole image, built from this checkout on the desktop base of lab/bases.sh, which comes in with Universal Blue's signature only
  local rule=$W/rule dir=$STORE/oci/parent
  step "the base, and TGOS built on it"
  source "$REPO/lab/bases.sh"; base_rule "$rule"
  skopeo --policy "$rule/policy.json" --registries.d "$rule/registries.d" copy --quiet --retry-times 3 --preserve-digests --remove-signatures \
    --dest-shared-blob-dir "$STORE/blobs" "docker://$DESKTOP_BASE" "oci:$dir:x"
  python3 "$REPO/lab/cloud/images.py" "$STORE" named parent "${DESKTOP_BASE#*@}"
  unpacked parent >/dev/null; podman image unmount --all >/dev/null
  "$REPO/lab/github/this-checkout.sh" build localhost/tgos:parent localhost/tgos:here "$DESKTOP_BASE"
  python3 "$REPO/lab/cloud/images.py" "$STORE" built "$1" localhost/tgos:here parent
}

image() {  # image TAG: $root is where its files are
  local tag=${1:?TAG} repo=tgos
  case $tag in latest) repo=tgos-dev ;; nvidia) repo=tgos-nvidia-dev; tag=latest ;; dev-*) repo=tgos-dev; tag=${tag#dev-} ;; esac
  step "the image $repo:$tag"
  if [[ $tag == this-build ]]; then
    this_build pc
  elif [[ $tag == this-checkout ]]; then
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

# The installer of VERSION as people get it, in one file and with the SHA-256 that release/ has for it: from its release page, or, before it is published, from the release run ID.
finished_installer() {  # finished_installer VERSION [ID]
  local name part out api=https://api.github.com/repos/mattgrass2001-bit/tgos/actions
  name=$(cd "$REPO/release"; ls tgos-*-tgos."$1"-x86_64-installer.iso.sha256); mkdir -p "$LAB_ROOT/images/tgos"; out=$LAB_ROOT/images/tgos/${name%.sha256}
  if [[ -n ${2:-} ]]; then
    part=$(curl -fsSL --retry 5 -H "Authorization: Bearer $GH_TOKEN" "$api/runs/$2/artifacts" | jq -r '.artifacts[] | select(.name == "installer") | .id')
    curl -fsSL --retry 5 -H "Authorization: Bearer $GH_TOKEN" -o "$W/installer.zip" "$api/artifacts/$part/zip"      # curl keeps the token from the other host that this leads to
    python3 -I -c 'import shutil, sys, zipfile; z = zipfile.ZipFile(sys.argv[1])
for n in sorted(n for n in z.namelist() if n.startswith(sys.argv[2])): shutil.copyfileobj(z.open(n), sys.stdout.buffer, 1 << 20)' "$W/installer.zip" "${name%.sha256}.part" >"$out"
    rm "$W/installer.zip"
  else
    for part in 1 2 3 4 5 6 7 8 9; do curl -fsSL --retry 5 "https://github.com/mattgrass2001-bit/tgos/releases/download/v$1/${name%.sha256}.part$part" || break; done >"$out"
  fi
  (cd "${out%/*}"; sha256sum -c "$REPO/release/$name")
}
installer() {
  local root name tools=$W/tools
  if [[ $1 == *-of-run-* ]]; then
    image latest; step "the installer of ${1%-of-run-*} that release run ${1##*-} made"; finished_installer "${1%-of-run-*}" "${1##*-}"
    return
  fi
  image "$1"
  if [[ $1 != latest && $1 != this-* ]]; then step "the published installer of $1"; finished_installer "$1"; return; fi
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
    developer-*) pc "${2#developer-}" ;;
    next-*) pc "${2#next-}" ;;
    to-this-build | to-this-build-from-*)
      if [[ $2 == *-from-* ]]; then pc "${2#to-this-build-from-}"; else pc "$1"; fi
      this_build new
      unpacked new >/dev/null; podman image unmount --all >/dev/null ;;
    installs) installer "$1" ;;
    installs-on-*) installer "${2#installs-on-}" ;;
    installs-*) installer "${2#installs-}" ;;
    on-*) pc "${2#on-}" ;;
    keys) pc "$1" keys ;;
    keys-on-*) pc "${2#keys-on-}" keys ;;
    memory | kernel-layer) step "the base's kernel"; apt-get install -y -qq --no-install-recommends busybox-static gcc libc6-dev python3-pytest >/dev/null; python3 -I "$REPO/tools/unpack-base.py" "$W/base" | tail -1 ;;
    release-stages) "$REPO/lab/github/release-run.sh" machine; "$REPO/lab/github/release-run.sh" previous "$3" ;;
    release-tests) "$REPO/lab/github/release-run.sh" machine ;;
    sweep | compare-bases) ;;      # no TGOS PC: a kernel from the base image and a VM of its own for each word, or files only
    *) pc "$1" ;;
  esac
}

real_registry() {
  local said ssh=("$REPO/lab/vm-ssh.sh" tgos-dev)
  step "the PC forgets the lab's registry: from now on ghcr.io is GitHub's"
  "$REPO/lab/vm-start.sh" tgos-dev --sb on --tpm on --iommu on --wait-ssh 600
  "${ssh[@]}" "sudo sed -i /registry.tgos.lab/d /etc/hosts; sudo rm /etc/pki/ca-trust/source/anchors/tgos-lab.crt; sudo update-ca-trust; sudo restorecon /etc/hosts"
  said=$("${ssh[@]}" "getent ahosts ghcr.io; trust list --filter=ca-anchors | grep -c 'TGOS lab'; true"); echo "$said"
  # a test that still asked the lab's registry, or trusted its certificate, would show nothing about GitHub
  [[ $said != *10.0.2.2* && $said =~ [0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ && $said == *$'\n'0 ]] || { echo "+++ FAILED: the PC still uses the lab's registry, or finds none"; return 1; }
  timeout 300 "$REPO/lab/vm-stop.sh" tgos-dev
}

published() {
  local rc=0
  real_registry || return 1
  "$REPO/lab/verifier-start.sh" 8080
  step "the update from GitHub"
  "$REPO/lab/github-update-test.sh" --installed tgos-dev --by-itself || rc=1
  step "the other edition from GitHub, and back"
  "$REPO/lab/github-nvidia-test.sh" tgos-dev || rc=1
  return "$rc"
}

sweep() {  # sweep DIGEST intel|amd I N: evidence/fixes/real-pc/kernel/param_sweep.py in the lab's Fedora, whose QEMU knows more of the AMD IOMMU than Ubuntu's
  local tools=evidence/fixes/real-pc/kernel out=sweep-$2-$3-of-$4.json
  step "the kernel of ghcr.io/ublue-os/bazzite@sha256:$1"
  mkdir -p "$W/sweep"
  python3 -B "$REPO/$tools/tables.py" fetch "$W/sweep/kernel" "ghcr.io/ublue-os/bazzite@sha256:$1"
  step "its words, part $3 of $4, one start each with the emulated $2 IOMMU"
  podman run --rm --device /dev/kvm --shm-size 4g --security-opt label=disable -v "$REPO:/tgos:ro" -v "$W/sweep:/sweep" -w /tgos registry.fedoraproject.org/fedora:45 bash -euc "
    dnf -y -q install --setopt=install_weak_deps=False qemu-system-x86 gcc python3-cryptography zstd >/dev/null
    rpm -q qemu-system-x86-core gcc
    python3 -B $tools/tables.py unpack /sweep/kernel
    python3 -B $tools/tables.py words /sweep/words.tsv /sweep/kernel
    python3 -B $tools/param_sweep.py --kernel /sweep/kernel --words /sweep/words.tsv --iommu $2 --part $3/$4 --workers $(nproc) --timeout 40 --out /sweep/$out"
  echo "==> $out, xz and base64 <=="; xz -9 -c "$W/sweep/$out" | base64 -w0; echo; echo "==> end of $out, SHA-256 $(sha256sum "$W/sweep/$out" | cut -d' ' -f1) <=="
}

compare_bases() {  # compare_bases VERSION
  local ref rc=0 out=$W/compare/logs
  mkdir -p "$out"; curl -fsS --retry 5 -o "$W/compare/bases.sh" "https://raw.githubusercontent.com/mattgrass2001-bit/tgos/v$1/lab/bases.sh"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends binutils sbsigntool kmod jq zstd file >/dev/null
  source "$REPO/lab/bases.sh"
  step "the four bases, only with Universal Blue's signature"
  for ref in $( (unset DESKTOP_BASE NVIDIA_BASE; source "$W/compare/bases.sh"; echo "$DESKTOP_BASE $NVIDIA_BASE") ) "$DESKTOP_BASE" "$NVIDIA_BASE"; do
    checked_base "$ref"; echo "$ref: signed by Universal Blue's key (lab/ublue-os.pub), id $(podman image inspect "$ref" --format '{{.Id}}')"
  done | tee "$out/identity.txt"
  df -h "$W" | tail -1
  step "the bases of $1 against those of this checkout"
  OLD_BASES="$W/compare/bases.sh" LOGS=$out W=$W/compare/work bash "$REPO/lab/compare-bases/compare.sh" || rc=$?
  ls -l "$out"
  echo "==> compare-bases.tar.xz, base64 <=="; tar -C "$out" -cJf - . | tee "$W/compare/all.tar.xz" | base64 -w0; echo; echo "==> end of compare-bases.tar.xz, SHA-256 $(sha256sum "$W/compare/all.tar.xz" | cut -d' ' -f1) <=="
  return $rc
}

cases() {
  if [[ $1 == sweep ]]; then shift; sweep "$@"; return; fi
  if [[ $1 == release-stages ]]; then "$REPO/lab/github/release-run.sh" rehearse "${@:2}"; return; fi
  if [[ $1 == release-tests ]]; then "$REPO/lab/github/release-run.sh" tests; return; fi
  if [[ $1 == compare-bases ]]; then compare_bases "$2"; return; fi
  if [[ $1 == installs* ]]; then
    shift; step "installations: $*"
    python3 "$REPO/lab/install-cases.py" run "$@"
    return
  fi
  if [[ $1 == keys || $1 == keys-on-* ]]; then
    shift; step "changes of keys: $*"
    python3 "$REPO/lab/key-cases.py" run "$STORE" "$@"
    return
  fi
  if [[ $1 == published-* ]]; then published; return; fi
  if [[ $1 == developer-* ]]; then real_registry && "$REPO/lab/github-dev-test.sh" tgos-dev "${1#developer-}" "${@:2}"; return; fi
  if [[ $1 == next-* ]]; then real_registry && "$REPO/lab/github-next-test.sh" tgos-dev "${1#next-}" "${@:2}"; return; fi
  if [[ $1 == memory ]]; then
    shift; step "a memory shortage: $*"
    local rc=0; python3 "$REPO/bench/memshort/run.py" --kernel "$W"/base/usr/lib/modules/*/ --out "$W/memory" "$@" || rc=$?
    # also of a run that shows nothing: why not? (thousands of short rounds keep no file)
    if compgen -G "$W/memory/*.txt" >/dev/null; then tail -v -n +1 "$W"/memory/*.txt | grep -vE '^(events|workingset)' | cut -c1-1500; fi
    return "$rc"
  fi
  if [[ $1 == kernel-layer ]]; then
    local rc=0 rounds=${2:-3} run=("$REPO/lab/kernel-layer/run.py" --kernel "$W"/base/usr/lib/modules/*/ --probe "$W/probe/layer_probe.ko")
    # the unit tests' container may not use userfaultfd, so the seal's audit is tested here, and nothing may skip itself
    step "the seal's own tests"; python3 -m pytest -q -rs -p no:cacheprovider --noconftest "$REPO/tests/test_kernel_layer.py" | tee "$W/seal-tests.log" || { echo "+++ FAILED: the seal's own tests"; return 1; }
    ! grep -q '^SKIPPED' "$W/seal-tests.log" || { echo "+++ FAILED: a test of the seal was skipped"; return 1; }
    step "the stand-in for a broken-into kernel"; "$REPO/lab/kernel-layer/probe/build.sh" "$W/base" "$W/probe"
    step "attacks and ordinary work, without the layer and with it: $rounds rounds"
    "${run[@]}" --out "$W/layer" --rounds "$rounds" || { rc=1; echo "+++ FAILED: a run did not start, had no end, did not do what it tried, or was not stopped where it has to be"; }
    step "what it costs"; "${run[@]}" --out "$W/layer-cost" --rounds $((rounds * 3)) --limit 300 bench.none bench.seal bench.check || { rc=1; echo "+++ FAILED: a measurement did not end"; }
    step "the runs' own words, first round"; tail -v -n +1 "$W"/layer/*.1.txt "$W"/layer/*.writes | grep -vE '^(XMM|YMM|FPR|DR|[CDEFGS]S |LDT|TR |[GI]DT)' | cut -c1-300
    return "$rc"
  fi
  if [[ $1 == kernel-layer-whole ]]; then
    shift; step "a whole TGOS whose kernel is watched, sealed or checked: $*"; python3 "$REPO/lab/kernel-layer/whole.py" --out "$W/layer-whole" "$@"
    tail -v -n +1 "$W"/layer-whole/*.json
    return
  fi
  [[ $1 != on-* ]] || shift
  local from=(--image localhost/tgos:pc)
  [[ $1 != from-* && $1 != to-* ]] || from=(--image localhost/tgos:new --before localhost/tgos:pc)
  if [[ $1 != updates && $1 != from-* && $1 != to-* ]]; then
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
  esac || { rm -f "$kept/kept.tar"; echo "what the next part needs could not be packed"; return 2; }        # half of it would stop every later machine
  ls -l "$kept"; df -h "$W" | tail -1
  return "$rc"
}

"$@"
