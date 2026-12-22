# One start's facts for the E-273 case and the audit's cases (as root in the VM: bash -s < this). Read-only.
echo "# $(date -u +%FT%TZ), uptime $(cut -d' ' -f1 /proc/uptime), boot $(tr -d - </proc/sys/kernel/random/boot_id)"
echo "## entry: $(tr ' ' '\n' </proc/cmdline | grep -E '^(tgos\.mode|ostree|panic)=' | tr '\n' ' ')"
echo "## bootc status: the order of the deployments"
bootc status --format=json 2>/dev/null | python3 -I -c '
import json, sys
s = json.load(sys.stdin)["status"]
for k in ("booted", "staged", "rollback"):
    e = s.get(k)
    if e:
        img = (e.get("image") or {}).get("imageDigest"); ost = ((e.get("ostree") or {}).get("checksum") or "")[:16]; pin = e.get("pinned")
        print("  " + k + ": " + str(img) + " ostree " + ost + " pinned=" + str(pin))
print("  rollbackQueued:", s.get("rollbackQueued"))' 2>&1
echo "## rpm-ostree status: the order (the first is the default)"
rpm-ostree status --json 2>/dev/null | python3 -I -c '
import json, sys
for i, d in enumerate(json.load(sys.stdin)["deployments"]):
    print("  " + str(i) + ": " + d.get("checksum", "")[:16] + " booted=" + str(d.get("booted")) + " " + str(d.get("container-image-reference-digest") or d.get("version")))' 2>&1
echo "## E-273's code in the running deployment: $(grep -c -E "def arm_next|chosen in the boot menu" /usr/libexec/tgos/tgos-failed-updates 2>/dev/null) lines"
echo "## tgos-count-next-starts: $(systemctl is-active tgos-count-next-starts.service)"
echo "## grubenv now"; grub2-editenv list 2>&1
echo "## this start's greenboot-healthcheck"
journalctl -b -o short-monotonic --no-pager -u greenboot-healthcheck | grep -vE '^-- |Device:|Identity:|Timeout:|Timeleft:|FLAG|KEEPALIVEPING|MAGICCLOSE|SETTIMEOUT' | head -40
echo "## tgos-count-next-starts and tgos-failed-updates in this start and the one before"
journalctl -b -o short-monotonic --no-pager -t tgos-failed-updates | head -10
journalctl -b -1 -o short-monotonic --no-pager -u tgos-count-next-starts -t tgos-failed-updates 2>&1 | grep -v '^-- ' | tail -8
echo "## /run/tgos/update-notice.json"; cat /run/tgos/update-notice.json 2>&1; echo
echo "## /var/lib/tgos/failed-updates.json"; cat /var/lib/tgos/failed-updates.json 2>&1; echo
echo "## tgos status: the verdict, K-10, K-11, PM-2"
timeout 120 tgos status --json 2>/dev/null | python3 -I -c '
import json, sys
d = json.load(sys.stdin); v = d.get("verdict")
print("verdict:", v.get("state") if isinstance(v, dict) else v)
for c in d.get("checks", []):
    if c.get("id") in ("K-10", "K-11", "PM-2"): print(c["id"], c["status"], c["detail"], "| words:", (c.get("evidence") or {}).get("words"))' 2>&1
echo "## journalctl --list-boots"; journalctl --list-boots --no-pager 2>&1 | tail -10
