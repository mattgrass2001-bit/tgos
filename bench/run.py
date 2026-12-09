#!/usr/bin/env python3
"""TGOS compatibility & performance bench (milestone M7) - orchestrator.

Runs the per-area guest scripts (bench/guest/*) on a target machine in each boot mode, stores one JSON result
document and renders a Markdown report (bench/tgosbench/report.py).

  # lab VM (run as root inside the tgos-lab WSL distro; the VM must have been prepared with bench/lab-prepare.sh):
  python3 bench/run.py --target vm:bench-fc45 --out evidence/M7/run-<id>
  # physical machine (from a second Linux machine with SSH key access and passwordless sudo on the target):
  python3 bench/run.py --target ssh:gamer@tgos-box --net-peer <this-host-ip>:5201 --out results/<id>
  # current machine only, no reboots (boot/perf-interleave areas are skipped):
  python3 bench/run.py --target local --areas sysinfo,security,graphics,dx,latency,stability --out results/<id>

Areas:
  sysinfo    machine description (hardware class VIRTUAL/PHYSICAL from systemd-detect-virt)
  boot       --boot-cycles reboots per mode (alternating), success rate, systemd-analyze, serial-log scan,
             memory after settling (memory-overhead samples come from these boots)
  perf       --runs fresh boots per mode (interleaved), each running bench/guest/perf_suite.py once
  security   bench/guest/secprobe.py root + user (enforcement and what it breaks), tgos status --json if present
  graphics   bench/guest/graphics.py
  dx         bench/guest/dx.py (Wine + DXVK / vkd3d / VKD3D-Proton functional tests, cross-process memory)
  latency    bench/guest/latency.py (frame pacing via MangoHud/vkcube and DXVK present loop, cyclictest)
  stability  bench/guest/soak.py --seconds --soak-seconds
  update     bench/update_reliability.sh --dry-run on the target (real cycles: see that script)
Every result carries the boot mode it was measured in (from the measured tgos.mode= marker) and the hardware class.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "guest"))
from tgosbench.targets import REMOTE_DIR, make_target  # noqa: E402
from tgosbench import report as report_mod  # noqa: E402
from tgosbench.scan import scan_serial  # noqa: E402

ALL_AREAS = ["sysinfo", "boot", "perf", "security", "graphics", "dx", "latency", "stability", "update"]
BENCH_VERSION = "tgos-bench/1"


class HarnessError(RuntimeError):
    """The bench itself cannot do what it was asked (e.g. the mode selection helper failed): abort the run."""


class WrongModeError(RuntimeError):
    """The target came up in a different boot mode than requested; results must not be filed under it."""


def log(msg: str) -> None:
    print(f"[bench {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def jparse(r: dict):
    """Guest scripts print one JSON document on stdout (pretty-printed)."""
    out = r.get("out", "")
    i = out.find("{")
    if r.get("rc", 1) != 0 and i < 0:
        return {"error": f"rc={r.get('rc')}", "stderr": r.get("err", "")[-2000:]}
    try:
        return json.loads(out[i:]) if i >= 0 else {"error": "no JSON output", "stderr": r.get("err", "")[-2000:]}
    except ValueError as ex:
        return {"error": f"bad JSON: {ex}", "stdout": out[-2000:], "stderr": r.get("err", "")[-2000:]}


class NetServer:
    """Throughput peer for VM targets: runs in the bench process on 127.0.0.1 (guest sees it as 10.0.2.2)."""

    def __init__(self):
        import netperf  # bench/guest/netperf.py
        self.mod = netperf
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self.mod.serve_conn, args=(c,), daemon=True).start()


class Bench:
    def __init__(self, a):
        self.a = a
        self.t = make_target(a.target, a.ssh_key)
        self.out = Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.doc = {"schema": BENCH_VERSION, "started": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "target": {"spec": a.target, "kind": self.t.kind}, "args": vars(a), "areas": {}}
        self.net_peer = a.net_peer
        if not self.net_peer and self.t.kind == "vm":
            self.ns = NetServer()
            self.net_peer = f"{self.t.net_peer_host}:{self.ns.port}"

    # -------------------------------------------------------------------------------------------------- utils
    def save(self):
        self.doc["updated"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        p = self.out / "results.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.doc, indent=1, default=str) + "\n")
        tmp.replace(p)
        try:  # keep a readable report next to partial results too (an interrupted run still has one)
            (self.out / "report.md").write_text(report_mod.render(self.doc), encoding="utf-8", newline="\n")
        except Exception as ex:  # noqa: BLE001 - reporting must never stop a measurement run
            log(f"report rendering failed: {ex!r}")

    def area(self, name: str) -> dict:
        return self.doc["areas"].setdefault(name, {})

    def current_mode(self) -> str:
        r = self.t.sh(f"bash ~/{REMOTE_DIR}/bench/guest/mode.sh current", timeout=30)
        return r["out"].strip() or "unknown"

    def boot_into(self, mode: str, cold: bool = False) -> dict:
        """Arrange a one-shot boot into `mode` and reboot (cold = power cycle, VM only). Returns boot record.

        A failed selection is a harness/configuration error, not a boot failure: abort instead of rebooting into the
        default entry and measuring the wrong mode (that happened once with a CRLF-damaged mode.sh, lab finding M7)."""
        rec: dict = {"want": mode, "cold": cold}
        sel = self.t.sh(f"sudo -n bash ~/{REMOTE_DIR}/bench/guest/mode.sh next {mode}", timeout=60)
        rec["select_rc"], rec["select_err"] = sel["rc"], sel["err"].strip()[-300:]
        if sel["rc"] != 0:
            raise HarnessError(f"mode selection for {mode!r} failed (rc {sel['rc']}): {rec['select_err']}")
        off = self.t.serial_offset()
        t0 = time.time()
        if cold and hasattr(self.t, "power_cycle"):
            rec["power"] = self.t.power_cycle()
            rec["ok"] = rec["power"]["ok"]
            rec["ssh_up_after_s"] = rec["power"]["ssh_up_after_s"]
        else:
            rr = self.t.reboot()
            rec.update(rr)
        rec["started_epoch"] = t0
        serial =self.t.serial_since(off) if self.t.has_serial else ""
        rec["serial_scan"] = scan_serial(serial) if self.t.has_serial else None
        rec["serial_bytes"] = len(serial)
        if serial:
            (self.out / "serial").mkdir(exist_ok=True)
            n = len(list((self.out / "serial").glob("*.log")))
            fn = self.out / "serial" / f"boot-{n:03d}-{mode}{'-cold' if cold else ''}.log"
            fn.write_text(serial)
            rec["serial_file"] = str(fn.relative_to(self.out))
        return rec

    def ensure_mode(self, mode: str, fresh: bool = False, attempts: int = 2) -> dict | None:
        """Boot into `mode` (unless already there and not `fresh`) and VERIFY the measured mode marker afterwards.
        A boot that comes up in another mode is retried once; if it still is wrong, WrongModeError is raised so the
        caller never files measurements under the wrong mode. Returns the boot record (None = no reboot needed)."""
        if not self.t.can_reboot:
            cur = self.current_mode()
            if cur != mode:
                raise WrongModeError(f"cannot reboot target into {mode} (current {cur})")
            return None
        if not fresh and self.current_mode() == mode:
            return None
        tries = []
        for _ in range(attempts):
            rec = self.boot_into(mode)
            if not rec.get("ok"):
                raise RuntimeError(f"target did not come back after reboot into {mode}: {rec}")
            rec["mode_got"] = self.current_mode()
            rec["mode_ok"] = rec["mode_got"] == mode
            if rec["mode_ok"]:
                if tries:
                    rec["earlier_wrong_mode_boots"] = tries
                return rec
            log(f"WARNING: asked for {mode}, booted {rec['mode_got']} (serial log {rec.get('serial_file')})")
            tries.append({k: rec.get(k) for k in ("mode_got", "serial_file", "select_err")})
        raise WrongModeError(f"booted {tries[-1]['mode_got']} instead of {mode} {attempts}x: {tries}")

    def modes(self) -> list[str]:
        if not self.t.can_reboot:
            return [self.current_mode()]
        return self.a.modes.split(",")

    # -------------------------------------------------------------------------------------------------- areas
    def do_sysinfo(self):
        self.area("sysinfo")["initial"] = jparse(self.t.guest("sysinfo.py", timeout=120))
        r = self.t.sh(f"sudo -n bash ~/{REMOTE_DIR}/bench/guest/provision.sh --check", timeout=120)
        line = next((ln for ln in r["out"].splitlines() if ln.startswith("TGOS-PROVISION ")), None)
        self.area("sysinfo")["provision"] = json.loads(line.split(" ", 1)[1]) if line else {"error": r["err"][-500:]}
        self.area("sysinfo")["mode_backend"] = self.t.sh(f"sudo -n bash ~/{REMOTE_DIR}/bench/guest/mode.sh describe",
                                                         timeout=30)["out"].strip()

    def do_boot(self):
        A = self.area("boot")
        boots = A.setdefault("boots", [])
        modes = self.modes()
        for i in range(self.a.boot_cycles):
            for mode in modes:
                cold = self.a.cold_boots and i == 0 and self.t.kind == "vm"
                log(f"boot cycle {i + 1}/{self.a.boot_cycles}: {mode}{' (cold)' if cold else ''}")
                rec = self.boot_into(mode, cold=cold)
                rec["cycle"] = i + 1
                if rec.get("ok"):
                    bi = jparse(self.t.guest("bootinfo.py", f"--settle {self.a.settle}", sudo=True, timeout=600))
                    rec["bootinfo"] = bi
                    got = (bi.get("boot") or {}).get("mode")
                    rec["mode_ok"] = got == mode
                    rec["state"] = bi.get("system_state")
                    rec["clean"] = bool(rec["mode_ok"] and rec["state"] == "running" and not bi.get("kernel_log_scan")
                                        and not (rec.get("serial_scan") or {}).get("bad"))
                boots.append(rec)
                self.save()

    def do_perf(self):
        A = self.area("perf")
        runs = A.setdefault("runs", [])
        modes = self.a.perf_modes.split(",") if (self.a.perf_modes and self.t.can_reboot) else self.modes()
        A["modes"] = modes
        for i in range(self.a.runs):
            for mode in modes:
                log(f"perf run {i + 1}/{self.a.runs}: {mode}")
                rec = {"run": i + 1, "mode": mode}
                try:
                    rec["boot"] = self.ensure_mode(mode, fresh=self.t.can_reboot)
                except WrongModeError as ex:
                    rec["error"] = f"skipped: {ex}"
                    runs.append(rec)
                    self.save()
                    continue
                if self.t.can_reboot:
                    rec["bootinfo"] = jparse(self.t.guest("bootinfo.py", f"--settle {self.a.settle}", sudo=True,
                                                          timeout=600))
                args = f"--threads {self.a.threads}" if self.a.threads else ""
                if self.net_peer:
                    args += f" --net-peer {self.net_peer}"
                if self.a.quick:
                    args += " --quick"
                if self.a.perf_tests:
                    args += f" --tests {self.a.perf_tests}"
                if self.a.io_dir:
                    args += f" --io-dir {self.a.io_dir}"
                if self.a.io_size:
                    args += f" --io-size {self.a.io_size}"
                rec["suite"] = jparse(self.t.guest("perf_suite.py", args, sudo=True, timeout=3600))
                runs.append(rec)
                self.save()

    PER_MODE = {"security": "_security", "graphics": "_graphics", "dx": "_dx", "latency": "_latency",
                "stability": "_stability"}

    def run_per_mode(self, names: list[str]):
        """Mode-major: one boot per mode, then every per-mode area in that boot (halves the reboots and keeps all
        functional results of a mode from the same boot)."""
        for mode in self.modes():
            try:
                rec = self.ensure_mode(mode)
            except HarnessError:
                raise
            except Exception as ex:  # keep going: a failing mode must not lose the other results
                for n in names:
                    self.area(n)[mode] = {"error": f"could not boot into {mode}: {ex!r}"}
                self.save()
                continue
            for n in names:
                log(f"=== area {n}: {mode}")
                t0 = time.time()
                try:
                    res = getattr(self, self.PER_MODE[n])()
                except Exception as ex:
                    res = {"error": repr(ex)}
                if isinstance(res, dict):
                    res["_seconds"] = round(time.time() - t0, 1)
                    if rec:
                        res["_boot"] = rec
                self.area(n)[mode] = res
                self.save()

    def _security(self):
        d = {"root": jparse(self.t.guest("secprobe.py", "root" + (" --intrusive" if self.t.kind == "vm" else ""),
                                         sudo=True, timeout=300)),
             "user": jparse(self.t.guest("secprobe.py", "user", timeout=300))}
        st = self.t.sh("command -v tgos >/dev/null && sudo -n tgos status --json", timeout=300)
        # tgos exit codes: 0 met, 1 not met, 2 error, 3 met on a virtual TPM (the normal result in a VM). Before
        # 2026-12-03 only 0-2 were parsed, so every protected-mode VM run was reported as "tgos CLI not available".
        if st["rc"] in (0, 1, 2, 3) and "{" in st["out"]:
            d["tgos_status"] = jparse(st)
        else:
            d["tgos_status"] = {"error": "tgos CLI not available" if st["rc"] == 127 else "tgos status failed",
                                "rc": st["rc"]}
        return d

    def _graphics(self):
        return jparse(self.t.guest("graphics.py", f"--seconds {3 if self.a.quick else 5}", timeout=900))

    def _dx(self):
        args = ""
        if self.a.vkd3d_proton:
            args += f" --vkd3d-proton {self.a.vkd3d_proton}"
        if self.a.dxvk:
            args += f" --dxvk {self.a.dxvk}"
        if self.t.kind == "vm":
            args += " --switch-alternatives"   # lab VM only: flips Fedora's wine-dxgi alternative during one test
        return jparse(self.t.guest("dx.py", args, timeout=2400))

    def _latency(self):
        """Frame-time captures repeated --latency-runs times in the same boot (run-to-run spread), then cyclictest."""
        secs = 8 if self.a.quick else 20
        runs = []
        for i in range(self.a.latency_runs):
            runs.append(jparse(self.t.guest("latency.py", f"--seconds {secs} --only vkcube,vkcube60,dxvk",
                                            timeout=1800)))
        d = dict(runs[0]) if runs else {}
        d["runs"] = runs
        ct = jparse(self.t.guest("latency.py", f"--seconds {max(secs, 30)} --only cyclictest", sudo=True,
                                 timeout=600))
        d["cyclictest"] = ct.get("cyclictest", ct)
        return d

    def _stability(self):
        args = f"--seconds {self.a.soak_seconds}"
        if self.net_peer:
            args += f" --net-peer {self.net_peer}"
        return jparse(self.t.guest("soak.py", args, sudo=True, timeout=self.a.soak_seconds + 900))

    def do_update(self):
        r = self.t.sh(f"sudo -n bash ~/{REMOTE_DIR}/bench/update_reliability.sh --local --dry-run --json", timeout=600)
        self.area("update")["dry_run"] = {"rc": r["rc"], "result": jparse(r), "stderr_tail": r["err"][-3000:]}
        self.save()

    def run(self):
        areas = self.a.areas.split(",") if self.a.areas != "all" else ALL_AREAS
        if not self.t.alive():
            raise SystemExit(f"target {self.a.target} is not reachable")
        log(f"pushing bench to {self.t.name}")
        pr = self.t.push_bench()
        if pr["rc"] != 0:
            raise SystemExit(f"could not copy the bench to the target: {pr['err']}")
        self.doc["target"]["modes"] = self.modes()
        self.doc["target"]["net_peer"] = self.net_peer
        self.save()
        per_mode_done = False
        try:
            for area in areas:
                t0 = time.time()
                if area in self.PER_MODE:
                    if not per_mode_done:
                        self.run_per_mode([a for a in areas if a in self.PER_MODE])
                        per_mode_done = True
                    continue
                log(f"=== area {area}")
                if area == "sysinfo":
                    self.do_sysinfo()
                elif area == "boot":
                    if self.t.can_reboot:
                        self.do_boot()
                    else:
                        self.area("boot")["skipped"] = "target cannot be rebooted by the bench"
                elif area == "perf":
                    self.do_perf()
                elif area == "update":
                    self.do_update()
                else:
                    log(f"unknown area {area} - skipped")
                self.area(area)["_area_seconds"] = round(time.time() - t0, 1)
                self.save()
        except HarnessError as ex:
            self.doc["aborted"] = str(ex)
            log(f"ABORTED: {ex}")
        self.doc["finished"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        self.save()
        md = report_mod.render(self.doc)
        (self.out / "report.md").write_text(md, encoding="utf-8", newline="\n")
        log(f"wrote {self.out / 'results.json'} and {self.out / 'report.md'}")
        if self.doc.get("aborted"):
            raise SystemExit(3)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="vm:NAME | ssh:USER@HOST[:PORT] | local")
    ap.add_argument("--ssh-key", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--areas", default="all", help="comma list of " + ",".join(ALL_AREAS) + " or 'all'")
    ap.add_argument("--modes", default="protected,general")
    ap.add_argument("--boot-cycles", type=int, default=5)
    ap.add_argument("--cold-boots", action="store_true", help="make the first boot of each mode a power cycle (VM)")
    ap.add_argument("--runs", type=int, default=3, help="perf runs per mode, each in a fresh boot")
    ap.add_argument("--perf-modes", default="", help="modes for the perf area only (default: --modes), e.g. "
                    "protected,general,diag-protected-lazy to attribute the iommu.strict cost (lab diagnostic entry "
                    "from bench/guest/add-diag-entry.sh)")
    ap.add_argument("--settle", type=int, default=30, help="idle seconds after boot before memory snapshot")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--soak-seconds", type=int, default=600)
    ap.add_argument("--latency-runs", type=int, default=3, help="frame-time capture repetitions per mode")
    ap.add_argument("--net-peer", default="", help="HOST:PORT running `netperf.py server` (physical targets)")
    ap.add_argument("--vkd3d-proton", default="", help="dir ON THE TARGET with VKD3D-Proton x64 DLLs")
    ap.add_argument("--dxvk", default="", help="dir ON THE TARGET with upstream DXVK x64 DLLs")
    ap.add_argument("--perf-tests", default="", help="perf_suite.py test groups, e.g. io,net (default: all)")
    ap.add_argument("--io-dir", default="", help="directory ON THE TARGET for the fio file (e.g. a scratch disk from "
                    "bench/lab-scratch-disk.sh)")
    ap.add_argument("--io-size", default="", help="fio file size (default 1G)")
    ap.add_argument("--quick", action="store_true", help="short durations: smoke-test the harness itself")
    a = ap.parse_args()
    Bench(a).run()


if __name__ == "__main__":
    main()
