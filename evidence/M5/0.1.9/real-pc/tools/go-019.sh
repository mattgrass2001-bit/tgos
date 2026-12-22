#!/usr/bin/bash
# GO: load the published TGOS 0.1.9 on the development PC for the owner's next restart (D-140 step 2; docs/build-and-test.md, Publishing a
# version, step 5). It never restarts the PC and never touches the TPM. Output: a new folder next to this script (outside the repository);
# private/ holds what names the owner's setup (package names, UUIDs, checksums) and must not be published.
#   0  before: 0.1.8 (sha256:f02beaea...) booted in its protected entry, nothing staged, no transaction, no update driver, neither uupd.service
#      nor uupd-manual.service running, rpm-ostree's automatic updates off, space; the booted deployment's own parameters (rpm-ostree kargs)
#   a  sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.9 (the PC has added packages: bootc switch
#      refuses, KI-08); then: deployment 0 staged with that reference, digest sha256:739541a9...ea9c and version ...tgos.0.1.9, the same
#      requested packages as the booted one and no package layered from a repository; deployment 1 the booted 0.1.8; at most one more, the older
#      0.1.8 (same digest, not pinned), which ostree removes when it writes the staged deployment at the shutdown
#   b  rpm-ostree's path does not bring a version's kargs.d (KI-08): the two words 0.1.9's protected-kargs.conf got since 0.1.8 are appended
#      to the staged deployment if missing; then the next start's parameters must hold every word of the staged image's own
#      /usr/lib/bootc/kargs.d/10-tgos-protected.toml (read with tomllib) and every word the booted deployment had (amdgpu.ppfeaturemask among
#      them), no other word, and no second value for a key of a protected word
#   c  nothing replaces it before the restart: no update running, the daily update's next run, the status again
# A failed check stops the script. If 0.1.9 is staged by then, the script takes it back (sudo rpm-ostree cleanup -p), so that the next start
# is the 0.1.8 that runs now, and says so.
set -euo pipefail
REF=ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.9
WANT=sha256:739541a962cbec927c2d5f45e79c84da82e792b11db83acda05d406ea607ea9c
OLD=sha256:f02beaea5abbe18fb79657f3aa23b8f1a8ecaf6edfc7a9f42f4219ee3829ae73
WANT_VERSION=45.20261207-tgos.0.1.9
ADD=(systemd.import_credentials=no ima_policy=critical_data)
HERE=$(cd "$(dirname "$0")" && pwd); NAME=go-$(date -u +%Y%m%dT%H%M%SZ); OUT=$HERE/$NAME; P=$OUT/private; mkdir -m 700 "$OUT" "$P"
exec > >(tee -a "$OUT/go.log") 2>&1
log() { echo "[$(date -u +%T)] $*"; }
mask() { sed -E 's/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/<UUID>/g; s/\b[0-9a-f]{64}\b/<hex64>/g'; }
STAGED_BY_US=0
die() { log "STOP: $*"; exit 1; }
on_exit() {
  rc=$?
  if (( rc != 0 && STAGED_BY_US )); then
    log "taking 0.1.9 back, so that the next start is the 0.1.8 that runs now: sudo rpm-ostree cleanup -p"
    if sudo rpm-ostree cleanup -p > "$P/cleanup.txt" 2>&1 && rpm-ostree status --json | python3 -I -c 'import json,sys; sys.exit(any(x.get("staged") for x in json.load(sys.stdin)["deployments"]))'; then
      log "nothing is staged now; the next start is 0.1.8 as before"
    else
      log "!! cleanup -p did not leave the PC without a staged deployment: 0.1.9 may become the default at the next shutdown or restart (also into Windows). Undo by hand: sudo rpm-ostree cleanup -p"
    fi
  fi
  (( rc == 0 )) || log "ended with exit $rc; folder $NAME"
}
trap on_exit EXIT
st() { rpm-ostree status --json > "$P/$1.json"; }
updates_idle() { for u in uupd.service uupd-manual.service; do s=$(systemctl show -P ActiveState "$u"); [[ $s == inactive || $s == failed ]] || die "$u is $s (an update runs)"; done; }
# Checks of one status file. Prints versions, digests and counts only, never package names or checksums.
check() {  # NAME MODE (before|staged)
  python3 -I - "$P/$1.json" "$2" "$REF" "$WANT" "$OLD" "$WANT_VERSION" "$P/$1.checksum" <<'PY'
import json, sys
f, mode, ref, want, old, want_version, csum_out = sys.argv[1:]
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
if len(booted) != 1 or dig(booted[0]) != old: problems.append(f"the booted deployment is not 0.1.8 ({old})")
if any(x.get("pinned") for x in deps): problems.append("a pinned deployment")
if mode == "before":
    if any(x.get("staged") for x in deps): problems.append("a deployment is staged already")
    if booted and any(booted[0].get(k) for k in LAY): problems.append("the booted deployment has packages layered from a repository")
else:
    s = deps[0] if deps else {}
    if not s.get("staged"): problems.append("deployment 0 is not staged")
    if s.get("container-image-reference") != ref: problems.append(f"staged reference {s.get('container-image-reference')}")
    if dig(s) != want: problems.append(f"staged digest {dig(s)}, not {want}")
    if s.get("version") != want_version: problems.append(f"staged version {s.get('version')}")
    if len(deps) < 2 or not deps[1].get("booted"): problems.append("deployment 1 is not the booted 0.1.8")
    for x in deps[2:]:
        if x.get("booted") or x.get("staged") or x.get("pinned") or dig(x) != old:
            problems.append("a deployment after the booted one is not the older 0.1.8")
    if len(deps) > 3: problems.append(f"{len(deps)} deployments")
    if len(deps) == 3: print("  deployment 2 (the older 0.1.8, same digest) is removed by ostree when the staged deployment is written at the shutdown")
    if booted:
        for k in REQ:
            if lst(s, k) != lst(booted[0], k): problems.append(f"{k} differ between the staged and the booted deployment")
    for k in LAY:
        if s.get(k): problems.append(f"the staged deployment has {k} (a package now comes from a repository: ask the owner first)")
    open(csum_out, "w").write(str(s.get("checksum")) + "\n")
for p in problems: print("  PROBLEM:", p)
sys.exit(1 if problems else 0)
PY
}

log "0. before"
updates_idle
grep -qE '^\s*AutomaticUpdatePolicy\s*=\s*none' /etc/rpm-ostreed.conf || die "rpm-ostree's automatic updates are not 'none'"
grep -qw 'tgos.mode=protected' /proc/cmdline || die "this start is not the protected entry"
st status-before; check status-before before || die "the state before is not as expected"
rpm-ostree kargs > "$P/kargs-before.txt"
df -B1M --output=target,avail /boot /sysroot
read -r boot_free < <(df -B1M --output=avail /boot | tail -1); read -r root_free < <(df -B1M --output=avail /sysroot | tail -1)
(( boot_free >= 400 )) || die "/boot has only $boot_free MiB free"
(( root_free >= 20000 )) || die "/sysroot has only $root_free MiB free"

log "a. rebase to $REF"
STAGED_BY_US=1                                          # from here on a stop takes back whatever got staged
sudo rpm-ostree rebase "$REF" > "$P/rebase.txt" 2>&1 || { grep -viE "inactive|local|request|package" "$P/rebase.txt" | tail -8 | mask | sed 's/^/  /'; die "rpm-ostree rebase failed"; }
grep -E "^(Staging|Freed|Run \"systemctl reboot\"|Changes queued)" "$P/rebase.txt" | sed 's/^/  /' || true
st status-after-rebase; check status-after-rebase staged || die "the staged deployment is not the one wanted"

log "b. kernel parameters of the next start"
updates_idle
args=(); for w in "${ADD[@]}"; do args+=("--append-if-missing=$w"); done
sudo rpm-ostree kargs "${args[@]}" > "$P/kargs-change.txt" 2>&1 || { tail -5 "$P/kargs-change.txt" | mask; die "rpm-ostree kargs failed"; }
st status-after-kargs; check status-after-kargs staged || die "after kargs, the staged deployment is not the one wanted"
rpm-ostree kargs > "$P/kargs-next.txt"
sudo ostree cat "$(cat "$P/status-after-kargs.checksum")" /usr/lib/bootc/kargs.d/10-tgos-protected.toml > "$P/protected-0.1.9.toml" || die "cannot read 0.1.9's kargs.d"
python3 -I - "$P/kargs-next.txt" "$P/protected-0.1.9.toml" "$P/kargs-before.txt" "${ADD[@]}" <<'PY' || die "the next start's parameters are not complete"
import sys, tomllib
nxt = open(sys.argv[1]).read().split()
doc = tomllib.loads(open(sys.argv[2]).read())
problems = []
if set(doc) - {"kargs", "match-architectures"}: problems.append(f"unknown keys in 0.1.9's kargs.d: {sorted(set(doc))}")
if "x86_64" not in doc.get("match-architectures", ["x86_64"]): problems.append("0.1.9's kargs.d is not for x86_64")
want = [w for e in doc.get("kargs", []) for w in e.split()]
before = [w for w in open(sys.argv[3]).read().split() if not w.startswith("ostree=")]
added = sys.argv[4:]
key = lambda w: w.split("=", 1)[0].replace("-", "_")
problems += [f"0.1.9's protected word missing: {w}" for w in want if w not in nxt]
problems += [f"a word of the booted deployment is gone: {w}" for w in before if w not in nxt and not w.startswith("root=")]
problems += [f"not added: {w}" for w in added if w not in nxt]
if not any(w.startswith("root=") for w in nxt): problems.append("no root= word")
if not any(w.startswith("amdgpu.ppfeaturemask=") for w in nxt): problems.append("amdgpu.ppfeaturemask is gone")
wkeys = {key(w) for w in want}
problems += [f"another value for a protected key: {w.split('=',1)[0]}=..." for w in nxt if key(w) in wkeys and w not in want]
extra = [w for w in nxt if w not in want and w not in before and not w.startswith("ostree=")]
if extra: problems.append(f"{len(extra)} word(s) neither 0.1.9's protected words nor the booted deployment's")
print(f"  0.1.9's protected words: {len(want)}, all present: {all(w in nxt for w in want)}; added now: {[w for w in added if w in nxt]}")
print(f"  words the booted deployment had, kept: {sum(w in nxt for w in before)} of {len(before)}; other new words: {len(extra)}")
print("  ppfeaturemask:", [w for w in nxt if w.startswith("amdgpu.ppfeaturemask=")])
for p in problems: print("  PROBLEM:", p)
sys.exit(1 if problems else 0)
PY

log "c. nothing replaces it before the restart"
updates_idle
next=$(systemctl show uupd.timer -P NextElapseUSecRealtime); nx=$(date -d "$next" +%s 2>/dev/null || echo 0)
if (( nx == 0 )); then log "  WARNING: the daily update's next run could not be read ('$next')"
else log "  the daily update's next run: $(date -u -d "@$nx" +%FT%TZ)"; (( nx > $(date +%s) + 3*3600 )) || log "  WARNING: the daily update runs within 3 hours"; fi
st status-end; check status-end staged || die "at the end, the staged deployment is not the one wanted"
STAGED_BY_US=0
log "done: 0.1.9 ($WANT) is loaded for the next start, with 0.1.8 as the second boot entry. No restart was made."
log "  The PC now follows the fixed tag tgos:0.1.9: the daily update (run by uupd, next run above) finds nothing newer there; after step 6 D-140's"
log "  rpm-ostree rebase ...:stable puts it back on the published address. This check holds for now: after-restart-019.sh checks the booted digest."
