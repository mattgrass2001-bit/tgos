"""Kernel-exact command-line semantics and IOMMU policy (review policy-1, -3, -4, -6, -8, -10).

Every attack is replayed on the genuine Fedora 45 GRUB boot (tests/vectors/fc45-generic): GRUB's two PCR 8
measurements of the kernel load ('grub_cmd: linux <argv>' and 'kernel_cmdline: <grub_create_loader_cmdline(argv)>')
are redone for the attacker's `linux` arguments with recomputed digests, so tcg.check_all() is empty and the PCR 8
grammar pairs them exactly as on real hardware. The log is then appraised the way the remote verifier does (quote,
replay and IMA seal verified; the attester's runtime section claims a clean protected boot - it is attester data) and
the way the local dashboard does. The genuine protected boot built the same way must still be 'met'.
"""
from __future__ import annotations

import copy
import hashlib
import os
import string
import struct
from pathlib import Path

import pytest

from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, UNKNOWN, WARN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors
from pm2_support import enforcement_ok

REPO = Path(__file__).resolve().parents[1]
VM = REPO / "tests" / "vectors" / "fc45-generic"
WK = WellKnownKeys.load()
RAW = (VM / "eventlog.bin").read_bytes()
LOG = tcg.parse(RAW)
MOK = {n: (VM / "mok" / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
ALG_ID = {"sha1": 0x0004, "sha256": 0x000B}
OGC_CONFIG_LSM = "yama,integrity,selinux,bpf,landlock,ipe"     # CONFIG_LSM of the Bazzite OGC 7.3.5 kernel

STOCK_ARGV = next(e for e in LOG.events if e.pcr == 8 and e.text().startswith("kernel_cmdline: ")).text()[16:].split(" ")


def _protected_kargs() -> list[str]:
    out = []
    for line in (REPO / "data" / "protected-kargs.conf").read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line.replace("@LSM@", OGC_CONFIG_LSM))
    return out


PROTECTED = _protected_kargs()


def without(prefix: str) -> list[str]:
    return [a for a in PROTECTED if not a.startswith(prefix)]


# Attester runtime claiming a clean protected boot (remote: attester-supplied JSON; local: an honest Intel desktop).
CLEAN_RUNTIME = dict(
    kernel_release="7.3.5-ogc3.1.fc45.x86_64", lockdown="integrity", lsm=("lockdown,capability," + OGC_CONFIG_LSM).split(","),
    sig_enforce=True, kexec_load_disabled=1, tainted=0, iommu_groups=6, iommu_domain_types=["DMA"] * 6,
    dmar_or_ivrs_present=True, selinux="enforcing", ptrace_scope=1, unprivileged_bpf_disabled=1, kptr_restrict=1,
    perf_event_paranoid=2, randomize_va_space=2, secure_boot_efivar=1, setup_mode_efivar=0, tpm_present=True,
    tpm_version=2, eventlog_present=True, virtualization="none", cpu_vendor="GenuineIntel",
    cpu_flags=["smep", "smap", "umip"], chassis_type=3)


def grub_cmdline(argv: list[str]) -> str:
    """grub-core/lib/cmdline.c grub_create_loader_cmdline(): backslash-escape \\ ' and " (a valid \\xHH passes through),
    wrap an argument that contains a space in double quotes, join with single spaces."""
    parts = []
    for a in argv:
        out, i = [], 0
        while i < len(a):
            hh = a[i + 2:i + 4]
            if a[i] == "\\" and a[i + 1:i + 2] == "x" and len(hh) == 2 and all(c in string.hexdigits for c in hh):
                out.append(a[i:i + 4])
                i += 4
                continue
            if a[i] in "\\'\"":
                out.append("\\")
            out.append(a[i])
            i += 1
        s = "".join(out)
        parts.append(f'"{s}"' if " " in a else s)
    return " ".join(parts)


def _pcr8(prefix: bytes, body: bytes) -> tcg.Event:
    return tcg.Event(0, 8, tcg.EV_IPL, {"sha1": hashlib.sha1(body).digest(), "sha256": hashlib.sha256(body).digest()},
                     prefix + body + b"\x00")


def log_for(argv: list[str]) -> bytes:
    """The genuine log with GRUB's measurements of the kernel load redone for `argv` (one character per byte)."""
    events = [copy.deepcopy(e) for e in LOG.events]
    i_cmd = next(i for i, e in enumerate(events) if e.pcr == 8 and e.text().startswith("grub_cmd: linux "))
    i_kcl = next(i for i, e in enumerate(events) if e.pcr == 8 and e.text().startswith("kernel_cmdline: "))
    events[i_cmd] = _pcr8(b"grub_cmd: ", ("linux " + " ".join(argv)).encode("latin-1"))
    events[i_kcl] = _pcr8(b"kernel_cmdline: ", grub_cmdline(argv).encode("latin-1"))
    size = struct.unpack_from("<I", RAW, 28)[0]
    out = bytearray(RAW[:32 + size])
    for ev in events:
        out += struct.pack("<III", ev.pcr, ev.type, len(ev.digests))
        for name, digest in ev.digests.items():
            out += struct.pack("<H", ALG_ID[name]) + digest
        out += struct.pack("<I", len(ev.data)) + ev.data
    return bytes(out)


def appraise(argv: list[str], mode: str = "remote", **runtime):
    log = tcg.parse(log_for(argv))
    assert tcg.check_all(log) == []                  # the crafted measurements are digest-consistent
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.anomalies == [] and mb.bootloader == "grub", mb.anomalies   # GRUB-shaped: nothing else trips
    common = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, MOK), mok_variables=MOK, boot_seal="ok")
    ctx = (EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, **common)
           if mode == "remote" else EvalContext(mode="local", **common))
    # D-009: locally, an honest protected boot also reports its runtime enforcement (PM-2); remotely an agent may
    # report it or not (n/a). The facts follow the measured line, so a test's own runtime values still decide K-9.
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mode == "local" else {}
    checks = evaluate(mb, RuntimeState(**dict(CLEAN_RUNTIME, **dict(facts, **runtime))), WK, ctx)
    return mb, {c.id: c for c in checks}, eac_v2_verdict(checks)


def clean(argv: list[str], v: dict) -> bool:
    """[control] Nothing on the line counts against it: met with TGOS's mark; without it only K-10 is open (D-330)."""
    if "tgos.mode=protected" in argv:
        return v["state"] == "met"
    return (v["state"], v["failing"], v["not_evaluated"], v["unverified"]) == ("not_met", [], [], ["K-10"])


# --- the genuine vectors still pass -------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["remote", "local"])
def test_genuine_protected_boot_is_met(mode):
    mb, c, v = appraise(STOCK_ARGV + PROTECTED, mode)
    assert v["state"] == "met", (v, {i: (c[i].status, c[i].detail) for i in v["failing"] + v["unverified"]})
    assert mb.kernel_cmdline.protected and kcmd.integrity_problems(mb.kernel_cmdline) == []
    assert all(c[i].status == PASS for i in ("MB-2", "K-2", "K-3", "K-4", "IO-1", "IO-2", "K-6"))


def test_genuine_measured_strings_parse_like_the_kernel():
    mb = measured.interpret(LOG)
    cmd = mb.kernel_cmdline
    assert cmd.image == "(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64" and cmd.malformed == [] and not cmd.dashes
    assert cmd.params[0] == ("no_timer_check", None) and cmd.last("rootflags") == "subvol=root"
    # /proc/cmdline of the same boot (BOOT_IMAGE= prefix) yields the same parameters (MB-3 compares them)
    proc = (VM / "runtime.txt").read_text().splitlines()[1]
    assert kcmd.parse(proc).params == cmd.params and kcmd.parse(proc).image == cmd.image


# --- policy-1: an exact port of next_arg()/parse_args(), never shlex -----------------------------------------------

@pytest.mark.parametrize("line, params, rest", [
    ('a="b c" d', [("a", "b c"), ("d", None)], None),
    ('"a b=c"', [("a b", "c")], None),                             # leading quote of the token dropped
    ('"a"=b', [('a"', "b")], None),                                # quotes do not delimit names
    ("=x=y", [("=x", "y")], None),                                 # an '=' at index 0 is not the separator
    ('a="b"c"d" e', [("a", 'b"c"d'), ("e", None)], None),          # only the outer value quotes go
    ('a=x\\"b c', [("a", 'x\\"b c')], None),                       # no escape character: the quote toggles
    ("a\tb\nc\vd\fe\rf\xa0g", [(x, None) for x in "abcdefg"], None),   # kernel isspace() incl. \v \f and 0xA0
    ("x -- lockdown=integrity", [("x", None)], "lockdown=integrity"),
    ('x "--" lockdown=integrity', [("x", None)], "lockdown=integrity"),   # the quoted form stops parsing too
    ("x --=1 y", [("x", None), ("--", "1"), ("y", None)], None),   # '--' with a value does not
])
def test_next_arg_port(line, params, rest):
    assert kcmd.parse_args(line) == (params, rest)


def test_quote_wrapped_protected_tokens_are_not_seen():
    """A1: the player puts tgos.x=" before and tgos.y=" after the protected tokens. GRUB measures tgos.x=\\" ...; the
    kernel's quote toggling swallows everything into tgos.x's value. shlex saw the protected tokens."""
    argv = STOCK_ARGV + ['tgos.x="'] + PROTECTED + ['tgos.y="']
    mb, c, v = appraise(argv)
    cmd = mb.kernel_cmdline
    assert "lockdown=integrity" in cmd.last("tgos.x") and cmd.last("lockdown") is None and cmd.last("tgos.mode") is None
    assert v["state"] == "not_met" and {"MB-2", "K-2", "K-3", "K-4", "IO-1"} <= set(v["failing"])
    assert cmd.protected and "not clean" in c["MB-2"].detail      # it still claims protected mode: strict rules apply
    honest = dict(lockdown="none", sig_enforce=False, kexec_load_disabled=0, iommu_groups=0, iommu_domain_types=[])
    assert appraise(argv, "local", **honest)[2]["state"] == "not_met"


def test_quote_in_the_kernel_image_path_swallows_the_protected_tokens():
    """GRUB's first argument (the kernel path, e.g. a copy of the signed kernel named vmlinuz") is part of the kernel's
    BOOT_IMAGE= value: its escaped quote opens a quoted run that ends at tgos.y=\\". The verifier parses the measured
    string as "BOOT_IMAGE=" + string, exactly like the kernel, so it does not see the swallowed tokens either."""
    argv = ['(hd0,gpt3)/boot/vmlinuz"'] + STOCK_ARGV[1:] + PROTECTED + ['tgos.y="']
    mb, c, v = appraise(argv)
    cmd = mb.kernel_cmdline
    assert cmd.image.startswith('(hd0,gpt3)/boot/vmlinuz\\"') and "lockdown=integrity" in cmd.image
    assert cmd.params == [] and {"MB-2", "K-3", "K-4", "IO-1"} <= set(v["failing"])


def test_grub_quoted_argument_smuggling_iommu_pt_is_seen_and_rejected():
    """A2: one GRUB argument 'tgos.note=a" iommu=pt "b' is measured as "tgos.note=a\\" iommu=pt \\"b"; the kernel
    applies iommu=pt. The verifier now sees it (IO-1), and the protected line is not clean (MB-2)."""
    mb, c, v = appraise(STOCK_ARGV + PROTECTED + ['tgos.note=a" iommu=pt "b'])
    assert ("iommu", "pt") in mb.kernel_cmdline.params
    assert c["IO-1"].status == FAIL and "iommu=pt" in c["IO-1"].detail
    assert c["MB-2"].status == FAIL and "not clean" in c["MB-2"].detail and "iommu=pt" in c["K-6"].detail
    assert v["state"] == "not_met"


@pytest.mark.parametrize("arg", ["tgos.a=x\x0biommu=pt", "tgos.a=x\x0ciommu=pt", "tgos.a=x\xa0iommu=pt"])
def test_unquoted_kernel_whitespace_inside_one_grub_argument(arg):
    """GRUB neither escapes nor quotes \\v, \\f or a raw 0xA0 byte; the kernel splits there and applies iommu=pt."""
    mb, c, v = appraise(STOCK_ARGV + PROTECTED + [arg])
    assert c["MB-2"].status == FAIL and c["IO-1"].status == FAIL and v["state"] == "not_met"


def test_raw_bytes_are_tokenised_exactly_and_non_utf8_is_malformed():
    cmd = kcmd.parse(b"(hd0)/vmlinuz tgos.a=x\xa0iommu=pt tgos.mode=protected")   # digest-bound bytes, latin-1
    assert ("iommu", "pt") in cmd.params and cmd.malformed and "UTF-8" in cmd.malformed[0]
    text = kcmd.parse("(hd0)/vmlinuz tgos.a=x\ufffdiommu=pt")                     # bytes already lost in decoding
    assert text.malformed and "U+FFFD" in text.malformed[0]
    nbsp = kcmd.parse("(hd0)/vmlinuz tgos.a=x\u00a0iommu=pt")                     # valid UTF-8 C2 A0: kernel splits at A0
    assert ("iommu", "pt") in nbsp.params and nbsp.malformed == []
    assert kcmd.parse(b"(hd0)/vmlinuz root=x\x00 iommu=pt").malformed          # embedded NUL: not GRUB's C string
    assert kcmd.parse(" iommu=pt x").params == [("iommu", "pt"), ("x", None)]  # leading space: empty BOOT_IMAGE=
    assert kcmd.parse("(hd0)/vmlinuz " + "x" * 2100).malformed                 # longer than COMMAND_LINE_SIZE - 1


def test_nbsp_smuggling_on_a_non_protected_boot_is_still_seen():
    general = without("tgos.mode") + ["tgos.a=x\xc2\xa0iommu=pt"]
    mb, c, v = appraise(STOCK_ARGV + general)
    assert ("iommu", "pt") in mb.kernel_cmdline.params and c["IO-1"].status == FAIL and v["state"] == "not_met"


@pytest.mark.parametrize("extra, why", [
    (["tgos.a=x  y"], "single spaces"),             # GRUB quotes it; the doubled space is inside the measured line
    (["tgos.a=it's"], "single-quote"),
    (["tgos.a=back\\slash"], "backslash"),
    (["tgos.a=x\ty"], "printable ASCII"),
    (["--", "rd.break"], "bare '--'"),
])
def test_protected_boot_needs_a_clean_command_line(extra, why):
    mb, c, v = appraise(STOCK_ARGV + PROTECTED + extra)
    assert c["MB-2"].status == FAIL and why in c["MB-2"].detail and v["state"] == "not_met"
    # the same words on a boot that is not marked protected are not held to the protected cleanliness rule
    assert appraise(STOCK_ARGV + without("tgos.mode") + extra)[1]["MB-2"].status == PASS


def test_protected_tokens_after_dashes_are_init_arguments():
    mb, c, v = appraise(STOCK_ARGV + ["--"] + PROTECTED)
    assert mb.kernel_cmdline.dashes and "lockdown=integrity" in mb.kernel_cmdline.init_args
    assert {"K-3", "K-4", "IO-1"} <= set(v["failing"]) and c["PM-1"].status == WARN


def test_x86_early_options_are_found_as_words():
    """nokaslr is read by the x86 decompressor's word parser (bytes <= 0x20 separate words, no quoting): inside a
    GRUB-quoted argument the kernel's next_arg() does not see it, the decompressor does."""
    mb, c, _ = appraise(STOCK_ARGV + PROTECTED + ["tgos.a=x nokaslr y"])
    assert not mb.kernel_cmdline.has("nokaslr") and "nokaslr" in c["K-6"].detail and c["MB-2"].status == FAIL


# --- policy-3: IOMMU parameters must be exactly the allowlisted ones -------------------------------------------------

@pytest.mark.parametrize("extra", [
    "iommu=pt", "iommu=pt,", "iommu=force,pt", "iommu=ptx", "iommu=off,merge", "iommu=nopt,off", "iommu=pt,nopt",
    "intel_iommu=on,off_", "intel_iommu=offline", "intel_iommu=on,igfx_off", "intel-iommu=off", "intel_iommu=on,sm_on",
    "amd_iommu=offline", "amd_iommu=off", "amd-iommu=off", "iommu.passthrough=1", "iommu.passthrough=on",
    "iommu.passthrough=0x", "iommu.strict=0", "iommu.forcedac=1", "amd_iommu_intr=legacy", "iommu",
    "iommu=on,pt", "iommu=1,off", "iommu=nopt,pt", "iommu=On", "iommu=2",     # iommu=on, =1 and =nopt pass (test_honest_machines), nothing near them
])
def test_iommu_spellings_fail_io1_on_a_protected_boot(extra):
    _, c, v = appraise(STOCK_ARGV + PROTECTED + [extra])
    assert c["IO-1"].status == FAIL and "IOMMU parameters other than" in c["IO-1"].detail, c["IO-1"].detail
    assert v["state"] == "not_met"
    assert appraise(STOCK_ARGV + PROTECTED + [extra], "local")[1]["IO-1"].status == FAIL
    # Review FF3-7: the remediation names the parameter and how to remove it, not only "enable VT-d / AMD-Vi".
    assert "sudo rpm-ostree kargs --delete=" in c["IO-1"].remediation, c["IO-1"].remediation


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_amd_iommu_on_is_a_no_op_also_on_a_protected_boot(mode):
    """Review FF3-7: amd_iommu=on is not an option (parse_amd_iommu_options() logs "AMD-Vi: Unknown option - 'on'",
    present in the TGOS 0.1.1 kernel) and VFIO guides add it; rpm-ostree kargs land on the protected entry. Round 3
    failed IO-1 with 'enable VT-d' advice; it is accepted now, on every line."""
    _, c, v = appraise(STOCK_ARGV + PROTECTED + ["amd_iommu=on"], mode)
    assert c["IO-1"].status == PASS and c["K-6"].status == PASS, (c["IO-1"].detail, c["K-6"].detail)
    assert v["state"] == "met", v
    assert not kcmd.iommu_allowlist_violations(kcmd.parse(" ".join(STOCK_ARGV + PROTECTED + ["amd_iommu=on"])))
    for other in ("amd_iommu=on,off", "amd_iommu=onoff", "amd_iommu=ON"):          # only the exact no-op word
        assert appraise(STOCK_ARGV + PROTECTED + [other], mode)[1]["IO-1"].status == FAIL, other


def test_non_tgos_boots_may_use_amd_iommu_on_and_iommu_nopt():
    general = [a for a in without("tgos.mode") if a != "iommu.passthrough=0"] + ["amd_iommu=on", "iommu=nopt"]
    _, c, _ = appraise(STOCK_ARGV + general)
    assert c["IO-1"].status == PASS, c["IO-1"].detail
    _, c, _ = appraise(STOCK_ARGV + general + ["iommu=nopt,pt"])
    assert c["IO-1"].status == FAIL


def test_iommu_passthrough_must_be_disabled_explicitly():
    _, c, _ = appraise(STOCK_ARGV + without("iommu.passthrough"))
    assert c["IO-1"].status == FAIL and "passthrough not explicitly disabled" in c["IO-1"].detail


def test_k6_reads_iommu_lists_with_kernel_prefix_semantics():
    found = " ".join(kcmd.dangerous_params(kcmd.parse(
        "(hd0)/vmlinuz iommu=force,pt, intel_iommu=on,igfx_off amd_iommu=offline iommu.strict=n")))
    for s in ("iommu=force,pt,: the IOMMU default domain is passthrough", "igfx_off", "amd_iommu=offline", "lazy IOTLB"):
        assert s in found, found
    assert "passthrough" not in " ".join(kcmd.dangerous_params(kcmd.parse("(hd0)/vmlinuz iommu=pt iommu.passthrough=0")))


def test_io2_strict_mode_uses_kstrtobool():
    assert appraise(STOCK_ARGV + without("iommu.strict") + ["iommu.strict=1"])[1]["IO-2"].status == PASS
    general = without("tgos.mode")
    assert appraise(STOCK_ARGV + [a for a in general if a != "iommu.strict=1"] + ["iommu.strict=y"])[1]["IO-2"].status == PASS
    assert appraise(STOCK_ARGV + general + ["iommu.strict=e"])[1]["IO-2"].status == WARN    # version-dependent value


# --- policy-4: sysctl names are matched exactly --------------------------------------------------------------------

@pytest.mark.parametrize("token, ok", [
    ("sysctl.kernel.kexec_load_disabled=1", True),
    ("sysctl/kernel/kexec_load_disabled=1", True),         # the forms process_sysctl_arg() resolves to the same file
    ("sysctl.kernel/kexec_load_disabled=1", True),
    ("sysctl.kernel.kexec-load-disabled=1", False),        # 'parameter not found': kexec stays enabled
    ("sysctl-kernel-kexec_load_disabled=1", False),
    ("kernel.kexec_load_disabled=1", False),               # no sysctl prefix: not a sysctl at all
    ("Sysctl.kernel.kexec_load_disabled=1", False),
    ("sysctl.kernel.kexec_load_disabled", False),          # no value: -EINVAL
    ("sysctl.kernel.kexec_load_disabled=01", False),       # accepted by the kernel, but not the exact token
])
def test_k4_requires_the_exact_kexec_sysctl(token, ok):
    _, c, v = appraise(STOCK_ARGV + without("sysctl.kernel.kexec_load_disabled") + [token])
    assert c["K-4"].status == (PASS if ok else FAIL), c["K-4"].detail
    assert (v["state"] == "met") == ok
    if token.endswith("kexec-load-disabled=1"):
        # Round 4: K-6 still names the look-alike, as a WARN that does not count (K-4 judges kexec).
        assert "Not applied by the kernel" in c["K-4"].detail and "does not disable kexec" in c["K-6"].detail


def test_k4_fails_on_any_other_value_for_the_sysctl():
    _, c, _ = appraise(STOCK_ARGV + PROTECTED + ["sysctl.kernel.kexec_load_disabled=0"])
    assert c["K-4"].status == FAIL


def test_sysctl_names_are_not_dash_normalised():
    cmd = kcmd.parse("(hd0)/vmlinuz sysctl.kernel.kexec-load-disabled=1 module.sig-enforce=1 intel-iommu=on")
    assert ("sysctl.kernel.kexec-load-disabled", "1") in cmd.params and cmd.sysctl("kernel/kexec_load_disabled") == []
    assert ("module.sig_enforce", "1") in cmd.params and ("intel_iommu", "on") in cmd.params   # parameq() names are


# --- policy-6: bootconfig ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("token", ["bootconfig", "bootconfig=1", "boot-config", "BootConfig"])
def test_bootconfig_fails_io1_and_mb2(token):
    _, c, v = appraise(STOCK_ARGV + PROTECTED + [token])
    assert c["IO-1"].status == FAIL and c["MB-2"].status == FAIL and "bootconfig" in c["K-6"].detail
    assert v["state"] == "not_met"
    _, c, _ = appraise(STOCK_ARGV + without("tgos.mode") + [token])     # any boot: the line is not the kernel's
    assert c["IO-1"].status == FAIL and c["MB-2"].status == FAIL


def test_bootconfig_mentioned_anywhere_on_a_protected_boot_fails():
    _, c, _ = appraise(STOCK_ARGV + PROTECTED + ["tgos.note=bootconfig"])
    assert c["MB-2"].status == FAIL and c["IO-1"].status == FAIL
    # after '--' the kernel never looks for it (bootconfig_cmdline_requested() stops there) - but '--' is unclean
    assert not kcmd.parse("(hd0)/vmlinuz x -- bootconfig").bootconfig()


# --- policy-10: lockdown and module.sig_enforce semantics ------------------------------------------------------------

@pytest.mark.parametrize("values, effective, status", [
    (["integrity"], "integrity", PASS),
    (["integrity", "none"], "integrity", PASS),                 # 'none' is -EINVAL: ignored
    (["none", "integrity"], "integrity", PASS),
    (["integrity", "Integrity", "bogus"], "integrity", PASS),
    (["confidentiality"], "confidentiality", UNKNOWN),           # stricter than Epic's integrity: not confirmable
    (["confidentiality", "integrity"], "confidentiality", UNKNOWN),   # the kernel never lowers the level
    (["integrity", "confidentiality"], "confidentiality", UNKNOWN),
    (["none"], "none", FAIL),
    (["Integrity"], "none", FAIL),                               # strcmp: case matters
    ([None], "none", FAIL),                                      # bare 'lockdown': -EINVAL
])
def test_k3_effective_lockdown_is_the_highest_valid_level(values, effective, status):
    tokens = ["lockdown" if v is None else f"lockdown={v}" for v in values]
    runtime_level = effective if effective != "none" else "integrity"     # e.g. Secure Boot auto-lockdown
    mb, c, v = appraise(STOCK_ARGV + without("lockdown") + tokens, lockdown=runtime_level)
    assert mb.kernel_cmdline.lockdown_level() == effective
    assert c["K-3"].status == status and f"effective lockdown={effective}" in c["K-3"].detail, c["K-3"].detail
    if status == UNKNOWN:
        assert "lockdown=integrity" in c["K-3"].remediation and v["state"] == "not_met" and "K-3" in v["unverified"]


def test_k3_fails_when_the_running_kernel_is_below_the_measured_level():
    assert appraise(STOCK_ARGV + PROTECTED, "local", lockdown="none")[1]["K-3"].status == FAIL
    assert appraise(STOCK_ARGV + without("lockdown") + ["lockdown=confidentiality"],
                    lockdown="integrity")[1]["K-3"].status == FAIL


@pytest.mark.parametrize("token, enabled", [
    ("module.sig_enforce", True), ("module.sig_enforce=1", True), ("module.sig_enforce=Y", True),
    ("module.sig_enforce=y", True), ("module.sig_enforce=on", True), ("module.sig_enforce=ON", True),
    ("module.sig_enforce=yes", True), ("module.sig-enforce=1", True),
    ("module.sig_enforce=true", False),                        # 't' is true only since v5.19 (0d6ea3ac94ca): not counted
    ("module.sig_enforce=1 module.sig_enforce=0", True),      # enable-only: the kernel refuses to clear it (-EROFS)
    ("module.sig_enforce=0", False), ("module.sig_enforce=off", False), ("module.sig_enforce=no", False),
    ("module.sig_enforce=bogus", False), ("module.sig_enforce=o", False), ("module.sig_enforce=", False),
    ("module.sig_enforce=enable", False),                      # 'e' is true only on recent kernels: not counted
])
def test_k2_module_sig_enforce_uses_kstrtobool_enable_only(token, enabled):
    argv = STOCK_ARGV + [a for a in without("lockdown") if not a.startswith("module.sig_enforce")] + token.split(" ")
    _, c, _ = appraise(argv)                                  # remote: no 'implied by Secure Boot' path
    assert c["K-2"].status == (PASS if enabled else FAIL), (token, c["K-2"].detail)


# --- policy-8: the kernel's AMD APU iGPU identity quirk -------------------------------------------------------------

def _device(address: str, vendor: str, cls: str, **over) -> dict:
    d = {"address": address, "vendor": vendor, "device": "0x0000", "class": cls, "bridge": "0000:00:08.1",
         "bridge_vendor": "0x1022", "driver": None, "iommu": "ivhd0", "removable": "fixed"}
    d.update(over)
    return d


IGPU = dict(address="0000:c4:00.0", vendor="0x1002", cls="0x030000", device="0x15bf", driver="amdgpu")


def amd_runtime(*identity_devices: dict, flags=("smep", "smap", "umip")) -> dict:
    groups = [{"group": str(i), "type": "DMA-FQ", "devices": [_device(f"0000:00:{i:02x}.0", "0x1022", "0x060400")]}
              for i in range(13)]
    groups.append({"group": "13", "type": "identity", "devices": list(identity_devices)})
    return dict(cpu_vendor="AuthenticAMD", cpu_flags=list(flags), iommu_groups=14,
                iommu_domain_types=["DMA-FQ"] * 13 + ["identity"], iommu_group_devices=groups)


def _igpu(**over) -> dict:
    kw = dict(IGPU)
    kw.update(over)
    return _device(kw.pop("address"), kw.pop("vendor"), kw.pop("cls"), **kw)


# Round 4b (review DV-R08): the kernel gives a PASID-capable iGPU an identity domain only WITHOUT
# amd_iommu=force_isolation, so the exemption is exercised on a line without it. Such a line fails for another reason (D-333).
NO_FORCE_ISOLATION = STOCK_ARGV + [a for a in PROTECTED if a != "amd_iommu=force_isolation"]


@pytest.mark.parametrize("mode", ["local", "remote"])
def test_amd_apu_igpu_identity_group_is_exempted(mode):
    _, c, v = appraise(NO_FORCE_ISOLATION, mode, **amd_runtime(_igpu()))
    assert c["IO-1"].detail.count("[") == c["IO-1"].detail.count("[measured] amd_iommu=force_isolation missing") == 1, c["IO-1"].detail
    assert "PASID-capable" in c["IO-1"].detail
    assert "amd_iommu_def_domain_type" in c["IO-1"].detail and "quirks_force_identity_mapping" not in c["IO-1"].detail
    assert c["IO-1"].evidence["amd_apu_igpu_exempt"] == ["13"] and v["failing"] == ["IO-1"]


@pytest.mark.parametrize("devices, flags, why", [
    ([_device("0000:01:00.0", "0x144d", "0x010802", driver="nvme")], None, "NVMe controller"),
    ([_igpu(bridge_vendor="0x1002")], None, "AMD dGPU behind its own ATI switch"),
    ([_igpu(iommu="dmar0")], None, "ATI GPU behind Intel VT-d: the quirk is AMD-Vi only"),
    ([_igpu(driver=None)], None, "unbound 'GPU' (a DMA card can claim 1002/0300)"),
    ([_igpu(driver="vfio-pci")], None, "GPU handed to VFIO"),
    ([_igpu(removable="removable")], None, "external-facing: the kernel uses a DMA domain"),
    ([_igpu(cls="0x040300")], None, "ATI audio function"),
    ([_igpu(vendor="0x1022")], None, "AMD (not ATI) vendor id"),
    ([_igpu(), _device("0000:c4:00.1", "0x1002", "0x040300", driver="snd_hda_intel")], None, "group with another device"),
    ([_igpu(bridge="0000:00:08.1", bridge_vendor="garbage")], None, "unreadable bridge vendor"),
    ([_igpu()], ("smep", "sme"), "SME active: the kernel does not force identity"),
    ([], None, "identity group without device data"),
])
def test_other_identity_groups_still_fail_io1(devices, flags, why):
    rt = amd_runtime(*devices) if flags is None else amd_runtime(*devices, flags=flags)
    for mode in ("local", "remote"):
        _, c, v = appraise(NO_FORCE_ISOLATION, mode, **rt)
        assert c["IO-1"].status == FAIL and "1 IOMMU groups in identity" in c["IO-1"].detail, (why, c["IO-1"].detail)
        assert v["state"] == "not_met"


def test_mem_encrypt_on_the_command_line_voids_the_igpu_exemption():
    _, c, _ = appraise(NO_FORCE_ISOLATION + ["mem_encrypt=on"], "local", **amd_runtime(_igpu()))
    assert c["IO-1"].status == FAIL


def test_igpu_exemption_never_turns_a_measured_failure_into_a_pass():
    for extra in (["iommu=pt"], ["amd_iommu=off"], ["bootconfig"]):
        _, c, v = appraise(NO_FORCE_ISOLATION + extra, "remote", **amd_runtime(_igpu()))
        assert c["IO-1"].status == FAIL and v["state"] == "not_met"


def test_attester_cannot_inflate_exemptions():
    rt = amd_runtime(_igpu())
    rt["iommu_domain_types"] = ["identity"] * 2 + ["DMA-FQ"] * 12      # two identity groups, only one is the iGPU
    _, c, _ = appraise(NO_FORCE_ISOLATION, "remote", **rt)
    assert c["IO-1"].status == FAIL and "1 IOMMU groups in identity" in c["IO-1"].detail
    rt = amd_runtime(_igpu())
    rt["iommu_group_devices"] = "not a list"
    assert appraise(NO_FORCE_ISOLATION, "remote", **rt)[1]["IO-1"].status == FAIL


def _link(target: Path, link: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(os.path.relpath(target, link.parent), link)


def test_collector_reports_per_group_device_identity(tmp_path):
    """sysfs layout of a Ryzen APU: the iGPU behind AMD's internal GPP bridge, an NVMe drive on its own root port."""
    root = tmp_path
    pci = root / "sys/devices/pci0000:00"
    igpu, nvme = pci / "0000:00:08.1/0000:c4:00.0", pci / "0000:00:02.4/0000:01:00.0"
    for dev, vendor, device, cls in ((igpu, "0x1002", "0x15bf", "0x030000"), (nvme, "0x144d", "0xa80c", "0x010802")):
        dev.mkdir(parents=True)
        for name, value in (("vendor", vendor), ("device", device), ("class", cls), ("removable", "fixed")):
            (dev / name).write_text(value + "\n")
        (dev.parent / "vendor").write_text("0x1022\n")
    ivhd = pci / "0000:00:00.2/iommu/ivhd0"
    ivhd.mkdir(parents=True)
    for dev, driver in ((igpu, "amdgpu"), (nvme, "nvme")):
        (root / "sys/bus/pci/drivers" / driver).mkdir(parents=True)
        _link(root / "sys/bus/pci/drivers" / driver, dev / "driver")
        _link(ivhd, dev / "iommu")
    for group, dev, kind in (("13", igpu, "identity"), ("7", nvme, "DMA-FQ")):
        (root / "sys/kernel/iommu_groups" / group).mkdir(parents=True)
        (root / "sys/kernel/iommu_groups" / group / "type").write_text(kind + "\n")
        _link(dev, root / "sys/kernel/iommu_groups" / group / "devices" / dev.name)
    rt = collectors.collect_runtime(str(root))
    assert rt.iommu_groups == 2 and [g["group"] for g in rt.iommu_group_devices] == ["7", "13"]
    assert rt.iommu_group_devices[1] == {"group": "13", "type": "identity", "devices": [{
        "address": "0000:c4:00.0", "vendor": "0x1002", "device": "0x15bf", "class": "0x030000", "bridge": "0000:00:08.1",
        "bridge_vendor": "0x1022", "driver": "amdgpu", "iommu": "ivhd0", "removable": "fixed"}]}
    assert [g["group"] for g in rt.amd_apu_igpu_identity_groups()] == ["13"]


# --- 0.1.8 base: virtio_mmio.device, systemd 262.2's one new command-line key (kernel section, part 3) -----------------
@pytest.mark.parametrize("word", [
    "virtio_mmio.device=4K@0xfe000000:5", "virtio_mmio.device=1M@0x100000000:12:3", "virtio_mmio.device=512@0xd0000000:7"])
def test_virtio_mmio_device_maps_a_command_line_address_and_counts(word):
    """0.1.8's systemd 262.2 reads virtio_mmio.device and loads the virtio_mmio module for it on its own (262.1 did not: the only new user-space
    command-line key between the bases). The module then maps the physical <address> and sets up a DMA-capable virtio device there. Its value's
    parser is NOT module_param_hw, so lockdown=integrity does not refuse it (unlike the HW-flagged ramoops.mem_address). Shown live in
    evidence/fixes/real-pc/kernel/virtio_mmio.sh. K-6 counts it on the measured line; this fails on the pre-0.1.8 policy, which had no such rule."""
    gating = kcmd.k6_findings(kcmd.parse(" ".join(PROTECTED + [word]))).gating
    assert any("virtio" in g and word in g and "physical memory address" in g for g in gating), gating
    assert appraise(PROTECTED + [word], "remote")[2]["failing"], "a protected line carrying virtio_mmio.device must not be met"
    assert any("virtio" in g for g in kcmd.k6_findings(kcmd.parse("/vmlinuz " + word)).gating), "it counts on a general line too"


@pytest.mark.parametrize("word", ["virtio_mmio.device", "virtio_mmio.device=garbage", "virtio_mmio.device=4K"])
def test_virtio_mmio_device_without_a_mapped_address_is_not_counted(word):
    """A value the kernel's parser rejects (no <size>@<address>:<irq>) maps no memory, so K-6 does not invent a finding - fail-closed, but honest."""
    assert not any("virtio" in g for g in kcmd.k6_findings(kcmd.parse(" ".join(PROTECTED + [word]))).gating)
