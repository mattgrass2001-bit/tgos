"""A simulated PC (tests/softpc.py) whose initrd measured words into PCR 11, and what every reader says about its result.

`python3 -I measuring_pc.py run STATE.json ...` is softpc.py's entry point with one addition: systemd's log of PCR 11 is the simulated
PC's own. softpc.py leaves `systemd_log.LOG_PATH` alone, so its programs would read the log of the machine that runs the tests."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

if __name__ == "__main__":                              # started with -I: neither this folder nor PYTHONPATH is searched
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import softpc  # noqa: E402

RELEASE = "0.1.8"                                       # the release of the vector that every PC here starts


def tree_with_a_measuring_initrd(folder: Path) -> Path:
    """TGOS's own src/ and data/, where the published initrd of RELEASE is marked as one that a lab run showed to measure its state
    (`pins_deployment`). No published release is marked yet, so without the mark no word in PCR 11 counts."""
    for part in ("src", "data"):
        shutil.copytree(softpc.ROOT / part, folder / part, ignore=shutil.ignore_patterns("__pycache__"))
    listed = folder / "data" / "reference" / "boot-files.json"
    doc = json.loads(listed.read_text())
    marked = [e for e in doc["entries"] if e["releases"] == [RELEASE]]
    assert marked, "the reference no longer lists the vector's release"
    for entry in marked:
        entry["pins_deployment"] = True
    listed.write_text(json.dumps(doc))
    return folder / "src"


class MeasuringPC(softpc.SoftPC):
    def command(self, *argv: str) -> list[str]:
        return [sys.executable, "-I", str(Path(__file__).resolve()), "run", str(self.state_file()), *argv]

    @property
    def pcr11_log(self) -> Path:
        return Path(f"{self.ima_file}.systemd-log")

    def measure(self, posture: str | None) -> None:
        """What a start leaves in PCR 11 and in systemd's log: the phases, the initrd's word about the PC's state, the deployment."""
        from test_deployment_pin import PIN, genuine_log
        words = ["enter-initrd", *([posture] if posture else []), PIN, "leave-initrd", "sysinit", "ready"]
        for word in words:
            self._tool("tpm2_pcrextend", "11:sha256=" + hashlib.sha256(word.encode()).hexdigest())
        self.pcr11_log.write_bytes(genuine_log(words))

    def verify(self, key: str, *options: str):
        """`tgos verify-result`, as a relying party runs it, on the result that this PC saved."""
        return self.tgos("verify-result", str(self.disk / "var" / "attestation" / "latest.json"), "--public-key", key, *options)


def view(pc: softpc.SoftPC, url: str, key: str) -> SimpleNamespace:
    """What the dashboard's window shows of this PC at this moment, from the files that the PC's programs wrote."""
    from tgos.dashboard import model as M
    from tgos.dashboard import simple
    run = pc.run_dir / "attest-last.json"
    m = M.build_model(M.Inputs(status=pc.snapshot(), status_source="helper", attestation=pc.latest(), local_boot_id=pc.boot_id,
                               config=M.AttestationConfig(present=True, verifier_url=url, verifier_public_key=key),
                               attest_run=json.loads(run.read_text()) if run.exists() else None, now=time.time() + pc.time_offset))
    s = simple.build(m)
    remote, = [x for x in s.notes if x.title == "The remote check of this PC"]
    return SimpleNamespace(model=m, attestation=m.attestation, simple=s, remote=remote,
                           memory=next(x for x in s.parts if x.title == "Memory protection"),
                           notes={x.title: x for x in s.notes})


if __name__ == "__main__":
    doc = json.loads(Path(sys.argv[2]).read_text())
    sys.path.insert(0, doc["src"])
    if "ima" in doc:
        from tgos.eventlog import systemd_log
        systemd_log.LOG_PATH = Path(doc["ima"] + ".systemd-log")
    sys.exit(softpc._run(Path(sys.argv[2]), sys.argv[3:]))
