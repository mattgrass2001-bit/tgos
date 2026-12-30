"""A whole attesting PC out of real programs, for the edge cases of the release criteria (docs/release-criteria-0.9.md).

What is real: a software TPM (swtpm) with an endorsement certificate from a CA made for the test, tpm2-tools, `tgos attest`, `tgos
status`, the dashboard's root helper and `tgos verifier` as separate processes, their HTTP exchange, their files. What stands in: the
firmware, GRUB and the kernel. A start of the PC resets the software TPM and extends its PCRs with the digests of a genuine event log and
IMA list of TGOS 0.1.8 (tests/vectors), so the quote that this TPM signs is over the PCRs of a genuine boot. The kernel's runtime state
is a stated good one, as in tests/test_policy_honesty.py. No kernel driver sits between tpm2-tools and the TPM: a wrapper in PATH frees
the TPM's object slots after each command, which the driver's resource manager (/dev/tpmrm0) does on a PC.

`python3 -I softpc.py run STATE.json ...` is the entry point of every simulated program (the agent, the status, the helper, the
verifier): it points the collectors at the PC's files, moves that process's clock, and calls tgos.cli or the helper. The judge's day is TODAY,
as in conftest.py: 0.1.8's own report of its IOMMU counts only until 2027-01-21 (D-331), and no result may depend on the day of the run.
"""
from __future__ import annotations

import contextlib
import datetime
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
VEC = ROOT / "tests" / "vectors"
TODAY = "2026-12-23"
PROGRAMS = ("swtpm", "swtpm_setup", "swtpm_localca", "tpm2_quote", "tpm2_pcrextend", "tpm2_flushcontext")
TOOLS = ("tpm2_createek", "tpm2_createak", "tpm2_load", "tpm2_nvread", "tpm2_getcap", "tpm2_startauthsession", "tpm2_policysecret",
         "tpm2_flushcontext", "tpm2_activatecredential", "tpm2_quote", "tpm2_readclock", "tpm2_getekcertificate", "tpm2_import",
         "tpm2_certify")


def missing_programs() -> list[str]:
    return [p for p in PROGRAMS if shutil.which(p) is None]


def hold_port(port: int = 0) -> socket.socket:
    """A port of this machine for one test. A server of the test can listen there; while none does, a client is refused, and no other test that runs beside it gets the port."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    return s


class Maker:
    """A TPM maker: the CA that signs the software TPMs' endorsement certificates."""

    def __init__(self, base: Path):
        self.dir = base
        base.mkdir(parents=True)
        (base / "localca.conf").write_text(f"statedir = {base}\nsigningkey = {base}/signkey.pem\nissuercert = {base}/issuercert.pem\n"
                                           f"certserial = {base}/certserial\n")
        (base / "options").write_text("--platform-manufacturer Test\n--platform-version 1\n--platform-model Test\n")
        (base / "setup.conf").write_text(f"create_certs_tool = {shutil.which('swtpm_localca')}\ncreate_certs_tool_config = "
                                         f"{base}/localca.conf\ncreate_certs_tool_options = {base}/options\nactive_pcr_banks = sha256\n")
        self.make(base / "first")                       # the CA's own files come into being with its first certificate

    def make(self, tpm: Path) -> None:
        tpm.mkdir()
        subprocess.run(["swtpm_setup", "--tpm2", "--tpmstate", str(tpm), "--create-ek-cert", "--config", str(self.dir / "setup.conf"),
                        "--overwrite"], check=True, capture_output=True, timeout=60)

    @property
    def root(self) -> Path:
        return self.dir / "swtpm-localca-rootca-cert.pem"

    @property
    def issuer(self) -> Path:
        return self.dir / "issuercert.pem"


class SoftPC:
    def __init__(self, base: Path, maker: Maker, vector: str = "tgos-0.1.8-protected"):
        self.base, self.maker, self.vector = base, maker, vector
        self.disk = base / "disk"                       # what a disk clone copies: /var/lib/tgos and /etc/tgos
        self.run_dir = base / "run"                     # /run: gone at every start
        self.proc: subprocess.Popen | None = None
        self.runtime: dict = {}                         # changes to the good runtime state
        self.time_offset = 0.0                          # seconds this PC's clock is off
        self.mok: Path | None = None                    # another directory of shim's variables than the vector's
        self.src = SRC                                  # the TGOS version this PC runs
        self.today = TODAY                              # the day that its own judge goes by
        base.mkdir(parents=True)
        (self.disk / "var").mkdir(parents=True)
        self.new_tpm()

    # --- the TPM ------------------------------------------------------------------------------------------------------
    def new_tpm(self) -> None:
        """A TPM fresh from the maker, with its own endorsement seed and certificate (also: another mainboard)."""
        self.power_off()
        self.tpm = self.base / f"tpm-{uuid.uuid4().hex[:8]}"
        self.maker.make(self.tpm)
        self.sock = self.tpm / "sock"

    def _tool(self, *args: str) -> str:
        return subprocess.run(args, check=True, capture_output=True, text=True, timeout=30,
                              env=dict(os.environ, TPM2TOOLS_TCTI=self.tcti)).stdout

    @property
    def tcti(self) -> str:
        return f"swtpm:path={self.sock}"

    def power_on(self, vector: str | None = None, edit=None, firmware=None) -> "SoftPC":
        """One start: the TPM is reset, and the firmware, GRUB and IMA of `vector` extend its PCRs. `edit(log bytes) -> bytes` changes
        what the PC later reports as its event log, not what was measured. `firmware(log bytes) -> bytes` changes what is measured, as
        another firmware version or setting does: the TPM, the log and IMA's boot_aggregate all follow it."""
        from tgos.eventlog import ima, tcg
        self.power_off()
        self.vector = vector or self.vector
        d = VEC / self.vector
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir)
        self.run_dir.mkdir()
        self.boot_id = str(uuid.uuid4())
        self.start_tpm()
        raw, ima_list = (d / "eventlog.bin").read_bytes(), (d / "ima.bin").read_bytes()
        if firmware:
            sys.path.insert(0, str(ROOT / "tests"))
            import test_ima_seal as seal
            raw = firmware(raw)
            ima_list = seal.ima_with_boot_aggregate(ima_list, seal.aggregate(raw))
        extend = [f"{e.pcr}:sha256={e.digests['sha256'].hex()}" for e in tcg.parse(raw).events if e.type != tcg.EV_NO_ACTION]
        extend += [f"{e.pcr}:sha256={e.extend_value('sha256').hex()}" for e in ima.parse(ima_list).entries]
        for i in range(0, len(extend), 60):
            self._tool("tpm2_pcrextend", *extend[i:i + 60])
        self.log_file, self.ima_file = self.run_dir / "eventlog.bin", self.run_dir / "ima.bin"
        self.log_file.write_bytes(edit(raw) if edit else raw)
        self.ima_file.write_bytes(ima_list)
        return self

    def start_tpm(self) -> None:
        self.sock.unlink(missing_ok=True)
        self.proc = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={self.tpm}", "--server",
                                      f"type=unixio,path={self.sock}", "--ctrl", f"type=unixio,path={self.sock}.ctrl", "--flags",
                                      "startup-clear"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(200):
            if self.sock.exists():
                return
            time.sleep(0.01)
        raise RuntimeError("swtpm did not start")

    def power_off(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc = None

    def clear_tpm(self) -> None:
        """TPM2_Clear, as the firmware's setup or Windows' `Clear-Tpm` does it: new owner hierarchy, the endorsement seed stays."""
        self._tool("tpm2_clear")

    # --- the programs -------------------------------------------------------------------------------------------------
    def config(self, url: str | None = None, key: str | None = None, extra: str = "") -> None:
        """The administrator's settings. Without root the verifier here belongs to the person who runs the tests, and the agent sends to such a one only when it is allowed to (audit L-1)."""
        conf, extra = self.disk / "attestation.conf", extra + ("ALLOW_INSECURE_HTTP=yes\n" if os.geteuid() else "")
        conf.write_text((f"VERIFIER_URL={url}\n" if url else "") + (f"VERIFIER_PUBLIC_KEY={key}\n" if key else "") + extra)

    def state_file(self) -> Path:
        tools = self.base / "tools"
        if not tools.exists():
            tools.mkdir()
            flush = shutil.which("tpm2_flushcontext")
            for name in TOOLS:              # swtpm has no resource manager as /dev/tpmrm0 is one: one program and its flush at a time
                (tools / name).write_text(f"#!/bin/sh\nexec 9>>{tools}/one-at-a-time\nflock 9\n{shutil.which(name)} \"$@\" 9>&-\nrc=$?\n"
                                          f"{flush} -t >/dev/null 2>&1 9>&-\nexit $rc\n")
                (tools / name).chmod(0o755)
        doc = {"src": str(self.src), "log": str(self.log_file), "ima": str(self.ima_file), "mok": str(self.mok or VEC / self.vector / "mok"),
               "vector": str(VEC / self.vector), "boot_id": self.boot_id, "tcti": self.tcti, "tools": str(tools), "runtime": self.runtime,
               "time_offset": self.time_offset, "tgos_state": str(self.disk / "var"), "conf": str(self.disk / "attestation.conf"),
               "run": str(self.run_dir), "today": self.today}
        path, new = self.base / "state.json", self.base / f"state-{uuid.uuid4().hex}.json"
        new.write_text(json.dumps(doc))
        new.replace(path)                   # at once: a program that was started a moment ago may be reading the file, and must never find it empty
        return path

    def command(self, *argv: str) -> list[str]:
        return [sys.executable, "-I", str(Path(__file__).resolve()), "run", str(self.state_file()), *argv]

    def tgos(self, *argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
        return subprocess.run(self.command("tgos", *argv), capture_output=True, text=True, timeout=timeout)

    def attest(self, url: str, key: str | None = None, *argv: str) -> subprocess.CompletedProcess:
        return self.tgos("attest", "--verifier", url, "--json", *(["--verifier-key", key] if key else []), *argv)

    def helper(self, *argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
        """The dashboard's root helper, as tgos-status.service (`status`) and tgos-attest.service (`attest`) start it."""
        return subprocess.run(self.command("helper", *argv), capture_output=True, text=True, timeout=timeout)

    def snapshot(self) -> dict:
        return json.loads((self.run_dir / "status.json").read_text())

    def latest(self) -> dict | None:
        p = self.disk / "var" / "attestation" / "latest.json"
        return json.loads(p.read_text()) if p.exists() else None


class SoftVerifier:
    """`tgos verifier` as a process, with a clock and a state directory of its own."""

    def __init__(self, base: Path, maker: Maker, *options: str, src: Path = SRC):
        self.base, self.maker, self.options, self.src = base, maker, options, src
        self.state = base / "state"
        self.place, self.time_offset, self.proc, self.today = hold_port(), 0.0, None, TODAY
        self.port = self.place.getsockname()[1]
        base.mkdir(parents=True, exist_ok=True)
        self.log = base / "log.txt"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "SoftVerifier":
        doc = self.base / "state.json"
        doc.write_text(json.dumps({"src": str(self.src), "time_offset": self.time_offset, "today": self.today}))
        argv = [sys.executable, "-I", str(Path(__file__).resolve()), "run", str(doc), "tgos", "verifier", "--port", str(self.port), "--state",
                str(self.state), "--trust-virtual", str(self.maker.root), "--trust-virtual-intermediate", str(self.maker.issuer),
                *self.options]
        self.proc = subprocess.Popen(argv, stdout=self.log.open("a"), stderr=subprocess.STDOUT)
        for _ in range(500):
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", self.port), timeout=1):
                return self
            if self.proc.poll() is not None:
                raise RuntimeError("the verifier ended: " + self.log.read_text()[-2000:])
            time.sleep(0.02)
        raise RuntimeError("the verifier did not start: " + self.log.read_text()[-2000:])

    def kill(self, sig: int = signal.SIGKILL) -> None:
        if self.proc is not None:
            self.proc.send_signal(sig)
            self.proc.wait()
            self.proc = None

    @property
    def key(self) -> str:
        import base64

        from cryptography.hazmat.primitives import serialization
        pub = serialization.load_pem_private_key((self.state / "verifier-ed25519.pem").read_bytes(), password=None).public_key()
        return base64.b64encode(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()

    def audit(self) -> list[dict]:
        p = self.state / "audit.jsonl"
        return [json.loads(ln) for ln in p.read_text().splitlines()] if p.exists() else []


# --- inside the simulated programs ------------------------------------------------------------------------------------
def _good_runtime(vector: Path, boot_id: str) -> dict:
    kernel, cmdline, lockdown, lsm = (vector / "runtime.txt").read_text().splitlines()[:4]
    good = {}
    if "tgos.mode=protected" in cmdline.split():
        sys.path.insert(0, str(ROOT / "tests"))
        import pm2_support
        good = pm2_support.enforcement_ok(cmdline.removeprefix("BOOT_IMAGE="), boot_id)
    return {**good, "kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": lockdown[lockdown.index("[") + 1:lockdown.index("]")],
            "lsm": lsm.split(","), "tpm_present": True, "tpm_version": 2, "eventlog_present": True, "virtualization": "kvm",
            "os_id": "bazzite", "os_version": "45", "iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6}


def _run(state: Path, argv: list[str]) -> int:
    doc = json.loads(state.read_text())
    sys.path.insert(0, doc["src"])
    if doc["time_offset"]:
        real, offset = time.time, doc["time_offset"]
        time.time = lambda: real() + offset
    with contextlib.suppress(ImportError):               # versions up to 0.1.10 have no such module
        from tgos.policy import refusal
        refusal.utc_today = lambda: datetime.date.fromisoformat(doc["today"])
    if "log" in doc:
        os.environ.update(TPM2TOOLS_TCTI=doc["tcti"], PATH=doc["tools"] + ":" + os.environ["PATH"], TGOS_STATE=doc["tgos_state"],
                          TGOS_ATTESTATION_CONF=doc["conf"])
        from tgos.agent import agent
        from tgos.eventlog import ima
        from tgos.policy.checks import RuntimeState
        from tgos.status import collectors
        vector = Path(doc["vector"])

        def runtime(root="/"):
            return RuntimeState(**{**_good_runtime(vector, doc["boot_id"]), **doc["runtime"]})

        def pcrs(bank="sha256", pcrs=range(24)):
            import yaml
            p = subprocess.run(["tpm2_pcrread", f"{bank}:" + ",".join(map(str, pcrs))], capture_output=True, timeout=30)
            vals = (yaml.safe_load(p.stdout) or {}).get(bank, {}) if p.returncode == 0 else {}
            return {int(k): int(v).to_bytes(32, "big") for k, v in vals.items()}

        collectors.EVENTLOG, collectors.MOK_DIR = doc["log"], doc["mok"]
        collectors.collect_local_measured_boot.__defaults__ = (doc["log"], doc["ima"])
        collectors.collect_runtime, collectors.read_pcrs_sysfs = runtime, pcrs
        collectors.started_by_uefi = lambda root="/": True                           # the simulated PC, not the one that runs the tests
        agent.read_ima_log.__defaults__ = (doc["ima"],)
        agent.current_boot_id = lambda: doc["boot_id"]
        ima.MEASUREMENTS = doc["ima"]
        with contextlib.suppress(ImportError):           # versions up to 0.1.8 have no such module
            from tgos.eventlog import systemd_log
            systemd_log.read.__defaults__ = tuple(doc["ima"] + ".no-systemd-log" if isinstance(v, (str, Path)) else v
                                                  for v in (systemd_log.read.__defaults__ or ()))
    if argv[0] == "tgos":
        from tgos import cli
        if "log" in doc:
            os.geteuid = lambda: 0
        return cli.main(argv[1:])
    from tgos.dashboard import helper
    read = helper._read
    helper._read = lambda path: doc["boot_id"] if path == "/proc/sys/kernel/random/boot_id" else read(path)
    os.geteuid = lambda: 0
    helper.HARDENING_RESULT = Path(doc["run"]) / "protected-hardening.json"
    files = {"status": ["--output", doc["run"] + "/status.json"],
             "attest": ["--config", doc["conf"], "--output", doc["run"] + "/status.json", "--run-record", doc["run"] + "/attest-last.json"]}
    return helper.main([argv[0 + 1], *files[argv[1]], *argv[2:]])


if __name__ == "__main__":
    if sys.argv[1:2] != ["run"]:
        sys.exit("usage: softpc.py run STATE.json tgos|helper ARGUMENT...")
    sys.exit(_run(Path(sys.argv[2]), sys.argv[3:]))
