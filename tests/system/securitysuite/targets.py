"""Target adapters: how a given OS under test selects Protected / General mode and one-shot test boot entries.

The suite itself is target-agnostic; everything distro-specific lives here:
  fedora-grubby  classic Fedora (package-based) with a cloned BLS entry "... - Protected Gaming Mode"
                 (lab/guest/add-protected-entry-grubby.sh); the stock default entry is the general boot.
                 Mode selection: grub2-reboot '<entry title>' (then reboot / power cycle).
  tgos-bootc     the TGOS bootc image (D-003): Protected Gaming Mode is the default ostree deployment
                 (kargs in /usr/lib/bootc/kargs.d), General mode is a generated GRUB entry in /boot/grub2/custom.cfg.
                 Mode selection: `tgos mode protected|general` (one-shot); the in-guest reboot uses
                 `tgos mode protected|general --reboot`, exactly what a user (or the dashboard via pkexec) runs.
One-shot "weakened" entries (extra kernel parameters for negative tests) are BLS clones of the protected entry in
/boot/loader/entries named *-tgos-suite-<tag>.conf, selected with grub2-reboot <id>; they are removed by cleanup().

Each adapter provides:
  select_next_boot(mode, extra)  make the NEXT boot use that entry (no reboot); returns what it did, plus
                                 'reboot_cmd': the in-guest command that reboots into it (used when the VM's
                                 firmware configuration does not change; otherwise the suite power-cycles the VM)
  mode_of(cmdline)               protected | general | unknown, from the running kernel's command line
  protected_cmdline()            the protected entry's kernel parameters (used by the kexec / forgery tests)
  boot_state()                   the target's own view of the boot selection (evidence)
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

from .lab import Lab, LabError

SUITE_TAG = "tgos-suite"


def quiet_tar(text: str) -> str:
    """Drop tar's per-file 'time stamp ... in the future' warnings (guest wall clock differs from the lab's)."""
    lines = text.strip().splitlines()
    keep = [l for l in lines if not (l.startswith("tar: ") and "time stamp" in l)]
    n = len(lines) - len(keep)
    return "\n".join(keep) + (f"\n({n} tar clock-skew warnings omitted)" if n else "")


@dataclass
class BlsEntry:
    path: str
    stem: str
    title: str
    options: str
    raw: str


class Target:
    name = "abstract"
    default_mode = "general"
    tgos = "sudo tgos"
    pythonpath = ""          # where the tgos package lives in the guest ("" = importable already)
    reboot = "systemctl reboot"

    def __init__(self, lab: Lab, deploy: bool = True):
        self.lab, self.deploy_enabled = lab, deploy

    # --- hooks ----------------------------------------------------------------------------------------------
    def prepare(self) -> str:
        return ""

    def select_next_boot(self, mode: str, extra_kargs: list[str] | None = None, drop_kargs: list[str] | None = None) -> dict:
        raise NotImplementedError

    def mode_of(self, cmdline: str) -> str:
        m = re.search(r"(?:^|\s)tgos\.mode=(\S+)", cmdline or "")
        return m.group(1) if m else "unknown"

    def protected_cmdline(self) -> str:
        raise NotImplementedError

    def boot_state(self) -> str:
        rc, out, err = self.lab.sudo("grub2-editenv list")
        return (out + err).strip()

    def py_env(self) -> str:
        """Environment prefix for running tgos modules (dashboard helper, tamper agent) with python3 in the guest."""
        return f"PYTHONPATH={shlex.quote(self.pythonpath)} " if self.pythonpath else ""

    # --- shared BLS helpers ---------------------------------------------------------------------------------
    def entries(self) -> list[BlsEntry]:
        rc, out, err = self.lab.sudo(
            'for f in /boot/loader/entries/*.conf; do [ -e "$f" ] || continue; echo "@@BLS $f"; cat "$f"; done')
        if rc != 0:
            raise LabError(f"cannot list BLS entries: {err.strip()}")
        res = []
        for chunk in out.split("@@BLS ")[1:]:
            path, _, body = chunk.partition("\n")
            kv = {}
            for line in body.splitlines():
                k, _, v = line.strip().partition(" ")
                kv.setdefault(k, v.strip())
            stem = path.rsplit("/", 1)[-1][:-5]
            res.append(BlsEntry(path, stem, kv.get("title", ""), kv.get("options", ""), body))
        return res

    def grubenv(self) -> dict:
        rc, out, _ = self.lab.sudo("grub2-editenv list")
        return dict(l.split("=", 1) for l in out.splitlines() if "=" in l)

    def boot_rw(self, cmd: str) -> str:
        """Shell command that may write /boot. Classic Fedora mounts /boot read-write; see TgosBootc."""
        return cmd

    def clone_entry(self, base: BlsEntry, tag: str, extra_kargs: list[str], drop_kargs: list[str] | None = None) -> BlsEntry:
        # "a-": GRUB lists the entries by file name, downwards, and starts the first one by itself. A copy above the
        # genuine entry would be started again and again when its first start hangs.
        stem = f"a-{SUITE_TAG}-{tag}"
        path = base.path.rsplit("/", 1)[0] + f"/{stem}.conf"
        lines = []
        for line in base.raw.splitlines():
            if line.startswith("title "):
                line = f"{line} [{SUITE_TAG}: {tag}]"
            elif line.startswith("options "):
                kept = [t for t in line.split()[1:] if t not in (drop_kargs or [])]
                line = " ".join(["options"] + kept + list(extra_kargs))
            elif line.startswith("id "):
                line = f"id {stem}"
            lines.append(line)
        body = "\n".join(lines) + "\n"
        q = shlex.quote(path)
        rc, _, err = self.lab.ssh("sudo bash -c " + shlex.quote(self.boot_rw(f"tee {q} >/dev/null && chmod 0644 {q}")),
                                  input=body.encode(), timeout=120)
        if rc != 0:
            raise LabError(f"copy to {path} failed: {err.strip()}")
        return BlsEntry(path, stem, "", "", body)

    def grub_reboot(self, entry: str) -> str:
        cmd = f"grub2-reboot {shlex.quote(entry)}"
        rc, out, err = self.lab.sudo(self.boot_rw(cmd))
        if rc != 0:
            raise LabError(f"{cmd} failed: {(out + err).strip()}")
        return cmd

    def one_shot_clone(self, base: BlsEntry, extra_kargs: list[str], what: str, drop_kargs: list[str] | None = None) -> dict:
        drop = list(drop_kargs or [])
        tag = re.sub(r"[^A-Za-z0-9]+", "-", "-".join(extra_kargs + [f"minus-{d}" for d in drop])).strip("-")[:40]
        ent = self.clone_entry(base, tag, extra_kargs, drop)
        cmd = self.grub_reboot(ent.stem)
        change = " ".join([f"+{k}" for k in extra_kargs] + [f"-{k}" for k in drop])
        return {"mechanism": f"one-shot BLS clone of {what} '{base.title}' {change}; {cmd}",
                "entry": ent.stem, "entry_file": ent.raw, "reboot_cmd": "systemctl reboot"}

    def cleanup(self) -> str:
        rc, out, err = self.lab.sudo(self.boot_rw(
            f'rm -fv /boot/loader/entries/*-{SUITE_TAG}-*.conf; grub2-editenv - unset next_entry; grub2-editenv list'))
        return out + err


class FedoraGrubby(Target):
    name = "fedora-grubby"
    default_mode = "general"
    tgos = "sudo /usr/local/bin/tgos"
    pythonpath = "/usr/local/lib/tgos/src"

    def prepare(self) -> str:
        if not self.deploy_enabled:
            return "deploy skipped"
        p = self.lab.script("deploy-tgos.sh", self.lab.vm, timeout=900)
        if p.returncode != 0:
            raise LabError(f"deploy-tgos.sh failed: {(p.stdout + p.stderr)[-500:]}")
        return quiet_tar(p.stdout + p.stderr)

    def _protected(self) -> BlsEntry:
        prot = [e for e in self.entries() if e.stem.endswith("-tgos-protected")]
        if not prot:
            raise LabError("no Protected Gaming Mode BLS entry (*-tgos-protected.conf); run lab/guest/add-protected-entry-grubby.sh")
        return prot[0]

    def _general(self) -> BlsEntry:
        env = self.grubenv()
        ents = [e for e in self.entries() if SUITE_TAG not in e.stem]
        for e in ents:
            if e.stem == env.get("saved_entry"):
                return e
        stock = [e for e in ents if not e.stem.endswith("-tgos-protected")]
        if not stock:
            raise LabError("no stock (general) BLS entry found")
        return stock[0]

    def select_next_boot(self, mode: str, extra_kargs: list[str] | None = None, drop_kargs: list[str] | None = None) -> dict:
        base = self._protected() if mode == "protected" else self._general()
        if extra_kargs or drop_kargs:
            return self.one_shot_clone(base, list(extra_kargs or []), f"the {mode} entry", drop_kargs)
        # As a user would do it: grub2-reboot with the menu entry title (GRUB matches next_entry against the menu
        # entry title or id; titles with UTF-8 such as the em dash are compared byte-wise).
        cmd = self.grub_reboot(base.title)
        return {"mechanism": f"{cmd}  (BLS id {base.stem})", "entry": base.stem, "entry_title": base.title,
                "reboot_cmd": "systemctl reboot"}

    def mode_of(self, cmdline: str) -> str:
        m = super().mode_of(cmdline)
        return "general" if m == "unknown" else m   # stock Fedora entries carry no marker

    def protected_cmdline(self) -> str:
        return self._protected().options


class TgosBootc(Target):
    """TGOS bootc image. Interface per D-003 (src/tgos/mode.py); validated in M5 by the image validation agent."""
    name = "tgos-bootc"
    default_mode = "protected"
    pythonpath = "/usr/lib/tgos/src"     # where the image installs the package (image/files/usr/bin/tgos)

    def __init__(self, lab: Lab, deploy: bool = False):
        super().__init__(lab, deploy)
        if deploy:  # test the repo's tgos instead of the image's copy (installed under /usr/local, which is writable)
            self.tgos, self.pythonpath = "sudo /usr/local/bin/tgos", "/usr/local/lib/tgos/src"

    def prepare(self) -> str:
        if self.deploy_enabled:
            p = self.lab.script("deploy-tgos.sh", self.lab.vm, timeout=900)
            if p.returncode != 0:
                raise LabError(f"deploy-tgos.sh failed: {(p.stdout + p.stderr)[-500:]}")
            return quiet_tar(p.stdout + p.stderr)
        rc, out, err = self.lab.ssh(f"{self.tgos} --version")
        if rc != 0:
            raise LabError(f"tgos not available in the image: {err.strip()}")
        return f"using the image's tgos {out.strip()}"

    def boot_rw(self, cmd: str) -> str:
        # bootc/ostree mount /boot read-only; write it from a private mount namespace, as tgos mode/bootentries do.
        return ("unshare -m --propagation private sh -c " +
                shlex.quote(f"mount -o remount,rw /boot && {{ {cmd} ; }}"))

    def _protected(self) -> BlsEntry:
        ents = [e for e in self.entries() if SUITE_TAG not in e.stem and "tgos.mode=protected" in e.options]
        if not ents:
            raise LabError("no BLS entry carrying tgos.mode=protected (ostree default deployment)")
        # An ostree host has one BLS entry per deployment (Bazzite's first-boot karg change already makes two), each
        # with its OWN /etc. Use the default one - the highest BLS 'version' (GRUB's sort order), i.e. ostree:0 - not
        # the first file name: kexec'ing into the rollback deployment landed in an /etc without the lab's sshd
        # (M6 on tgos-dev, N-06).
        def version(e: BlsEntry) -> int:
            m = re.search(r"^version\s+(\d+)", e.raw, re.M)
            return int(m.group(1)) if m else -1
        return max(ents, key=version)

    def select_next_boot(self, mode: str, extra_kargs: list[str] | None = None, drop_kargs: list[str] | None = None) -> dict:
        if extra_kargs or drop_kargs:
            if mode != "protected":
                raise LabError("changed kernel parameters are only supported on top of the protected entry")
            return self.one_shot_clone(self._protected(), list(extra_kargs or []), "the ostree protected entry", drop_kargs)
        rc, out, err = self.lab.ssh(f"{self.tgos} mode {mode}")
        if rc != 0:
            raise LabError(f"tgos mode {mode} failed: {(out + err).strip()}")
        return {"mechanism": f"tgos mode {mode} (one-shot selection)", "output": (out + err).strip(),
                "reboot_cmd": f"{self.tgos.replace('sudo ', '')} mode {mode} --reboot"}

    def boot_state(self) -> str:
        rc, out, err = self.lab.ssh(f"{self.tgos} mode status --json")
        return (out + err).strip()

    def protected_cmdline(self) -> str:
        return self._protected().options


TARGETS = {"fedora-grubby": FedoraGrubby, "tgos-bootc": TgosBootc}
