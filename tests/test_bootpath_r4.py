"""Round 4 boot-path false-fail fixes (review FF3-1, FF3-3, FF3-4, FF3-6, FF3-8) and the remediation interface (FF3-9).

Every case is an HONEST boot built from a genuine vector (OVMF Secure Boot + swtpm: VIRTUAL TPM): the TPM's PCRs are the
replay of the case's log and the kernel's IMA sealed it (boot_aggregate over PCR 0-9 of that log, seal 'ok'), so only the
policy can reject it. The REAL Verifier appraises the remote cases; the local cases run evaluate() as `tgos status` does.
The regression tests fail on the pre-round-4 tree (/srv/tgos-lab/snap/pre-r4-20261203) and pass now
(evidence/fixes/round4/bootpath/r4b/counterfactual-*.txt); the guards marked 'stays failing' pass on both trees.
Verdicts are compared with the genuine control appraised the same way, so other checks' rules cannot mask a change here.

Genuine data: tests/vectors/tgos-dev-protected (TGOS 0.1.1 Protected Gaming Mode: shim 16.1-7 -> GRUB 2.12-83 -> kernel) and
tests/vectors/tgos-0.1.8-protected (TGOS 0.1.8, the same shim and GRUB, a newer kernel; every protected case runs on both);
tests/vectors/fc45-mokmanager (round 4: Fedora 45 cloud boot on which shim 16.1-7 ran MokManager for a pending MOK
request, the countdown expired and the boot continued: shim #31 -> MokManager #37 -> GRUB 2.12-81 #38 -> kernel #104;
evidence/fixes/round4/bootpath/r4b/vm_mokmanager.log); tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz (the
mmx64.efi of the rpm -K verified shim-x64-16.1-7 package, byte-identical in both TGOS 0.1.1 images).
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import shutil
import struct
import sys
import uuid
from pathlib import Path

import pytest
import test_ima_seal as S
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tgos.eventlog import ima, tcg, uefi
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, evaluate
from tgos.policy.wellknown import ShimAllowlist, WellKnownKeys
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
PROT = "tgos-dev-protected"
PROT_018 = "tgos-0.1.8-protected"      # the genuine TGOS 0.1.8 Protected Gaming Mode boot (same shim and GRUB, kernel 7.3.6)
# review RV18-5: every case built from a protected boot runs on both genuine vectors
PROTECTED = [pytest.param(PROT, id="0.1.1"), pytest.param(PROT_018, id="0.1.8")]
MMV = "fc45-mokmanager"
SHIM = "9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f"   # Fedora 45 shim-x64 16.1-7
MM = "e451b44e33891cbefa0fc09ce602f3b9a692c42933744779f34b134a9c91846c"     # its mmx64.efi (MokManager)
GRUB_81 = "a1f4e105059c2816e6f1a3a961fb66ae8ad273fe6cbbb04b37053f7b7949ff78"
GRUB_83 = "f29ae65741d350a1d73be8230dbfda62c6c63bcb00992f9b36931340ab5448be"
EV_APP = tcg.EV_EFI_BOOT_SERVICES_APPLICATION
CALLING = b"Calling EFI Application from Boot Option"
RETURNING = b"Returning from EFI Application from Boot Option"
DEVDB_GUID = "b9c2b4f4-bf5f-462d-8adf-c5c70ac35dad"
# TCG PFP 1.06 r52 Table 9 values as literals: the counterfactual run imports the pre-round-4 tcg module.
EV_SPDM_POLICY, EV_SPDM_AUTHORITY = 0x800000E3, 0x800000E4
OVMF_DXEFV, UIAPP = "7cb8bdc9-f8eb-4f34-aaea-3ee4af6516a1", "462caa21-7614-4503-836e-8ab6f4662331"


# --- harness ------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def vfy(tmp_path_factory):
    work = tmp_path_factory.mktemp("bootpath-r4")
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, work / "state")


def runtime(vm: str, extra: str = "") -> dict:
    """runtime.txt as lab/guest/capture-vectors.sh writes it (attester-reported; it can only add failures)."""
    kernel, cmdline, lockdown, lsm = ((VEC / vm / "runtime.txt").read_text().splitlines() + [""] * 4)[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": f"{cmdline} {extra}".strip(), "lockdown": level,
            "lsm": lsm.split(","), "virtualization": "kvm"}


def honest(vfy, vm: str, log_bytes: bytes, extra: str = "") -> dict:
    """The REAL Verifier on an honest boot whose log is `log_bytes`: the TPM holds its replay, IMA sealed it at boot."""
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    res = S.appraise(vfy, vm, log_bytes, pcrs, ima_bytes, runtime=runtime(vm, extra))
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok", res["boot"]["boot_seal"]
    return res


def verdict(res: dict) -> dict:
    return res["verdicts"]["eac_linux_v2_platform_requirements"]


def same_verdict(res: dict, control: dict) -> bool:
    return (verdict(res)["state"], verdict(res)["failing"]) == (verdict(control)["state"], verdict(control)["failing"])


def interp(raw: bytes) -> measured.MeasuredBoot:
    return measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS))


def local_checks(vm: str, raw: bytes, wk) -> dict:
    """evaluate() as `tgos status` runs it: log bound to the local TPM, the vector's MOK variables, seal ok."""
    mb = interp(raw)
    mv = {n: (VEC / vm / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    return {c.id: c for c in evaluate(mb, RuntimeState(), wk, ctx)}


def recs(raw: bytes) -> dict[int, bytes]:
    return {i: raw[a:b] for i, a, b in S.records(raw)}


def first(raw: bytes, pred) -> int:
    return next(e.index for e in tcg.parse(raw).events if pred(e))


def action(pcr: int, text: bytes, etype: int = tcg.EV_EFI_ACTION) -> bytes:
    return S.tcg_event(pcr, etype, text, text)


def image_event(path: str) -> bytes:
    fp = path.encode("utf-16-le") + b"\x00\x00"
    dp = bytes([4, 4]) + struct.pack("<H", 4 + len(fp)) + fp + bytes([0x7F, 0xFF, 4, 0])
    return struct.pack("<QQQQ", 0x7E000000, 0x40000, 0, len(dp)) + dp


def fv_image_event(fv: str, file: str) -> bytes:
    dp = (bytes([4, 7]) + struct.pack("<H", 20) + uuid.UUID(fv).bytes_le + bytes([4, 6]) + struct.pack("<H", 20)
          + uuid.UUID(file).bytes_le + bytes([0x7F, 0xFF, 4, 0]))
    return struct.pack("<QQQQ", 0x7E000000, 0x40000, 0, len(dp)) + dp


def app(data: bytes, digest_hex: str) -> bytes:
    """A PCR 4 boot application measured with the given Authenticode SHA-256 (what firmware/shim extend)."""
    sha256 = bytes.fromhex(digest_hex)
    return (struct.pack("<III", 4, EV_APP, 2) + struct.pack("<H", 0x0004) + hashlib.sha1(sha256).digest()
            + struct.pack("<H", 0x000B) + sha256 + struct.pack("<I", len(data)) + data)


def var_data(guid: str, name: str, data: bytes) -> bytes:
    n = name.encode("utf-16-le")
    return uuid.UUID(guid).bytes_le + struct.pack("<QQ", len(name), len(data)) + n + data


def with_kargs(vm: str, extra: str) -> bytes:
    """The genuine GRUB vector with `extra` appended to GRUB's 'linux' command and its kernel_cmdline, both re-measured
    exactly as GRUB measures them (the text after the label is hashed): the user added the karg with rpm-ostree."""
    raw = S.raw_log(vm)
    edits = {}
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = text[len(prefix):] + " " + extra
            edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
    return S.rewrite(raw, edits)


def device_cert_der() -> bytes:
    """A throwaway SPDM device CA (test-only)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TGOS test SPDM device CA")])
    now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(7).not_valid_before(now).not_valid_after(now + dt.timedelta(days=3650))
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER)


def esl(der: bytes) -> bytes:
    """One EFI_SIGNATURE_LIST holding one x509 EFI_SIGNATURE_DATA."""
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    return (uuid.UUID(uefi.EFI_CERT_X509_GUID).bytes_le + struct.pack("<III", 28 + 16 + len(der), 0, 16 + len(der))
            + owner + der)


def _refvalues():
    spec = importlib.util.spec_from_file_location("refvalues_tool_r4", ROOT / "tools" / "refvalues.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod             # Python 3.13: @dataclass looks its own module up in sys.modules
    spec.loader.exec_module(mod)
    return mod


def remediation(problem: str) -> str:
    fn = getattr(measured, "boot_problem_remediation", None)
    assert fn is not None, "measured.boot_problem_remediation is missing (round-4 interface)"
    return fn(problem) or ""


# === FF3-1: rollback across a GRUB update (bootupd never downgrades the ESP) ========================================
def installed_data(dest: Path, grub_versions: tuple[str, ...]) -> Path:
    """/usr/lib/tgos/data of a TGOS release whose GRUB allowlist lists exactly `grub_versions`."""
    d = dest / "usr" / "lib" / "tgos" / "data"
    shutil.copytree(ROOT / "data" / "wellknown-keys", d / "wellknown-keys")
    (d / "reference").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "reference" / "shim-allowlist.json", d / "reference" / "shim-allowlist.json")
    ref = json.loads((ROOT / "data" / "reference" / "grub-allowlist.json").read_text())
    (d / "reference" / "grub-allowlist.json").write_text(
        json.dumps(dict(ref, entries=[e for e in ref["entries"] if e["version"] in grub_versions])))
    return d


@pytest.fixture
def ostree(tmp_path, monkeypatch):
    """A booted ostree/bootc system after `bootc rollback`: the booted deployment N (its TGOS release lists GRUB 2.12-81
    only) runs `tgos status`; the rollback deployment N+1 (lists 2.12-81 and 2.12-83) put 2.12-83 on the ESP. The genuine
    tgos-dev-protected boot is exactly that ESP state: PCR 4 #37 is GRUB 2.12-83."""
    deploy = tmp_path / "ostree" / "deploy"
    booted = installed_data(deploy / "default" / "deploy" / "1111aaaa.0", ("2.12-81.fc45",))
    newer = installed_data(deploy / "default" / "deploy" / "2222bbbb.0", ("2.12-81.fc45", "2.12-83.fc45"))
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "ostree-booted").write_text("")
    # raising=False: on pre-round-4 code these names do not exist and nothing reads them (the test then fails)
    monkeypatch.setattr(measured, "DEFAULT_GRUB_ALLOWLIST", booted / "reference" / "grub-allowlist.json")
    monkeypatch.setattr(measured, "OSTREE_BOOTED", tmp_path / "run" / "ostree-booted", raising=False)
    monkeypatch.setattr(measured, "OSTREE_DEPLOY_ROOT", deploy, raising=False)
    monkeypatch.setattr(measured, "GRUB_ALLOWLIST_DROPIN_DIR", tmp_path / "etc" / "tgos" / "grub-allowlist.d", raising=False)
    return {"tmp": tmp_path, "booted": booted, "newer": newer, "wk": WellKnownKeys.load(booted / "wellknown-keys")}


@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_1_local_status_after_rollback_accepts_the_grub_another_installed_deployment_lists(ostree, vector):
    raw = S.raw_log(vector)
    assert interp(raw).boot_apps[1].sha256 == GRUB_83
    c = local_checks(vector, raw, ostree["wk"])
    assert c["MB-2"].status == PASS and c["K-1"].status == PASS, (c["MB-2"].detail, c["K-1"].detail)
    build = measured.grub_allowlist_for(ostree["wk"]).match(GRUB_83)
    assert build is not None and "TGOS deployment default/2222bbbb.0" in build.label


@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_1_without_another_deployment_the_unlisted_grub_is_named_with_the_bootupd_reason(ostree, vector):
    """Stays failing (fail closed) when no installed deployment lists it, but says what happened and what to do."""
    shutil.rmtree(ostree["newer"].parents[3])
    raw = S.raw_log(vector)
    c = local_checks(vector, raw, ostree["wk"])
    assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL
    bp = measured.tgos_boot_path(interp(raw), ostree["wk"].shims, measured.grub_allowlist_for(ostree["wk"]))
    problem = next(p for p in bp.problems if GRUB_83 in p)            # names the build: its full Authenticode digest
    assert "\\EFI\\fedora\\grubx64.efi" in problem and "never downgrades" in problem, problem
    text = remediation(problem)
    assert "bootupd" in text and "never downgrades" in text and "refvalues.py add-grub" in text and "systemd-boot" not in text


def _full_entry(version: str) -> dict:
    return next(e for e in json.loads((ROOT / "data" / "reference" / "grub-allowlist.json").read_text())["entries"]
                if e["version"] == version)


@pytest.mark.parametrize("bad", [None, "foreign CA", "no package_url", "refused core-image object", "not json",
                                 "wrong format"])
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_1_etc_dropin_is_used_only_when_every_entry_passes_the_checks(ostree, bad, vector):
    """Deployment N+1 is gone (pruned); the administrator listed the ESP's build in /etc/tgos/grub-allowlist.d."""
    shutil.rmtree(ostree["newer"].parents[3])
    entry = _full_entry("2.12-83.fc45")
    doc = {"format": "tgos-grub-allowlist/1", "entries": [entry]}
    if bad == "foreign CA":
        entry["signed_under"] = ["my-own-ca"]
    elif bad == "no package_url":
        entry.pop("package_url")
    elif bad == "refused core-image object":
        entry["core_image_objects"] = dict(entry["core_image_objects"], disable_tpm_string_pcr=1)
    elif bad == "wrong format":
        doc["format"] = "tgos-grub-allowlist/0"
    dropin = ostree["tmp"] / "etc" / "tgos" / "grub-allowlist.d"
    dropin.mkdir(parents=True)
    (dropin / "local.json").write_text("{not json" if bad == "not json" else json.dumps(doc))
    c = local_checks(vector, S.raw_log(vector), ostree["wk"])
    allow = measured.grub_allowlist_for(ostree["wk"])
    if bad is None:
        assert c["MB-2"].status == PASS and c["K-1"].status == PASS, c["K-1"].detail
        assert "local.json" in allow.match(GRUB_83).label and allow.skipped == []
    else:
        assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL and allow.match(GRUB_83) is None, bad
        assert len(allow.skipped) == 1 and "local.json" in allow.skipped[0], allow.skipped
        assert "local.json" in c["K-1"].detail                       # the skipped file is named in the problem


@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_1_the_union_is_for_local_appraisal_on_ostree_only(ostree, monkeypatch, tmp_path, vector):
    """Stays failing: no /run/ostree-booted (a verifier host) or an appraiser pinned to its own data directory never
    picks up other allowlists."""
    raw = S.raw_log(vector)
    monkeypatch.setattr(measured, "OSTREE_BOOTED", tmp_path / "absent", raising=False)
    assert local_checks(vector, raw, ostree["wk"])["K-1"].status == FAIL
    monkeypatch.setattr(measured, "OSTREE_BOOTED", ostree["tmp"] / "run" / "ostree-booted", raising=False)
    pinned = installed_data(tmp_path / "verifier", ("2.12-81.fc45",))   # e.g. tgos verifier --wellknown <dir>
    assert local_checks(vector, raw, WellKnownKeys.load(pinned / "wellknown-keys"))["K-1"].status == FAIL


@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_1_remote_verifier_names_the_unlisted_grub(vfy, vector):
    """G1: the ESP holds a Fedora-signed GRUB build the verifier does not list. Stays failing, with a specific text."""
    raw = S.raw_log(vector)
    gi = interp(raw).boot_apps[1].index                                    # GRUB: #37 in both vectors
    g = tcg.parse(raw).events[gi - 1]
    other = hashlib.sha256(b"Fedora 45 grub2-efi-x64 2.12-84.fc45 (not yet listed)").hexdigest()
    res = honest(vfy, vector, S.rewrite(raw, replace={gi: app(g.data, other)}))
    c = S.by_id(res)
    assert c["MB-2"]["status"] == FAIL and c["K-1"]["status"] == FAIL
    problems = c["K-1"]["evidence"]["boot_path"]["problems"]
    assert any(other in p and measured.P_GRUB_ROLLBACK in p for p in problems), problems
    assert "never downgrades" in remediation(next(p for p in problems if other in p))


# === FF3-3: harmless initcall_blacklist values and an ima_hash the kernel rejects ====================================
HARMLESS = ["initcall_blacklist=acpi_cpufreq_init", "initcall_blacklist=simpledrm_platform_driver_init",
            "initcall-blacklist=sysfb_init", "initcall_blacklist=amd_pstate_init,acpi_cpufreq_init", "ima_hash=SHA256",
            "ima_hash=Sha256 ima_hash=sha256"]


@pytest.mark.parametrize("extra", HARMLESS)
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_3_harmless_parameters_on_the_protected_entry_pass(vfy, extra, vector):
    control = honest(vfy, vector, S.raw_log(vector))
    res = honest(vfy, vector, with_kargs(vector, extra), extra)
    c = S.by_id(res)
    assert c["MB-2"]["status"] == PASS and c["K-6"]["status"] == PASS, (c["MB-2"]["detail"], c["K-6"]["detail"])
    assert same_verdict(res, control) and verdict(control)["state"] == "met_on_virtual_tpm", verdict(res)
    seal = measured.ima_seal_params(interp(with_kargs(vector, extra)).kernel_cmdline)
    assert seal.all() == [] and seal.ignored, seal


STILL_FAILING = {"initcall_blacklist=pci_iommu_init": "initcall_blacklist=pci_iommu_init",
                 "initcall_blacklist=foo_driver_init": "initcall_blacklist=foo_driver_init",
                 "initcall_blacklist=acpi_cpufreq_init,kexec_core_sysctl_init":
                     "initcall_blacklist=acpi_cpufreq_init,kexec_core_sysctl_init",
                 "initcall_blacklist=init_ima": "initcall_blacklist=init_ima",
                 "ima_hash=sha1": "ima_hash=sha1",
                 "ima_hash=SHA256 ima_hash=md5": "ima_hash=md5",
                 "ima_hash=sha1x": "ima_hash=sha1x"}


@pytest.mark.parametrize("extra", list(STILL_FAILING))
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_3_other_initcalls_and_effective_weak_hashes_still_fail_with_a_kargs_remediation(vfy, extra, vector):
    """Stays failing (MB-2 and K-6); the new part is the remediation that names the parameter to delete."""
    res = honest(vfy, vector, with_kargs(vector, extra), extra)
    c = S.by_id(res)
    assert c["MB-2"]["status"] == FAIL and c["K-6"]["status"] == FAIL and verdict(res)["state"] == "not_met"
    seal = measured.ima_seal_params(interp(with_kargs(vector, extra)).kernel_cmdline)
    token = STILL_FAILING[extra]
    finding = next(f for f in seal.all() if f.startswith(token + ":"))
    assert f"rpm-ostree kargs --delete={token}" in remediation(finding)
    assert f"rpm-ostree kargs --delete={token}" in remediation(f"protected boot command line not clean: {finding}")


def test_ff3_3_kernel_semantics_of_ima_hash_and_initcall_names():
    p = measured.ima_seal_params
    from tgos.policy import cmdline as kcmd
    for v in ("SHA256", "Sha1", "sha-256", "", "MD5"):           # match_string()/strncmp are case-sensitive and exact
        assert p(kcmd.parse(f"/vmlinuz ima_hash={v}")).all() == [], v
    for v in ("sha1", "md5", "sha1foo", "sha224", "sm3", "sha3-256"):   # accepted by the kernel and not SHA-256/384/512
        assert p(kcmd.parse(f"/vmlinuz ima_hash={v}")).weakens, v
    assert p(kcmd.parse("/vmlinuz initcall_blacklist=")).all() == []
    assert p(kcmd.parse("/vmlinuz tgos.mode=protected initcall_blacklist=Acpi_cpufreq_init")).protected_only  # strcmp
    assert all(not any(h in n for h in ("tpm", "crb", "tis", "ima")) for n in measured.HARMLESS_INITCALLS)


# === FF3-4: MokManager between shim and GRUB (a pending MOK request) =================================================
def test_ff3_4_genuine_mokmanager_boot_is_on_the_accepted_path(vfy):
    """tests/vectors/fc45-mokmanager is a genuine boot: shim 16.1-7 ran MokManager (#37), its countdown expired, shim
    started GRUB 2.12-81 (#38), GRUB the kernel (#104). Only the stock-Fedora checks that fc45-generic fails remain."""
    control = honest(vfy, "fc45-generic", S.raw_log("fc45-generic"))
    res = honest(vfy, MMV, S.raw_log(MMV))
    c = S.by_id(res)
    for i in ("MB-2", "SB-1", "SB-2", "SB-3", "K-1"):
        assert c[i]["status"] == PASS, (i, c[i]["detail"])
    assert same_verdict(res, control), (verdict(res), verdict(control))
    bp = measured.tgos_boot_path(interp(S.raw_log(MMV)), S.WK.shims, measured.grub_allowlist_for(S.WK))
    assert bp.ok and bp.mokmanager.sha256 == MM and bp.mokmanager.index == 37 and bp.grub_app.index == 38
    assert bp.kernel.index == 104 and "MokManager (#37" in bp.summary


def test_ff3_4_another_mokmanager_build_is_rejected_and_explained(vfy):
    """Stays failing; the new part is the wording ('MokManager ran on this boot') and the 'reboot once' remediation."""
    raw = S.raw_log(MMV)
    mm = tcg.parse(raw).events[37 - 1]
    res = honest(vfy, MMV, S.rewrite(raw, replace={37: app(mm.data, hashlib.sha256(b"other mmx64").hexdigest())}))
    c = S.by_id(res)
    assert c["MB-2"]["status"] == FAIL and c["K-1"]["status"] == FAIL
    problem = next(p for p in c["K-1"]["evidence"]["boot_path"]["problems"] if measured.P_MOKMANAGER in p)
    assert "Reboot once" in remediation(problem) and "UKI" not in problem


@pytest.mark.parametrize("case", ["mokmanager where the kernel belongs", "mokmanager twice", "mokmanager, no grub",
                                  "not listed with the shim that ran"])
def test_ff3_4_mokmanager_is_accepted_only_once_right_after_its_own_shim(case, tmp_path):
    """Guards (stay failing): the listed MokManager is accepted exactly between its own shim and GRUB."""
    raw = S.raw_log(MMV)
    r = recs(raw)
    wk = S.WK
    if case == "mokmanager where the kernel belongs":
        log = S.rewrite(raw, replace={37: None, 104: r[37]})
    elif case == "mokmanager twice":
        log = S.rewrite(raw, insert_before={38: r[37]})
    elif case == "mokmanager, no grub":
        log = S.rewrite(raw, replace={38: None})
    else:
        doc = json.loads((ROOT / "data" / "reference" / "shim-allowlist.json").read_text())
        for e in doc["entries"]:
            e.pop("mokmanager", None)
        (tmp_path / "shim.json").write_text(json.dumps(doc))
        wk = WellKnownKeys(S.WK.keys, ShimAllowlist.load(tmp_path / "shim.json"))
        wk.grubs = measured.grub_allowlist()
        log = raw
    c = local_checks(MMV, log, wk)
    assert c["K-1"].status == FAIL and c["MB-2"].status == FAIL, (case, c["K-1"].detail)


def test_ff3_4_listed_mokmanager_is_the_genuine_signed_image():
    rv = _refvalues()
    data = gzip.decompress((ROOT / "tests" / "fixtures" / "shim" / "fedora-45-shim-x64-16.1-7.mmx64.efi.gz").read_bytes())
    assert hashlib.sha256(data).hexdigest() == "ed4442fa88cccba3a9e6a32d21a8f4c56bf5aab184f1fb9aadde8d3a9d04dc27"
    assert rv.is_mokmanager(data) and rv.authenticode_digest(data).hex() == MM
    assert rv.vendor_signed(rv.describe_mokmanager(data, rv.vendor_cas())) == ["fedora-secure-boot-ca-20200709"]
    shim = gzip.decompress((ROOT / "tests" / "fixtures" / "shim" / "fedora-45-shim-x64-16.1-7.shimx64.efi.gz").read_bytes())
    assert not rv.is_mokmanager(shim)
    assert S.WK.shims.mokmanagers(SHIM) == frozenset({MM})
    assert tcg.parse(S.raw_log(MMV)).events[37 - 1].digests["sha256"].hex() == MM      # what shim measured
    assert rv.verify_allowlist(rv.DEFAULT_SHIM_ALLOWLIST) == []


@pytest.mark.parametrize("mm", ["not a list", [{"authenticode_sha256": "zz"}], [{"authenticode_sha256": MM}],
                                [{"authenticode_sha256": SHIM, "signed_under": ["x"]}]])
def test_ff3_4_malformed_mokmanager_records_are_rejected_by_the_loader(tmp_path, mm):
    doc = json.loads((ROOT / "data" / "reference" / "shim-allowlist.json").read_text())
    entry = next(e for e in doc["entries"] if e["authenticode_sha256"] == SHIM)
    entry["mokmanager"] = mm
    (tmp_path / "shim.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        ShimAllowlist.load(tmp_path / "shim.json")


# === FF3-6: firmware applications and boot attempts before shim ======================================================
def _preshim(case: str, vm: str = PROT) -> bytes:
    raw = S.raw_log(vm)
    calling = first(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_ACTION)
    db_auth = first(raw, lambda e: e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_AUTHORITY)
    if case == "setup/boot-menu application (UiApp) before 'Calling'":
        ui = S.tcg_event(4, EV_APP, fv_image_event(OVMF_DXEFV, UIAPP), b"OVMF UiApp Authenticode (illustrative)")
        return S.rewrite(raw, insert_before={calling: ui})
    usb = S.tcg_event(4, EV_APP, image_event("\\EFI\\BOOT\\BOOTX64.EFI"), b"removable media loader (illustrative)")
    return S.rewrite(raw, insert_before={db_auth: usb + action(4, RETURNING) + action(4, CALLING)})


@pytest.mark.parametrize("case", ["setup/boot-menu application (UiApp) before 'Calling'",
                                  "boot option that ran and returned, then TGOS"])
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_6_firmware_events_before_shim_are_named_as_such_and_k1_still_fails(vfy, case, vector):
    raw = _preshim(case, vector)
    mb = interp(raw)
    assert mb.anomalies == [], mb.anomalies             # not 'post-boot PCR extension': PCR 4 order is TPM-bound
    res = honest(vfy, vector, raw)
    c = S.by_id(res)
    assert c["K-1"]["status"] == FAIL and c["MB-2"]["status"] == FAIL and verdict(res)["state"] == "not_met"
    assert measured.P_PRESHIM in c["MB-2"]["detail"] and measured.P_PRESHIM in c["K-1"]["detail"]
    assert "post-boot PCR extension" not in c["MB-2"]["detail"]
    problem = next(p for p in c["K-1"]["evidence"]["boot_path"]["problems"] if measured.P_PRESHIM in p)
    assert "Boot TGOS directly" in remediation(problem)


@pytest.mark.parametrize("marker", ["EV_OMIT_BOOT_DEVICE_EVENTS replaces 'Calling'", "PFP 1.06 'Booting to <Boot####>'",
                                    "EV_ACTION 'Returned Ready to Boot'"])
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_6_pfp_boot_manager_markers_before_any_application_are_not_applications(vfy, marker, vector):
    """PFP 1.06 r52: EV_OMIT_BOOT_DEVICE_EVENTS ('BOOT ATTEMPTS OMITTED', Table 9) is measured once instead of the
    per-attempt 'Calling ...', every UEFI application is still measured (3.3.4.5); 'Booting to <Boot####> Option'
    (Table 30) and 'Returned Ready to Boot' (Table 29) are PCR 4 boot-manager strings. Classified by digest."""
    raw = S.raw_log(vector)
    calling = first(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_ACTION)
    if marker.startswith("EV_OMIT"):
        log = S.rewrite(raw, replace={calling: S.tcg_event(4, tcg.EV_OMIT_BOOT_DEVICE_EVENTS, b"BOOT ATTEMPTS OMITTED")})
    elif marker.startswith("PFP 1.06"):
        log = S.rewrite(raw, insert_before={calling + 1: action(4, b"Booting to Boot0001 Option")})
    else:
        log = S.rewrite(raw, insert_before={calling: action(4, b"Returned Ready to Boot", tcg.EV_ACTION)})
    control = honest(vfy, vector, raw)
    res = honest(vfy, vector, log)
    c = S.by_id(res)
    assert c["MB-2"]["status"] == PASS and c["K-1"]["status"] == PASS, (c["MB-2"]["detail"], c["K-1"]["detail"])
    assert same_verdict(res, control)
    assert [a.sha256 for a in interp(log).boot_apps] == [a.sha256 for a in interp(raw).boot_apps]   # shim, GRUB, kernel


@pytest.mark.parametrize("case,vector", [
    pytest.param(c, v.values[0], id=f"{c}-{v.id}") for c in ("marker after the kernel", "preloader relabelled as 'Booting to'")
    for v in PROTECTED] + [pytest.param("UKI boot with an application before shim", None, id="UKI boot with an application before shim")])
def test_ff3_6_guards(case, vector):
    """Guards (stay failing): a marker after the kernel is post-boot tampering; a 'Booting to' text whose digest is not
    that string's hash is an application; off the GRUB path pre-shim markers stay an MB-2 anomaly (FF3-6 wording)."""
    if case == "marker after the kernel":
        raw = S.raw_log(vector) + action(4, CALLING)
        mb = interp(raw)
        bp = measured.tgos_boot_path(mb, S.WK.shims, measured.grub_allowlist())
        assert mb.anomalies and any(measured.P_ACTION_AFTER_KERNEL in p for p in bp.problems)
        assert "tampering" in remediation(next(p for p in bp.problems if measured.P_ACTION_AFTER_KERNEL in p))
        c = local_checks(vector, raw, S.WK)
    elif case == "preloader relabelled as 'Booting to'":
        raw = S.raw_log(vector)
        calling = first(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_ACTION)
        pre = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Booting to Boot0001 Option", b"unsigned pre-loader image")
        raw = S.rewrite(raw, insert_before={calling + 1: pre})
        assert interp(raw).boot_apps[0].type_name == "EV_EFI_ACTION"         # its digest is not the string's hash
        c = local_checks(vector, raw, S.WK)
        assert "unknown first-stage boot application" in c["K-1"].detail
    else:
        raw = S.raw_log("fc45-uki")
        calling = first(raw, lambda e: e.pcr == 4 and e.type == tcg.EV_EFI_ACTION)
        ui = S.tcg_event(4, EV_APP, fv_image_event(OVMF_DXEFV, UIAPP), b"OVMF UiApp Authenticode (illustrative)")
        raw = S.rewrite(raw, insert_before={calling: ui})
        mb = interp(raw)
        assert mb.bootloader != "grub" and any(measured.P_PRESHIM in a for a in mb.anomalies), mb.anomalies
        c = local_checks("fc45-uki", raw, S.WK)
    assert c["K-1"].status == FAIL and c["MB-2"].status == FAIL, (case, c["MB-2"].detail)


# === two GRUB kernel loads: both layers (E-248 review RR-5) ============================================================
def _two_kernel_loads(vm: str, extra: str) -> bytes:
    """The genuine boot with a second GRUB 'linux' command and its kernel_cmdline before the initrd, as GRUB measures them;
    `extra` is appended to the second pair (the line GRUB would boot, while a reader of the first sees the genuine one)."""
    raw = S.raw_log(vm)
    p8 = list(tcg.parse(raw).by_pcr(8))
    lin = next(e for e in p8 if e.data.startswith(b"grub_cmd: linux "))
    kc = next(e for e in p8 if e.data.startswith(b"kernel_cmdline: "))
    second = b""
    for ev in (lin, kc):
        text = ev.data.rstrip(b"\x00").decode() + (" " + extra if extra else "")
        body = text.split(": ", 1)[1]
        second += S.tcg_event(8, tcg.EV_IPL, text.encode() + b"\x00", body.encode())
    after = next(e for e in p8 if e.index > kc.index)                    # the initrd command
    return S.rewrite(raw, insert_before={after.index: second})


@pytest.mark.parametrize("extra", ["", "nopti"], ids=["same-line-twice", "second-line-weaker"])
@pytest.mark.parametrize("vector", PROTECTED)
def test_two_grub_kernel_loads_fail_in_the_log_and_on_the_boot_path(vfy, vector, extra):
    """Two 'linux' commands leave the booted kernel and its command line ambiguous. interpret() makes that an anomaly
    (MB-2, and K-1 through it), and tgos_boot_path() refuses the path on its own (P_NOT_GRUB_LOADED). The review found the
    second layer guarded by no test: removing `or mb.kernel_loads != 1` changed no verdict. Both are asserted here."""
    raw = _two_kernel_loads(vector, extra)
    mb = interp(raw)
    assert mb.kernel_loads == 2 and any("2 kernel loads" in a for a in mb.anomalies), mb.anomalies
    bp = measured.tgos_boot_path(mb, S.WK.shims, measured.grub_allowlist())
    assert any(p.startswith(measured.P_NOT_GRUB_LOADED) for p in bp.problems), bp.problems
    c = local_checks(vector, raw, S.WK)
    assert {k: c[k].status for k in ("MB-2", "K-1", "K-10")} == {"MB-2": FAIL, "K-1": FAIL, "K-10": FAIL}
    assert measured.P_NOT_GRUB_LOADED in c["K-1"].detail, c["K-1"].detail
    res = honest(vfy, vector, raw)
    assert verdict(res)["state"] == "not_met" and {"MB-2", "K-1"} <= set(verdict(res)["failing"]), verdict(res)


# === FF3-8: PCR 7 SPDM device policy and device authority (TCG PFP 1.06) ============================================
def _spdm_boot(policy_where: str = "before separator", authority_name: tuple[str, str] = (DEVDB_GUID, "devdb"),
               authority_type: int = EV_SPDM_AUTHORITY, der: bytes | None = None, vm: str = PROT) -> bytes:
    raw = S.raw_log(vm)
    der = der or device_cert_der()
    sep7 = first(raw, lambda e: e.pcr == 7 and e.type == tcg.EV_SEPARATOR)
    db_auth = first(raw, lambda e: e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_AUTHORITY)
    policy = S.tcg_event(7, EV_SPDM_POLICY, var_data(DEVDB_GUID, "devdb", esl(der)))
    owner = uuid.UUID("11111111-2222-3333-4444-555555555555").bytes_le
    auth = S.tcg_event(7, authority_type, var_data(authority_name[0], authority_name[1], owner + der))
    ins = {db_auth: auth}
    ins[sep7 if policy_where == "before separator" else db_auth] = policy + (ins.get(db_auth, b"")
                                                                             if policy_where != "before separator" else b"")
    return S.rewrite(raw, insert_before=ins)


@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_8_spdm_device_policy_and_authority_are_bound_and_evaluated_not_anomalies(vfy, vector):
    raw = _spdm_boot(vm=vector)
    mb = interp(raw)
    assert mb.anomalies == [] and mb.pcr7_unexplained == [] and mb.unbound_events == []
    assert len(mb.spdm_device_policy) == 1 and "1 signature entry" in mb.spdm_device_policy[0]
    assert [a.subject for a in mb.device_authorities] == ["CN=TGOS test SPDM device CA"]
    assert all(a.variable != "devdb" for a in mb.authorities)            # never counted as a boot authority
    warn = measured.device_authority_warning(mb, S.WK)
    assert "CN=TGOS test SPDM device CA" in warn and "not a well-known key" in warn and "Epic has not said" in warn
    control = honest(vfy, vector, S.raw_log(vector))
    res = honest(vfy, vector, raw)
    c = S.by_id(res)
    assert c["MB-2"]["status"] == PASS and c["K-1"]["status"] == PASS and c["SB-2"]["status"] != FAIL, c["SB-2"]["detail"]
    assert same_verdict(res, control), verdict(res)


@pytest.mark.parametrize("case", ["db authority relabelled as an SPDM device authority", "devdb policy after the separator",
                                  "SPDM event whose data contradicts its digest"])
@pytest.mark.parametrize("vector", PROTECTED)
def test_ff3_8_guards(case, vector):
    """Guards (stay failing): the digest-bound variable name decides, so a 'db' authority cannot hide behind the SPDM
    type; the device policy is configuration measured before the separator; unbound data is never read."""
    if case.startswith("db authority"):
        raw = _spdm_boot(authority_name=(uefi.EFI_IMAGE_SECURITY_DATABASE, "db"), vm=vector)
    elif case.startswith("devdb policy"):
        raw = _spdm_boot(policy_where="after separator", vm=vector)
    else:
        raw = _spdm_boot(vm=vector)
        r = recs(raw)
        idx = first(raw, lambda e: e.type == EV_SPDM_AUTHORITY)
        rec = bytearray(r[idx])
        rec[-1] ^= 0xFF                                                   # data no longer what was hashed
        raw = S.rewrite(raw, replace={idx: bytes(rec)})
    mb = interp(raw)
    c = local_checks(vector, raw, S.WK)
    assert mb.anomalies or mb.unbound_events
    assert c["MB-2"].status == FAIL, (case, c["MB-2"].detail)
    if not case.startswith("devdb policy"):
        assert mb.pcr7_unexplained and c["SB-2"].status == FAIL and c["K-1"].status == FAIL, (case, c["SB-2"].detail)


# === FF3-9 interface: a specific remediation for every problem kind measured.py produces ============================
def test_boot_problem_remediation_covers_every_problem_kind():
    cases = {
        f"2 PCR 4 application(s) ... {measured.P_PRESHIM} (...)": "Boot TGOS directly",
        f"... {measured.P_MOKMANAGER} (it is logged as MokManager ...)": "Reboot once",
        f"... {measured.P_GRUB_UNLISTED} (2 builds): ... - {measured.P_GRUB_ROLLBACK}, so ...": "never downgrades",
        f"... {measured.P_GRUB_UNLISTED} (2 builds) - TGOS accepts exactly shim -> GRUB -> kernel; {measured.P_DIRECT}":
            "without load options",
        "#36: shim measured MokSBState - shim's image validation is disabled": "mokutil --enable-validation",
        "#9: firmware measured 'UEFI Debug Mode' into PCR 7": "debug mode",
        "initcall_blacklist=foo_init: blacklists foo_init - not an initcall": "--delete=initcall_blacklist=foo_init",
        "protected boot command line not clean: ima_hash=sha1: IMA's boot_aggregate": "--delete=ima_hash=sha1",
        "elfcorehdr=0x1000: declares a kdump capture kernel, in which ima=off is honoured": "--delete=elfcorehdr=0x1000",
        f"firmware action 'Calling EFI Application from Boot Option' (PCR 4 #95) {measured.P_ACTION_AFTER_KERNEL}":
            "tampering",
        f"1 PCR 4 {measured.P_APPS_AFTER_KERNEL} (#96)": "post-boot",
        f"... before any kernel measurement: {measured.P_ACTION_ON_PATH} and another boot attempt followed":
            "bootupctl update",
        "#40: firmware action 'Returning from EFI Application from Boot Option' in PCR 4 after the first boot "
        "application (shim, #31) - a boot application returned to the firmware and another boot attempt followed":
            "another boot option ran",
        f"{measured.P_NO_KERNEL}: shim measures": "GRUB must load the kernel",
        f"shim's PCR 14 measurement of MokList {measured.P_MOK_MISSING}": "PCR 14",
        f"{measured.P_NOT_GRUB_LOADED}: PCR 8 holds no single GRUB 'linux' command": "one 'linux' command",
        f"{measured.P_PCR9_STUB} (#50 ...)": "PCR 9",
        "#12: additional kernel_cmdline-like measurement in PCR 8 (post-boot PCR 8 extension?)": "tampering",
        "#12: PCR 7 EV_EFI_SPDM_DEVICE_AUTHORITY whose digest-bound data names the variable 'db' (relabelled event?)":
            "tampering",
    }
    for problem, want in cases.items():
        text = remediation(problem)
        assert want in text, (problem, text)
        assert "systemd-boot" not in text
    assert measured.boot_problem_remediation("protected boot command line not clean: double-quote characters") is None
    assert measured.boot_problem_remediation("") is None
