#!/usr/bin/bash
# Load the published TGOS 0.1.10 on the development PC for its next ordinary restart (D-140 step 2; docs/build-and-test.md, Publishing a
# version, step 5). go-019.sh for this version. It never restarts the PC and never touches the TPM. Output: a new folder next to this script
# (outside the repository); private/ holds what names the PC's setup (package names, UUIDs, checksums) and must not be published.
#   0  before: 0.1.9 (sha256:739541a9...) booted in its protected entry, nothing staged, no transaction, no update driver, neither uupd.service
#      nor uupd-manual.service running, rpm-ostree's automatic updates off, no game running, space; the booted deployment's own parameters
#   a  sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.10 (the PC has added packages, which bootc
#      switch would drop, E-203); then: deployment 0 staged with that reference, digest sha256:221fb451... and version ...tgos.0.1.10, the same
#      requested packages as the booted one and no package layered from a repository; deployment 1 the booted 0.1.9; after it only 0.1.9 or
#      0.1.8, of which only 0.1.8 may be pinned (tgos-keep-version.service, D-157)
#   b  0.1.10's kargs.d is 0.1.9's word for word, so nothing is appended; the next start's parameters must hold every word of the staged
#      image's own /usr/lib/bootc/kargs.d/10-tgos-protected.toml and every word the booted deployment had, no other word, and no second value
#      for a key of a protected word
#   c  0.1.9's tgos-verity-migrate has ended (KI-284), nothing replaces 0.1.10 before the restart: no update running, the daily update's next run, the status again
# With the argument --look it does step 0 only and changes nothing.
# A failed check stops the script. If 0.1.10 is staged by then, the script takes it back (sudo rpm-ostree cleanup -p), so that the next start
# is the 0.1.9 that runs now, and says so. Do not stop the script while rpm-ostree works (KI-285).
set -euo pipefail
REF=ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.10
WANT=sha256:221fb451b233c1b4900556e849d68af84f3297f3976f57afcf1e1df5e10b4319
OLD=sha256:739541a962cbec927c2d5f45e79c84da82e792b11db83acda05d406ea607ea9c
OLDER=sha256:f02beaea5abbe18fb79657f3aa23b8f1a8ecaf6edfc7a9f42f4219ee3829ae73
WANT_VERSION=45.20261221-tgos.0.1.10
case "$*" in '') LOOK=0 ;; --look) LOOK=1 ;; *) echo "usage: $0 [--look]" >&2; exit 2 ;; esac
HERE=$(cd "$(dirname "$0")" && pwd); NAME=go-$(date -u +%Y%m%dT%H%M%SZ); OUT=$HERE/$NAME; P=$OUT/private; mkdir -m 700 "$OUT" "$P"
exec > >(exec setsid tee -p -a "$OUT/go.log") 2>&1
log() { echo "[$(date -u +%T)] $*"; }
mask() { sed -E 's/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/<UUID>/g; s/\b[0-9a-f]{64}\b/<hex64>/g'; }
STAGED_BY_US=0
die() { log "STOP: $*"; exit 1; }
on_exit() {
  rc=$?; trap '' HUP INT TERM
  if (( rc != 0 && STAGED_BY_US )); then
    log "taking 0.1.10 back, so that the next start is the 0.1.9 that runs now: sudo rpm-ostree cleanup -p"
    if sudo rpm-ostree cleanup -p > "$P/cleanup.txt" 2>&1 && rpm-ostree status --json | python3 -I -c 'import json,sys; sys.exit(any(x.get("staged") for x in json.load(sys.stdin)["deployments"]))'; then
      log "nothing is staged now; the next start is 0.1.9 as before"
    else
      log "!! cleanup -p did not leave the PC without a staged deployment: 0.1.10 may become the default at the next shutdown or restart (also into Windows). Undo by hand: sudo rpm-ostree cleanup -p"
    fi
  fi
  (( rc == 0 )) || log "ended with exit $rc; folder $NAME"
}
trap on_exit EXIT; trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM      # so that a stopped script takes 0.1.10 back too
st() { rpm-ostree status --json > "$P/$1.json"; }
updates_idle() { for u in uupd.service uupd-manual.service; do s=$(systemctl show -P ActiveState "$u"); [[ $s == inactive || $s == failed ]] || die "$u is $s (an update runs)"; done; }
# Checks of one status file. Prints versions, digests and counts only, never package names or checksums.
check() {  # NAME MODE (before|staged)
  python3 -I - "$P/$1.json" "$2" "$REF" "$WANT" "$OLD" "$OLDER" "$WANT_VERSION" "$P/$1.checksum" <<'PY'
import json, sys
f, mode, ref, want, old, older, want_version, csum_out = sys.argv[1:]
d = json.load(open(f)); deps = d["deployments"]
def dig(x): return x.get("container-image-reference-digest") or (x.get("base-commit-meta") or {}).get("ostree.manifest-digest")
REQ = ("requested-packages", "requested-local-packages", "requested-base-removals", "requested-base-local-replacements",
       "requested-local-fileoverride-packages")
LAY = ("packages", "base-removals", "base-local-replacements")
def lst(x, k): return sorted(map(str, x.get(k) or []))
problems = []
for i, x in enumerate(deps):
    print(f"  {i}: {'booted' if x.get('booted') else 'staged' if x.get('staged') else '      '} {x.get('version')} {dig(x)} "
          f"pinned={x.get('pinned')} " + " ".join(f"{k.removeprefix('requested-')}={len(x.get(k) or [])}" for k in REQ + LAY))
if d.get("transaction"): problems.append(f"a transaction runs: {d['transaction']}")
if d.get("update-driver"): problems.append(f"an update driver is registered: {d['update-driver']}")
booted = [x for x in deps if x.get("booted")]
if len(booted) != 1 or dig(booted[0]) != old: problems.append(f"the booted deployment is not 0.1.9 ({old})")
if any(x.get("pinned") and dig(x) != older for x in deps): problems.append("a pinned deployment that is not 0.1.8")
if not booted or (mode == "before" and deps[0] is not booted[0]): problems.append("the running 0.1.9 is not the first boot entry")
for x in deps:
    if not (x.get("booted") or x.get("staged")) and dig(x) not in (old, older): problems.append("a deployment that is neither 0.1.9 nor 0.1.8")
if mode == "before":
    if any(x.get("staged") for x in deps): problems.append("a deployment is staged already")
    if booted and any(booted[0].get(k) for k in LAY): problems.append("the booted deployment has packages layered from a repository")
else:
    s = deps[0] if deps else {}
    if not s.get("staged"): problems.append("deployment 0 is not staged")
    if s.get("container-image-reference") != ref: problems.append(f"staged reference {s.get('container-image-reference')}")
    if dig(s) != want: problems.append(f"staged digest {dig(s)}, not {want}")
    if s.get("version") != want_version: problems.append(f"staged version {s.get('version')}")
    if len(deps) < 2 or not deps[1].get("booted"): problems.append("deployment 1 is not the booted 0.1.9")
    if any(x.get("booted") or x.get("staged") for x in deps[2:]): problems.append("another deployment after the first two is booted or staged")
    if len(deps) > 4: problems.append(f"{len(deps)} deployments")
    if booted:
        for k in REQ:
            if lst(s, k) != lst(booted[0], k): problems.append(f"{k} differ between the staged and the booted deployment")
    for k in LAY:
        if s.get(k): problems.append(f"the staged deployment has {k} (a package now comes from a repository: ask first)")
    open(csum_out, "w").write(str(s.get("checksum")) + "\n")
for p in problems: print("  PROBLEM:", p)
sys.exit(1 if problems else 0)
PY
}

log "0. before"
updates_idle
[[ -z "$(find /sys/fs/cgroup/user.slice -type d -name 'app-steam-app*.scope' 2>/dev/null; pgrep -a -x wineserver)" ]] || die "a game runs"   # as tools/pc-use.sh
grep -qE '^\s*AutomaticUpdatePolicy\s*=\s*none' /etc/rpm-ostreed.conf || die "rpm-ostree's automatic updates are not 'none'"
grep -qw 'tgos.mode=protected' /proc/cmdline || die "this start is not the protected entry"
st status-before; check status-before before || die "the state before is not as expected"
rpm-ostree kargs > "$P/kargs-before.txt"
df -B1M --output=target,avail /boot /sysroot
read -r boot_free < <(df -B1M --output=avail /boot | tail -1); read -r root_free < <(df -B1M --output=avail /sysroot | tail -1)
(( boot_free >= 400 )) || die "/boot has only $boot_free MiB free"
(( root_free >= 20000 )) || die "/sysroot has only $root_free MiB free"

(( ! LOOK )) || { log "--look: everything is as expected, nothing was changed"; exit 0; }

log "a. rebase to $REF"
STAGED_BY_US=1                                          # from here on a stop takes back whatever got staged
sudo rpm-ostree rebase "$REF" > "$P/rebase.txt" 2>&1 || die "rpm-ostree rebase failed: see private/rebase.txt, which can name packages"
grep -E "^(Staging|Freed|Run \"systemctl reboot\"|Changes queued)" "$P/rebase.txt" | sed 's/^/  /' || true
st status-after-rebase; check status-after-rebase staged || die "the staged deployment is not the one wanted"

log "b. kernel parameters of the next start"
updates_idle
rpm-ostree kargs > "$P/kargs-next.txt"
sudo ostree cat "$(cat "$P/status-after-rebase.checksum")" /usr/lib/bootc/kargs.d/10-tgos-protected.toml > "$P/protected-0.1.10.toml" || die "cannot read 0.1.10's kargs.d"
python3 -I - "$P/kargs-next.txt" "$P/protected-0.1.10.toml" "$P/kargs-before.txt" <<'PY' || die "the next start's parameters are not complete"
import sys, tomllib
nxt = open(sys.argv[1]).read().split()
doc = tomllib.loads(open(sys.argv[2]).read())
problems = []
if set(doc) - {"kargs", "match-architectures"}: problems.append(f"unknown keys in 0.1.10's kargs.d: {sorted(set(doc))}")
if "x86_64" not in doc.get("match-architectures", ["x86_64"]): problems.append("0.1.10's kargs.d is not for x86_64")
want = [w for e in doc.get("kargs", []) for w in e.split()]
before = [w for w in open(sys.argv[3]).read().split() if not w.startswith("ostree=")]
key = lambda w: w.split("=", 1)[0].replace("-", "_")
problems += [f"0.1.10's protected word missing: {w}" for w in want if w not in nxt]
problems += [f"a word of the booted deployment is gone: {w.split('=', 1)[0]}" for w in before if w not in nxt and not w.startswith("root=")]
if not any(w.startswith("root=") for w in nxt): problems.append("no root= word")
if not any(w.startswith("amdgpu.ppfeaturemask=") for w in nxt): problems.append("amdgpu.ppfeaturemask is gone")
wkeys = {key(w) for w in want}
problems += [f"another value for a protected key: {w.split('=',1)[0]}=..." for w in nxt if key(w) in wkeys and w not in want]
extra = [w for w in nxt if w not in want and w not in before and not w.startswith("ostree=")]
if extra: problems.append(f"{len(extra)} word(s) neither 0.1.10's protected words nor the booted deployment's")
print(f"  0.1.10's protected words: {len(want)}, all present: {all(w in nxt for w in want)}")
print(f"  words the booted deployment had, kept: {sum(w in nxt for w in before)} of {len(before)}; other new words: {len(extra)}")
print("  ppfeaturemask:", [w for w in nxt if w.startswith("amdgpu.ppfeaturemask=")])
for p in problems: print("  PROBLEM:", p)
sys.exit(1 if problems else 0)
PY

log "c. nothing replaces it before the restart, and nothing works on its files"
# 0.1.9's own tgos-verity-migrate starts when a version is loaded; a restart during its work can lose the update (KI-284, repaired in 0.1.10)
sleep 20; t=$SECONDS
while [[ $(systemctl show -P ActiveState tgos-verity-migrate.service) =~ ^(active|activating|deactivating|reloading)$ ]]; do
  (( SECONDS - t < 2400 )) || die "tgos-verity-migrate still works after 40 minutes"; sleep 10
done
log "  tgos-verity-migrate: $(systemctl show -P ActiveState tgos-verity-migrate.service) ($(systemctl show -P Result tgos-verity-migrate.service)), waited $((SECONDS - t)) s more"
updates_idle
next=$(systemctl show uupd.timer -P NextElapseUSecRealtime); nx=0; [[ -z $next ]] || nx=$(date -d "$next" +%s 2>/dev/null || echo 0)
if (( nx == 0 )); then log "  WARNING: the daily update's next run could not be read ('$next')"
else log "  the daily update's next run: $(date -u -d "@$nx" +%FT%TZ)"; (( nx > $(date +%s) + 3*3600 )) || log "  WARNING: the daily update runs within 3 hours"; fi
st status-end; check status-end staged || die "at the end, the staged deployment is not the one wanted"
STAGED_BY_US=0
log "done: 0.1.10 ($WANT) is loaded for the next start, with 0.1.9 as the second boot entry. No restart was made."
log "  The PC now follows the fixed tag tgos:0.1.10: the daily update (run by uupd, next run above) finds nothing newer there; after step 6 D-140's"
log "  rpm-ostree rebase ...:stable puts it back on the published address. This check holds for now: after-restart-0110.sh checks the booted digest."
