#!/usr/bin/bash
# E-231 B (VIRTUAL): the migration of an updated PC to fs-verity with ostree's own command, and whether new objects get fs-verity.
# Method from ostree 2026.4's source (src/libostree/ostree-sysroot-cleanup.c, ostree_sysroot_update_post_copy; ostree-repo-verity.c):
# `ostree admin post-copy` does nothing while the repository's fs_verity_wanted is NO (no ex-integrity.fsverity, no composefs setting);
# with ex-integrity.fsverity=maybe it enables fs-verity on every loose regular object (symlinks skipped, "already enabled" accepted),
# then on every deployment's .ostree.cfs. From the offline snapshot e231-switched (0.1.8 switched to registry.tgos.lab:5000/tgos:e231,
# the pinning prototype; GRUB's next_entry is the new General entry):
#  B1  two images derived from localhost/tgos:pin-d1476ef with one changed file each (tgos:e231b, tgos:e231c), signed, served
#  B2  the General start of the e231 deployment
#  B3  before: /sysroot's use (df, btrfs), FS_IOC_MEASURE_VERITY on every loose object and on each deployment's .ostree.cfs
#  B4  `ostree admin post-copy` without any setting: its time; the same measurement (expected: nothing changed)
#  B5  ex-integrity.fsverity=maybe, then `ostree admin post-copy`: its time, the use after, the same measurement
#  B6  a second deploy with the setting (bootc switch tgos:e231b): FS_IOC_MEASURE_VERITY on the objects it adds and its .ostree.cfs
#  B7  the setting removed, a third deploy (tgos:e231c, replacing the staged e231b): the same, for comparison; the setting put back
#  B8  the staged deployment removed (rpm-ostree cleanup -p), so the default entry is e231's protected entry again, without a
#      redeploy; the VM stopped; the offline snapshot e231-migrated (steps 5 to 7 start from it)
# Fallback, not used unless post-copy fails: verity.py enable (FS_IOC_ENABLE_VERITY: version 1, SHA-256, block 4096, no salt, no
# signature, open read-only, symlinks skipped).
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=e231-switched; REG=registry.tgos.lab:5000; KEYS="$LAB_KEYS/image-signing"; BASE=localhost/tgos:pin-d1476ef
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=e231-switched; REG=registry.tgos.lab:5000; KEYS="$LAB_KEYS/image-signing"; BASE=localhost/tgos:pin-d1476ef
D0=sha256:018f39fa74cc2adad17288e428cfbd8a71ab1c000b43b80098882ac10c844f14
EV=/srv/tgos-lab/work/e231-evidence/b; mkdir -p "$EV"
PASS=0; FAIL=0
ok() { echo "+++ ok: $*"; PASS=$((PASS+1)); }
bad() { echo "+++ FAILED: $*"; FAIL=$((FAIL+1)); }
note() { echo "+++ seen: $*"; }
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
bootid() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
wait_new_boot() { local b; for _ in $(seq ${2:-120}); do b=$(bootid) && [[ -n $b && $b != "$1" ]] && return 0; sleep 5; done; return 1; }
general_start() {  # ENTRY-ID: GRUB's next_entry=ENTRY-ID, a restart, a new boot id, the system running
  local b0; b0=$(bootid)
  gssh "sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=$1; sudo mount -o remount,ro /boot; sudo systemctl reboot" >/dev/null 2>&1
  wait_new_boot "$b0" 120 && gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
}
booted_digest() { gssh 'sudo bootc status --format=json' 2>/dev/null | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["status"]["booted"]["image"]["imageDigest"])' 2>/dev/null; }
publish() {  # IMAGE TAG: serve IMAGE signed at REG/tgos:TAG; prints the digest
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:$1" "docker://$REG/tgos:$2" >&2 || return 1
  skopeo inspect --tls-verify=false "docker://$REG/tgos:$2" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])'
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs: one VM at a time"; exit 1; }
trap 'echo; echo "RESULT: FAIL (the run stopped early)"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

# The guest's measuring program (python3 is in the image; the fsverity program is not)
cat >"$EV/verity.py" <<'PY'
"""verity.py measure ROOT [LISTFILE] | files PATH... | list ROOT | enable ROOT
measure: FS_IOC_MEASURE_VERITY on every regular loose object under ROOT (ostree's objects/), counted by kind (.file, .dirtree, ...);
  with LISTFILE only the regular objects not in it (the objects added since). files: the same on the named files. list: the regular
  objects' paths. enable (the fallback, not used unless ostree's post-copy fails): FS_IOC_ENABLE_VERITY on every regular object (open
  read-only, symlinks skipped; version 1, SHA-256, block 4096, no salt, no signature: libostree's own values). One JSON line."""
import errno, fcntl, json, os, stat, struct, sys, time
FS_IOC_ENABLE_VERITY, FS_IOC_MEASURE_VERITY = 0x40806685, 0xC0046686
ARG = struct.pack("<IIIIQIIQ", 1, 1, 4096, 0, 0, 0, 0, 0) + bytes(88)      # struct fsverity_enable_arg, 128 bytes
assert len(ARG) == 128
mode = sys.argv[1]
def walk(root):
    regular, links = [], 0
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n); m = os.lstat(p).st_mode
            if stat.S_ISLNK(m): links += 1
            elif stat.S_ISREG(m): regular.append(p)
    return regular, links
def one(p, enable):
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        return "open:" + errno.errorcode.get(e.errno, str(e.errno))
    try:
        if enable:
            fcntl.ioctl(fd, FS_IOC_ENABLE_VERITY, ARG); return "enabled"
        buf = bytearray(struct.pack("<HH", 0, 64) + bytes(64)); fcntl.ioctl(fd, FS_IOC_MEASURE_VERITY, buf, True)
        alg, size = struct.unpack("<HH", buf[:4]); return f"fs-verity, alg {alg}"
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))
    finally:
        os.close(fd)
if mode == "files":
    print(json.dumps({p: one(p, False) for p in sys.argv[2:]})); sys.exit(0)
root = sys.argv[2]
regular, links = walk(root)
if mode == "list":
    print("\n".join(regular)); sys.exit(0)
if len(sys.argv) > 3:
    old = set(open(sys.argv[3]).read().split()); regular = [p for p in regular if p not in old]
res, t0 = {"mode": mode, "regular": len(regular), "symlinks": links, "new_only": len(sys.argv) > 3}, time.monotonic()
by = {}
for p in regular:
    kind = os.path.splitext(p)[1] or "(none)"; r = one(p, mode == "enable")
    by.setdefault(kind, {}); by[kind][r] = by[kind].get(r, 0) + 1
res["seconds"] = round(time.monotonic() - t0, 1); res["by_kind"] = by
print(json.dumps(res))
PY
OBJ=/sysroot/ostree/repo/objects
use() { gssh "echo \"df -B1 /sysroot used, available: \$(df -B1 --output=used,avail /sysroot | tail -1)\"; sudo btrfs filesystem usage -b /sysroot 2>/dev/null | grep -E '^ *(Used|Free \(estimated\)):'" 2>&1; }
vpy() { gssh "sudo python3 -I - $*" <"$EV/verity.py" 2>&1; }
cfs() { gssh "ls -d /sysroot/ostree/deploy/default/deploy/*.0" 2>/dev/null | sed 's|$|/.ostree.cfs|' | tr '\n' ' '; }
allverity() {  # JSON of verity.py measure: 0 if every regular .file object has fs-verity
  python3 -I -c 'import json,sys; r=json.loads(sys.argv[1]); f=r["by_kind"].get(".file",{}); n=sum(f.values()); h=sum(v for k,v in f.items() if k.startswith("fs-verity")); print(f"{h} of {n} .file objects have fs-verity"); sys.exit(0 if n and h==n else 1)' "$1"; }
noverity() {  # the same: 0 if no regular .file object has fs-verity
  python3 -I -c 'import json,sys; r=json.loads(sys.argv[1]); f=r["by_kind"].get(".file",{}); n=sum(f.values()); h=sum(v for k,v in f.items() if k.startswith("fs-verity")); print(f"{h} of {n} .file objects have fs-verity"); sys.exit(0 if n and h==0 else 1)' "$1"; }
postcopy() {  # LABEL: ostree admin post-copy as root, timed; /sysroot's mount options are recorded first
  gssh "echo \"/sysroot: \$(findmnt -no OPTIONS /sysroot)\"; s=\$(date +%s%N); sudo ostree admin post-copy; e=\$?; echo \"ostree admin post-copy: exit \$e, \$(( (\$(date +%s%N) - s) / 1000000 )) ms\"" 2>&1 | tee "$EV/post-copy-$1.txt"
}

step "B1: two images from $BASE with one changed file each, signed and served"
lab/image-update-test.sh registry >/dev/null 2>&1
for n in b c; do
  C=$(mktemp -d); printf 'FROM %s\nRUN echo "E-231 %s: one changed file" > /usr/share/tgos/e231-marker\n' "$BASE" "$n" >"$C/Containerfile"
  podman build -q -t "localhost/tgos:e231$n" -f "$C/Containerfile" "$C" >/dev/null 2>&1 || { bad "B1: podman build e231$n"; exit 1; }; rm -rf "$C"
  podman run --rm "localhost/tgos:e231$n" cat /usr/share/tgos/e231-marker
  d=$(publish "localhost/tgos:e231$n" "e231$n") || { bad "B1: publish e231$n"; exit 1; }; echo "$REG/tgos:e231$n serves: $d"
done
D=$(skopeo inspect --tls-verify=false "docker://$REG/tgos:e231" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["Digest"])')
[[ $D == "$D0" ]] && ok "B1: $REG/tgos:e231 still serves $D0" || { bad "B1: $REG/tgos:e231 serves '$D'"; exit 1; }

step "B2: the General start of the e231 deployment, from $SNAP"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" delete e231-migrated 2>/dev/null | tail -1
lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || { bad "B2: the revert to $SNAP failed"; exit 1; }
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; findmnt -no FSTYPE,OPTIONS /; findmnt -no OPTIONS /sysroot; rpm -q ostree bootc rpm-ostree util-linux' 2>&1); echo "$o"
grep -q 'tgos.mode=general' <<<"$o" && [[ "$(booted_digest)" == "$D0" ]] && ok "B2: General start of $D0" || { bad "B2: not the General start of $D0"; exit 1; }
gssh "sudo grep -A3 -E '^\[ex-' /sysroot/ostree/repo/config || echo '(no [ex-...] section in /sysroot/ostree/repo/config)'" 2>&1 | tee "$EV/repo-config-before.txt"
CFS=$(cfs); echo "the deployments' composefs images: $CFS"
[[ $(wc -w <<<"$CFS") -ge 2 ]] || { bad "B2: fewer than two deployments' .ostree.cfs found"; exit 1; }

step "B3: before"
use | tee "$EV/use-before.txt"
o=$(vpy measure $OBJ); echo "$o" | tee "$EV/measure-before.json"; noverity "$o" && ok "B3: no .file object has fs-verity" || bad "B3: some objects already have fs-verity"
vpy files $CFS | tee "$EV/cfs-before.json"

step "B4: ostree admin post-copy without any setting (expected: nothing changes)"
postcopy no-setting
grep -q 'post-copy: exit 0' "$EV/post-copy-no-setting.txt" && ok "B4: ostree admin post-copy exit 0" || bad "B4: ostree admin post-copy failed (B4's measurement then says nothing about post-copy)"
o=$(vpy measure $OBJ); echo "$o" | tee "$EV/measure-after-post-copy-no-setting.json"; noverity "$o" && ok "B4: still no .file object has fs-verity" || bad "B4: post-copy changed objects without a setting"
vpy files $CFS | tee "$EV/cfs-after-post-copy-no-setting.json"

step "B5: ex-integrity.fsverity=maybe, then ostree admin post-copy"
o=$(gssh 'sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe; echo "ostree config set: exit $?"; sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity' 2>&1); echo "$o"
if ! grep -q '^maybe$' <<<"$o"; then
  note "B5: ostree config set failed on the read-only /sysroot; again with /sysroot remounted read-write"
  o=$(gssh 'sudo mount -o remount,rw /sysroot && sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe; echo "ostree config set: exit $?"; sudo mount -o remount,bind,ro /sysroot; sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity' 2>&1); echo "$o"
fi
echo "$o" >"$EV/repo-config-maybe.txt"; grep -q '^maybe$' <<<"$o" && ok "B5: ex-integrity.fsverity is maybe" || { bad "B5: the setting was not written"; exit 1; }
postcopy maybe
METHOD="ostree admin post-copy"
if ! grep -q 'post-copy: exit 0' "$EV/post-copy-maybe.txt"; then
  note "B5: post-copy failed with /sysroot as the system has it; again with /sysroot remounted read-write"
  gssh 'sudo mount -o remount,rw /sysroot' 2>&1; postcopy maybe-rw; gssh 'sudo mount -o remount,bind,ro /sysroot' 2>&1
  grep -q 'post-copy: exit 0' "$EV/post-copy-maybe-rw.txt" && METHOD="ostree admin post-copy, /sysroot remounted read-write"
fi
if [[ $METHOD == "ostree admin post-copy" ]] || grep -q 'post-copy: exit 0' "$EV/post-copy-maybe-rw.txt" 2>/dev/null; then :; else
  bad "B5: ostree admin post-copy failed; the fallback (verity.py enable, /sysroot remounted read-write) is used"
  METHOD="verity.py enable (fallback)"
  gssh 'sudo mount -o remount,rw /sysroot' 2>&1; vpy enable $OBJ | tee "$EV/enable-fallback.json"; gssh 'sudo mount -o remount,bind,ro /sysroot' 2>&1
fi
echo "the migration's method: $METHOD"
use | tee "$EV/use-after.txt"
o=$(vpy measure $OBJ); echo "$o" | tee "$EV/measure-after-migration.json"; allverity "$o" && ok "B5: every .file object has fs-verity ($METHOD)" || bad "B5: not every .file object has fs-verity"
o=$(vpy files $CFS); echo "$o" | tee "$EV/cfs-after-migration.json"
python3 -I -c 'import json,sys; r=json.loads(sys.argv[1]); sys.exit(0 if len(r) >= 2 and all(v.startswith("fs-verity") for v in r.values()) else 1)' "$o" \
  && ok "B5: each deployment's .ostree.cfs has fs-verity" || bad "B5: not every deployment's .ostree.cfs has fs-verity"

step "B5b: the rollback deployment (0.1.8) still starts in General mode after the migration (HANDOFF step 4)"
if general_start tgos-general-1; then
  o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline; findmnt -no OPTIONS /' 2>&1); echo "$o" | tee "$EV/rollback-general.txt"
  grep -q 'tgos.mode=general' <<<"$o" && [[ "$(booted_digest)" == "sha256:9a5aacfd78cf2a841f8342c0c31efd38d27112e08e313de96237e6bcc66eec74" ]] \
    && ok "B5b: 0.1.8's General entry started after the migration" || bad "B5b: not 0.1.8's General start"
else bad "B5b: 0.1.8's General entry did not come up after the migration"; exit 1; fi
general_start tgos-general-0 || { bad "B5b: e231's General entry did not come up again"; exit 1; }
o=$(gssh 'grep -o "tgos.mode=[a-z]*" /proc/cmdline' 2>&1); grep -q 'tgos.mode=general' <<<"$o" && [[ "$(booted_digest)" == "$D0" ]] \
  && ok "B5b: back in e231's General start" || { bad "B5b: not e231's General start"; exit 1; }

for n in b c; do
  if [[ $n == b ]]; then step "B6: a second deploy with ex-integrity.fsverity=maybe (bootc switch $REG/tgos:e231b)"
  else step "B7: the setting removed; a third deploy (bootc switch $REG/tgos:e231c, replacing the staged e231b), for comparison"
    gssh 'sudo ostree config --repo=/sysroot/ostree/repo unset ex-integrity.fsverity || { sudo mount -o remount,rw /sysroot && sudo ostree config --repo=/sysroot/ostree/repo unset ex-integrity.fsverity; sudo mount -o remount,bind,ro /sysroot; }
      sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity 2>&1 | tail -1' 2>&1 | tee "$EV/repo-config-unset.txt"
    grep -q '^maybe$' "$EV/repo-config-unset.txt" && { bad "B7: ex-integrity.fsverity is still set: e231c would not be a deploy without it"; exit 1; } || ok "B7: the setting is removed"
  fi
  gssh "sudo python3 -I - list $OBJ > /tmp/objs-before-$n" <"$EV/verity.py"
  o=$(gssh "s=\$(date +%s); sudo bootc switch --enforce-container-sigpolicy $REG/tgos:e231$n 2>&1 | tail -3; echo \"bootc switch took \$(( \$(date +%s) - s )) s\"" 2>&1); echo "$o"
  grep -q 'Queued for next boot' <<<"$o" || { bad "B6/B7: the switch to e231$n was not queued"; exit 1; }
  o=$(vpy measure $OBJ /tmp/objs-before-$n); echo "$o" | tee "$EV/measure-new-objects-e231$n.json"
  python3 -I -c 'import json,sys; r=json.loads(sys.argv[1]); print("objects added by the deploy:", r["regular"], r["by_kind"]); sys.exit(0 if r["by_kind"].get(".file") else 1)' "$o" \
    && ok "e231$n: the deploy added .file objects, measured above" || bad "e231$n: the deploy added no .file object"
  NEW=$(gssh 'ls -dt /sysroot/ostree/deploy/default/deploy/*.0 | head -1'); vpy files "$NEW/.ostree.cfs" | tee "$EV/cfs-new-deployment-e231$n.json"
done
gssh 'sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe || { sudo mount -o remount,rw /sysroot && sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe; sudo mount -o remount,bind,ro /sysroot; }
  echo "put back: $(sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity)"' 2>&1 | tee "$EV/repo-config-put-back.txt"
grep -q 'put back: maybe' "$EV/repo-config-put-back.txt" && ok "B7: ex-integrity.fsverity is maybe again" || bad "B7: the setting was not put back"

step "B8: the staged deployment removed; the default entry is e231's protected entry again (no redeploy); the snapshot e231-migrated"
o=$(gssh 'sudo rpm-ostree cleanup -p 2>&1 | tail -2; sudo bootc status --format=json | python3 -I -c "import json,sys; s=json.load(sys.stdin)[\"status\"]; print(\"staged:\", s.get(\"staged\")); print(\"booted:\", s[\"booted\"][\"image\"][\"imageDigest\"])"
  sudo sh -c "for f in /boot/loader/entries/*.conf; do echo \"## \$f: \$(grep ^title \$f | cut -c7-) \$(grep -o \"systemd.tpm2_measured_os=1\" \$f)\"; done"; sudo grub2-editenv list | grep -E "^(next_entry|saved_entry)"' 2>&1); echo "$o"
grep -q '^staged: None' <<<"$o" && grep -q "booted: $D0" <<<"$o" && grep -q 'ostree:0) systemd.tpm2_measured_os=1' <<<"$o" \
  && ok "B8: nothing staged; the booted deployment is e231 and its protected entry is ostree:0" || { bad "B8: still staged or another deployment"; exit 1; }
lab/vm-stop.sh "$VM" 2>&1 | tail -1
lab/vm-snapshot.sh "$VM" create e231-migrated 2>&1 | tail -1
trap - EXIT
echo; echo "RESULT: $([[ $FAIL == 0 ]] && echo PASS || echo FAIL) ($PASS passed, $FAIL failed); the migration's method: $METHOD"
echo "##### e231-b done $(date -u +%T)"
