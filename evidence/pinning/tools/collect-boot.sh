#!/usr/bin/bash
# D-115 prototype: what one boot of the lab VM shows about the deployment pin (E-231). Read-only; run as root in the VM:
#   sudo bash collect-boot.sh > boot-<entry>-<n>.txt
# It prints the measured command line's relevant words, what is mounted at /, the PCR 11 log and its replay against the
# TPM, the booted deployment's composefs digest, and the initrd units' journal lines. It changes nothing.
set -u
echo "# collect-boot.sh $(date -u +%FT%TZ)"
echo "## /proc/cmdline (relevant words)"
tr ' ' '\n' < /proc/cmdline | grep -E '^(ostree=|tgos\.mode=|systemd\.tpm2_measured_os=|ostree\.prepare-root\.composefs=|composefs)' || echo "(none)"
echo "## mount at /"
findmnt -no SOURCE,FSTYPE,OPTIONS /
echo "## the booted deployment's composefs image"
dep=$(ostree admin --print-current-dir 2>/dev/null || true)
echo "deployment: ${dep:-unknown}"
if [[ -n "$dep" && -f "$dep/.ostree.cfs" ]]; then
  sha256sum "$dep/.ostree.cfs" | sed 's/^/cfs-sha256 (what the initrd measures): /'
  if command -v fsverity >/dev/null; then
    fsverity digest --hash-alg=sha256 --block-size=4096 "$dep/.ostree.cfs"
    fsverity measure "$dep/.ostree.cfs" 2>&1 | sed 's/^/fs-verity on the file: /'
  else echo "no fsverity program in this image"; fi
fi
echo "## repository config (ex-integrity) and fs-verity on a sample of objects"
grep -A3 -i 'ex-integrity' /ostree/repo/config || echo "(no [ex-integrity] section)"
total=0; with=0
while IFS= read -r f; do total=$((total+1)); fsverity measure "$f" >/dev/null 2>&1 && with=$((with+1)); done \
  < <(find /ostree/repo/objects -type f -name '*.file' 2>/dev/null | head -n 500)
echo "objects sampled: $total, with fs-verity: $with"
echo "## PCR 11 log (/run/log/systemd/tpm2-measure.log, PCR 11 records only)"
python3 -I - <<'PY'
import hashlib, json, subprocess
recs = []
try:
    raw = open("/run/log/systemd/tpm2-measure.log", "rb").read()
except FileNotFoundError:
    raw = b""
for chunk in raw.split(b"\x1e"):
    chunk = chunk.strip()
    if not chunk:
        continue
    r = json.loads(chunk)
    if r.get("pcr") != 11:
        continue
    d = {x["hashAlg"]: x["digest"] for x in r.get("digests", [])}
    c = r.get("content", {})
    recs.append((d.get("sha256"), c.get("string") or c.get("eventType") or json.dumps(c)[:80]))
pcr = bytes(32)
for digest, what in recs:
    print(f"  {what}  sha256={digest}")
    pcr = hashlib.sha256(pcr + bytes.fromhex(digest)).digest()
print("replayed PCR 11:", pcr.hex())
out = subprocess.run(["tpm2_pcrread", "sha256:11"], capture_output=True, text=True).stdout
print("tpm2_pcrread  :", " ".join(out.split())[-70:])
PY
echo "## initrd units"
journalctl -b -o short-monotonic --no-pager -u tgos-pin-config -u tgos-measure-deployment -u ostree-prepare-root \
  -u systemd-pcrphase-initrd -u emergency -u rescue -u dracut-emergency 2>/dev/null | tail -n 40
echo "## local verdict (K-10 and the summary)"
tgos status --json 2>/dev/null | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print("verdict:", d.get("verdict")); [print(c["id"], c["status"], c["detail"][:160]) for c in d.get("checks", []) if c.get("id") in ("K-6","K-10","PM-1","PM-2")]' 2>/dev/null || echo "(tgos status not readable)"
