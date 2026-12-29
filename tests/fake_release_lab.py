"""A release lab without VMs, for tests about WHICH build a release run gives credit to.

The scripts that decide are the repository's own and run whole: lab/release-all.sh, lab/release-test.sh, lab/release_judge.py and tools/tested-images.py.
Everything that they start is a stand-in (podman, skopeo, the VM scripts, the build, the installer). The stand-ins keep what the real things keep: which image lies in the
storage, which one the lab registry serves, which one the VM and each of its snapshots run. What they print are the logs of 0.1.10's release run (evidence/M5/0.1.10),
with the digests of the image that stands there now. So a log names the build that it was made with, as a real one does. UNIT: nothing boots."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VER, OLD = "0.1.10", "0.1.9"
PUBLISHED = "sha256:" + "ab12" * 16                              # OLD's images, as release/tested-images.json names them
EDITIONS = ("tgos", "tgos-nvidia")
SCRIPTS = ("image-update-test.sh", "vm-ssh.sh", "vm-snapshot.sh", "vm-start.sh", "vm-stop.sh", "image-runtime-checks.sh", "suite/run-suite.sh", "image-leave-test.sh", "image-nvidia-test.sh",
           "record-deployments.sh", "image-iso.sh", "image-install-test.sh", "proton-test.sh", "dashboard-shots.sh", "release-build.sh")

SILENT = ("sleep", "vm-start.sh", "vm-stop.sh")


def sha(*words: str) -> str:
    return hashlib.sha256(" ".join(words).encode()).hexdigest()


def image(build: str, edition: str) -> str:
    """The image id of one edition of a build. Two builds of one version differ only here. "A+B": the desktop image is bit for bit A's, the NVIDIA image is B's."""
    return sha("image", build.split("+")[EDITIONS.index(edition)] if "+" in build else build, edition)


def registry_digest(image_id: str) -> str:
    return sha("registry manifest", image_id)


def published_digest(image_id: str) -> str:
    """The digest that GitHub's build has to arrive at (release/tested-images.json)."""
    return sha("oci manifest", image_id)


def with_states(doc: dict) -> dict:
    """A record of the security suite with the state of each phase's start, which the suite writes since D-485. The phases of 0.1.2 to 0.1.10 had these: evidence/M6/*/phases/*/precondition.txt."""
    for t in doc["tests"]:
        off = t.get("phase") == "sb-off"
        t.setdefault("precondition_observed", {}).update({"system_state": "degraded" if off else "running", "failed_units": "systemd-modules-load.service" if off else ""})
    return doc


def nvidia_update_log(one: str, published: str) -> str:
    """The log of the stage nvidia-update, put together from 0.1.10's log of the stage nvidia: the same facts after each of three starts. No release run has written one yet."""
    facts = one[one.index("new boot reached ssh"):].replace("=================== [", "# [")
    before = facts.replace(VER, OLD).replace(re.search(r"^booted\s+\S+ \S+ (\S+)", facts, re.M)[1], published[:19])
    steps = ((f"bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos-nvidia:{OLD}", "rc=0\n"), (f"reboot into the NVIDIA image of {OLD}", before),
             (f"bootc switch --enforce-container-sigpolicy registry.tgos.lab:5000/tgos-nvidia:{VER}", "rc=0\n"), (f"reboot into the NVIDIA image of {VER}", facts),
             (f"bootc rollback (the NVIDIA image of {OLD} becomes the default)", "Next boot: rollback deployment\nrc=0\n"), (f"reboot: back on the NVIDIA image of {OLD}", before))
    return "".join(f"\n=================== [10:0{n}:00Z] {title}\n{body}" for n, (title, body) in enumerate(steps, 1))


class FakeLab:
    def __init__(self, source: Path, tmp: Path):
        self.repo, self.root, self.bin = tmp / "repo", tmp / "lab", tmp / "bin"
        for f in ("lab/lib.sh", "lab/release-all.sh", "lab/release-test.sh", "lab/release_judge.py", "tools/tested-images.py", "data/update-source.json"):
            (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / f, self.repo / f)
        for key in json.loads((source / "data/update-source.json").read_text())["keys"]:
            to = self.repo / "image/files" / key.lstrip("/")
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / "image/files" / key.lstrip("/"), to)
        (self.repo / "src/tgos").mkdir(parents=True)
        (self.repo / "src/tgos/__init__.py").write_text(f'__version__ = "{VER}"\n')
        (self.repo / "release").mkdir()
        (self.repo / "release/tested-images.json").write_text(json.dumps({OLD: {n: PUBLISHED for n in EDITIONS} | {"keys": ["/etc/pki/containers/tgos.pub"]}}))
        self.bin.mkdir()
        for name, path in [*((s, self.repo / "lab" / s) for s in SCRIPTS), *((c, self.bin / c) for c in ("podman", "skopeo", "curl", "date", "sleep"))]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\n" + ("" if name in SILENT else f"exec '{sys.executable}' -I -S '{Path(__file__).resolve()}' '{name}' \"$@\"\n"))
            path.chmod(0o755)
        (self.root / "world").mkdir(parents=True)
        (self.root / "build/logs").mkdir(parents=True)
        (self.root / "images/tgos").mkdir(parents=True)
        for vm in ("tgos-dev", "tgos-iso", "tgos-second"):
            (self.root / "vms" / vm / "snapshots").mkdir(parents=True)
            (self.root / "vms" / vm / "vm.conf").write_text("SSH_PORT=1\n")
            self.say(f"snap-{vm}-m6-protected-{OLD}", f"tgos {sha('image', OLD)}")
        (self.root / "world/clock").write_text("2026-12-23T00:00:00+00:00")
        frozen = self.root / f"snap/release-{VER}/lab/verifier-start.sh"
        frozen.parent.mkdir(parents=True)
        frozen.write_text("#!/bin/sh\n")
        self.env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "LAB_ROOT": str(self.root), "FAKE_REPO": str(self.repo), "FAKE_SOURCE": str(source), "HOME": str(tmp)}
        self.m4, self.m5 = self.repo / "evidence/M4" / VER, self.repo / "evidence/M5" / VER

    def say(self, name: str, what: str) -> None:
        (self.root / "world" / name).write_text(what)

    def script(self, name: str, *words: str, build: str = "", breaks: str = "", builds_during: str = "") -> subprocess.CompletedProcess:
        """Runs one of the repository's scripts. build: what step 1 would build now. breaks: a stage or step that finds a fault. builds_during: the script during which the build is
        made, by somebody else in the same lab."""
        env = {**self.env, "FAKE_BUILD": build, "FAKE_BREAKS": breaks, "FAKE_DURING": builds_during}
        return subprocess.run(["bash", str(self.repo / "lab" / name), *words], capture_output=True, text=True, timeout=300, env=env)

    def judge(self, *words) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(self.repo / "lab/release_judge.py"), *map(str, words)], capture_output=True, text=True, timeout=60)

    def judged_stages(self) -> tuple[int, dict[str, bool]]:
        """The judge asked again, on the records as they lie there: exit status, and each stage with whether all of its facts passed."""
        r = self.judge("stages", self.m5 / "summary.txt", "--to", VER, "--build", self.m4 / "release.txt")
        stages: dict[str, bool] = {}
        for word, stage in re.findall(r"^(PASS|FAIL)  stage ([\w-]+)", r.stdout, re.M):
            stages[stage] = stages.get(stage, True) and word == "PASS"
        return r.returncode, stages

    def recorded(self) -> dict[str, str]:
        """release/tested-images.json: what GitHub may sign as this version."""
        f = self.repo / "release/tested-images.json"
        entry = json.loads(f.read_text()).get(VER, {}) if f.exists() else {}
        return {n: entry[n] for n in EDITIONS if n in entry}


def digests(build: str) -> dict[str, str]:
    return {n: "sha256:" + published_digest(image(build, n)) for n in EDITIONS}


# --- the stand-ins ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def stand_in(name: str, a: list[str]) -> int:
    root, repo, source = (Path(os.environ[k]) for k in ("LAB_ROOT", "FAKE_REPO", "FAKE_SOURCE"))
    world, breaks = root / "world", os.environ.get("FAKE_BREAKS", "").split()
    logs, built = source / "evidence/M5" / VER, (source / "evidence/M4" / VER / "release.txt").read_text()
    get = lambda n: (world / n).read_text() if (world / n).exists() else ""
    put = lambda n, text: (world / n).write_text(text)
    out = lambda text: sys.stdout.write(text if text.endswith("\n") else text + "\n")

    def now() -> str:
        t = dt.datetime.fromisoformat(get("clock")) + dt.timedelta(minutes=1)
        put("clock", t.isoformat())
        return t.isoformat()

    def log(text: str) -> str:
        """A recorded log, as the image that the VM runs or the registry serves now would have written it."""
        for n, digest in re.findall(r"localhost/([\w-]+):\S+ id \w+ registry sha256:(\w+)", built):
            for size in (64, 12):
                text = text.replace(digest[:size], registry_digest(get(f"registry-{n}"))[:size])
        return text

    if name == "date":
        out(now() if a == ["-Is"] else "00:00:00")
    elif name == "curl":
        out(json.dumps({"public_key": "k", "version": VER}))
    elif name == "podman" and a[:2] == ["image", "inspect"]:
        out(get("storage-" + a[2].removeprefix("localhost/").split(":")[0]))
    elif name == "skopeo" and a[0] == "inspect":
        out(json.dumps({"config": {"digest": "sha256:" + get("registry-" + a[-1].rsplit("/", 1)[1].split(":")[0])}}))
    elif name == "skopeo" and a[0] == "copy":
        n = a[-2].split("localhost/")[1].split(":")[0]
        folder = Path(a[-1].removeprefix("oci:").rsplit(":", 1)[0])
        folder.mkdir()
        (folder / "index.json").write_text(json.dumps({"manifests": [{"digest": "sha256:" + published_digest(get(f"storage-{n}"))}]}))
    elif name == "release-build.sh":                                 # what the real one leaves: both editions in the storage and in the registry, and its record at the end
        ids = {n: image(os.environ["FAKE_BUILD"], n) for n in EDITIONS}
        for n, i in ids.items():
            put(f"storage-{n}", i)
            put(f"registry-{n}", i)
        ev = repo / "evidence/M4" / VER
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "helper.txt").write_text(f"# The helper ujust tgos-updates of localhost/tgos:{VER} (id {ids['tgos'][:12]}) against the real bootc, ostree and rpm-ostree daemon\nRESULT: PASS (1 facts)\n")
        text = re.sub(r"(?<=release build, )\S+", now(), built, count=1)
        for n in EDITIONS:
            text = re.sub(rf"(localhost/{n}:\S+ id )\w+( registry sha256:)\w+", rf"\g<1>{ids[n]}\g<2>{registry_digest(ids[n])}", text)
        (ev / "release.txt").write_text(text)
    elif name == "vm-snapshot.sh":
        vm, what, snap = a
        if what == "create":
            put(f"snap-{vm}-{snap}", get(f"runs-{vm}"))
            (root / "vms" / vm / "snapshots" / snap).mkdir(exist_ok=True)
        elif what == "revert":
            put(f"runs-{vm}", get(f"snap-{vm}-{snap}"))
        else:
            (root / "vms" / vm / "snapshots" / snap).rmdir()
    elif name == "vm-ssh.sh":
        vm, command = a[0], " ".join(a[1:])
        if "bootc status --format=json" in command:
            v = OLD if get(f"runs-{vm}").endswith(sha("image", OLD)) else VER
            out(json.dumps({"status": {"booted": {"image": {"version": f"45.20261221-tgos.{v}"}}}}))
        elif "echo \"uptime:" in command:
            out("uptime: 300")
        elif "echo \"system state:" in command:
            units = (["nvidia-cdi-refresh.path", "nvidia-cdi-refresh.service"] if "nvidia" in get(f"runs-{vm}") else []) + (["some.service"] if "service" in breaks or "general" in breaks and get(f"boots-{vm}") == "general" else [])
            out(f"system state: {'degraded' if units else 'running'}\n--- failed units: {' '.join(units) or 'none'}")
        elif "end of the services:" in command:
            out((logs / "restarts.txt").read_text() + "end of the services: exit 0")
        elif "is-system-running" in command:
            out("running")
        elif "tgos mode general --reboot" in command:
            put(f"boots-{vm}", "general")
        elif "boot_id" in command:
            out("the start in " + (get(f"boots-{vm}") or "protected"))
        elif "grep -qw tgos.mode=general" in command:
            return 0 if get(f"boots-{vm}") == "general" else 1
    elif name == "image-update-test.sh":
        text, vm = (logs / f"update-{OLD}-to-{VER}.txt").read_text(), os.environ.get("VM", "tgos-dev")
        cut = [text.index(t) for t in ("=================== ", " before the update", " bootc rollback")]
        cut[1:] = [text.rindex("=================== ", 0, c) for c in cut[1:]]
        what = a[0]
        if what in ("update", "rollback"):
            put(f"runs-{vm}", "tgos " + get("registry-tgos"))
        part = {"negative": text[cut[0]:cut[1]], "update": text[cut[1]:cut[2]], "rollback": text[cut[2]:], "fallback": (logs / "fallback.txt").read_text()}.get(what, "")
        out(log(part if what not in breaks else part.replace("met_on_virtual_tpm", "not_met")))
    elif name == "image-runtime-checks.sh":
        return 1 if "runtime" in breaks else 0
    elif name == "suite/run-suite.sh":
        folder = Path(a[a.index("--out") + 1])
        folder.mkdir(parents=True)
        doc = json.loads((source / f"evidence/M6/tgos-dev-{VER}/security-report.json").read_text())
        if "suite" in breaks:
            next(t for t in doc["tests"] if t["id"] == "N-08a")["outcome"] = "FAIL"
        (folder / "security-report.json").write_text(json.dumps(with_states(doc)))
    elif name == "image-leave-test.sh":
        out(log((logs / "leave.txt").read_text()) if a[0] == "leave" else "")
    elif name == "image-nvidia-test.sh":
        update, vm = a[0] == "update", a[3 if a[0] == "update" else 1]
        put(f"runs-{vm}", f"tgos {sha('image', OLD)}" if update else "tgos-nvidia " + get("registry-tgos-nvidia"))
        one = (logs / "nvidia-open.txt").read_text() + "--- update rule: in force\n"
        out("the switch failed" if ("nvidia-update" if update else "nvidia") in breaks else log(nvidia_update_log(one, PUBLISHED) if update else one))
    elif name == "record-deployments.sh":
        edition, i = get(f"runs-{a[0]}").split()
        Path(a[1]).parent.mkdir(parents=True, exist_ok=True)
        Path(a[1]).write_text(json.dumps([{"deployment": sha("commit", i) + ".0", "booted": True, "image": edition, "tgos_version": VER, "build_id": "release",
                                           "cfs_sha256": sha("cfs", i), "problem": ""}]))
    elif name == "image-iso.sh":
        if "iso" in breaks:
            return 1
        (root / f"images/tgos/tgos-45.20261221-tgos.{VER}-x86_64-LAB-unattended.iso").write_text(get("storage-tgos"))
    elif name == "image-install-test.sh":
        ev = Path(os.environ["EV"])
        ev.mkdir(parents=True, exist_ok=True)
        inside, recorded = Path(a[0]).read_text(), json.loads((source / "release/tested-images.json").read_text())[VER]["tgos"].removeprefix("sha256:")
        for f in ("tgos-iso-status.json", "tgos-iso-attest.json", "tgos-iso-install.txt"):
            up = f"system state: {'degraded' if 'service' in breaks else 'running'}\n--- failed units: {'some.service' if 'service' in breaks else 'none'}\n" if f.endswith(".txt") else ""      # since D-485
            (ev / f).write_text(up * 2 + (logs / "iso" / f).read_text().replace(recorded, published_digest(inside)))
        put("runs-tgos-iso", "tgos " + inside)
        put("boots-tgos-iso", "protected")
        return stand_in("record-deployments.sh", ["tgos-iso", str(ev / "deployments.json")])
    elif name == "proton-test.sh":
        mode, folder = get(f"boots-{a[0]}"), Path(a[1])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{mode}.json").write_text(json.dumps({"ok": True, "mode": mode}))
        out("ok")
    elif name == "dashboard-shots.sh":
        Path(a[1]).mkdir(parents=True)
        for n in range(24):
            (Path(a[1]) / f"{n}.png").write_text("")
    if name == os.environ.get("FAKE_DURING"):
        os.environ["FAKE_DURING"] = ""
        return stand_in("release-build.sh", [])
    return 0


if __name__ == "__main__":
    sys.exit(stand_in(sys.argv[1], sys.argv[2:]))
