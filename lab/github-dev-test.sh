#!/usr/bin/env bash
# From a tested version to the newest developer build and back, the way a person does it (VIRTUAL lab, but GitHub's real registry and the real keys). D-425: the look at a developer build
# before the development PC gets it. It is short on purpose: the build starts, it passes its checks, and the way back works. It is no release test.
#
#   lab/github-dev-test.sh VM OLD [PACKAGE [BUILD [FIRST]]]
#
# VM runs the published version OLD (for example 0.1.10), follows the address of the tested versions and is off (lab/github/run.sh, "developer-0.1.10"). OLD is pinned first, so that it
# stays in the boot menu however many developer builds follow.
#   without PACKAGE   `ujust tgos-updates dev`, a restart, `ujust tgos-updates`, a restart
#                     A build with other update keys than OLD refuses OLD (D-425): then that command must end with the reason and change nothing, and OLD chosen in the boot menu is the way back
#   with PACKAGE      a PC on which that Fedora package was added: `ujust tgos-updates` and `bootc switch` do not take it along, so tools/load-dev-build.py loads the build and pins OLD, as on
#                     the development PC, which follows OLD's own address (D-140). Two ways back: OLD chosen in the boot menu, as when a build does not start, and `ujust tgos-updates hold`
#                     there, which makes it the next start; then the build once more, and `load-dev-build.py --back` in it
#                     BUILD (for example dev-g1234567): that build instead of the newest. With PACKAGE the build is held by its digest, so that no newer one comes by itself (E-847)
#                     FIRST (another build): that one is loaded and runs before, and BUILD is loaded from it
# Evidence: evidence/developer-builds/BUILD[-PACKAGE].txt, which ends in RESULT: PASS or FAIL. The helper runs as root (sudo ujust), as in lab/github-update-test.sh: over ssh, pkexec has no agent.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 skopeo
usage="usage: github-dev-test.sh VM OLD [PACKAGE [BUILD [FIRST]]]"
VM="${1:?$usage}" OLD="${2:?$usage}" PKG="${3:-}" ONLY="${4:-}" FIRST="${5:-}"
[[ "$OLD" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$PKG" =~ ^[A-Za-z0-9-]*$ && "$ONLY" =~ ^(dev-g[0-9a-f]{7})?$ && "$FIRST" =~ ^(dev-g[0-9a-f]{7})?$ ]] || die "$usage"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
read -r TESTED DEV < <(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"] + ":" + s["tag"], s["dev"]["desktop"] + ":" + s["dev"]["tag"])' "$REPO/data/update-source.json")
[[ -z "$ONLY" ]] || DEV="${DEV%:*}:${ONLY#dev-}"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() { if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi; }
state() {  # what runs, the boot menu, the check of the start and the verdict
  gssh "set +e
    grep -E '^(PRETTY_NAME|BUILD_ID)=' /etc/os-release
    sudo rpm-ostree status --json | python3 -c 'import json, sys
for n, d in enumerate(json.load(sys.stdin)[\"deployments\"]):
    print(f\"--- {n}:\", \" \".join(w for w in (\"booted\", \"staged\", \"pinned\") if d.get(w)) or \"-\", d.get(\"version\"), str(d.get(\"container-image-reference-digest\") or (d.get(\"base-commit-meta\") or {}).get(\"ostree.manifest-digest\"))[:19],
          d.get(\"container-image-reference\"), \"packages:\", *(d.get(\"requested-packages\") or [\"none\"]))'
    sudo sh -c 'grep -h ^title /boot/loader/entries/*.conf' | sort
    echo \"--- greenboot: \$(systemctl is-active greenboot-success.target)\"
    echo \"--- parameters of the protected entry that this start lacks: \$(python3 -I -c 'import tomllib
have = open(\"/proc/cmdline\").read().split()
print(*(w for e in tomllib.load(open(\"/usr/lib/bootc/kargs.d/10-tgos-protected.toml\", \"rb\"))[\"kargs\"] for w in e.split() if w not in have))' 2>&1)\"
    echo \"--- failed units: \$(systemctl --failed --no-legend --plain | cut -d' ' -f1 | xargs)\"
    sudo tgos status >/dev/null 2>&1; echo \"--- tgos status: exit \$? (3 = met on a virtual TPM)\"" 2>&1
}
reboot_wait() {
  local old new=""; old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 1 180); do
    sleep 5
    new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -n "$new" && "$new" != "$old" ]] && break
  done
  if [[ -z "$new" || "$new" == "$old" ]]; then          # a refused restart, too (KI-286)
    echo "+++ FAILED: the PC did not restart. The end of its console:"; tail -c 3000 "$LAB_ROOT/vms/$VM/logs/serial.log" | tr -d '\r' || true
    timeout 300 "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1 || true
    exit 1
  fi
  settled
}
key() { gssh 'sha256sum </etc/pki/containers/tgos-updates.pub | cut -c1-16' 2>/dev/null || true; }          # the key that the tested versions are signed with, as this PC knows it
settled() { gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true; }          # greenboot's check has ended
healthy() { expect "$1" "greenboot: active$" "the start passed its check"; expect "$1" "failed units: $" "no unit failed"; expect "$1" "this start lacks: $" "it has every protected kernel parameter of its version"; expect "$1" "tgos status: exit 3" "the verdict: met on a virtual TPM"
  if ! grep -q "^--- failed units: $" <<<"$1" || ! grep -q "^--- greenboot: active$" <<<"$1"; then gssh 'systemctl --failed --no-pager; sudo journalctl -b -p warning --no-pager | tail -40' 2>&1 || true; fi; }
for _ in $(seq 1 90); do          # a merge to dev is published about 45 minutes later: the machine may be ready before
  IFS=$'\t' read -r DIGEST VERSION BUILD < <(skopeo inspect --no-creds --no-tags "docker://$DEV" | python3 -I -c 'import json, sys
d = json.load(sys.stdin); print(d["Digest"], d["Labels"]["org.opencontainers.image.version"], d["Labels"]["org.opencontainers.image.revision"], sep="\t")') || { sleep 60; continue; }
  [[ "$VERSION" != *-tgos."$VER" ]] || break
  echo "$DEV is still $VERSION: waiting for $VER"; sleep 60
done
[[ "$BUILD" =~ ^dev-g[0-9a-f]{7}$ ]] || die "$DEV is no developer build: '$BUILD'"
[[ -z "$PKG" ]] || DEV="${DEV%:*}@$DIGEST"
OUT="$REPO/evidence/developer-builds/$BUILD${PKG:+-$PKG}${FIRST:+-after-${FIRST#dev-}}.txt"
mkdir -p "${OUT%/*}"
{
step "the newest developer build, read without a login as a PC does"
echo "$DEV $DIGEST $VERSION $BUILD"
expect "$VERSION" "-tgos\.${VER//./\\.}\$" "it has the number of this checkout, $VER"

step "the PC before: version $OLD"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_oom "$VM"
settled
gssh 'sudo systemctl disable --now uupd.timer' >/dev/null 2>&1        # no daily run during the test
if [[ -n "$PKG" ]]; then
  TESTED="${TESTED%:*}:$OLD"
  # A mirror of Fedora that is just being updated answers with files that do not fit together (seen on 2026-12-24).
  gssh "for _ in 1 2 3 4 5; do sudo rpm-ostree rebase ostree-image-signed:docker://$TESTED --install $PKG 2>&1 | tail -3; [[ \${PIPESTATUS[0]} != 0 ]] || break; sleep 60; done"
  reboot_wait
fi
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${OLD//./\\.} .*$TESTED packages: ${PKG:-none}\$" "$OLD runs from $TESTED${PKG:+ with the package $PKG}"
healthy "$s"
KEY=$(key)
if [[ -n "$PKG" ]] && ! grep -q "^--- 0: booted .* packages: $PKG\$" <<<"$s"; then echo "+++ FAILED: the package could not be added, so the rest would say nothing"; timeout 300 "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1; exit 1; fi

load_build() {  # the PC with the package: DIGEST
  local o; o=$(gssh "python3 -I /var/tmp/load-dev-build.py --digest ${1:-$DIGEST} --hold 2>&1; echo rc=\$?")
  echo "$o"; expect "$o" "^rc=0\$" "it was loaded"
}
step "the developer build"
if [[ -n "$PKG" ]]; then
  gssh 'cat > /var/tmp/load-dev-build.py' < "$REPO/tools/load-dev-build.py"
  # 0.1.10 gives new files their fs-verity two minutes into the start and after each load, and holds ostree's lock at the end of that, which rpm-ostree does not wait for.
  quiet() { gssh 'sleep 20; for _ in $(seq 1 240); do s=$(systemctl show -P ActiveState tgos-verity-migrate.service); [[ $(cut -d. -f1 /proc/uptime) -gt 180 && $s == @(inactive|failed) ]] && break; sleep 5; done; echo "tgos-verity-migrate: $s"'; }
  quiet
  if [[ -n "$FIRST" ]]; then
    was=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://${DEV%@*}:${FIRST#dev-}")
    load_build "$was"; reboot_wait
    s=$(state); echo "$s"
    expect "$s" "^--- 0: booted .* ${was:0:19} .*${DEV%@*}@$was packages: $PKG\$" "$FIRST runs before, with the package $PKG"
    healthy "$s"
  else
    gssh "sudo rpm-ostree rebase ostree-image-signed:docker://${TESTED%:*}:stable 2>&1 | tail -1"        # a copy that follows "stable" waits for the restart, as after a release (D-140)
  fi
  quiet
  o=$(gssh "DIGEST=$DIGEST bash -s" <<'SH' 2>&1 || true
python3 -I /var/tmp/load-dev-build.py --digest "$DIGEST" --hold >/var/tmp/stopped.txt 2>&1 & p=$!
for _ in $(seq 1 150); do
  now=$(rpm-ostree status --json | python3 -c 'import json, sys; print(json.load(sys.stdin).get("transaction") or "")')
  [[ -z $now ]] || break; sleep 2
done
sleep 10; echo "rpm-ostree at work: ${now:+yes}"; kill -TERM $p; rc=0; wait $p || rc=$?; cat /var/tmp/stopped.txt; echo "rc=$rc"
echo "builds that would start next: $(rpm-ostree status --json | python3 -c 'import json, sys; print(sum(bool(d.get("staged")) and "tgos-dev@" in d["container-image-reference"] for d in json.load(sys.stdin)["deployments"]))')"
SH
)
  echo "$o"; [[ -n "$FIRST" ]] || expect "$o" "^  0: staged: .*${TESTED%:*}:stable, " "a copy of $OLD was loaded before, as on the development PC"
  expect "$o" "^rpm-ostree at work: yes" "the program is stopped while rpm-ostree loads"; expect "$o" "^rc=143\$" "it ends because of that"
  expect "$o" "^Taken back: " "it takes the build back"; expect "$o" "start next: 0\$" "and the build does not start next"
  load_build
else
  gssh 'sudo ostree admin pin 0'
  o=$(gssh "yes | sudo ujust tgos-updates dev 2>&1 | tail -12; echo rc=\${PIPESTATUS[1]}")
  echo "$o"; expect "$o" "^rc=0\$" "it was loaded"
fi
[[ "$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$DEV")" == "$DIGEST" ]] || echo "!!! a newer build was published meanwhile: the PC may have that one, and then the checks of the name fail"
reboot_wait
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${VER//./\\.} ${DIGEST:0:19} .*$DEV packages: ${PKG:-none}\$" "$BUILD runs and follows $DEV${PKG:+, with the package $PKG}"
expect "$s" "^BUILD_ID=\"TGOS ${VER//./\\.} $BUILD " "os-release names the build"
expect "$s" "^PRETTY_NAME=\"TGOS ${VER//./\\.} pre-release " "the system calls itself a pre-release of $VER"
expect "$s" "^title TGOS ${VER//./\\.} pre-release .*\(ostree:0\)" "so does its line in the boot menu"
AT=$(( ${#FIRST} ? 2 : 1 ))
[[ -z "$FIRST" ]] || expect "$s" "^--- 1: - .* ${was:0:19} " "$FIRST, which ran before, is the second line of the boot menu"
expect "$s" "^--- $AT: pinned .*-tgos\.${OLD//./\\.} " "$OLD stays in the boot menu"
healthy "$s"
o=$(gssh 'ujust tgos-updates status 2>&1 | head -4; echo "warnings and worse in the log of this start: $(sudo journalctl -b -p warning -o cat --no-pager | wc -l)"; systemd-analyze 2>&1 | head -1'); echo "$o"
expect "$o" "^Running: TGOS ${VER//./\\.} pre-release \(build ${DIGEST:7:12}\)" "the page Updates names the pre-release and its build"

MENU=$PKG
if [[ -z "$PKG" ]]; then
  step "back: ujust tgos-updates"
  NEW_KEY=$(key); echo "the update key of $OLD: $KEY; of the build: $NEW_KEY"
  o=$(gssh "yes | sudo ujust tgos-updates 2>&1 | tail -12; echo rc=\${PIPESTATUS[1]}"); echo "$o"
  if [[ -z "$KEY" || -z "$NEW_KEY" || "$NEW_KEY" == "$KEY" ]]; then
    expect "$o" "^rc=0\$" "ujust tgos-updates ends without an error"
  else          # OLD has no signature that this build accepts
    MENU=yes
    expect "$o" "^rc=[1-9]" "the build has another update key than $OLD, and ujust tgos-updates ends with an error"
    expect "$o" "cryptographic signature verification failed|invalid signature" "$OLD is refused because of its signature, not for another reason"
    expect "$o" "^Nothing changed\." "the command says that nothing changed"
    expect "$o" "choose the tested version" "and that the boot menu is the way back"
    before=$(grep -E '^(title|--- [0-9]+:) ' <<<"$s"); s=$(state); echo "$s"
    [[ "$(grep -E '^(title|--- [0-9]+:) ' <<<"$s")" == "$before" ]] && same=yes || same=no
    expect "$same" yes "that is so: the same versions in the same order, on the disk and in the boot menu"
  fi
fi
if [[ -n "$MENU" ]]; then
  step "back: $OLD chosen in the boot menu (as grub2-reboot does it), then ujust tgos-updates${PKG:+ hold} there"
  o=$(gssh "sudo python3 -I - $AT" <<'PY' 2>&1 || true
import glob, os, sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import mode as m
ids = [os.path.basename(f)[:-5] for f in sorted(glob.glob("/boot/loader/entries/*.conf"))
       if any(ln.startswith("title ") and ln.rstrip().endswith(f"(ostree:{sys.argv[1]})") for ln in open(f))]
if len(ids) != 1:
    sys.exit(f"no single entry of ostree:{sys.argv[1]}: {ids}")
p = m.grubenv_path(); e = m.read_grubenv(p); e["next_entry"] = ids[0]
for note in m.write_grubenv(p, e):
    print("   ", note)
print(f"chosen: the entry of ostree:{sys.argv[1]}, for the next start only")
PY
)
  echo "$o"; expect "$o" "^chosen: " "the line of $OLD is chosen for the next start"
  reboot_wait
  s=$(state); echo "$s"
  expect "$s" "^--- $AT: booted pinned .*-tgos\.${OLD//./\\.} " "$OLD runs, and the developer build still starts next"
  healthy "$s"
  o=$(gssh "yes | sudo ujust tgos-updates${PKG:+ hold} 2>&1 | tail -4; echo rc=\${PIPESTATUS[1]}"); echo "$o"
  expect "$o" "^rc=0\$" "ujust tgos-updates${PKG:+ hold} ends without an error"
fi
reboot_wait
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${OLD//./\\.} .*$TESTED packages: ${PKG:-none}\$" "$OLD runs again, starts next and follows $TESTED${PKG:+, with the package $PKG}"
healthy "$s"
if [[ -n "$PKG" ]]; then
  step "the build once more, and back from the running build with load-dev-build.py --back"
  load_build
  reboot_wait
  s=$(state); echo "$s"
  expect "$s" "^--- 0: booted .*-tgos\.${VER//./\\.} ${DIGEST:0:19} .*$DEV packages: $PKG\$" "$BUILD runs again and follows $DEV, with the package $PKG"
  healthy "$s"
  o=$(gssh "grep ^BUILD_ID= /etc/os-release; python3 -I /var/tmp/load-dev-build.py --back 2>&1; echo rc=\$?"); echo "$o"
  expect "$o" "^BUILD_ID=\"TGOS ${VER//./\\.} $BUILD " "the build runs again"
  expect "$o" "^rc=0\$" "it makes $OLD the next start"
  reboot_wait
  s=$(state); echo "$s"
  expect "$s" "^--- 0: booted pinned .*-tgos\.${OLD//./\\.} .*$TESTED packages: $PKG\$" "$OLD runs again, starts next and follows $TESTED, with the package $PKG"
  healthy "$s"
fi
timeout 300 "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
