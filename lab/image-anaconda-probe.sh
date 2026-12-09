#!/usr/bin/env bash
# Static inspection of the Anaconda that a TGOS installer ISO actually contains: how does its `ostreecontainer`
# kickstart path deploy the payload, and does it read /usr/lib/bootc/kargs.d? (Reason for image/installer/protected-kargs.ks.)
#
#   lab/image-anaconda-probe.sh ISO_MANIFEST_JSON   (the *.osbuild-manifest.json lab/image-iso.sh keeps next to the ISO)
#     -> evidence/M4/anaconda-ostreecontainer-kargs.txt
#
# The anaconda-core RPM is taken from the osbuild source cache by the checksum the ISO's manifest names, its signature
# is checked against the Fedora 45 key, and it is unpacked into a scratch directory (nothing from it is executed).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need rpm rpm2cpio cpio rpmkeys python3
MANIFEST="${1:?usage: image-anaconda-probe.sh ISO_MANIFEST_JSON}"
SRC="$LAB_ROOT/build/bib-store/sources/org.osbuild.files"
W="$LAB_ROOT/build/anaconda-probe"; rm -rf "$W"; mkdir -p "$W/root" "$W/keys"
OUTF="$REPO/evidence/M4/anaconda-ostreecontainer-kargs.txt"

read -r sum url < <(python3 -I - "$MANIFEST" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
for kind, src in m.get("sources", {}).items():
    for k, v in src.get("items", {}).items():
        u = v if isinstance(v, str) else (v.get("url") or (v.get("mirror") and v.get("path")) or "")
        if "/anaconda-core-" in str(u) or "/anaconda-core-" in json.dumps(v):
            print(k, u if isinstance(u, str) else json.dumps(v)); raise SystemExit
print("none none")
PY
)
[[ "$sum" != none && -f "$SRC/$sum" ]] || die "anaconda-core not found in $MANIFEST / $SRC"
rpmkeys --root "$W/keys" --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary
sig=$(rpmkeys --root "$W/keys" --checksig "$SRC/$sum" 2>&1)
(cd "$W/root" && rpm2cpio "$SRC/$sum" | cpio -idm --quiet)
P="$W/root/usr/lib64/python3*/site-packages/pyanaconda"
P=$(echo $P)
{
  echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ): static inspection of the Anaconda inside the TGOS installer ISO (lab/image-anaconda-probe.sh)"
  echo "ISO manifest: $MANIFEST"
  echo "package: $(rpm -qp --qf '%{NVRA}' "$SRC/$sum" 2>/dev/null) (osbuild source $sum)"
  echo "signature (Fedora 45 key only): $sig"
  echo
  echo "## 1. kickstart command -> source type: 'ostreecontainer' selects RPM_OSTREE_CONTAINER; only the 'bootc' command selects the bootc path"
  grep -rn -B1 -A2 -E "ostreecontainer.seen|ks_data.bootc.seen" "$P/modules/payloads" | sed 's|^.*site-packages/||' | head -20
  echo
  echo "## 2. ostreecontainer deployment = 'ostree container image deploy'"
  grep -rn -A12 -E 'args = \["container", "image", "deploy"' "$P/modules/payloads" | sed 's|^.*site-packages/||' | head -16
  echo
  echo "## 3. kernel arguments on that path = 'ostree admin instutil set-kargs --merge' + Anaconda's own arguments"
  grep -rn -A10 -E 'set_kargs_args = \["admin", "instutil", "set-kargs"' "$P/modules/payloads" | sed 's|^.*site-packages/||' | head -14
  echo
  echo "## 4. occurrences of 'kargs.d' anywhere in Anaconda (bootc reads /usr/lib/bootc/kargs.d; Anaconda does not):"
  grep -rln "kargs.d" "$W/root" | sed "s|^$W/root||" || true
  [[ -n "$(grep -rl "kargs.d" "$W/root")" ]] || echo "  none"
} >"$OUTF" 2>&1
log "report: $OUTF"
