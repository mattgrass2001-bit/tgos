#!/usr/bin/bash
# E-231 step 10: what one start of the lab VM shows (as root in the VM: bash -s < this; FAST=1 leaves out the PCR 0-7/9 replay and
# tgos status, for the starts that are cut short). Read-only. Steps 8b and 9's collect, plus the start-up's state (the end of this file).
set -u
echo "# $(date -u +%FT%TZ)"
echo "## entry"; tr ' ' '\n' </proc/cmdline | grep -E '^(tgos\.mode|systemd\.tpm2_measured_os|ostree)=' ; echo "boot id: $(cat /proc/sys/kernel/random/boot_id)"
echo "## / mount"; findmnt -no FSTYPE,OPTIONS /
echo "## the booted deployment's .ostree.cfs"
t=$(tr ' ' '\n' </proc/cmdline | sed -n 's/^ostree=//p' | head -1); d=$(readlink -f /sysroot$t)
echo "deployment: $(basename $d)"; sha256sum $d/.ostree.cfs | cut -d' ' -f1 | sed 's/^/sha256: /'; lsattr $d/.ostree.cfs 2>&1 | cut -d' ' -f1 | sed 's/^/lsattr flags: /'
echo "## repository config [ex-integrity]"; grep -A3 '^\[ex-integrity\]' /sysroot/ostree/repo/config || echo "(none)"
echo "## TPM persistent handles"; tpm2_getcap handles-persistent 2>&1
echo "## TPM NV indexes"; tpm2_getcap handles-nv-index 2>&1
echo "## SRK public key files"; ls -l /var/lib/systemd/tpm2-srk-public-key.* /run/systemd/tpm2-srk-public-key.* 2>&1
echo "## PCR 11: the log replayed against tpm2_pcrread"
python3 -I - <<'PY'
import hashlib, json, subprocess
try: raw = open("/run/log/systemd/tpm2-measure.log", "rb").read()
except FileNotFoundError: raw = b""
pcr = bytes(32); n = 0; bound = True
for chunk in raw.split(b"\x1e"):
    chunk = chunk.strip()
    if not chunk: continue
    r = json.loads(chunk)
    if r.get("pcr") != 11: continue
    d = {x["hashAlg"]: x["digest"] for x in r.get("digests", [])}; s = (r.get("content") or {}).get("string") or json.dumps(r.get("content"))[:80]
    if hashlib.sha256(s.encode()).hexdigest() != d.get("sha256"): bound = False
    print(f"  {s}  sha256={d.get('sha256')}"); pcr = hashlib.sha256(pcr + bytes.fromhex(d["sha256"])).digest(); n += 1
out = subprocess.run(["tpm2_pcrread", "sha256:11"], capture_output=True, text=True).stdout
real = "".join(out.split()).split("11:0x")[-1].lower() if "0x" in out else ""
print(f"records: {n}; each digest is the SHA-256 of its string: {bound}; replay {pcr.hex()}; tpm2_pcrread {real}; equal: {pcr.hex() == real}")
PY
if [ -z "${FAST:-}" ]; then
echo "## PCR 0-7 and 9: the firmware's event log replayed against tpm2_pcrread"
tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements 2>/dev/null | python3 -I -c '
import re, sys, subprocess
t = sys.stdin.read()
i = t.find("pcrs:"); seg = t[i:]
m = re.search(r"sha256:\s*\n((?:\s+\d+\s*:\s*0x[0-9A-Fa-f]+\s*\n)+)", seg)
rep = {int(a): b.lower() for a, b in re.findall(r"(\d+)\s*:\s*0x([0-9A-Fa-f]+)", m.group(1))} if m else {}
out = subprocess.run(["tpm2_pcrread", "sha256:0,1,2,3,4,5,6,7,9"], capture_output=True, text=True).stdout
real = {int(a): b.lower() for a, b in re.findall(r"(\d+)\s*:\s*0x([0-9A-Fa-f]+)", out)}
for p in (0,1,2,3,4,5,6,7,9): print(f"  PCR {p}: replay {rep.get(p,"?")[:16]}... pcrread {real.get(p,"?")[:16]}... equal: {rep.get(p) == real.get(p)}")'
fi
echo "## units of the running system (systemctl show: LoadState ActiveState SubState ConditionResult Result ExecMainStatus)"
for u in systemd-tpm2-setup systemd-pcrproduct systemd-pcrphase-sysinit systemd-pcrphase tgos-verity-migrate; do
  echo "$u: $(systemctl show -p LoadState,ActiveState,SubState,ConditionResult,Result,ExecMainStatus --value $u.service | tr '\n' ' ')"
done
echo "## the initrd's and early units, from PID 1's journal (ran: a Finished line; skipped: 'skipped, unmet condition'; absent: no line)"
journalctl -b -o short-monotonic --no-pager _PID=1 | grep -E '(systemd-pcrphase-initrd|tgos-measure-deployment|tgos-pin-config|systemd-tpm2-setup-early|systemd-tpm2-setup|systemd-pcrnvdone|systemd-pcrosseparator|systemd-pcrproduct|systemd-pcrphase-sysinit|systemd-pcrphase)\.service' | grep -E 'Starting|Finished|Stopped|skipped|Failed' | head -40
echo "## this start's journal: the pin, the measurement, the migration, SRK/NvPCR"
journalctl -b -o short-monotonic --no-pager -u tgos-pin-config -u tgos-measure-deployment -u tgos-verity-migrate -u systemd-pcrphase-initrd -u systemd-tpm2-setup-early -u systemd-tpm2-setup 2>&1 | grep -v "^-- " | head -60
journalctl -b -o short-monotonic --no-pager | grep -iE "SRK|NvPCR|composefs: mounted|has no fs-verity" | head -20
[ -n "${FAST:-}" ] || { echo "## local verdict"; timeout 120 tgos status --json 2>/dev/null | python3 -I -c 'import json,sys; d=json.load(sys.stdin); v=d.get("verdict"); print("verdict:", v.get("state") if isinstance(v,dict) else v); [print(c["id"], c["status"], c["detail"], "| mode:", (c.get("evidence") or {}).get("mode"), "| words:", (c.get("evidence") or {}).get("words")) for c in d.get("checks",[]) if c.get("id") in ("K-6","K-10","K-11","PM-1")]' 2>&1; }
echo "## the start-up's state"; echo "uptime: $(cut -d' ' -f1 /proc/uptime) s; is-system-running: $(systemctl is-system-running 2>&1)"
systemd-analyze 2>&1 | head -3
echo "## units (ActiveState SubState Result ExecMainStatus)"
for u in tgos-verity-migrate greenboot-healthcheck tuned tuned-ppd bazzite-hardware-setup rpm-ostreed rpm-ostree-fix-shadow-mode systemd-user-sessions; do
  echo "$u: $(systemctl show -p ActiveState,SubState,Result,ExecMainStatus --value $u.service | tr '\n' ' ')"
done
echo "## systemd's jobs"; systemctl list-jobs --no-pager 2>&1 | head -20
echo "## greenboot-healthcheck in this start (without the watchdog's table)"
journalctl -b -o short-monotonic --no-pager -u greenboot-healthcheck | grep -vE '^-- |Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVEPING|MAGICCLOSE|SETTIMEOUT' | head -40
echo "## tuned and tuned-ppd in this start"
journalctl -b -o short-monotonic --no-pager -u tuned -u tuned-ppd | grep -vE '^-- |^ +(Module |#[0-9]|Stack trace)|^ *$' | head -25
echo "## coredumpctl list"; coredumpctl list --no-pager 2>&1 | tail -8
echo "## grubenv"; grub2-editenv list 2>&1
echo "## /run/nologin"; ls -l /run/nologin 2>&1
