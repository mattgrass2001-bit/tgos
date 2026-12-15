#!/usr/bin/env python3
"""In the lab container, /work/tgos: the bad cases of lab/suite/physical_restarts.py in the VM "rehearsal" (VIRTUAL). provoke_restarts.py CASE... ; each case copies the scripts freshly into the VM, changes
the copy there, runs a series and says what happened."""
import json, re, socket, subprocess, sys, time
V = "/srv/tgos-lab/vms/rehearsal"
def run(cmd, inp=None, timeout=900):
    return subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout)
def ssh(cmd, timeout=300):
    p = run(["lab/vm-ssh.sh", "rehearsal", cmd], timeout=timeout); return p.returncode, p.stdout, p.stderr
def qmp(name):
    s = socket.socket(socket.AF_UNIX); s.connect(f"{V}/run/qmp.sock"); f = s.makefile("rw"); f.readline()
    for c in ("qmp_capabilities", name):
        f.write(json.dumps({"execute": c}) + "\n"); f.flush(); f.readline()
    s.close()
class Serial:
    def __init__(self): self.f = open(f"{V}/logs/serial.log", errors="replace"); self.f.seek(0, 2); self.buf = ""
    def until(self, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            self.buf += self.f.read(); m = re.search(pattern, self.buf)
            if m: self.buf = self.buf[m.end():]; return m
            time.sleep(0.3)
        return None
    def skip(self):
        """After a reset: forget what the start before wrote (its later lines would match again) and read from here on."""
        time.sleep(0.5); self.buf = ""; self.f.seek(0, 2)
def sync(patches=()):
    run(["bash", "lab/suite/sync-rehearsal-vm.sh"])
    for a, b, f in patches:
        rc, out, err = ssh("python3 - <<'P'\nfrom pathlib import Path\np = Path('repo/%s'); s = p.read_text(); a, b = %r, %r\nassert s.count(a) == 1, s.count(a)\np.write_text(s.replace(a, b))\nP" % (f, a, b))
        assert rc == 0, err
STATE = r'''echo "grubenv: $(sudo grub2-editenv list | tr "\n" " ")"; echo "entries: $(sudo ls /boot/loader/entries | tr "\n" " ")"
echo "custom.cfg $(sudo sha256sum < /boot/grub2/custom.cfg | cut -c1-16)"
echo "etc $(sudo find /etc -xdev \( -type f -o -type l \) -not -name '*.lock' -not -path '/etc/cups/*' -printf '%p %l %m %u ' -exec sh -c 'sha256sum < "$1" 2>/dev/null' _ {} \; | sort | sha256sum | cut -c1-16)"
echo "tgos $(sudo find /var/lib/tgos -type f -exec sha256sum {} + | sort | sha256sum | cut -c1-16)"
echo "units: $(systemctl list-unit-files 'tgos-restart*' --no-legend | wc -l); nologin: $(ls /run/nologin 2>/dev/null); timer: $(systemctl is-active uupd.timer)"; sudo tgos status | grep requirements:'''
def begin():
    s = Serial()
    ssh("sudo rm -rf /var/lib/tgos-restart-tests*")
    rc, out, err = ssh("sudo python3 -B repo/lab/suite/physical_restarts.py --yes --rehearsal ca")
    print("  begun:", re.findall(r"^(?:PASS|FAIL)  \S+", out, re.M), "restarts now" if "The PC restarts now" in out else (out + err)[-600:], flush=True)
    return s
def wait_end(limit=420):
    t = time.time()
    while time.time() - t < limit:
        rc, out, _ = ssh("test -e /var/lib/tgos-restart-tests/summary.txt || ! test -e /etc/systemd/system/tgos-restart-tests.service", 30)
        if rc == 0: break
        time.sleep(3)
    else: print("  !! not ended within", limit, "s"); return
    time.sleep(2)
    print(f"  ended after {time.time() - t:.0f} s")
    print(ssh(r"""grep -E '^(PASS|FAIL|#.*passed)|^      .*(did not start|broke|ended|restart did)' /var/lib/tgos-restart-tests/summary.txt | cut -c1-150; ls /var/lib/tgos-restart-tests | tr '\n' ' '""")[1])
    print(ssh(STATE)[1], flush=True)
KMSG = ('    from tests.system.securitysuite.cases import caught, expect\n    tid, what', '    from tests.system.securitysuite.cases import caught, expect\n    open("/dev/kmsg", "w").write(f"<2>TGOSTEST examine {plan[0]}\\n"); time.sleep(4)\n    tid, what', "lab/suite/physical_restarts.py")
def case_whole():
    sync(); print(ssh(STATE)[1], flush=True); begin(); wait_end()
    print("  login screen after the lock, for each start of the series:")
    print(ssh(r"""for b in $(seq -8 0); do sudo journalctl -b $b -o short-monotonic --no-pager -u tgos-restart-tests.service -u plasmalogin.service -u sddm.service -u display-manager.service 2>/dev/null | grep -E 'Starting tgos-restart|Started tgos-restart|Starting (plasmalogin|sddm)|Started (plasmalogin|sddm)' | cut -c1-110 | sed "s/^/    $b /"; done""")[1])
def case_limit():
    sync([("LIMIT = 3600 ", "LIMIT = 45 ", "lab/suite/physical_restarts.py")]); begin(); wait_end()
def hang(old_name):
    p = [('["mitigations=off"], [], ("K-6",)', '["mitigations=off", "systemd.unit=emergency.target"], [], ("K-6",)', "lab/suite/physical_restarts.py")]
    if old_name: p.append(('stem = f"a-{SUITE_TAG}-{tag}"', 'stem = f"{base.stem}-{SUITE_TAG}-{tag}"', "tests/system/securitysuite/targets.py"))
    sync(p); s = begin()
    for i in (1, 2):
        m = s.until(r"emergency mode|Reached target emergency", 260 if i == 1 else 90)
        if not m: print(f"  after reset {i - 1}: no changed start any more" if i > 1 else "  !! the changed start was not seen"); break
        print(f"  the changed start {i} hangs; reset", flush=True); time.sleep(3); qmp("system_reset"); s.skip()
    else:
        print("  !! the changed start came again after a reset"); time.sleep(1)
        m = s.until(r"emergency mode|Reached target emergency", 90); print("  and again:", bool(m))
        return False
    wait_end(); return True
def case_hang(): hang(False)
def case_hang_old_name(): hang(True)
def case_reset():
    sync([KMSG]); s = begin(); m = s.until(r"TGOSTEST examine N-03b", 200)
    if not m: print("  !! not seen"); return
    time.sleep(5); print("  N-03b is being examined; reset", flush=True); qmp("system_reset"); wait_end()
def case_damaged():
    sync([('st["results"], st["next"] = ph.RESULTS, n + 1; save(st)\n', 'st["results"], st["next"] = ph.RESULTS, n + 1; save(st)\n        if n == 1: STATE.write_text("{\\"next\\": ")\n', "lab/suite/physical_restarts.py")]); begin(); wait_end()
for c in sys.argv[1:]:
    print(f"=== {c} ({time.strftime('%H:%M:%S')})", flush=True); globals()["case_" + c]()
print("=== done", time.strftime("%H:%M:%S"))
