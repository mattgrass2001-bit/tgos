#!/usr/bin/env python3
"""The same seal under a whole TGOS: which ordinary work changes the kernel's code, and does the PC live on when it cannot? (E-572, E-576, D-285)

  lab/kernel-layer/whole.py --out DIR [--from SNAPSHOT] [audit] [seal] [check]

LAB ONLY, on one of GitHub's machines (lab/github/run.sh, the word kernel-layer-whole). The PC is the lab's tgos-dev, unchanged: the published image in a VM with Secure Boot and a TPM in software.
Once it is up, the pages of its kernel's code and constants are watched (audit), sealed (seal), or sealed except for the changes that rules.py reads out of the kernel's file (check), from outside,
as lab/kernel-layer/run.py does it with a small VM. Then a list of ordinary things is done, one after the other. audit names the kernel's functions that each of them changed; seal says at which of them the PC stopped. After a stop the PC is started again and the rest follows.
seal and check also name each page or place that was refused, and check each switch that was let through. audit writes down which programs ask for the arrival times of packets, whose switch turned
in E-572 and nobody knew why. VIRTUAL.
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m)
    return m


edge, small = load("edge_cases", HERE.parent / "edge-cases.py"), load("kernel_layer", HERE / "run.py")
THINGS = {                                                                    # what an ordinary PC does; each is one command in the PC, and "done" is only said when it succeeded
    "nothing for a minute": "sleep 60",
    "nothing for a minute, the time service off": "sudo systemctl stop chronyd && sleep 60",
    "tgos status": "sudo tgos status --json | grep -c verdict",
    "a second login": "sudo systemd-run --quiet --wait --pipe --uid=tgos --property=PAMName=login true",
    "a sandboxed program (bwrap)": "bwrap --ro-bind / / --unshare-all true",
    "a unit with its own network rules": "sudo systemd-run --quiet --wait --property=IPAddressDeny=any true",
    "the network again": "sudo nmcli device reapply $(ip -o route show default | sed 's/.* dev \\([^ ]*\\).*/\\1/;q')",
    "the firewall again": "sudo firewall-cmd --reload",
    "a USB stick is put in and taken out": None,
    "drivers are loaded (loop, dummy)": "sudo modprobe loop && sudo modprobe dummy && grep -c -E '^(loop|dummy) ' /proc/modules",
    "a file system is mounted": "truncate -s 200M /var/tmp/lab.img && mkfs.ext4 -q /var/tmp/lab.img && sudo mount -o loop /var/tmp/lab.img /mnt && sudo umount /mnt && rm /var/tmp/lab.img",
    "another profile of TuneD, and back": "was=$(tuned-adm active | sed 's/.*: //'); sudo tuned-adm profile throughput-performance && sudo tuned-adm profile \"$was\"",
    "a CPU goes and comes back, as in every sleep": "echo 0 | sudo tee /sys/devices/system/cpu/cpu1/online && ! grep -q '^processor.*: 1$' /proc/cpuinfo && echo 1 | sudo tee /sys/devices/system/cpu/cpu1/online && grep '^processor.*: 1$' /proc/cpuinfo",
    "a scheduler of sched_ext (scx_bpfland) for ten seconds": "sudo timeout -s INT 10 scx_bpfland >/var/tmp/scx 2>&1 & sleep 6; cat /sys/kernel/sched_ext/state; grep -q enabled /sys/kernel/sched_ext/state; rc=$?; wait; tail -3 /var/tmp/scx; exit $rc",
    "the desktop starts": "sudo systemctl unmask plasmalogin.service; printf '[Autologin]\\nUser=tgos\\nSession=plasma.desktop\\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; sudo systemctl start plasmalogin; "
                          "for i in $(seq 150); do pgrep -u tgos -f '^/usr/bin/plasmashell' && break; sleep 1; done; sleep 20; pgrep -u tgos -f '^/usr/bin/kwin_wayland' && pgrep -u tgos -f '^/usr/bin/plasmashell'",
    "the time service again": "sudo systemctl start chronyd && sleep 20 && systemctl is-active chronyd",
    "sleep and back": None,
}
TRACE = "/sys/kernel/tracing"
WHO = f"""cd {TRACE} && echo 'p:asks net_enable_timestamp' >kprobe_events && echo 'p:stops net_disable_timestamp' >>kprobe_events && echo 1 >options/stacktrace && echo 1 >events/kprobes/enable"""


def who(trace: str) -> dict[str, int]:
    """Who called the kernel to turn the switch for the arrival times of packets, on or off, and through which of its functions: "program: event < caller < caller" -> how often."""
    if not trace.startswith("# tracer"):
        return {"not recorded": 1}
    events: list[list[str]] = []; last: dict[str, int] = {}
    for one in re.split(r"\n(?=.*-\d+ +\[\d+\] )", trace)[1:]:                                                          # the stack follows as an entry of its own, of the same processor
        m = re.match(r"\s*(\S.*?)-\d+ +\[(\d+)\] .*?: (?:(asks|stops): )?", one)
        if m[3]:
            last[m[2]] = len(events); events.append([f"{m[1]}: {m[3]}"])
        elif "<stack trace>" in one and m[2] in last:
            events[last.pop(m[2])] += [f for f in re.findall(r"^ => ([^\s+]+)", one, re.M)[:9] if "trace" not in f and "probe" not in f]
    return dict(Counter(" < ".join(e) for e in events))


class Pc(edge.Edge):
    def sealed_start(self, work: Path) -> None:
        """lab/vm-start.sh as it is, with a stand-in for qemu-system-x86_64 that loads the seal. -daemonize would lose the seal's thread."""
        self.socket = work / "seal.sock"; self.socket.unlink(missing_ok=True)
        stand_in = work / "bin/qemu-system-x86_64"; stand_in.parent.mkdir(exist_ok=True)
        stand_in.write_text(f"""#!/bin/bash
args=(); for a in "$@"; do [[ $a == -daemonize ]] || args+=("$a"); [[ $a != -pidfile ]] || p=1; [[ -z ${{p:-}} || $a == -pidfile ]] || {{ pid=${{pid:-$a}}; }}; done
SEAL_SOCKET={self.socket} setsid bash -c 'export LD_PRELOAD={work}/seal.so; exec -a qemu-system-x86_64 /usr/bin/qemu-system-x86_64 "$@"' _ "${{args[@]}}" >{work}/qemu.txt 2>&1 </dev/null &
for _ in $(seq 100); do [[ ! -s $pid ]] || exit 0; sleep 0.1; done; cat {work}/qemu.txt; exit 1
"""); stand_in.chmod(0o755)
        self.start("-device qemu-xhci,id=lab-usb", PATH=f"{stand_in.parent}:{os.environ['PATH']}")
        self.ssh("systemctl is-system-running --wait", 300)

    def ranges(self) -> tuple[dict[str, tuple[int, int]], dict[str, int]]:
        """Where the kernel's code and constants lie: in the guest, and in QEMU's own memory."""
        guest = small.ranges_of(self.out("sudo grep -E 'Kernel (code|rodata)' /proc/iomem"))
        return guest, {n: int(re.search(r"is (0x[0-9a-f]+)", self.qmp("human-monitor-command", **{"command-line": f"gpa2hva {at:#x}"})["return"])[1], 16) for n, (at, _) in guest.items()}

    def state(self) -> str:
        try:
            return self.qmp("query-status")["return"]["status"]
        except (OSError, ValueError):
            return "gone"

    def do(self, thing: str) -> str:
        """What came of it: "done", "failed (N)", or the VM's state when it runs no more."""
        command = THINGS[thing]
        if thing == "sleep and back":
            done, rc = self.sleep(10), None
        elif command is None:
            stick = self.dir / "stick.img"; stick.write_bytes(b""); os.truncate(stick, 64 << 20)
            self.qmp("human-monitor-command", **{"command-line": f"drive_add 0 if=none,id=stick,format=raw,file={stick}"})
            self.qmp("human-monitor-command", **{"command-line": "device_add usb-storage,id=stick,drive=stick,bus=lab-usb.0"}); time.sleep(6)
            done, rc = self.state() == "running" and "QEMU_HARDDISK" in self.out("ls /dev/disk/by-id | grep -i usb"), None
            self.qmp("human-monitor-command", **{"command-line": "device_del stick"}); time.sleep(3)
        else:
            said = tempfile.TemporaryFile("w+")
            p = subprocess.Popen([edge.REPO / "lab/vm-ssh.sh", self.name, command], stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT)
            end = time.time() + 300
            while p.poll() is None and self.state() == "running" and time.time() < end:
                time.sleep(1)
            rc = p.poll()
            if rc is None:
                p.kill()
            done = rc == 0
            if rc:
                said.seek(0); self.r.say(f"  it said: {said.read()[-600:].strip()}")
        time.sleep(1)
        return "done" if done and self.state() == "running" else s if (s := self.state()) != "running" else f"failed ({rc})"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True); p.add_argument("--from", dest="snapshot", default="installed"); p.add_argument("modes", nargs="*")
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=True); work = a.out / "work"; work.mkdir(exist_ok=True)
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-pthread", "-o", work / "seal.so", HERE / "seal.c"], check=True)
    for mode in a.modes or ["audit", "seal"]:
        r = edge.Report(a.out / f"whole-{mode}.txt"); v = Pc(r, {}, 1, 0, None)
        r.say(f"a whole TGOS, {mode}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}")
        v.revert(a.snapshot); left = list(THINGS); results = {}
        while left:
            v.sealed_start(work); guest, host = v.ranges(); boot = v.out("cat /proc/sys/kernel/random/boot_id")
            if len(left) == len(THINGS):
                r.say(v.out("rpm-ostree status --booted | sed -n 1,6p; uname -r; tgos mode 2>&1 | head -5; cat /proc/cmdline"))
                (work / "System.map").write_text(v.out("sudo cat /usr/lib/modules/$(uname -r)/System.map")); table = small.symbols(work)
                (work / "vmlinuz").write_bytes(base64.b64decode(v.out("sudo base64 /usr/lib/modules/$(uname -r)/vmlinuz")))
                subprocess.run([sys.executable, "-I", HERE / "rules.py", work, "-o", work / "rules"], check=True)
            if mode == "audit":
                if "are written down" not in (said := v.out(f"sudo sh -c \"{WHO}\" && echo the programs that ask for the arrival times of packets are written down")):
                    raise RuntimeError(f"the probes for the arrival times were not set: {said}")
                r.say(said)
            if mode == "check" and (said := small.seal(v.socket, f"rules {work}/rules")) != "done\n":
                raise edge.Failed(f"rules: {said}")
            for n, (at, length) in guest.items():
                said = small.seal(v.socket, small.ask_for(mode, n, host[n], length, at))
                if said != "done\n":
                    raise edge.Failed(f"{mode}: {said}")
            r.say(f"{mode}: code {guest['code'][1] >> 10} KiB, constants {guest['rodata'][1] >> 10} KiB")
            while left:
                thing = left.pop(0); came = v.do(thing); found = Counter(); log = small.seal(v.socket, "log"); lines = log.splitlines() if mode == "audit" else []
                for line in lines:
                    kind, names = small.changed_by(line, table, guest, host)
                    found.update({f"{kind} {name.split('+')[0]}" for name in names} or {"(no byte changed)"})
                now = v.out("cat /proc/sys/kernel/random/boot_id")
                if re.fullmatch(r"[0-9a-f-]{36}", now) and now != boot:                          # its kernel lies elsewhere now, without a seal
                    raise edge.Failed(f"{thing}: the PC restarted by itself")
                results[thing] = {"came": came, "page writes": sum(len(x.split()) > 2 for x in lines), "functions": dict(found.most_common())}
                if mode == "audit":
                    asked = v.out(f"sudo sh -c 'cat {TRACE}/trace; echo >{TRACE}/trace'"); results[thing]["asked for arrival times"] = who(asked)
                else:
                    let, refused = small.told(log); results[thing] = {"came": came, "let through": let, "refused": refused}
                r.say(f"{thing}: {came}" + (f"; {results[thing]['page writes']} page writes, {len(found)} functions: " + ", ".join(f"{n} {c}" for n, c in found.most_common(40)) + f"; asked for arrival times: {results[thing]['asked for arrival times'] or 'nobody'}" if mode == "audit" else
                      "".join(f"; {word}: {', '.join(f'{n} {c}' for n, c in let.items()) if word == 'let through' else ' | '.join(refused)}" for word, some in (("let through", let), ("refused", refused)) if some)))
                if v.state() != "running":
                    text = (work / "qemu.txt").read_text(errors="replace")
                    r.say("  " + "; ".join(re.findall(r"^error: kvm run failed.*$|\bRDI=\S+|^RIP=\S+", text, re.M)[:3])); break
            if v.state() == "running":
                r.say(f"at the end: {v.out('systemctl is-system-running; sudo dmesg --level=err,crit,alert,emerg | tail -5')}")
            v.cut()
        (a.out / f"whole-{mode}.json").write_text(json.dumps(results, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
