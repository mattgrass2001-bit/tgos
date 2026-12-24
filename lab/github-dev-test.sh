#!/usr/bin/env bash
# From a tested version to the newest developer build and back, the way a person does it (VIRTUAL lab, but GitHub's real registry and the real keys). D-425: the look at a developer build
# before the development PC gets it. It is short on purpose: the build starts, it passes its checks, and the way back works. It is no release test.
#
#   lab/github-dev-test.sh VM OLD [PACKAGE]
#
# VM runs the published version OLD (for example 0.1.10), follows the address of the tested versions and is off (lab/github/run.sh, "developer-0.1.10"). OLD is pinned first, so that it
# stays in the boot menu however many developer builds follow.
#   without PACKAGE   `ujust tgos-updates dev`, a restart, `ujust tgos-updates`, a restart
#   with PACKAGE      a PC on which that Fedora package was added: `ujust tgos-updates` and `bootc switch` do not take it along, so tools/load-dev-build.py loads the build and pins OLD, as on
#                     the development PC. The way back is the pinned version, chosen in the boot menu, and `ujust tgos-updates` there, which makes it the next start
# Evidence: evidence/developer-builds/BUILD[-PACKAGE].txt, which ends in RESULT: PASS or FAIL. The helper runs as root (sudo ujust), as in lab/github-update-test.sh: over ssh, pkexec has no agent.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 skopeo
usage="usage: github-dev-test.sh VM OLD [PACKAGE]"
VM="${1:?$usage}" OLD="${2:?$usage}" PKG="${3:-}"
[[ "$OLD" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$PKG" =~ ^[A-Za-z0-9.+-]*$ ]] || die "$usage"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
read -r TESTED DEV < <(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"] + ":" + s["tag"], s["dev"]["desktop"] + ":" + s["dev"]["tag"])' "$REPO/data/update-source.json")
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() { if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi; }
state() {  # what runs, the boot menu, the check of the start and the verdict
  gssh "set +e
    grep -E '^(PRETTY_NAME|BUILD_ID)=' /etc/os-release
    sudo rpm-ostree status --json | python3 -c 'import json, sys
for n, d in enumerate(json.load(sys.stdin)[\"deployments\"]):
    print(f\"--- {n}:\", \" \".join(w for w in (\"booted\", \"staged\", \"pinned\") if d.get(w)) or \"-\", d.get(\"version\"), str(d.get(\"container-image-reference-digest\"))[:19],
          d.get(\"container-image-reference\"), \"packages:\", *(d.get(\"requested-packages\") or [\"none\"]))'
    sudo sh -c 'grep -h ^title /boot/loader/entries/*.conf' | sort
    echo \"--- greenboot: \$(systemctl is-active greenboot-success.target)\"
    echo \"--- failed units: \$(systemctl --failed --no-legend --plain | cut -d' ' -f1 | xargs)\"
    sudo tgos status >/dev/null 2>&1; echo \"--- tgos status: exit \$? (3 = met on a virtual TPM)\"" 2>&1
}
reboot_wait() {
  local old new; old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 1 180); do
    sleep 5
    new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -n "$new" && "$new" != "$old" ]] && break
  done
  gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true
}
healthy() { expect "$1" "greenboot: active$" "the start passed its check"; expect "$1" "failed units: $" "no unit failed"; expect "$1" "tgos status: exit 3" "the verdict: met on a virtual TPM"; }
IFS=$'\t' read -r DIGEST VERSION BUILD < <(skopeo inspect --no-creds --no-tags "docker://$DEV" | python3 -I -c 'import json, sys
d = json.load(sys.stdin); print(d["Digest"], d["Labels"]["org.opencontainers.image.version"], d["Labels"]["org.opencontainers.image.revision"], sep="\t")')
[[ "$BUILD" =~ ^dev-g[0-9a-f]{7}$ ]] || die "$DEV is no developer build: '$BUILD'"
OUT="$REPO/evidence/developer-builds/$BUILD${PKG:+-$PKG}.txt"
mkdir -p "${OUT%/*}"
{
step "the newest developer build, read without a login as a PC does"
echo "$DEV $DIGEST $VERSION $BUILD"
expect "$VERSION" "-tgos\.${VER//./\\.}\$" "it has the number of this checkout, $VER"

step "the PC before: version $OLD"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_oom "$VM"
gssh 'sudo systemctl disable --now uupd.timer' >/dev/null 2>&1        # no daily run during the test
if [[ -n "$PKG" ]]; then gssh "sudo rpm-ostree install $PKG 2>&1 | tail -3"; reboot_wait; fi
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${OLD//./\\.} .*$TESTED packages: ${PKG:-none}\$" "$OLD runs from $TESTED${PKG:+ with the package $PKG}"
healthy "$s"

step "the developer build"
if [[ -n "$PKG" ]]; then
  gssh 'cat > /tmp/load-dev-build.py' < "$REPO/tools/load-dev-build.py"
  o=$(gssh "python3 -I /tmp/load-dev-build.py --digest $DIGEST 2>&1; echo rc=\$?")
else
  gssh 'sudo ostree admin pin 0'
  o=$(gssh "yes | sudo ujust tgos-updates dev 2>&1 | tail -12; echo rc=\${PIPESTATUS[1]}")
fi
echo "$o"; expect "$o" "^rc=0\$" "it was loaded"
reboot_wait
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${VER//./\\.} ${DIGEST:0:19} .*$DEV packages: ${PKG:-none}\$" "$BUILD runs and follows $DEV${PKG:+, with the package $PKG}"
expect "$s" "^BUILD_ID=\"TGOS ${VER//./\\.} $BUILD " "os-release names the build"
expect "$s" "^PRETTY_NAME=\"TGOS ${VER//./\\.} pre-release " "the system calls itself a pre-release of $VER"
expect "$s" "^title TGOS ${VER//./\\.} pre-release .*\(ostree:0\)" "so does its line in the boot menu"
expect "$s" "^--- 1: pinned .*-tgos\.${OLD//./\\.} " "$OLD stays in the boot menu"
healthy "$s"
o=$(gssh 'ujust tgos-updates status 2>&1 | head -4; echo "warnings and worse in the log of this start: $(sudo journalctl -b -p warning -o cat --no-pager | wc -l)"; systemd-analyze 2>&1 | head -1'); echo "$o"
expect "$o" "^Running: TGOS ${VER//./\\.} pre-release \(build ${DIGEST:7:12}\)" "the page Updates names the pre-release and its build"

if [[ -n "$PKG" ]]; then
  step "back: $OLD chosen in the boot menu (as grub2-reboot does it), then ujust tgos-updates there"
  o=$(gssh 'sudo python3 -I -' <<'PY' 2>&1 || true
import glob, os, sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import mode as m
ids = [os.path.basename(f)[:-5] for f in sorted(glob.glob("/boot/loader/entries/*.conf"))
       if any(ln.startswith("title ") and ln.rstrip().endswith("(ostree:1)") for ln in open(f))]
if len(ids) != 1:
    sys.exit(f"no single entry of ostree:1: {ids}")
p = m.grubenv_path(); e = m.read_grubenv(p); e["next_entry"] = ids[0]
for note in m.write_grubenv(p, e):
    print("   ", note)
print("chosen: the entry of ostree:1, for the next start only")
PY
)
  echo "$o"; expect "$o" "^chosen: " "the line of $OLD is chosen for the next start"
  reboot_wait
  s=$(state); echo "$s"
  expect "$s" "^--- 1: booted pinned .*-tgos\.${OLD//./\\.} " "$OLD runs, and the developer build still starts next"
  o=$(gssh "yes | sudo ujust tgos-updates 2>&1 | tail -4; echo rc=\${PIPESTATUS[1]}"); echo "$o"
  expect "$o" "^rc=0\$" "ujust tgos-updates ends without an error"
else
  step "back: ujust tgos-updates"
  o=$(gssh "yes | sudo ujust tgos-updates 2>&1 | tail -6; echo rc=\${PIPESTATUS[1]}"); echo "$o"
  expect "$o" "^rc=0\$" "ujust tgos-updates ends without an error"
fi
reboot_wait
s=$(state); echo "$s"
expect "$s" "^--- 0: booted .*-tgos\.${OLD//./\\.} .*$TESTED packages: ${PKG:-none}\$" "$OLD runs again, starts next and follows $TESTED${PKG:+, with the package $PKG}"
healthy "$s"
timeout 300 "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
