"""A PC without a VM for lab/github-dev-test.sh, which runs whole: its commands run here, with stand-ins for the PC's programs, and `ujust tgos-updates` is the repository's own recipe.
The stand-ins keep what the real ones keep: the versions on the disk with their order, which one runs, which key each of them trusts, and which key signed what the registry gives. UNIT:
nothing boots, and no signature is judged; the words of the refusal are bootc's (evidence/M5/0.1.10/github-update.txt)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OLD, VER = "0.1.10", re.search(r'__version__ = "(.*)"', (REPO / "src/tgos/__init__.py").read_text())[1]
DIGESTS = {"stable": "sha256:" + "1a" * 32, "latest": "sha256:" + "2b" * 32}
IN_THE_PC = ("/etc/os-release", "/etc/pki/containers", "/boot/loader/entries", "/proc/cmdline", "/proc/sys/kernel/random/boot_id", "/usr/lib/bootc/kargs.d", "/usr/share/tgos/image-info.json",
             "/usr/lib/tgos/data/update-source.json", "/usr/libexec/tgos")
SHELL = {"sleep": "exit 0", "journalctl": "exit 0", "systemd-analyze": "echo Startup finished", "sudo": 'exec "$@"', "tgos": "exit 3", "vm-start.sh": "echo ssh is up", "vm-stop.sh": "echo stopped",
         "systemctl": 'case "$*" in is-active*) echo active;; is-system-running*) echo running;; reboot) exec restart;; esac'}


class DeveloperPc:
    def __init__(self, tmp: Path, keys: str = "first", breaks: str = ""):
        """KEYS: "first" (the build trusts what 0.1.10 trusts) or "new". BREAKS: what goes wrong in the build, see `switch`."""
        self.tmp, self.repo, self.env = tmp, tmp / "repo", {**os.environ, "FAKE_PC": str(tmp), "FAKE_KEYS": keys, "FAKE_BREAKS": breaks, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}",
                                                            "LAB_ROOT": str(tmp / "lab")}
        for f in ("lab/lib.sh", "lab/github-dev-test.sh", "data/update-source.json", "src/tgos/__init__.py"):
            (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / f, self.repo / f)
        (tmp / "bin").mkdir()
        for name in (*SHELL, "vm-ssh.sh", "skopeo", "ujust", "ostree", "rpm-ostree", "pkexec", "restart"):
            path = (self.repo / "lab" if name.endswith(".sh") else tmp / "bin") / name
            path.write_text(f"#!/bin/bash\n{SHELL.get(name) or f'exec {sys.executable} -I {__file__} {name}' + ' "$@"'}\n")
            path.chmod(0o755)
        with_pc(tmp, lambda pc: pc.update(boots=0, once=None, deployments=[version("stable")]))
        start(tmp, 0, "first")

    def run(self) -> tuple[int, str]:
        r = subprocess.run([self.repo / "lab/github-dev-test.sh", "tgos-dev", OLD], env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=100)
        return r.returncode, r.stdout + r.stderr


def version(tag: str) -> dict:
    number, repo = (VER, "tgos-dev") if tag == "latest" else (OLD, "tgos")
    return {"version": f"45.20261221-tgos.{number}", "checksum": DIGESTS[tag][7:], "booted": False, "staged": False, "pinned": False, "container-image-reference-digest": DIGESTS[tag],
            "container-image-reference": f"ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/{repo}:{tag}"}


def with_pc(tmp: Path, change=lambda pc: None) -> dict:
    f = tmp / "pc.json"
    pc = json.loads(f.read_text()) if f.exists() else {}
    change(pc)
    f.write_text(json.dumps(pc))
    return pc


def start(tmp: Path, n: int, keys: str) -> None:
    """The entry N of the boot menu starts: what the disk then has, and the files of that version."""
    def change(pc):
        for i, d in enumerate(pc["deployments"]):
            d.update(booted=i == n, staged=False)
        pc.update(boots=pc["boots"] + 1, once=None)
    pc = with_pc(tmp, change)
    dev = "tgos-dev:" in pc["deployments"][n]["container-image-reference"]
    source = json.loads((REPO / "data/update-source.json").read_text())
    source["dev"] = {k: v for k, v in source["dev"].items() if k != "keys"} | ({"keys": ["/etc/pki/containers/tgos-dev.pub"]} if dev and keys == "new" else {})
    name = lambda d: f"TGOS {VER} pre-release (Bazzite-based)" if "tgos-dev:" in d["container-image-reference"] else "TGOS (Bazzite-based)"
    build = f'TGOS {VER} dev-g0123abc on Bazzite Stable (F45.20261221)' if dev else f'TGOS {OLD} release on Bazzite Stable (F45.20261221)'
    for path, text in {"/etc/os-release": f'PRETTY_NAME="{name(pc["deployments"][n])}"\nBUILD_ID="{build}"\n', "/etc/pki/containers/tgos-updates.pub": f"{keys if dev else 'first'} key\n",
                       "/proc/cmdline": "a=1 b\n", "/proc/sys/kernel/random/boot_id": f"start {pc['boots']}\n", "/usr/lib/bootc/kargs.d/10-tgos-protected.toml": 'kargs = ["a=1", "b"]\n',
                       "/usr/share/tgos/image-info.json": json.dumps({"variant": "desktop", "tgos_version": VER if dev else OLD}), "/usr/lib/tgos/data/update-source.json": json.dumps(source),
                       "/usr/libexec/tgos/tgos-failed-updates": f"#!/bin/sh\necho 'Running: TGOS {VER} pre-release (build {DIGESTS['latest'][7:19]})'\n"}.items():
        (tmp / "pc" / path[1:]).parent.mkdir(parents=True, exist_ok=True)
        (tmp / "pc" / path[1:]).write_text(text)
    (tmp / "pc/usr/libexec/tgos/tgos-failed-updates").chmod(0o755)
    shutil.rmtree(tmp / "pc/boot/loader/entries", ignore_errors=True)
    (tmp / "pc/boot/loader/entries").mkdir(parents=True)
    for i, d in enumerate(pc["deployments"]):
        (tmp / f"pc/boot/loader/entries/ostree-{i}.conf").write_text(f"title {name(d)} (ostree:{i})\n")


def switch(tmp: Path, address: str, breaks: str) -> int:
    """`bootc switch`. BREAKS: "takes" (a build with new keys takes 0.1.10 all the same), "network" (another reason than the signature), "loads" (the refused version starts next all the same),
    "unpins" (the older version is not kept anymore after the refusal)."""
    tag = address.rsplit(":", 1)[1]
    refused = "new key" in (tmp / "pc/etc/pki/containers/tgos-updates.pub").read_text() and tag == "stable" and breaks != "takes"
    if not refused or breaks == "loads":
        with_pc(tmp, lambda pc: pc["deployments"].insert(0, version(tag) | {"staged": True}))
    if refused and breaks == "unpins":
        with_pc(tmp, lambda pc: pc["deployments"][-1].update(pinned=False))
    if refused:
        print("error: Switching: Switching (ostree): Preparing import: Fetching manifest: failed to invoke method OpenImage: " + (
            "pinging container registry ghcr.io: dial tcp: lookup ghcr.io: no such host" if breaks == "network" else
            "cryptographic signature verification failed: invalid signature when validating ASN.1 encoded signature"), file=sys.stderr)
    return int(refused)


def inside(tmp: Path, text: str) -> str:
    for path in IN_THE_PC:
        text = text.replace(path, f"{tmp}/pc{path}")
    return text


def stand_in(name: str, a: list[str]) -> int:
    tmp, keys, breaks = Path(os.environ["FAKE_PC"]), os.environ["FAKE_KEYS"], os.environ["FAKE_BREAKS"]
    if name == "vm-ssh.sh" and (menu := re.fullmatch(r"sudo python3 -I - (\d)", a[1])):            # the entry of the boot menu for the next start only, as in tgos.mode's grubenv
        with_pc(tmp, lambda pc: pc.update(once=int(menu[1])))
        print(f"chosen: the entry of ostree:{menu[1]}, for the next start only")
    elif name == "vm-ssh.sh":
        return subprocess.run(["bash", "-c", inside(tmp, " ".join(a[1:]))]).returncode
    elif name == "skopeo":
        labels = {"org.opencontainers.image.version": f"45.20261221-tgos.{VER}", "org.opencontainers.image.revision": "dev-g0123abc"}
        print(DIGESTS["latest"] if "--format" in a else json.dumps({"Digest": DIGESTS["latest"], "Labels": labels}))
    elif name == "ujust":
        recipe = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
        recipe = "\n".join(line.removeprefix("    ") for line in recipe.replace("{{ WHAT }}", " ".join(a[1:])).splitlines())
        return subprocess.run(["bash", "-c", inside(tmp, recipe)]).returncode
    elif name == "rpm-ostree":
        print(json.dumps({"deployments": with_pc(tmp)["deployments"], "transaction": None}))
    elif name == "ostree":
        with_pc(tmp, lambda pc: pc["deployments"][int(a[-1])].update(pinned=True))
    elif name == "pkexec" and a[-1] == "put-first":
        with_pc(tmp, lambda pc: pc["deployments"].sort(key=lambda d: not d["booted"]))
    elif name == "pkexec":
        return switch(tmp, a[-1], breaks)
    elif name == "restart":
        pc = with_pc(tmp)
        if pc["deployments"][0]["staged"]:                                                          # the loaded version, the one that ran and the pinned ones stay
            with_pc(tmp, lambda pc: pc.update(deployments=[d for d in pc["deployments"] if d["staged"] or d["booted"] or d["pinned"]]))
        start(tmp, pc["once"] or 0, keys)
    return 0


if __name__ == "__main__":
    sys.exit(stand_in(sys.argv[1], sys.argv[2:]))
