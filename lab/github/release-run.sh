#!/usr/bin/env bash
# A version's whole release run (lab/release-all.sh) on one of GitHub's machines (.github/workflows/lab-release.yml), in the lab's own container (lab/host-container.sh),
# so that nobody's PC is needed for it. LAB ONLY, runs as root, changes this machine. VIRTUAL, as on any other PC with the lab.
#
#   lab/github/release-run.sh machine            packages, room on the disk, the lab's container
#   lab/github/release-run.sh previous VERSION   the VM tgos-dev with that published version, installed anew, and its snapshot m6-protected-VERSION
#   lab/github/release-run.sh run VERSION        lab/release-all.sh --from m6-protected-VERSION; its whole output is kept as evidence/M5/NEW/release-run.log. When it stops in the
#                                                ISOs, the installation or Proton (steps 3 to 5), it goes on from there once: the machine and the tested images are gone otherwise
#   lab/github/release-run.sh fresh              the checkout's own version, built as the release run builds it, on tgos-dev, installed anew, and its snapshot m6-protected-NEW
#   lab/github/release-run.sh after              the three tests that follow a release run and revert the same VM (greenboot's count, the way back, rpm-ostree at a shutdown)
#   lab/github/release-run.sh keep DIR           what the run made, for the workflow to keep: lab-logs.tar.zst, evidence.tar.zst (every file of the repository that is new or
#                                                changed), deleted.txt (those that are gone), and the installer for users in parts of less than 2 GiB with its SHA-256
#
# The keys of the lab (updates, the TPMs' certificates, the login) are made here and are gone with the machine. Nothing is signed for anybody or published, and no secret is used.
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
DIR=${TGOS_LAB_DIR:-/var/tgos-lab}
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
MEM=$(awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo)
# The machine has nothing else to do, so the lab gets all but 1.5 GB of its memory (lab/host-container.sh takes 7 GB on a PC that people use), and VMs that less 5 GB for the builds.
# Nobody else needs memory here: a VM does not wait until some is free, and is the last that the kernel ends (lab/lib.sh, LAB_PC).
export LAB_MEMORY=$((MEM - 1500))m LAB_MEM_RESERVE_MB=6500 LAB_MIN_FREE_GB=60
step() { echo; echo "=== [$(date -u +%T)] $*"; }
lab() { "$REPO/lab/host-container.sh" run env LAB_CONTAINER_MARK=/none "$@"; }

machine() {
  step "the machine"
  uname -r; nproc; sed -n 's/^model name[^:]*: //p' /proc/cpuinfo | sort -u; free -m | sed -n 2p; ls -l /dev/kvm
  bash "$REPO/.github/scripts/make-room.sh" | tail -4
  # more that this run does not use; the machine is thrown away afterwards
  rm -rf /opt/hostedtoolcache /usr/local/julia* /usr/local/aws* /usr/local/share/chromium /opt/google /opt/microsoft /usr/lib/jvm /usr/lib/llvm-* /usr/lib/firefox /usr/share/gradle* /usr/share/sbt /imagegeneration
  swapoff -a; rm -f /swapfile /mnt/swapfile
  df -h / | tail -1
  podman --version || { apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends podman netavark aardvark-dns crun >/dev/null; }
  # The container shares this kernel and loads no module itself.
  for m in kvm_intel kvm_amd loop btrfs xfs vfat overlay fuse tun nf_tables nft_compat veth bridge; do modprobe "$m" 2>/dev/null || echo "no module $m"; done
  # Ubuntu's AppArmor profile for containers refuses every mount; the lab's container starts containers and builds file systems.
  mkdir -p /etc/containers/containers.conf.d; printf '[containers]\napparmor_profile = "unconfined"\n' >/etc/containers/containers.conf.d/90-tgos-lab.conf
  step "the lab's container"
  for try in 1 2 3; do "$REPO/lab/host-container.sh" build >"/tmp/lab-container.log" 2>&1 && break; tail -5 /tmp/lab-container.log; sleep $((try * 20)); done
  mkdir -p "$DIR"; "$REPO/lab/host-container.sh" start "$DIR"
  lab git config --system --add safe.directory /work/tgos       # the checkout belongs to another user; without this the records say "commit unknown"
  lab bash -c 'grep PRETTY_NAME= /etc/os-release; rpm -q systemd podman qemu-system-x86-core edk2-ovmf swtpm; ls -l /dev/kvm; df -h /srv/tgos-lab | tail -1; free -m | sed -n 2p'
  step "containers from elsewhere that the run needs"
  # Docker Hub refuses GitHub's machines now and then, and quay.io breaks off
  lab bash -euc 'podman pull -q mirror.gcr.io/library/registry:2; podman tag mirror.gcr.io/library/registry:2 docker.io/library/registry:2
    bib=$(sed -n "s/^BIB=//p" lab/image-iso.sh); for try in 1 2 3 4; do podman pull -q "$bib" && break; sleep $((try * 20)); done; podman image exists "$bib"'
  lab lab/host-container/test-files.sh | tail -3 || echo "without the test files some unit tests are skipped"
}

# The image localhost/tgos:dev on the VM tgos-dev, installed anew, and after two good starts the snapshot m6-protected-VERSION.
install() {
  lab bash -euc '
    EVID=/srv/tgos-lab/installed BIB_CPUS=0-$(($(nproc) - 1)) lab/image-iso.sh --qcow2 --image localhost/tgos:dev
    lab/image-validate.sh create
    lab/verifier-start.sh 8080 >/dev/null'      # after the first VM: the verifier trusts the certificates that are made with its TPM
  # a first start in which nothing else happens: the files get fs-verity (KI-270), and the start passes its check
  step "its first starts, until its files have fs-verity"
  lab bash -euc '
    lab/vm-start.sh tgos-dev --sb on --tpm on --iommu on --wait-ssh 600
    g() { lab/vm-ssh.sh tgos-dev "$@"; }
    within() { local n=$1 what=$2; shift 2; while ((n--)); do "$@" >/dev/null 2>&1 && return 0; sleep 10; done; echo "NOT READY: $what"; exit 1; }
    marked() { g "sudo sh -c '\''ls -l /ostree/deploy/default/deploy/*/.ostree.cfs'\''" | grep -qE "^[-rwx]{9}[tT]"; }      # the mark of D-214
    good() { g "timeout 300 systemctl is-system-running --wait; systemctl is-active -q greenboot-success.target"; }
    within 60 "the first start did not pass its check" good
    within 120 "the files have no fs-verity" marked
    g "journalctl -b -u tgos-verity-migrate.service -o cat --no-pager | tail -5"
    first=$(g "cat /proc/sys/kernel/random/boot_id"); g "sudo systemctl reboot" || true
    again() { [[ $(g "cat /proc/sys/kernel/random/boot_id") != "$first" ]] && good; }
    within 60 "the second start did not pass its check" again
    g "grep -E \"^(OSTREE_VERSION|BUILD_ID)=\" /etc/os-release; systemctl --failed --no-legend; cat /proc/cmdline"
    rc=0; g "sudo tgos status" || rc=$?; echo "tgos status: exit $rc"; ((rc == 3)) || { echo "NOT READY: not met_on_virtual_tpm"; exit 1; }
    lab/vm-stop.sh tgos-dev
    lab/vm-snapshot.sh tgos-dev create "m6-protected-$1"
    df -h /srv/tgos-lab | tail -1' x "$1"
}

previous() { prepare "$1" 2>&1 | tee "$DIR/installed.log"; }
prepare() {
  local old=$1 digest
  digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]["tgos"])' "$REPO/release/tested-images.json" "$old")
  step "the published $old ($digest), installed on tgos-dev"
  lab bash -euc 'for try in 1 2 3; do podman pull -q "$1" && break; sleep $((try * 20)); done; podman tag "$1" localhost/tgos:dev' x "ghcr.io/mattgrass2001-bit/tgos@$digest"
  install "$old"
  lab podman rmi -f localhost/tgos:dev "ghcr.io/mattgrass2001-bit/tgos@$digest" >/dev/null      # both of its names, or its 11 GB stay
  # what these scripts wrote into the checkout is about the old version
  git -C "$REPO" -c safe.directory="$REPO" checkout -q -- evidence; git -C "$REPO" -c safe.directory="$REPO" clean -fdq evidence
}

fresh() { build 2>&1 | tee "$DIR/installed.log"; }
build() {
  step "$VER from this checkout, with the options of lab/release-build.sh, installed on tgos-dev"
  lab bash -euo pipefail -c '
    lab/image-update-test.sh registry
    lab/image-build.sh --tag "localhost/tgos:$1" --build-id release --no-cache --evidence /srv/tgos-lab/build/evidence 2>&1 | tail -5
    podman tag "localhost/tgos:$1" localhost/tgos:dev; podman image inspect "localhost/tgos:$1" --format "{{.Digest}}  image id {{.Id}}"' x "$VER"
  install "$VER"
  git -C "$REPO" -c safe.directory="$REPO" checkout -q -- evidence; git -C "$REPO" -c safe.directory="$REPO" clean -fdq evidence
}

after() {
  local t bad=""
  # one after the other: each reverts tgos-dev; and all three, also when one of them finds something
  for t in count-starts-test updates-back-test rpmostree-shutdown-test; do
    step "lab/$t.sh"
    lab bash "lab/$t.sh" --from "m6-protected-$VER" "localhost/tgos:$VER" || bad+=" $t"
  done
  [[ -z $bad ]] || { echo "FAILED:$bad"; return 1; }
}

chain() { local rc=0; lab BIB_CPUS="0-$(($(nproc) - 1))" lab/release-all.sh "$@" 2>&1 || rc=$?; echo "##### $(date -u +%T) chain exit $rc"; }

run() {
  local old=$1 log="$REPO/evidence/M5/$VER/release-run.log" at watch
  ended() { sed -n 's/^##### [0-9:]* chain exit //p' "$log" | tail -1; }
  mkdir -p "${log%/*}"
  ( while sleep 300; do echo "[$(date -u +%T)] disk $(df --output=used,avail -BG / | tail -1 | xargs), memory $(free -m | sed -n 2p | awk '{print $3 " of " $2 " MB"}')"; done ) >"$DIR/room.log" 2>&1 & watch=$!
  {
    echo "##### TIME start: release-all.sh --from m6-protected-$old, $(date -Is), on GitHub's machine (commit $(git -C "$REPO" -c safe.directory="$REPO" rev-parse HEAD))"
    echo "##### m6-protected-$old is the published image, installed anew on this machine for the run: $(grep -o 'the published .*), installed' "$DIR/installed.log" 2>/dev/null || echo "see installed.log")"
    chain --from "m6-protected-$old"
  } | tee "$log"
  # Steps 3 to 5 download from Fedora, GitHub and Valve, and one refused file would cost the whole run. release-all.sh goes on only with the images that passed step 2. Proton needs
  # a fresh installation in Protected Gaming Mode, so after a stop in step 5 it begins with step 4. The step has 300 minutes, and a second try takes up to 80.
  at=$(sed -n "s/^.*=== TGOS ${VER//./\\.}: \([1-6]\)\. .*/\1/p" "$log" | tail -1)
  if [[ $(ended) != 0 && $at == [345] ]] && ((SECONDS < ${SECOND_TRY_UNTIL:-13200})); then
    { echo "##### SECOND TRY from step $((at == 3 ? 3 : 4)): step $at stopped. Why stands above, and has to be read before this version is published."
      chain --start-at "$((at == 3 ? 3 : 4))"; } | tee -a "$log"
  fi
  kill "$watch"; step "room on the disk and memory, every five minutes"; cat "$DIR/room.log"
  return "$(ended)"
}

keep() {
  local out=$1 iso; mkdir -p "$out"
  pack() { { tar --null -T - -cf - || (($? == 1)); } | zstd -q -10 -o "$1"; }      # 1: a file that grew while tar read it
  # The journals of the VMs and of the lab say why a run stopped. After a step's time is up its programs go on, so the lab is stopped first.
  timeout 120 "$REPO/lab/host-container.sh" run journalctl --no-pager >"$DIR/lab-journal.log" 2>&1 || true
  timeout 180 "$REPO/lab/host-container.sh" stop || true
  cd "$DIR"
  find . -path './vms/*/logs' -print0 -o -path ./build/logs -print0 -o -path ./room.log -print0 -o -path ./installed.log -print0 -o -path ./lab-journal.log -print0 | pack "$out/lab-logs.tar.zst"
  cd "$REPO"
  files() { git -c safe.directory="$REPO" ls-files -z "$@" | sort -zu; }
  files --deleted | tr '\0' '\n' >"$out/deleted.txt"
  comm -z -23 <(files --modified --others --exclude-standard) <(files --deleted) | pack "$out/evidence.tar.zst"
  iso=$(ls "$DIR"/images/tgos/*-tgos."$VER"-x86_64-installer.iso 2>/dev/null || true)
  if [[ -n $iso ]]; then
    cp "$iso.sha256" "$out/"; split -b 1900M -d -a 1 --numeric-suffixes=1 "$iso" "$out/$(basename "$iso").part"
  fi
  ls -l "$out"
}

"$@"
