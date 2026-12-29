#!/usr/bin/env python3
"""Switch a PC that runs stock Bazzite to TGOS, with the signature of every image checked from the first download on (E-136, D-063).

    sudo python3 -I switch-from-bazzite.py [--dry-run] [--yes]

A player who has Bazzite already can come to TGOS this way, without installing again. This file needs nothing else from the project: the address of TGOS's updates and its two public keys are in it, and
tests/test_switch_from_bazzite.py makes sure that they are the ones in the image. Read it before you run it with sudo.

What it does, in this order, and nothing else:
  1. It looks, and changes nothing: the image this PC runs (`bootc status`), local package changes (`rpm-ostree status`), the
     version of TGOS that is published (`skopeo inspect`, no signature check needed for a look), Secure Boot and the kernel key
     (`mokutil`), and whether the account that called sudo has a password.
  2. It stops, with the reason, if TGOS cannot follow from here: another variant than Bazzite's KDE desktop (`bazzite`) or its
     image for NVIDIA's open driver (`bazzite-nvidia-open`); a Bazzite on a newer Fedora than TGOS, or versions it cannot read;
     a PC that started the old BIOS way, without UEFI; a PC that already follows TGOS; a /etc/containers/policy.json that is missing, not valid, or accepts every image by default
     (`bootc switch --enforce-container-sigpolicy` refuses that); a security chip that the firmware names and Linux cannot use
     (KI-535): TGOS's first start cannot be measured then, and it has no General mode entry yet to go to. It names local rpm-ostree changes (packages from
     `rpm-ostree install`, overrides, initramfs settings such as `ujust setup-luks-tpm-unlock`), also one loaded for the next
     start: `bootc switch` writes a new origin with nothing but the image, so they are not taken along.
  3. After a yes: TGOS's rule for its updates into /etc/containers/policy.json (every image under TGOS's namespace only with a
     signature of one of the two keys), the two keys into /etc/pki/containers, and /etc/containers/registries.d/tgos.yaml (the
     signatures are stored next to the images). Bazzite's own rules stay. They are the same files that TGOS keeps in place at
     every start (tgos-update-rule.service).
  4. `bootc switch --enforce-container-sigpolicy` to TGOS's address, with CONTAINERS_POLICY_JSON set to the file in /etc, so that
     a policy.json in root's home cannot take its place. Its output goes to the terminal; the download takes a while. bootc applies TGOS's protected kernel parameters (its
     kargs.d) to the new boot entry; TGOS writes its General entries at its first start. The switch is used from the next
     restart; until then nothing else changes. Before that restart `sudo rpm-ostree cleanup -p` drops the switch; after it,
     `sudo bootc rollback` and a restart go back to Bazzite.

Tested in a virtual PC: from stock Bazzite 45.20261207 to TGOS 0.1.8, and back with `sudo bootc rollback` (E-147).

Exit status: 0 switched (restart to use TGOS) or --dry-run without problems, 1 TGOS cannot follow from here, 2 an error, 3 the
answer was no, 4 not run as root."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

NAMESPACE = "ghcr.io/mattgrass2001-bit"
TAG = "stable"
# Bazzite's image -> TGOS's image built on it (image/Containerfile, lab/bases.sh)
TARGETS = {"ghcr.io/ublue-os/bazzite": f"{NAMESPACE}/tgos",
           "ghcr.io/ublue-os/bazzite-nvidia-open": f"{NAMESPACE}/tgos-nvidia"}
KEYS = {
    "/etc/pki/containers/tgos-updates.pub": """-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEAWin8Y2RgVhv3RZJnh7qVkBzgNTO
GLEXFipPSnmoX+j2vzHoivyRLWaVgicYowO1fwlSPH17uiDeIibgmLwACA==
-----END PUBLIC KEY-----
""",
    "/etc/pki/containers/tgos-updates-backup.pub": """-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEtlNgbAwWJdNwysXzHBjV91/hKnWO
BKWWiMXLkKQ+3VvhVUlEuqWX3nJcUDyfkMu5fptlVBLKZtWI9TuqpgOJZw==
-----END PUBLIC KEY-----
""",
}
RULE = [{"type": "sigstoreSigned", "keyPaths": list(KEYS), "signedIdentity": {"type": "matchRepository"}}]
POLICY = "/etc/containers/policy.json"
REGISTRIES = "/etc/containers/registries.d/tgos.yaml"
REGISTRIES_TEXT = f"docker:\n  {NAMESPACE}:\n    use-sigstore-attachments: true\n"
UBLUE_KEY = "/etc/pki/akmods/certs/akmods-ublue.der"
# rpm-ostree's names for local changes of a deployment (as in the image's `ujust tgos-updates`); `bootc switch` writes a new
# origin with nothing but the image, so none of them is taken along
LOCAL_CHANGES = {"requested-packages": "packages installed with rpm-ostree install",
                 "requested-local-packages": "local packages installed with rpm-ostree install",
                 "requested-local-fileoverride-packages": "local packages installed with rpm-ostree install",
                 "requested-base-removals": "packages removed with rpm-ostree override remove",
                 "requested-base-local-replacements": "packages replaced with rpm-ostree override replace",
                 "requested-base-remote-replacements": "packages replaced with rpm-ostree override replace --from",
                 "requested-modules": "modules enabled with rpm-ostree",
                 "initramfs-etc": "files added to the initramfs (rpm-ostree initramfs-etc)"}
OTHER_VARIANTS = (("-deck", "the handheld variant: handhelds are not a target of TGOS (D-006)"),
                  ("-gnome", "the GNOME variant: TGOS is built on Bazzite's KDE desktop only"),
                  ("-nvidia", "the image for NVIDIA's closed driver: TGOS has an image only for NVIDIA's open driver; switch to "
                              "ghcr.io/ublue-os/bazzite-nvidia-open:stable first"))

NO_UEFI = ("This PC started the old BIOS way (CSM, also called Legacy), without UEFI. TGOS would keep that start, and Secure Boot, which anti-cheats ask for, only works with UEFI. No setting changes "
           "that later: TGOS has to be installed from its USB stick instead, in place of this Bazzite (guide, section 2). First save your files on another disk, those of Windows too. If a Windows on this PC "
           "was installed the old way as well, leave CSM on for now: that Windows does not start without it. On a disk of its own, convert it with Microsoft's mbr2gpt: "
           "https://learn.microsoft.com/windows/deployment/mbr-to-gpt. On the same disk as this Bazzite, mbr2gpt refuses: change nothing, and ask for help first at "
           "https://github.com/mattgrass2001-bit/tgos/issues. If there is no such Windows, or once it is converted, turn CSM off in the BIOS settings, and start the PC from the stick through the entry "
           "with UEFI in its name.")


def log(msg: str = "") -> None:
    print(msg, flush=True)


# --- looking (no changes) -------------------------------------------------------------------------------------------------

def image_name(ref: str) -> str:
    """'ghcr.io/ublue-os/bazzite:stable', 'docker://...', 'ostree-image-signed:docker://...@sha256:...' -> the repository."""
    ref = re.sub(r"^(ostree-(unverified-)?(image-signed|remote-image:[^:]+|unverified-registry):)?(docker://)?", "", ref.strip())
    ref = ref.split("@", 1)[0]
    head, _, last = ref.rpartition("/")
    return f"{head}/{last.split(':', 1)[0]}" if head else last.split(":", 1)[0]


def booted_deployment(rpm: dict) -> dict:
    return next((d for d in rpm.get("deployments") or [] if d.get("booted")), {})


def booted_image(bootc: dict, rpm: dict) -> tuple[str | None, str | None]:
    """(image reference, version) of the running system. `bootc status --json` names no image for a deployment with local
    rpm-ostree changes ("incompatible"); rpm-ostree's `container-image-reference` names it then."""
    booted = ((bootc.get("status") or {}).get("booted") or {}).get("image") or {}
    dep = booted_deployment(rpm)
    ref = ((booted.get("image") or {}).get("image") or ((bootc.get("spec") or {}).get("image") or {}).get("image")
           or dep.get("container-image-reference"))
    return ref, booted.get("version") or dep.get("version")


def fedora(version: str | None) -> int | None:
    m = re.match(r"(\d+)\.", version or "")
    return int(m.group(1)) if m else None


def local_changes(rpm: dict) -> list[str]:
    """The local rpm-ostree changes of the running deployment and of one loaded for the next start."""
    out = []
    for dep in rpm.get("deployments") or []:
        if not (dep.get("booted") or dep.get("staged")):
            continue
        for key, what in LOCAL_CHANGES.items():
            if dep.get(key):
                text = f"{what}: {' '.join(map(str, dep[key]))}"
                out += [] if text in out else [text]
        if dep.get("regenerate-initramfs"):
            text = "an initramfs that rpm-ostree builds on this PC (rpm-ostree initramfs --enable, or ujust setup-luks-tpm-unlock)"
            out += [] if text in out else [text]
    return out


def plan(bootc: dict, rpm: dict, published: str | None) -> tuple[str | None, list[str], list[str]]:
    """(TGOS's address to switch to, problems that stop the switch, notes)."""
    problems, notes = [], []
    ref, version = booted_image(bootc, rpm)
    if not ref:
        return None, ["Neither bootc nor rpm-ostree names the image this PC runs; is this a Bazzite installed from its ISO?"], notes
    name = image_name(ref)
    target = TARGETS.get(name)
    if name.startswith(NAMESPACE + "/"):
        problems.append(f"This PC already follows TGOS ({ref}). For other TGOS images use: ujust tgos-updates")
    elif target is None:
        why = next((w for suffix, w in OTHER_VARIANTS if name.startswith("ghcr.io/ublue-os/bazzite" + suffix)), None)
        problems.append(f"This PC runs {ref}, " + (why if why else "which is not Bazzite's KDE desktop (ghcr.io/ublue-os/bazzite) or "
                                                   "its image for NVIDIA's open driver (ghcr.io/ublue-os/bazzite-nvidia-open)") + ".")
    changes = local_changes(rpm)
    if changes:
        notes.append("These local rpm-ostree changes are not taken along to TGOS: " + "; ".join(changes) + ". Note them and make "
                     "them again in TGOS if you need them. A disk that the TPM unlocked asks for its password again until then.")
    if any(d.get("staged") for d in rpm.get("deployments") or []):
        notes.append("A change of Bazzite is loaded and waits for the next restart; the switch replaces it.")
    have, want = fedora(version), fedora(published)
    if published is None:
        problems.append(f"The published version of TGOS ({target or NAMESPACE}:{TAG}) could not be read; is the PC online?")
    elif have is None or want is None:
        problems.append(f"The Fedora versions could not be compared (Bazzite: {version or 'unknown'}, TGOS: {published}); "
                        "going back to an older Fedora is not supported, so this stops here.")
    elif have > want:
        problems.append(f"This Bazzite ({version}) is on Fedora {have}, the published TGOS ({published}) on Fedora {want}: going back "
                        f"to an older Fedora is not supported. Wait for a TGOS on Fedora {have}.")
    elif target:
        notes.append(f"TGOS {published} will replace Bazzite {version or '(version unknown)'}.")
    return (f"{target}:{TAG}" if target else None), problems, notes


def chip_problem(root: Path) -> str | None:
    """A TPM 2.0 that the firmware names and Linux has no device for, as tgos.mode.chip_silent sees it (a test compares them)."""
    devices = root / "sys/class/tpmrm"
    if not (root / "sys/firmware/acpi/tables/TPM2").exists() or devices.is_dir() and any(devices.iterdir()):
        return None
    return ("The BIOS says this PC has a security chip (TPM), but it isn't answering. TGOS's first start would restart again and again. Shut the PC down completely, start it "
            "again, then try this again. If that doesn't help, install TGOS with its installer: that one can start in General mode. Or turn the TPM off in the BIOS settings "
            "first. If this PC also has Windows, get its BitLocker recovery key before you do that: https://aka.ms/myrecoverykey")


def policy_problem(text: str | None) -> str | None:
    """Why POLICY cannot take TGOS's rule, or None. Checked before anything is written."""
    if text is None:
        return f"{POLICY} is missing."
    try:
        policy = json.loads(text)
    except ValueError as exc:
        return f"{POLICY} is not valid JSON ({exc})."
    transports = policy.get("transports", {}) if isinstance(policy, dict) else None
    if not isinstance(transports, dict) or not isinstance(transports.get("docker", {}), dict):
        return f"{POLICY} does not have the shape of a containers policy."
    if policy.get("default") == [{"type": "insecureAcceptAnything"}]:
        return (f"{POLICY} accepts every image by default; bootc switch --enforce-container-sigpolicy refuses that. Bazzite's own "
                "file rejects by default.")
    return None


def secure_boot_notes(sb_state: str, key_enrolled: bool | None) -> list[str]:
    if "SecureBoot enabled" not in sb_state:
        return ["Secure Boot is off. TGOS starts, but Protected Gaming Mode does not meet the anti-cheat requirements until it is on "
                "(guide, section 7.2: enroll the kernel's key first, then turn Secure Boot on). Until then it also does not load some drivers, "
                "such as NVIDIA's and the Xbox wireless adapter's. General mode does."]
    if key_enrolled is False:
        return ["The Universal Blue kernel key is not enrolled, although Secure Boot is on. Run 'ujust enroll-secure-boot-key' and "
                "confirm it on the blue screen after the restart (password universalblue)."]
    return []


def password_note(passwd_status: str) -> list[str]:
    """`passwd -S USER`: the second word is P (a password), NP (none) or L (locked)."""
    words = passwd_status.split()
    if len(words) > 1 and words[1] == "NP":
        return [f"The account {words[0]} has no password: whoever sits at this PC can change everything. Set one with 'passwd'."]
    return []


# --- changing (after the yes) ---------------------------------------------------------------------------------------------

def with_rule(policy: dict) -> dict:
    """POLICY plus TGOS's rule for its namespace. A rule for a single repository, tag or digest under the namespace would win
    over it (the most specific one counts), so such a rule goes, as tgos-update-rule does at every start. Every other rule stays."""
    out = json.loads(json.dumps(policy))
    docker = out.setdefault("transports", {}).setdefault("docker", {})
    for scope in [s for s in docker if s.startswith((NAMESPACE + "/", NAMESPACE + ":", NAMESPACE + "@"))]:
        del docker[scope]
    docker[NAMESPACE] = json.loads(json.dumps(RULE))
    return out


def write(path: Path, text: str, mode: int = 0o644) -> bool:
    """Write TEXT to PATH atomically; False if it was there already, unchanged."""
    try:
        if path.read_text() == text:
            return False
    except FileNotFoundError:
        pass
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return True


def install_rule(root: Path = Path("/")) -> list[str]:
    """The keys, the rule and the signature store, below ROOT. Returns the files that were written."""
    at = lambda p: root / p.lstrip("/")  # noqa: E731
    policy_path = at(POLICY)
    text = policy_path.read_text()
    problem = policy_problem(text)
    if problem:
        raise ValueError(problem)
    policy = json.loads(text)
    written = [p for p, key in KEYS.items() if write(at(p), key)]
    if write(policy_path, json.dumps(with_rule(policy), indent=4) + "\n", policy_path.stat().st_mode & 0o777):
        written.append(POLICY)
    if write(at(REGISTRIES), REGISTRIES_TEXT):
        written.append(REGISTRIES)
    return written


# --- the program ----------------------------------------------------------------------------------------------------------

def run(cmd: list[str], check: bool = True, live: bool = False, env: dict | None = None) -> subprocess.CompletedProcess:
    """A command; LIVE: its output goes to the terminal, without a time limit (the switch's download takes a while)."""
    if live:
        return subprocess.run(cmd, check=check, env=env)
    return subprocess.run(cmd, capture_output=True, text=True, check=check, timeout=600, env=env)


def look(runner=run) -> tuple[dict, dict, str | None, str, bool | None, str]:
    bootc = json.loads(runner(["bootc", "status", "--json"]).stdout)
    rpm = json.loads(runner(["rpm-ostree", "status", "--json"]).stdout)
    ref, _ = booted_image(bootc, rpm)
    target = TARGETS.get(image_name(ref or ""))
    published = None
    if target:
        out = runner(["skopeo", "inspect", "--retry-times", "3", f"docker://{target}:{TAG}"], check=False)
        if out.returncode == 0:
            published = (json.loads(out.stdout).get("Labels") or {}).get("org.opencontainers.image.version")
    sb = runner(["mokutil", "--sb-state"], check=False)
    sb_state = (sb.stdout or "") + (sb.stderr or "")
    key = runner(["mokutil", "--test-key", UBLUE_KEY], check=False)
    enrolled = True if "already enrolled" in (key.stdout + key.stderr) else (False if key.returncode == 0 else None)
    user = os.environ.get("SUDO_USER") or ""
    pw = runner(["passwd", "-S", user], check=False).stdout if user and user != "root" else ""
    return bootc, rpm, published, sb_state, enrolled, pw


def main(argv: list[str] | None = None, runner=run, ask=input, root: Path = Path("/")) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="only look and say what would happen; change nothing")
    ap.add_argument("--yes", action="store_true", help="do not ask before the switch")
    a = ap.parse_args(argv)
    if os.geteuid() != 0:
        log("Run it with sudo: sudo python3 -I switch-from-bazzite.py")
        return 4
    if not (root / "run/ostree-booted").exists():
        log("This is not a Bazzite, or another system of its kind (no /run/ostree-booted). Nothing was changed.")
        return 2
    if not (root / "sys/firmware/efi").is_dir():
        log(f"Stop: {NO_UEFI}")
        log("Nothing was changed.")
        return 1
    try:
        bootc, rpm, published, sb_state, enrolled, pw = look(runner)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        log(f"This PC could not be read ({exc}). Nothing was changed.")
        return 2
    target, problems, notes = plan(bootc, rpm, published)
    try:
        problem = policy_problem((root / POLICY.lstrip("/")).read_text())
    except FileNotFoundError:
        problem = policy_problem(None)
    except (OSError, UnicodeDecodeError) as exc:
        problem = f"{POLICY} could not be read ({exc})."
    if problem:
        problems.append(problem + " Nothing in it was changed; look at it by hand.")
    if chip := chip_problem(root):
        problems.append(chip)
    notes += secure_boot_notes(sb_state, enrolled) + password_note(pw)
    for n in notes:
        log(f"Note: {n}")
    if problems:
        for p in problems:
            log(f"Stop: {p}")
        log("Nothing was changed.")
        return 1
    log(f"This PC can switch to TGOS: {target}, every image only with the signature of TGOS's key.")
    if a.dry_run:
        log("--dry-run: nothing was changed.")
        return 0
    if not a.yes:
        try:
            answer = ask("Switch this PC to TGOS? It is used from the next restart. [y/N] ")
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            log("Nothing was changed.")
            return 3
    try:
        for f in install_rule(root):
            log(f"Written: {f}")
    except (OSError, ValueError) as exc:
        log(f"TGOS's rule for its updates could not be written ({exc}). The switch did not start.")
        return 2
    harmless = f"TGOS's rule for its images stays in {POLICY}; it concerns only images under {NAMESPACE} and does no harm."
    log(f"Downloading {target} (a few GB); bootc shows its progress.")
    env = dict(os.environ, CONTAINERS_POLICY_JSON=POLICY)   # the rule in /etc, not a policy.json in root's home
    try:
        sw = runner(["bootc", "switch", "--enforce-container-sigpolicy", target], check=False, live=True, env=env)
    except (KeyboardInterrupt, OSError, subprocess.SubprocessError) as exc:
        log(f"The switch was stopped ({type(exc).__name__}). If 'rpm-ostree status' shows a TGOS deployment loaded for the next "
            f"start, 'sudo rpm-ostree cleanup -p' drops it; otherwise this PC stays on Bazzite. {harmless}")
        return 2
    if sw.returncode != 0:
        log(f"The switch failed; the message above says why. This PC stays on Bazzite. {harmless}")
        return 2
    log("Done. Restart the PC: it starts TGOS in Protected Gaming Mode. Then check it with: sudo tgos status")
    log("To drop the switch before that restart: sudo rpm-ostree cleanup -p. To go back to Bazzite after it: sudo bootc rollback, then restart.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
