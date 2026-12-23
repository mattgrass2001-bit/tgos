"""The VM security suite's case functions (tests/system/securitysuite/cases.py) without a VM.

`context` is a `cases.Ctx` without a lab: a test gives it the guest's answers. `on_soft_pc` is one whose guest is the PC of softpc.py: what a case copies to the
guest lands in a folder, and `tamper` starts the suite's own tamper agent (lab/suite/guest/tamper_agent.py) as a process there, with a software TPM and tpm2-tools.

`python3 -I softsuite.py STATE.json SCENARIO ...` is that process.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / "lab" / "suite" / "guest" / "tamper_agent.py"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "system")]
NO_SSH = (255, "", "ssh: connect to host 127.0.0.1 port 2222: Connection refused")


def context(out: Path, pubkey: str):
    from securitysuite import cases
    c = cases.Ctx.__new__(cases.Ctx)
    c.repo, c.out, c.pubkey, c.guest_verifier, c.krel = ROOT, out, pubkey, "http://10.0.2.2:8080", "7.3.9"
    c.phase, c.phase_obs, c.phase_problems, c.phase_evidence, c.phase_measured, c.shared = None, {}, [], [], {}, {}
    c.target = SimpleNamespace(tgos="tgos", pythonpath="", protected_cmdline=lambda: "lockdown=integrity tgos.mode=protected")
    c.lab = SimpleNamespace(put=lambda *a: None, ssh=lambda *a, **k: NO_SSH, sudo=lambda *a, **k: NO_SSH, running=lambda: True)
    (out / "results").mkdir(parents=True)
    return c


def on_soft_pc(out: Path, pc, verifier, protected: str):
    """`protected`: the kernel command line that the attacks pretend to have started with."""
    from securitysuite import cases
    c, guest = context(out, verifier.key), out / "guest"
    c.guest_verifier = verifier.url
    c.target.protected_cmdline = lambda: protected

    def put(data: bytes, path: str, mode: str = "") -> None:
        p = guest / path.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def tamper(scenario: str, *args: str) -> dict:
        args = [str(guest) + a if a.startswith(cases.GUEST_DIR) else a for a in args]
        p = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), str(pc.state_file()), scenario, "--verifier", c.guest_verifier,
                            "--out", str(guest) + cases.GUEST_OUT, *args], capture_output=True, text=True, timeout=120)
        return json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"harness_error": p.stderr[-800:], "steps": []}

    c.lab.put, c.tamper, c.guest = put, tamper, Path(str(guest) + cases.GUEST_OUT)
    for f in ("ak.pub", "ak.priv", "ek.pub", "ek-rsa-cert.der"):                        # as setup_guest does
        put((ROOT / "tests" / "vectors" / "fc45-uki" / f).read_bytes(), f"{cases.GUEST_DIR}/foreign/{f}")
    return c


def main(state: str, *argv: str) -> int:
    os.environ["TGOS_STATE"] = json.loads(Path(state).read_text())["tgos_state"]        # before the imports: the agent reads it once, and would otherwise use this machine's own folder
    import softpc
    from tgos import cli
    spec = importlib.util.spec_from_file_location("tamper_agent", AGENT)
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    sys.argv = [str(AGENT), *argv]
    cli.main = lambda _: agent.main()                                                   # softpc prepares the PC, and then starts this instead of `tgos`
    return softpc._run(Path(state), ["tgos"]) or 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
