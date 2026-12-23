#!/usr/bin/env python3
"""Judge the evidence of the release test stages (lab/release-test.sh).

The lab scripts (image-update-test.sh, image-leave-test.sh, the security suite) record facts; they do not decide. This
module reads those records and decides: one PASS/FAIL line per fact, exit status 1 if any fact FAILed or is missing. A
fact that cannot be found is a FAIL, never a skip.

  release_judge.py update   LOG --from 0.1.1 --to 0.1.2     update, rollback and roll-forward (attested after each boot)
  release_judge.py negative LOG                             unsigned and foreign-signed images refused, for that reason
  release_judge.py fallback LOG --from 0.1.1 --to 0.1.2     an update that never passes its health check: the old version comes
                                                            back by itself and attests
  release_judge.py leave    LOG                             nothing of TGOS is left after switching to stock Bazzite, and a
                                                            rollback from there brings back TGOS, protected
  release_judge.py nvidia   LOG --to 0.1.2                  NVIDIA image boots protected, its modules' signature is accepted
  release_judge.py suite    security-report.json            the whole suite ran, nothing failed, only X-* not executable
  release_judge.py build    DIR [--repro] [--release]       image-build.sh evidence: lint, boot payload, reference check; --release: K-10's list too
  release_judge.py deployments --to 0.1.2 [--need IMAGE=N] FILE...
                                                            K-11's reference values (D-115, E-259, E-284): each FILE is the
                                                            output of `tools/deployments.py read` on a VM of the release run;
                                                            its booted deployment is the release's, and every deployment of
                                                            one image has the same .ostree.cfs digest
  release_judge.py restarts LOG                             no service that systemd starts again and again, read at least
                                                            five minutes into a protected start (E-285, KI-228)
  release_judge.py stages   summary.txt --to 0.1.2 --build release.txt
                                                            every stage of the release test has passed on this build: the last
                                                            run of each stage counts, and only runs after the build
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

RESTARTS_AFTER = 300          # seconds of uptime before the restarts are read: a service that fails takes a while each time
RESTARTS_MAX = 2              # restarts that a service may have (as lab/edge-cases.py's AGAIN); more is a loop
RESTARTS_MIN_SERVICES = 20    # fewer services in the read means that the read itself went wrong
SUITE_TESTS = 35              # tests/system/securitysuite: P-01..P-04, S-01, N-*, X-01..X-05
SECTION = re.compile(r"^={10,} \[\d\d:\d\d:\d\dZ\] (.*)$")
ATTEST = re.compile(r"^--- (?:remote )?attestation: (\S+) \| trust: (\S+) \| authenticated: (.*?) \| measured mode: (\S+) \| seal: (\S+)"
                    r"(?: \| key proof: (\S+) \| failing: (\S+))?", re.M)
KEY_PROOF_SINCE = (0, 9)      # the first version whose TPM certifies its key for the verifier (D-365)
BOOTED = re.compile(r"^booted\s+(\S+)\s+(\S+)", re.M)
RC = re.compile(r"^rc=(\d+)\s*$", re.M)
# The refusal must be a signature decision: a registry that is down also gives rc=1 and stages nothing.
REFUSAL = {
    "unsigned": re.compile(r"A signature was required, but no signature exists"),
    "foreign": re.compile(r"cryptographic signature verification failed|invalid signature"),
}
PROTECTED_WORDS = ("lockdown=", "module.sig_enforce", "kexec_load_disabled", "iommu.passthrough", "iommu.strict",
                   "amd_iommu=force_isolation", "disable_early_pci_dma", "ptrace_scope", "tgos.mode=")


class Judge:
    def __init__(self) -> None:
        self.rows: list[tuple[bool, str, str]] = []

    def check(self, name: str, ok, detail: str = "") -> None:
        self.rows.append((bool(ok), name, detail))

    @property
    def ok(self) -> bool:
        return bool(self.rows) and all(r[0] for r in self.rows)

    def report(self) -> str:
        lines = [f"{'PASS' if ok else 'FAIL'}  {name}" + (f": {detail}" if detail else "") for ok, name, detail in self.rows]
        lines.append(f"RESULT: {'PASS' if self.ok else 'FAIL'} ({sum(r[0] for r in self.rows)}/{len(self.rows)} facts)")
        return "\n".join(lines)


def sections(text: str) -> list[tuple[str, str]]:
    out: list[list] = []
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            out.append([m.group(1), []])
        elif out:
            out[-1][1].append(line)
    return [(t, "\n".join(b)) for t, b in out]


def find(secs: list[tuple[str, str]], prefix: str) -> str | None:
    """Body of the LAST section whose title starts with `prefix` (a re-run appended to a log supersedes an earlier one)."""
    hits = [b for t, b in secs if t.startswith(prefix)]
    return hits[-1] if hits else None


def _attested(j: Judge, label: str, body: str | None, version: str) -> None:
    """`version` attested to the verifier of the version under test. One from before 0.9 has no key proof, and a verifier of 0.9 says not_met for that reason
    alone (D-365): everything else about it must still be as it was."""
    m = ATTEST.search(body or "")
    if m is None:
        j.check(f"{label}: attestation", False, "no attestation line in this step")
        return
    state, trust, auth, mode, seal, proof, failing = m.groups()
    proves = tuple(int(x) for x in version.split(".")) >= KEY_PROOF_SINCE
    if proof == "missing" and not proves:
        want = ("not_met", "untrusted", "authenticated", "protected", "ok", "missing", "TPM-1")
    else:
        want = ("met_on_virtual_tpm", "virtual", "authenticated", "protected", "ok", "certified" if proves else proof, "none" if proof else None)
    j.check(f"{label}: attestation", m.groups() == want, f"{state}, trust {trust}, {auth}, mode {mode}, seal {seal}"
            + (f", key proof {proof}, failing {failing}" if proof else ""))


def _booted(j: Judge, label: str, body: str | None, version: str) -> None:
    m = BOOTED.search(body or "")
    got = m.group(2) if m else "(no 'booted' line)"
    j.check(f"{label}: booted tgos {version}", got.endswith(f"-tgos.{version}"), got)


def _rule(j: Judge, label: str, body: str | None, version: str) -> None:
    """From 0.1.6 on: the rule that updates must be signed is in force, also on a VM whose policy.json the lab had changed before the update (tgos-update-rule.service)."""
    if tuple(int(x) for x in version.split(".")) >= (0, 1, 6):
        m = re.search(r"^--- update rule: (.*)$", body or "", re.M)
        j.check(f"{label}: updates accepted only with TGOS's signature", m is not None and m.group(1).strip() == "in force", m.group(1) if m else "no 'update rule' line")


def judge_update(text: str, old: str, new: str) -> Judge:
    j, secs = Judge(), sections(text)
    before, switch = find(secs, "before the update"), find(secs, "bootc switch --enforce-container-sigpolicy")
    after = find(secs, "reboot into the new deployment")
    back, forward = find(secs, "bootc rollback"), find(secs, "roll forward again")
    _booted(j, "before", before, old)
    _attested(j, "before", before, old)
    rc = RC.search(switch or "")
    j.check("signed switch accepted", rc is not None and rc.group(1) == "0", f"rc={rc.group(1) if rc else 'missing'}")
    for label, body, ver in (("after update", after, new), ("rolled back", back, old), ("rolled forward", forward, new)):
        _booted(j, label, body, ver)
        _attested(j, label, body, ver)
        _rule(j, label, body, ver)
    return j


def judge_negative(text: str) -> Judge:
    j, secs = Judge(), sections(text)
    for kind, reason in REFUSAL.items():
        hits = [b for t, b in secs if re.match(rf"bootc switch to \S+:{kind} \(must be refused\)", t)]
        if not hits:
            j.check(f"{kind} image refused", False, "the step is missing from the log")
            continue
        body = hits[-1]
        rc, staged = RC.search(body), re.search(r"^staged after refusal: (.*)$", body, re.M)
        j.check(f"{kind} image: bootc switch failed", rc is not None and rc.group(1) != "0",
                f"rc={rc.group(1) if rc else 'missing'}")
        j.check(f"{kind} image: refused because of its signature", bool(reason.search(body)),
                (reason.search(body).group(0) if reason.search(body) else "no signature error in the output"))
        j.check(f"{kind} image: nothing staged", staged is not None and staged.group(1).strip() == "None",
                (staged.group(1)[:80] if staged else "no 'staged after refusal' line"))
    return j


def judge_fallback(text: str, old: str, new: str) -> Judge:
    """The health check of the log leaves one line per start (time, image version, result, boot id), in /var, which both versions share."""
    j, secs = Judge(), sections(text)
    _booted(j, "before", find(secs, "fallback: before"), old)
    rc = RC.search(find(secs, "fallback: bootc switch") or "")
    j.check("signed switch accepted", rc is not None and rc.group(1) == "0", f"rc={rc.group(1) if rc else 'missing'}")
    starts = re.findall(r"^\S+Z \S+-tgos\.(\S+) (pass|fail) (\S+)\s*$", find(secs, "fallback: one restart by hand") or "", re.M)
    bad = {boot for v, r, boot in starts if (v, r) == (new, "fail")}
    j.check(f"{new} started and failed its health check", len(bad) >= 1, f"{len(bad)} start(s)")
    j.check(f"{old} came back without a person", bool(starts) and starts[-1][:2] == (old, "pass"), " ".join(starts[-1][:2]) if starts else "no start recorded")
    after = find(secs, "fallback: the system that came back")
    _booted(j, "after", after, old)
    _attested(j, "after", after, old)
    return j


def judge_leave(text: str) -> Judge:
    j, secs = Judge(), sections(text)
    switch, after = find(secs, "bootc switch "), find(secs, "after: ")
    rc = RC.search(switch or "")
    j.check("switch to stock Bazzite accepted", rc is not None and rc.group(1) == "0", f"rc={rc.group(1) if rc else 'missing'}")
    if after is None:
        j.check("state after the reboot", False, "the 'after' inspection is missing")
        return j
    osr = re.search(r"^--- os-release: (.*)$", after, re.M)
    j.check("stock Bazzite booted", osr is not None and 'NAME="Bazzite"' in osr.group(1), (osr.group(1)[:60] if osr else "missing"))
    cmd = re.search(r"^--- /proc/cmdline: (.*)$", after, re.M)
    left = [w for w in PROTECTED_WORDS if cmd and w in cmd.group(1)]
    j.check("no TGOS protected parameter on the command line", cmd is not None and not left,
            "missing" if cmd is None else (", ".join(left) or "none left"))
    j.check("General-mode block removed from custom.cfg", "/boot/grub2/custom.cfg" in after and "BEGIN TGOS" not in after,
            "TGOS block still present" if "BEGIN TGOS" in after else "no TGOS block")
    sw = re.search(r"^--- TGOS software: (.*)$", after, re.M)
    j.check("no TGOS software or units", sw is not None and sw.group(1).startswith("tgos=absent; units:")
            and not sw.group(1).split("units:", 1)[1].strip(), (sw.group(1)[:80] if sw else "missing"))
    undo, back = find(secs, "bootc rollback on stock Bazzite"), find(secs, "back: ") or ""
    rc = RC.search(undo or "")
    j.check("back: rollback accepted", rc is not None and rc.group(1) == "0", f"rc={rc.group(1) if rc else 'missing'}")
    osr = re.search(r"^--- os-release: (.*)$", back, re.M)
    j.check("back: TGOS booted", osr is not None and 'NAME="TGOS"' in osr.group(1), (osr.group(1)[:60] if osr else "missing"))
    cmd = re.search(r"^--- /proc/cmdline: (.*)$", back, re.M)
    j.check("back: Protected Gaming Mode", cmd is not None and {"tgos.mode=protected", "lockdown=integrity"} <= set(cmd.group(1).split()),
            "missing" if cmd is None else ("protected parameters present" if "tgos.mode=protected" in cmd.group(1) else cmd.group(1)[:80]))
    j.check("back: General-mode entries written again", "BEGIN TGOS" in back and "tgos.mode=general" in back,
            "TGOS block present" if "BEGIN TGOS" in back else "no TGOS block")
    v = re.search(r"^--- verdict: .*platform requirements: (\S+)", back, re.M)
    j.check("back: verdict", v is not None and v.group(1) == "MET_ON_VIRTUAL_TPM", v.group(1) if v else "missing")
    return j


NVIDIA_MODULES = ("nvidia", "nvidia_drm", "nvidia_modeset", "nvidia_peermem", "nvidia_uvm")
SIGNATURE_REFUSED = re.compile(r"Key was rejected by service|Required key not available|module verification failed|"
                               r"Loading of unsigned module|PKCS#7 signature not signed", re.I)


def judge_nvidia(text: str, version: str) -> Judge:
    """The lab VM has no NVIDIA GPU: the driver must get past the kernel's signature check and then find no device."""
    j = Judge()
    b = re.search(r"^(?:booted\s+|--- bootc booted: )(\S+/tgos-nvidia:\S+) (\S+)", text, re.M)
    j.check(f"NVIDIA image {version} booted", b is not None and b.group(2).endswith(f"-tgos.{version}"),
            " ".join(b.groups()) if b else "no booted tgos-nvidia image in the log")
    osr = re.search(r"^--- os-release: (.*)$", text, re.M)
    j.check("NVIDIA variant", osr is not None and 'VARIANT_ID="bazzite-nvidia-open"' in osr.group(1),
            "VARIANT_ID bazzite-nvidia-open" if osr and "bazzite-nvidia-open" in osr.group(1) else "missing")
    mods = dict(re.findall(r"^(?:module )?(nvidia\w*)\s+\S+ \| signer: (.*?) \|", text, re.M))
    j.check("all five NVIDIA modules signed by Universal Blue", sorted(mods) == sorted(NVIDIA_MODULES)
            and set(mods.values()) == {"ublue kernel"}, ", ".join(f"{m}: {s}" for m, s in sorted(mods.items())) or "none found")
    refused, nodev = SIGNATURE_REFUSED.search(text), re.search(r"No such device|No NVIDIA GPU found", text)
    j.check("kernel accepted the driver's signature in Protected Gaming Mode", refused is None and nodev is not None,
            refused.group(0) if refused else (nodev.group(0) if nodev else "the driver was never loaded"))
    st = re.search(r"^(?:--- local status: |verdict: )(\S+)(?: failing:)? (\[.*?\])", text, re.M)
    j.check("local status", st is not None and st.groups() == ("met_on_virtual_tpm", "[]"), " ".join(st.groups()) if st else "missing")
    _attested(j, "NVIDIA image", text, version)
    return j


def judge_suite(doc: dict, min_total: int = SUITE_TESTS) -> Judge:
    """A release needs the whole suite: a partial run (--only) or a test that silently became not executable must not
    count. Only the X-* tests (physical attacker, TPM bus, vendor firmware, and the relay, which no TPM protocol detects) may be
    NOT_EXECUTABLE in the lab."""
    j = Judge()
    tests = [t for t in (doc.get("tests") or []) if isinstance(t, dict)]
    by: dict[str, list[str]] = {}
    for t in tests:
        by.setdefault(str(t.get("outcome")), []).append(str(t.get("id")))
    j.check("complete suite", len(tests) >= min_total, f"{len(tests)} tests recorded, at least {min_total} expected")
    bad = {k: v for k, v in by.items() if k not in ("PASS", "NOT_EXECUTABLE")}
    j.check("no failed or errored test", bool(tests) and not bad,
            "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(bad.items())) or f"{len(by.get('PASS', []))} passed")
    skipped = [i for i in by.get("NOT_EXECUTABLE", []) if not i.startswith("X-")]
    j.check("only the tests no lab VM can run (X-*) not executable", not skipped,
            "unexpected: " + ", ".join(skipped) if skipped else ", ".join(by.get("NOT_EXECUTABLE", [])) or "none")
    return j


_INITRAMFS_LINE = re.compile(r"^(image|record): ([0-9a-f]{64})  /usr/lib/modules/([^/\s]+)/initramfs\.img$", re.M)


def tgos_initramfs(touched: list[str], evidence: str) -> list[str]:
    """D-115: the lines of `touched` that are TGOS's own initramfs. Accepted only for one kernel, only as a
    change ('C') of that kernel's initramfs.img and its directory, and only if initramfs.txt holds exactly one line for the
    image's file and one for the build's record of it, well formed and with the same digest: the digest GRUB measures into
    PCR 9, which K-10 judges. Any other line that names either is refused (review RP-5: the last of several used to win)."""
    lines = [ln for ln in evidence.splitlines() if ln.startswith(("image:", "record:"))]
    matched = [_INITRAMFS_LINE.fullmatch(ln) for ln in lines]
    if len(lines) != 2 or not all(matched):
        return []
    found = {mt[1]: (mt[2], mt[3]) for mt in matched}
    if set(found) != {"image", "record"} or found["image"] != found["record"]:
        return []
    kver = found["image"][1]
    own = {f"C /usr/lib/modules/{kver}", f"C /usr/lib/modules/{kver}/initramfs.img"}
    return [t for t in touched if t in own]


_RECORDS_RIGHT = re.compile(r"bootupd-record: bootupd's records are right: \{'grub2': '([0-9A-Za-z.:~^+_-]+)', 'shim': '([0-9A-Za-z.:~^+_-]+)'\}")
_LOADER = re.compile(r"^(?:OK|MISSING) +[0-9a-f]{64}  efi/(grub2|shim)/([^/\s]+)/\S+  \(", re.M)


def right_records(evidence: str, refcheck: str) -> dict[str, str]:
    """D-230: {component: version} if the check in the finished image said one thing, that bootupd's records are right, and the versions it names are
    the ones of the image's shim and GRUB in boot-path-refcheck.txt, which another program wrote. Else {}. (podman may write lines of its own.)"""
    lines = [ln for ln in evidence.splitlines() if "bootupd-record" in ln]
    said = _RECORDS_RIGHT.fullmatch(lines[0]) if len(lines) == 1 else None
    if said is None:
        return {}
    versions = {"grub2": said[1], "shim": said[2]}
    return versions if set(_LOADER.findall(refcheck)) == set(versions.items()) else {}


def bootupd_records(touched: list[str], records: dict[str, str]) -> list[str]:
    """D-230: the lines of `touched` that are bootupd's two records, which hold versions and no code. Accepted only as changes ('C') and only if they are right."""
    own = {"C /usr/lib/bootupd", "C /usr/lib/bootupd/updates", "C /usr/lib/bootupd/updates/EFI.json", "C /usr/lib/bootupd/updates/BIOS.json"}
    return [t for t in touched if t in own] if records else []


_ALL_READ = re.compile(r"root-programs: (\d+) programs run with more rights than the person who starts them \((\d+) with file capabilities\), and all of them were read")
# The folders of the boot payload. "C" is a folder with something changed in it, or with another mode, so the folder itself counts too; only the two in which the build may
# write (D-115, D-230) are named by what they hold.
_PAYLOAD = re.compile(r"^(?:[ACD] /(?:usr/lib/(?:modules|efi|bootupd|ostree-boot)|boot)/.*|[AD] /usr/lib/modules|[ACD] /(?:usr/lib/(?:efi|bootupd|ostree-boot)|boot))$", re.M)


def listed_boot_files(log: str) -> bool:
    """K-10: the repository's list already names this image's kernel and initramfs. The build adds an entry of its own when it does not, and with that entry a
    PC vouches for itself while every other verifier says not_met: the release run of 0.1.10 noticed it only in the release test (E-505). Read from the end
    of the build log: the step that adds an entry, then the count of the finished list."""
    step = log.rfind("\n+ TGOS_IMAGE_VERSION=")
    return step >= 0 and "the image's own list gets" not in log[step:] and bool(
        re.search(r"^\d+ entries in /usr/lib/tgos/data/reference/boot-files\.json; 0 problems$", log[step:], re.M))


def judge_build(d: Path, repro: bool, release: bool = False) -> Judge:
    j = Judge()

    def read(name: str) -> str:
        p = d / name
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

    j.check("bootc container lint", "lint exit code: 0" in read("bootc-lint.txt"), str(d / "bootc-lint.txt"))
    diff = read("image-diff-vs-bazzite.txt")
    touched = _PAYLOAD.findall(diff)
    own = tgos_initramfs(touched, read("initramfs.txt"))       # D-115: kernel, modules, shim, GRUB stay the base's
    versions = right_records(read("bootupd-record.txt"), read("boot-path-refcheck.txt"))
    records = bootupd_records(touched, versions)
    rest = [t for t in touched if t not in own and t not in records]
    # Every TGOS build brings this folder, so a list without it is not the whole difference. (podman wrote "D" for what the second image has more: evidence/M4/0.1.8.)
    whole = bool(re.search(r"^[AD] /usr/lib/tgos$", diff, re.M))
    j.check("kernel, shim, GRUB and modules unchanged from Bazzite", whole and not rest,
            "; ".join(rest[:3]) or ("no change below the boot payload paths"
                                    + ("; the initramfs is TGOS's, as the build recorded it (D-115)" if own else "")
                                    + ("; bootupd's records name the image's shim and GRUB (D-230)" if records else "")
                                    if whole else "the difference is missing, or not whole"))
    j.check("shim and GRUB builds are in the reference lists", re.search(r"^missing: 0$", read("boot-path-refcheck.txt"), re.M),
            str(d / "boot-path-refcheck.txt"))
    if release:                                                # between two releases the initramfs changes, and the list names only releases
        listed = listed_boot_files(read("image-build.txt"))
        j.check("the list of published boot files names the image's kernel and initramfs (K-10)", listed,
                "no entry of the build's own" if listed else "the build added its own entry, or its log is not whole: docs/build-and-test.md, Publishing a version")
    # Without these two the records in the image could be as wrong as the base's (KI-275), or a program could run as root that nobody read, and the image would pass.
    j.check("bootupd's records name the image's shim and GRUB (D-230)", bool(versions), ", ".join(f"{k} {v}" for k, v in versions.items()) or str(d / "bootupd-record.txt"))
    programs = [ln for ln in read("root-programs.txt").splitlines() if "root-programs" in ln]
    j.check("every program with root's rights was read (D-231)", len(programs) == 1 and bool(_ALL_READ.fullmatch(programs[0])), (programs or ["root-programs.txt says nothing"])[0][:160])
    if repro:
        r = read("reproducibility.txt")
        j.check("bit-identical rebuild", "RESULT: identical image id" in r, (r.strip().splitlines() or ["missing"])[-1][:100])
    return j


_HEX64 = re.compile(r"[0-9a-f]{64}")
DEPLOYMENT_IMAGES = ("tgos", "tgos-nvidia")          # = tools/deployments.py IMAGES.values() (a test holds them equal)


def _read_output(text: str) -> list:
    """The JSON list that `tools/deployments.py read` printed, from the first line that starts with '['; lines before it
    (a banner, which may itself hold a '[') are ignored."""
    start = re.search(r"^\[", text, re.M)
    if start is None:
        raise ValueError("no JSON list")
    try:
        doc, _ = json.JSONDecoder().raw_decode(text[start.start():])
    except RecursionError:
        raise ValueError("nested too deeply") from None
    if not isinstance(doc, list) or not all(isinstance(d, dict) for d in doc):
        raise ValueError("not a list of deployments")
    return doc


def judge_deployments(files: list[Path], new: str, need: dict[str, int]) -> Judge:
    """D-115's K-11 needs each release image's .ostree.cfs digest in data/reference/deployments.json, and the release
    cannot list its own (docs/build-and-test.md, "Publishing a version", step 4). The release run reads the deployments of
    its VMs with tools/deployments.py read. Each read must show exactly one booted deployment: the release's image at
    version `new`, built with the build id `release`, with a well-formed digest. Every read of one image must give the same
    digest, since a release publishes one digest per image (E-231 step 6). `need` says how many reads each image needs: the
    desktop image has an updated VM and a fresh installation, the NVIDIA image only the switched VM."""
    j = Judge()
    digests: dict[str, dict[str, str]] = {}
    for f in files:
        label = f"{f.parent.name}/{f.name}"
        try:
            found = _read_output(f.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError) as e:
            j.check(f"{label}: read", False, f"cannot use it: {e}")
            continue
        booted = [d for d in found if d.get("booted") is True]
        if len(booted) != 1:
            j.check(f"{label}: one booted deployment", False, f"{len(booted)} booted of {len(found)}")
            continue
        d = booted[0]
        image, ver, build, cfs = d.get("image"), d.get("tgos_version"), d.get("build_id"), d.get("cfs_sha256")
        ok = (image in DEPLOYMENT_IMAGES and ver == new and build == "release" and isinstance(cfs, str)
              and _HEX64.fullmatch(cfs) is not None and not d.get("problem"))
        j.check(f"{label}: booted {image} {new}, build id release, digest read", ok,
                f"{str(d.get('deployment'))[:20]}: image {image!r:.40}, version {ver!r:.40}, build id {build!r:.40}, "
                f"cfs_sha256 {cfs!r:.70}" + (f", problem {str(d.get('problem'))[:120]!r}" if d.get("problem") else ""))
        if ok:
            digests.setdefault(image, {})[label] = cfs
    for image in sorted(set(need) | set(digests)):
        seen = digests.get(image, {})
        values = sorted(set(seen.values()))
        want = need.get(image, 1)
        j.check(f"{image}: one .ostree.cfs digest in {want} or more reads", len(seen) >= want and len(values) == 1,
                (f"cfs_sha256 {values[0]} ({', '.join(sorted(seen))})" if len(values) == 1 else
                 "the reads differ, so one digest per image does not hold for this release (E-231 question 2): "
                 + "; ".join(f"{lb}: {v}" for lb, v in sorted(seen.items())) if values else "no usable read"))
    return j


def judge_restarts(text: str) -> Judge:
    """`systemctl --failed` never lists a service that systemd starts again and again: it is "activating" between its tries. On every
    protected start of `dev` Bazzite's graphics card manager did that for as long as the PC ran (KI-228), and no stage of the release
    test noticed. LOG: a line `uptime: SECONDS`, then `systemctl show '*.service' -p Id -p NRestarts -p ActiveState -p SubState` (a block
    for each service; systemd prints the properties in its own order). A slow loop (a start that hangs until its limit, then a wait) has
    only a few restarts after five minutes, so a service that was started again and is waiting for the next try ("auto-restart") or
    still starting counts as a loop too, whatever its count. Not read: the services of the user's session, and a service without
    Restart= that D-Bus starts anew at each request (NRestarts stays 0)."""
    j = Judge()
    up = re.search(r"^uptime: (\d+)\s*$", text, re.M)
    j.check(f"read at least {RESTARTS_AFTER} s into the start", up is not None and int(up.group(1)) >= RESTARTS_AFTER,
            f"{up.group(1)} s" if up else "no 'uptime:' line")
    services: dict[str, int] = {}
    waiting: dict[str, str] = {}
    for block in re.split(r"\n\s*\n", text):
        props = dict(line.split("=", 1) for line in block.splitlines() if re.fullmatch(r"(Id|NRestarts|ActiveState|SubState)=.*", line))
        if props.get("Id", "").endswith(".service") and props.get("NRestarts", "").isdigit():
            services[props["Id"]] = int(props["NRestarts"])
            if int(props["NRestarts"]) >= 1 and (props.get("SubState") == "auto-restart" or props.get("ActiveState") == "activating"):
                waiting[props["Id"]] = props.get("SubState") or props.get("ActiveState", "")
    j.check("the restarts of the services were read", len(services) >= RESTARTS_MIN_SERVICES,
            f"{len(services)} services (at least {RESTARTS_MIN_SERVICES} expected)")
    loops = {s: n for s, n in sorted(services.items()) if n > RESTARTS_MAX}
    j.check(f"no service was started again more than {RESTARTS_MAX} times", not loops,
            ", ".join(f"{s} ({n} times)" for s, n in loops.items()) or f"highest {max(services.values(), default=0)}")
    j.check("no service that was started again is still waiting for its next try or starting", not waiting,
            ", ".join(f"{s} ({services[s]} times, {state})" for s, state in sorted(waiting.items())) or "none")
    return j


def _stage_lines(new: str) -> dict[str, list[tuple[str, str]]]:
    """lab/release-test.sh's `result` lines of each stage: a name, and the pattern of the text before ": RESULT: "."""
    v = re.escape(new)
    return {"update": [("refusals", "unsigned and foreign-signed images refused"),
                       ("update and rollback", rf"update \S+ -> {v}, rollback, roll-forward"),
                       ("deployment read", rf"deployment of {v} read for K-11 \(updated VM\)")],
            "fallback": [("back by itself", rf"{v} does not come up: back to \S+ by itself")],
            "runtime": [("no restarting service", "no service started again and again"), ("enforcement", "runtime enforcement")],
            "suite": [("security suite", "security suite")],
            "leave": [("leaving TGOS", "leaving TGOS")],
            "nvidia": [("NVIDIA-open image", "NVIDIA-open image"), ("deployment read", rf"deployment of the NVIDIA image {v} read for K-11")]}


def judge_stages(summary: str, build: str, new: str) -> Judge:
    """A stage that stopped because of a fault of the test itself can be run again alone on the same images (release-all.sh --start-at 2
    --stages). Then no single run says that step 2 passed, so this reads every run in summary.txt, which release-test.sh only ever
    appends to. For each stage the LAST run that had it counts, so a later failure takes an earlier pass away, and so does a later run
    that began and never ended. A run from before the build in release.txt tested other images and counts for nothing. The stages after
    `update` start from the snapshot that `update` makes, which outlives a new build: they count only from the last update run on. That
    the images are still the build's is release-all.sh's own check."""
    j = Judge()
    when = re.search(rf"^# TGOS {re.escape(new)} release build, (\S+)", build, re.M)

    def time_of(text: str) -> datetime | None:
        try:
            t = datetime.fromisoformat(text)
        except ValueError:
            return None
        return t if t.tzinfo is not None else None

    built = time_of(when.group(1)) if when else None
    j.check(f"the build of {new} has a time", built is not None, when.group(1) if when else "no 'release build' line")
    if not j.ok:
        return j
    runs: list[tuple[datetime, list[str], str, str]] = []       # end (or beginning, when it never ended), stages, block, what it is
    begun: tuple[datetime, list[str]] | None = None

    def aborted() -> None:
        if begun:
            runs.append((*begun, "", f"run that began {begun[0].isoformat()} and never ended"))

    for block in re.split(r"^(?=# TGOS )", summary, flags=re.M):
        head = re.match(rf"# TGOS {re.escape(new)} release test on \S+, stages (\S+), (started|finished) (\S+) ", block)
        t = time_of(head.group(3)) if head else None
        if t is None or t <= built:
            continue
        stages = head.group(1).split(",")
        if head.group(2) == "started":
            aborted()
            begun = (t, stages)
            continue
        if begun and begun[1] != stages:
            aborted()
        begun = None
        runs.append((t, stages, block, f"run that ended {t.isoformat()}"))
    aborted()
    runs.sort(key=lambda r: r[0])
    snapshot = max((t for t, stages, _, _ in runs if "update" in stages), default=None)
    for stage, wanted in _stage_lines(new).items():
        mine = [r for r in runs if stage in r[1]]
        if not mine:
            j.check(f"stage {stage}", False, "never run on this build")
            continue
        end, _, block, which = mine[-1]
        if snapshot is None or (stage != "fallback" and end < snapshot):
            j.check(f"stage {stage}", False, f"{which}: before the last update run, so from another snapshot")
            continue
        for name, w in wanted:
            lines = re.findall(rf"^{w}: (RESULT: .*)$", block, re.M)
            j.check(f"stage {stage}: {name}", len(lines) == 1 and lines[0].startswith("RESULT: PASS"),
                    f"{lines[0] if len(lines) == 1 else f'{len(lines)} results'}, {which}"
                    + (f" (run {len(mine)} of this stage)" if len(mine) > 1 else ""))
    return j


def _need(text: str) -> tuple[str, int]:
    image, sep, n = text.partition("=")
    if not sep or image not in DEPLOYMENT_IMAGES or not n.isdigit() or int(n) < 1:
        raise argparse.ArgumentTypeError(f"{text!r}: give IMAGE=N, IMAGE one of {', '.join(DEPLOYMENT_IMAGES)}, N 1 or more")
    return image, int(n)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="stage", required=True)
    for name in ("update", "negative", "fallback", "leave", "nvidia", "suite", "build", "restarts"):
        p = sub.add_parser(name)
        p.add_argument("path", type=Path)
        if name in ("update", "fallback"):
            p.add_argument("--from", dest="old", required=True)
            p.add_argument("--to", dest="new", required=True)
        if name == "nvidia":
            p.add_argument("--to", dest="new", required=True)
        if name == "build":
            p.add_argument("--repro", action="store_true")
            p.add_argument("--release", action="store_true", help="the image of a version that is to be published")
        if name == "suite":
            p.add_argument("--min-total", type=int, default=SUITE_TESTS)
    p = sub.add_parser("deployments")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--to", dest="new", required=True)
    p.add_argument("--need", type=_need, action="append", default=[], help="IMAGE=N: N reads of IMAGE must agree")
    p = sub.add_parser("stages")
    p.add_argument("path", type=Path)
    p.add_argument("--to", dest="new", required=True)
    p.add_argument("--build", type=Path, required=True, help="release.txt of step 1")
    a = ap.parse_args(argv)
    try:
        if a.stage == "deployments":
            j = judge_deployments(a.files, a.new, dict(a.need))
        elif a.stage == "build":
            j = judge_build(a.path, a.repro, a.release)
        elif a.stage == "stages":
            j = judge_stages(a.path.read_text(encoding="utf-8"), a.build.read_text(encoding="utf-8"), a.new)
        else:
            text = a.path.read_text(encoding="utf-8", errors="replace")
            j = {"update": lambda: judge_update(text, a.old, a.new), "negative": lambda: judge_negative(text),
                 "fallback": lambda: judge_fallback(text, a.old, a.new),
                 "leave": lambda: judge_leave(text), "nvidia": lambda: judge_nvidia(text, a.new),
                 "suite": lambda: judge_suite(json.loads(text), a.min_total), "restarts": lambda: judge_restarts(text)}[a.stage]()
    except (OSError, ValueError) as e:
        print(f"FAIL  {a.stage}: cannot judge {getattr(a, 'path', None) or ' '.join(map(str, a.files))}: {e}\nRESULT: FAIL")
        return 1
    print(j.report())
    return 0 if j.ok else 1


if __name__ == "__main__":
    sys.exit(main())
