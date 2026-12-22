# One start's facts for the audit's cases (b) to (e) and the E-265 case (as root in the VM: bash -s < this). Read-only.
echo "# $(date -u +%FT%TZ), uptime $(cut -d' ' -f1 /proc/uptime), boot $(tr -d - </proc/sys/kernel/random/boot_id)"
echo "## entry: $(tr ' ' '\n' </proc/cmdline | grep -E '^(tgos\.mode|ostree|panic)=' | tr '\n' ' ')"
echo "## PID 1: $(grep -E '^Cap(Bnd|Eff|Prm)' /proc/1/status | tr '\n' ' '); CAP_SYS_RAWIO (17) in CapBnd: $(( (0x$(awk '/^CapBnd/{print $2}' /proc/1/status) >> 17) & 1 ))"
echo "## usermode helpers' bset: $(cat /proc/sys/kernel/usermodehelper/bset)"
echo "## processes with CAP_SYS_RAWIO in CapBnd or CapEff now: $(for s in /proc/[0-9]*/status; do awk '/^Name:/{n=$2} /^Pid:/{p=$2} /^CapBnd:/{b=$2} /^CapEff:/{e=$2} END{print p, n, b, e}' $s 2>/dev/null; done | while read -r p n b e; do (( ((0x$b >> 17) & 1) || ((0x$e >> 17) & 1) )) && echo -n "$p/$n "; done; echo)"
echo "## kernel.panic: $(cat /proc/sys/kernel/panic); /run/tgos-panic-restart: $(ls -lZ /run/tgos-panic-restart 2>&1)"
echo "## the initrd's and early units (journal)"
journalctl -b -o short-monotonic --no-pager | grep -E 'tgos-rawio-lock|tgos-initrd-smart|tgos-panic-restart|tgos-measure-deployment|tgos-pin-config|Reexecuting|Reloading|systemd [0-9]+ running|plymouth' | grep -vE '^ +(Module|#)' | head -60
echo "## the TGOS units of the start, by unit (the initrd's are in the same journal)"
journalctl -b -o short-monotonic --no-pager -u tgos-rawio-lock.service -u tgos-initrd-smart.service -u tgos-panic-restart.service -u tgos-panic-restart-end.service -u tgos-disk-health.service 2>&1 | grep -v "^-- " | head -40
echo "## unmet conditions of TGOS units"; journalctl -b -o short-monotonic --no-pager | grep -E "Condition check resulted in TGOS|skipped, unmet condition" | grep -iE "tgos|TGOS" | head -20
echo "## /run/tgos-disk-health"; ls -lZ /run/tgos-disk-health 2>&1; cat /run/tgos-disk-health/disk-health.json 2>&1 | head -c 3000; echo
echo "## /run/tgos-initrd-smart"; ls -lZ /run/tgos-initrd-smart 2>&1; for f in /run/tgos-initrd-smart/*; do [ -f "$f" ] && { echo "--- $f"; head -c 2000 "$f"; echo; }; done
echo "## the disks: $(lsblk -dno NAME,TRAN,SIZE,MODEL 2>&1 | tr '\n' ';')"
echo "## tgos status: the verdict, K-10, K-11, PM-1, PM-2, and the disk health part"
timeout 120 tgos status --json 2>/dev/null | python3 -I -c '
import json, sys
d = json.load(sys.stdin); v = d.get("verdict")
print("verdict:", v.get("state") if isinstance(v, dict) else v)
for c in d.get("checks", []):
    if c.get("id") in ("K-10", "K-11", "PM-1", "PM-2"): print(c["id"], c["status"], c["detail"], "| words:", (c.get("evidence") or {}).get("words"))
def walk(o, path=""):
    if isinstance(o, dict):
        if o.get("source") == "initramfs" or "disk" in path.lower() and isinstance(o, dict) and "source" in o: print(path, json.dumps(o)[:600])
        for k, x in o.items(): walk(x, f"{path}.{k}")
    elif isinstance(o, list):
        for i, x in enumerate(o): walk(x, f"{path}[{i}]")
walk(d)' 2>&1
echo "## AVC denials in this start: $(journalctl -b --no-pager | grep -c "avc:  denied"); by command, permission and contexts:"
journalctl -b --no-pager | grep -o 'avc:  denied  { [^}]* } for  pid=[0-9]* comm="[^"]*".*scontext=[^ ]* tcontext=[^ ]* tclass=[^ ]*' | sed -E 's/pid=[0-9]+ //; s/(name|path|dev|ino)=[^ ]* //g' | sort | uniq -c | head -20
