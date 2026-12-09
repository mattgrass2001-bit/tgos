#!/usr/bin/env python3
"""Prover (round 4b): mutation check of the round-4b regression tests, written independently of the engineers' mutation lists.

Each mutation restores ONE pre-fix behaviour (or weakens one fix) in a PRIVATE COPY of the tree, runs the new tests and records every
test that fails. At the end: which new test functions no mutation killed (controls and guards are expected there, regression tests not).
Worker trees: /srv/tgos-lab/prover4b/mut/<n>, copied from the shared repo at the start; the shared repo is never edited.

usage (tgos-lab): python3 -B mutations.py [-j N] [ID ...]
"""
from __future__ import annotations

import concurrent.futures as cf
import os
import queue
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO, WORK = Path("/srv/tgos-lab/repo"), Path("/srv/tgos-lab/prover4b/mut")
V, B, P = "tests/test_verdict_r4b.py", "tests/test_bootpath_r4b.py", "tests/test_round4b_protocol.py"
DP, IR, CS = "tests/test_dashboard_packaging.py", "tests/test_image_runtime.py", "tests/test_cmdline_semantics.py"
CK, CL, CO = "src/tgos/policy/checks.py", "src/tgos/policy/cmdline.py", "src/tgos/status/collectors.py"
ME, WN, IM = "src/tgos/policy/measured.py", "src/tgos/policy/wellknown.py", "src/tgos/eventlog/ima.py"
SV, CLI, UN = "src/tgos/verifier/service.py", "src/tgos/cli.py", "packaging/dashboard/tgos-status.service"

# (id, item, what the mutation does, [(file, old, new)...], tests)
M = [
    # --- verdict ------------------------------------------------------------------------------------------------------------
    ("VB1", "DV-R02", "K-6 counts initcall_blacklist= findings on protected lines only (round 4)", [
        (CK, 'always = set(lists["disables"]) | set(lists["weakens"]) | set(lists["security_initcalls"])', 'always = set(lists["disables"]) | set(lists["weakens"])'),
        (CK, 'if cmd.protected or f in always or "initcall_blacklist" in f]', "if cmd.protected or f in always]")], [V]),
    ("VB1b", "DV-R02", "K-6 counts only the initcalls known to be security-relevant off protected lines (a denylist)", [
        (CK, 'if cmd.protected or f in always or "initcall_blacklist" in f]', "if cmd.protected or f in always]")], [V]),
    ("VB2", "DV-R02", "K-4 ignores the blacklisted initcall that registers kexec_load_disabled", [
        (CK, "and not cmd_malformed and not blocked", "and not cmd_malformed")], [V]),
    ("VB3", "DV-R02", "IO-1 ignores words that keep the IOMMU from starting", [
        (CK, "measured_r += kcmd.iommu_prevented(cmd)", "measured_r += []")], [V]),
    ("VB4", "DV-R02", "remediations name the normalised, not the written, parameter", [
        (CL, "    return next((_tok(r, v) for k, v, r in (cmd.spelled() if cmd is not None else []) if _tok(k, v) == token), token)", "    return token")], [V, CS]),
    ("VB5", "DV-R04", "PID 1 option words not counted on protected lines (round 4)", [
        (CL, "    options = set(init_option_words(cmd))", "    options = set()")], [V]),
    ("VB6", "DV-R04", "words after a bare '--' not counted as PID 1 options", [
        (CL, '            + [t for t in cmd.init_args if t.startswith("-")])', "            + [])")], [V]),
    ("VB7", "DV-R04", "container=/CREDENTIALS_DIRECTORY= not counted", [
        (CL, "elif v is not None and k in INIT_ENVIRONMENT:", "elif False:")], [V]),
    ("VB7b", "DV-R04", "PID 1 option words counted on every line (false fails off TGOS)", [
        (CL, "    if not cmd.protected:\n        return []\n    out: list[str] = []\n    options", "    out: list[str] = []\n    options")], [V]),
    ("VB8", "DV-R04b", "mitigations= matched by the exact value 'off' (round 4)", [
        (CL, '            if low.startswith("off"):', '            if low == "off":')], [V]),
    ("VB9", "DV-R04b", "mitigations= attack-vector opt-outs ignored", [
        (CL, "vectors = [ATTACK_VECTORS[e] for e in dict.fromkeys(low.split(\",\")) if e in ATTACK_VECTORS]", "vectors = []")], [V]),
    ("VB10", "DV-R04b", "per-mitigation =off switches ignored", [(CL, "elif k in CPU_MITIGATION_OFF and v is not None and (", "elif False and (")], [V]),
    ("VB11", "DV-R04b", "values the kernel reports as partly vulnerable ignored", [(CL, "elif (k, low) in CPU_MITIGATION_PARTIAL:", "elif False:")], [V]),
    ("VB12", "DV-R04b", "nopti / nospectre_* / nospec_store_bypass_disable ignored", [(CL, "        elif k in CPU_MITIGATION_FLAGS:", "        elif False:")], [V]),
    ("VB13", "DV-R04b", "ibt=, kvm.nx_huge_pages=, kvm_intel.vmentry_l1d_flush= ignored", [(CL, "elif k in _OTHER_OFF and _OTHER_OFF[k][0](v):", "elif False:")], [V]),
    ("VB14", "DV-R04b", "x86 word parser not modelled for nopti, spectre_v2= ... in quotes", [(CL, "    for w in cmd.x86_words():\n        name, eq, value", "    for w in []:\n        name, eq, value")], [V]),
    ("VB15", "DV-R04b", "noefi not counted", [(CL, 'if "noruntime" in els or k == "noefi":', 'if "noruntime" in els:')], [V]),
    ("VB16", "DV-R04b", "user-space ASLR switches not counted", [(CL, "out.gating += cpu_mitigation_findings(cmd) + user_aslr_findings(cmd)", "out.gating += cpu_mitigation_findings(cmd)")], [V]),
    ("VB16b", "DV-R04b", "K-8 does not report the measured ASLR switches", [(CK, "    user_aslr = kcmd.user_aslr_findings(cmd) ", "    user_aslr = [] ")], [V]),
    ("VB16c", "DV-R04b", "randomize_va_space=1 accepted (only 0 counted)", [(CL, "if n is None or n < 2:", "if n is None or n < 1:")], [V]),
    ("VB17", "DV-R04b", "K-6 judges only the LAST value of a parameter (round 4)", [
        (CL, "                if (k.startswith(key) if key in _PREFIX_SETUP else k == key and pred(\"\" if v is None else v))]",
         "                if (k.startswith(key) if key in _PREFIX_SETUP else k == key and pred(\"\" if v is None else v) and v == cmd.params[max(i for i, (x, _) in enumerate(cmd.params) if x == key)][1])]")], [V]),
    ("VB18", "DV-R04b", "efi=no_disable_early_pci_dma,disable_early_pci_dma accepted (round 4)", [
        (CL, 'if "no_disable_early_pci_dma" in els:', 'if "no_disable_early_pci_dma" in els and els[-1] != "disable_early_pci_dma":')], [V]),
    ("VB19", "DV-R04b", "nointremap / intremap=off not counted", [(CL, 'elif k == "nointremap" or (k == "intremap" and v):', "elif False:")], [V]),
    ("VB20", "DV-R02/R04b", "acpi=off not seen", [(CL, 'if k == "acpi" and v == "off":', "if False:")], [V]),
    ("VB21", "DV-R04b", "setcpuid=, noxsave, noxsaves, ohci1394_dma= not counted", [
        (CL, "    for key, (pred, why) in DANGEROUS.items():", '    for key, (pred, why) in ((a, b) for a, b in DANGEROUS.items() if a not in ("setcpuid", "noxsave", "noxsaves", "ohci1394_dma")):')], [V]),
    ("VB22", "DV-R04b", "debug_core.* not counted", [(CL, 'k.startswith(("kgdb", "kdb.", "debug_core."))', 'k.startswith(("kgdb", "kdb."))')], [V]),
    ("VB23", "DV-R04b", "retbleed= read as one value instead of a comma list", [(CL, '_LIST_VALUED = ("retbleed",)', "_LIST_VALUED = ()")], [V]),
    ("VB24", "DV-R05", "holder records used as they come (round 4: unhashable pid raises)", [
        (CK, "    if not usable(pid) or not (start is None or usable(start)):\n        return None\n", "")], [V]),
    ("VB25", "DV-R05", "a malformed recorded holder is ignored", [(CK, "    if any(_holder_key(h) is None for h in listed):", "    if False:")], [V]),
    ("VB26", "DV-R05", "runtime lockdown of any JSON type used as it comes", [
        (CK, "    rt_lockdown = (rt.lockdown if rt.lockdown is None or isinstance(rt.lockdown, str)\n                   else f\"unreadable ({type(rt.lockdown).__name__})\")", "    rt_lockdown = rt.lockdown")], [V]),
    ("VB27", "DV-R05", "taint mask of any JSON type used as it comes", [
        (CK, "    taint_unsigned = rt.tainted is not None and (taint is None or bool(taint & (1 << 13)))", "    taint_unsigned = rt.tainted is not None and bool(rt.tainted & (1 << 13))")], [V]),
    ("VB27b", "DV-R05", "a taint mask that is no integer passes", [
        (CK, "    taint_unsigned = rt.tainted is not None and (taint is None or bool(taint & (1 << 13)))", "    taint_unsigned = taint is not None and bool(taint & (1 << 13))")], [V]),
    ("VB28", "DV-R05", "cpu_flags of any JSON type used as they come", [
        (CK, "    cpu_flags = {str(f) for f in rt.cpu_flags} if isinstance(rt.cpu_flags, (list, tuple)) else set()", "    cpu_flags = set(rt.cpu_flags or [])")], [V]),
    ("VB29", "DV-R05", "a unit record without mask_files passes PM-2", [(CK, '        if not isinstance(st.get("mask_files"), list): ', "        if not st: ")], [V]),
    ("VB30", "DV-R05", "deeply nested result file aborts tgos status", [
        (CO, "except (ValueError, RecursionError) as exc:", "except ValueError as exc:"), (CO, "MAX_RESULT_DEPTH = 16 ", "MAX_RESULT_DEPTH = 10 ** 6 ")], [V]),
    ("VB31", "DV-R08", "the iGPU exemption applies whatever force_isolation says (round 4)", [
        (CK, "        return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))", "        return True")], [V, CS]),
    ("VB32", "DV-R08", "the brief read literally: never with force_isolation, also on Linux 7.4+", [
        (CK, "        return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))", "        return not force_isolation")], [V, CS]),
    ("VB33", "DV-R08", "amd_iommu=force_isolation on the line not noticed", [(CL, 'return any(e.lower().startswith("force_isolation")', "return any(False")], [V, CS]),
    ("VB34", "P-MM", "MB-2/K-1 name the second PCR 4 application as GRUB (round 4)", [
        (CK, '    s = getattr(bp, "summary", None)\n    if isinstance(s, str) and s:\n        return s\n', ""),
        (CK, '            + f"{grub.label} (#{grub_app.index}) -> kernel (#{kernel.index})")', '            + f"{grub.label} (#{mm.index if mm else grub_app.index}) -> kernel (#{kernel.index})")')], [V]),
    ("VB35", "FF3-6", "MB-2's old prefix", [
        (CK, 'problems.append("the boot path is not the one TGOS accepts for PCR 8\'s GRUB kernel load (shim -> [a listed "\n                            "MokManager] -> an allowlisted GRUB -> one kernel): "',
         'problems.append("PCR 8 holds a GRUB kernel load that the boot path does not back (GRUB measurements extended after a "\n                            "boot GRUB did not run): "')], [V]),
    ("VB36", "FF3-8", "SB-2 does not disclose SPDM device authorities (round 4)", [(CK, "device_warn = _device_authority_warning(mb, wk)", "device_warn = None")], [V]),
    ("VB37", "FF3-8", "no disclosure if measured.device_authority_warning() is missing or fails", [(CK, "    if auths:\n        return (f\"{len(auths)} SPDM", "    if False:\n        return (f\"{len(auths)} SPDM")], [V]),
    ("VB38", "DV-R01", "PM-2 PASS says 'every measured sysctl.* value is in force' again", [
        (CK, 'and the measured sysctl values "\n                  "are unchanged since boot (as measured; see K-9 for TGOS\'s baseline)."', 'and every measured sysctl.* "\n                  "value is in force."')], [V]),
    ("V16", "P-MUT", "K-9 does not require dmesg_restrict (round-4 survivor)", [
        (CK, '"dmesg_restrict": (_num(rt.dmesg_restrict), 1)}', '"dmesg_restrict": (_num(rt.dmesg_restrict), 0)}')], [V]),
    ("V23", "P-MUT", "MB-2/K-1 ignore measured.boot_problem_remediation() (round-4 survivor)", [(CK, 'fn = getattr(measured, "boot_problem_remediation", None)', "fn = None")], [V]),
    ("V24", "P-MUT", "K-6 passes without a measured command line (round-4 survivor)", [
        (CK, 'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", UNKNOWN, "measured",', 'add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", PASS, "measured",')], [V]),
    ("V29", "P-MUT", "the hardening file need not report the lock active (round-4 survivor)", [(CK, 'if not (isinstance(lock, dict) and lock.get("active") is True):', "if False:")], [V]),
    # --- boot path ----------------------------------------------------------------------------------------------------------
    ("BB1", "M1", "MokPolicy after MokListTrusted rejected (round 4)", [(ME, "if trusted and pos < len(seq) and labels[pos] == MOK_POLICY:", "if False:")], [B]),
    ("BB2", "M1", "MokPolicy accepted whatever shim build ran", [
        (ME, "        if build is None:\n            why =", "        if build is None and False:\n            why ="),
        (ME, '        elif not build.logs_after("MokListTrusted", MOK_POLICY):', "        elif False:"),
        (ME, 'mb.notes.append(f"#{ev.index}: the {build.label} shim logged', 'mb.notes.append(f"#{ev.index}: the {getattr(build, \'label\', \'?\')} shim logged')], [B]),
    ("BB3", "M1", "any MokPolicy value accepted", [(ME, "        elif value is None:\n            why = (f\"its SHA-256", "        elif False:\n            why = (f\"its SHA-256"),
                                                   (ME, "value = _MOK_POLICY_BY_DIGEST.get(ev.digests.get(\"sha256\", b\"\"))", "value = _MOK_POLICY_BY_DIGEST.get(ev.digests.get(\"sha256\", b\"\"), 0)")], [B]),
    ("BB4", "M1", "the label of the event after MokListTrusted not checked", [(ME, "if trusted and pos < len(seq) and labels[pos] == MOK_POLICY:", "if trusted and pos < len(seq):")], [B]),
    ("BB5", "M1", "MokSBState placed by its (unbound) PCR 14 label only", [(ME, 'sbstate7 = next((a for a in mb.authorities if a.variable == "MokSBState"), None)', "sbstate7 = None")], [B]),
    ("BB6", "M1", "MokPolicy accepted in place of MokListTrusted", [(ME, '        if label == MOK_POLICY and name == "MokListTrusted":\n            mb.anomalies.append(', '        if label == MOK_POLICY and name == "MokListTrusted":\n            mb.notes.append(')], [B]),
    ("BB7", "M1", "events after MokPolicy accepted", [(ME, "    for ev, label in zip(seq[pos:], labels[pos:]):", "    for ev, label in zip(seq[pos:], labels[pos:]) if mb.mok_policy is None else []:")], [B]),
    ("BB8", "M1", "pcr14_log of the allowlist not validated", [(WN, "            and len(set(listed)) == len(listed)):", "            and len(set(listed)) == len(listed)) and False:")], [B]),
    ("BB9", "M1", "two log orders for one shim build accepted", [(WN, "if b.pcr14_log and cur.pcr14_log and b.pcr14_log != cur.pcr14_log:", "if False:")], [B]),
    ("BB9b", "M1", "a log order recorded for the second listing of a build only is lost", [(WN, "if b.pcr14_log and not cur.pcr14_log:", "if False:")], [B]),
    ("BB10", "DV-R02 support", "initcalls IMA depends on not known (round 4)", [(ME, "dep_hit = [e for e in entries if e in IMA_DEPENDENCY_INITCALLS]", "dep_hit = []")], [B, V]),
    ("BB11", "DV-R02 support", "only name fragments, no table of security-relevant initcalls (round 4)", [(ME, "known = IMA_DEPENDENCY_INITCALLS.get(name) or SECURITY_INITCALLS.get(name)", "known = None")], [B, V]),
    ("BB12", "DV-R02 support", "the AF_ALG mitigations are not harmless", [(ME, '                                "algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init"})', "                                })")], [B]),
    ("BB13", "DV-R02 support", "printk_late_init listed as harmless", [(ME, '"algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init"})', '"algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init", "printk_late_init"})')], [B, V]),
    ("BB14", "long line", "no bound on the judged line", [(ME, "_SEAL_LINE_LIMIT = 4 * kcmd.X86_COMMAND_LINE_SIZE", "_SEAL_LINE_LIMIT = 1 << 40"), (ME, "_SHOWN = 6", "_SHOWN = 1 << 40")], [B]),
    ("BB15", "long line", "the judged line ends before the kernel's 2047 bytes", [(ME, "_SEAL_LINE_LIMIT = 4 * kcmd.X86_COMMAND_LINE_SIZE", "_SEAL_LINE_LIMIT = 1900")], [B]),
    ("BB16", "DV-R02 support", "blocked_sysctls() answers nothing", [(ME, "    if cmd is None:\n        return out\n    blacklisted", "    return out\n    blacklisted")], [B, V]),
    ("BB17", "M1", "no remediation for a rejected MokPolicy", [(ME, "    if P_MOKPOLICY in p:\n        return _R_MOKPOLICY\n", "")], [B]),
    ("BB18", "IMA mem", "IMA entries without slots", [(IM, "@dataclass(slots=True)", "@dataclass")], [B]),
    ("BB19", "IMA mem", "one template-name object per entry", [(IM, "template = names.setdefault(template, template)", "template = str(bytes(template, 'ascii'), 'ascii')")], [B]),
    ("BB20", "IMA mem", "legacy entries split out of the zero-padded hash input", [(IM, "return list(self.legacy) if self.legacy is not None else _split_fields(self.hash_input, self.index)", "return _split_fields(self.hash_input, self.index)")], [B]),
    ("BB21", "DV-R02 support", "a mixed list reports the worst kind only (round 4)", [(ME, "            if security:\n                if sysctls is None:", "            if security and not (ima_hit or tpm_hit or dep_hit):\n                if sysctls is None:")], [B]),
    # --- protocol -----------------------------------------------------------------------------------------------------------
    ("PB1", "DS-1", "round-4 token regex (an unterminated string fails at every quote)", [(SV, r"""_JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)""", r"""_JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]', re.DOTALL)""")], [P]),
    ("PB2", "DS-1", "token regex without re.DOTALL", [(SV, r"""(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)""", r"""(?:"|\\?\Z)|[\[\]{}]')""")], [P]),
    ("PB2b", "DS-1", "token regex that skips a string's last backslash at the end of the body", [(SV, r"""(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)""", r"""(?:"|\Z)|[\[\]{}]', re.DOTALL)""")], [P]),
    ("PB3", "P-SESS", "no per-address session limit (round 4)", [(SV, "            if mine >= self.max_sessions_per_client:", "            if False:")], [P]),
    ("PB4", "P-SESS", "the HTTP handler does not pass the client address", [(SV, "client = client_key(self.client_address[0])\n            if endpoint", "client = None\n            if endpoint")], [P]),
    ("PB5", "P-SESS", "each loopback address counts as its own client", [(SV, "    if ip.is_loopback:\n        return \"127.0.0.0/8\"\n", "")], [P]),
    ("PB6", "P-SESS", "no per-address connection limit (round 4)", [(SV, "self.client_slots = ClientSlots(self.max_connections_per_client\n", "self.client_slots = ClientSlots(None and self.max_connections_per_client\n")], [P]),
    ("PB7", "P-SESS", "a connection over the address's limit is refused at once instead of waiting", [(SV, "if not verifier.client_slots.acquire(client, self.client_slot_wait):", "if not verifier.client_slots.acquire(client, 0):")], [P]),
    ("PB8", "P-SESS", "no thread limit per address", [(SV, "max_threads_per_client=(4 * verifier.max_connections_per_client", "max_threads_per_client=(None and 4 * verifier.max_connections_per_client")], [P]),
    ("PB8b", "P-SESS", "the accept loop ignores the thread limit per address", [(SV, "        if not self.client_threads.acquire(client): ", "        if not self.client_threads.acquire(client) and False: ")], [P]),
    ("PB9", "P-SESS", "fixed CLI defaults: off when a global limit is lowered", [
        (CLI, "(max(1, args.max_open_sessions // 16) if args.max_sessions_per_client is None", "(64 if args.max_sessions_per_client is None"),
        (CLI, "(max(1, args.max_connections // 2) if args.max_connections_per_client is None", "(8 if args.max_connections_per_client is None")], [P]),
    ("PB10", "PROTO-1 memory", "freed bodies stay in glibc's arenas (round 4)", [(SV, "    give_freed_bodies_back()\n    # Threads", "    # Threads")], [P]),
    ("PB11", "P-SESS", "503 instead of 429 for an address at its own limit", [(SV, "return self._refuse(429 if per_client else 503,", "return self._refuse(503,")], [P]),
    ("PB12", "P-SESS", "the address's limit is checked only after the body was read and parsed", [(SV, "                    verifier.check_session_capacity(client)   # limit is refused before the body is buffered", "                    pass")], [P]),
    ("PB13", "P-SESS", "every IPv6 address counts as its own client", [(SV, "return str(ip) if ip.version == 4 else str(ipaddress.IPv6Network((int(ip) >> 72 << 72, 56)))", "return str(ip)")], [P]),
    ("PB14", "P-SESS", "the address's connection slot is not given back", [(SV, "            finally:\n                verifier.client_slots.release(client)\n", "            finally:\n                pass\n")], [P]),
    ("PB15", "P-SESS", "a waiting address blocks for holders of other addresses too", [(SV, "lambda: self.held(client) < self.limit, wait)", "lambda: sum(self._held.values()) < self.limit, wait)")], [P]),
    ("PB16", "P-SESS", "per-client limits at the global limits are not switched off (reverse proxy)", [(SV, "                                        if self.max_connections_per_client < max_connections else None)", "                                        )")], [P]),
    ("DP1", "DV-R07", "boot snapshot not ordered after the splash (round 4)", [(UN, "After=local-fs.target tpm2.target plymouth-quit.service plymouth-quit-wait.service", "After=local-fs.target tpm2.target")], [DP]),
    ("DP2", "DV-R07", "only plymouth-quit-wait.service (void when that unit is masked)", [(UN, "tpm2.target plymouth-quit.service plymouth-quit-wait.service", "tpm2.target plymouth-quit-wait.service")], [DP]),
    ("DP3", "DV-R07", "a Wants= on plymouth", [(UN, "After=local-fs.target tpm2.target plymouth-quit.service", "Wants=plymouth-quit-wait.service\nAfter=local-fs.target tpm2.target plymouth-quit.service")], [DP]),
    ("DP4", "DV-R07", "Before= a unit the end of the splash waits for", [(UN, "After=local-fs.target tpm2.target plymouth-quit.service", "Before=display-manager.service\nAfter=local-fs.target tpm2.target plymouth-quit.service")], [DP]),
    ("IR1", "DS-2", "the suite's loader no longer suppresses bytecode", [(IR, "    sys.dont_write_bytecode = True\n", "    sys.dont_write_bytecode = sys.dont_write_bytecode\n")], [IR]),
]


def make_tree(n: int) -> Path:
    t = WORK / str(n)
    shutil.rmtree(t, ignore_errors=True)
    t.mkdir(parents=True)
    for d in ("src", "tests", "data", "image", "lab", "tools", "packaging", "bench", "docs"):
        shutil.copytree(REPO / d, t / d, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("evidence", "research"):
        (t / d).symlink_to(REPO / d)
    return t


def run_tests(tree: Path, targets: list[str]) -> tuple[str, list[str]]:
    env = dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", "--tb=no", *targets],
                           cwd=tree, env=env, capture_output=True, text=True, timeout=1200)
    except subprocess.TimeoutExpired:
        return "TIMEOUT after 1200 s", ["TIMEOUT"]
    lines = p.stdout.strip().splitlines()
    failed = [ln.split(" ", 1)[1].split(" - ")[0] for ln in lines if ln.startswith(("FAILED ", "ERROR "))]
    return (lines[-1] if lines else p.stderr.strip()[-200:]), failed


def one(trees: queue.Queue, mut) -> dict:
    mid, item, what, edits, targets = mut
    tree = trees.get()
    saved = {}
    try:
        for rel, old, new in edits:
            f = tree / rel
            saved.setdefault(rel, f.read_bytes())
            text = f.read_text()
            if text.count(old) != 1:
                return {"id": mid, "item": item, "what": what, "state": f"ANCHOR {text.count(old)}x in {rel}", "failed": [], "summary": ""}
            f.write_text(text.replace(old, new))
        summary, failed = run_tests(tree, targets)
        return {"id": mid, "item": item, "what": what, "state": "KILLED" if failed else "SURVIVED", "failed": failed, "summary": summary}
    finally:
        for rel, data in saved.items():
            (tree / rel).write_bytes(data)
        trees.put(tree)


def functions(path: str) -> list[str]:
    return re.findall(r"^def (test_\w+)", (REPO / path).read_text(), re.M)


def main() -> int:
    args = sys.argv[1:]
    jobs = int(args[args.index("-j") + 1]) if "-j" in args else 5
    only = {a for i, a in enumerate(args) if a != "-j" and (i == 0 or args[i - 1] != "-j")}
    muts = [m for m in M if not only or m[0] in only]
    print(f"# {time.strftime('%FT%TZ', time.gmtime())} {len(muts)} mutations on private copies of the shared tree, {jobs} at a time", flush=True)
    trees: queue.Queue = queue.Queue()
    for n in range(jobs):
        trees.put(make_tree(n))
    bad, killed_by = 0, {}
    with cf.ThreadPoolExecutor(jobs) as pool:
        for r in pool.map(lambda m: one(trees, m), muts):
            bad += r["state"] != "KILLED"
            print(f"{r['id']:5} {r['item']:15} {r['state']:9} {r['what']} :: {r['summary']}", flush=True)
            for t in r["failed"][:3]:
                print(f"         {t[:170]}")
            if len(r["failed"]) > 3:
                print(f"         ... {len(r['failed']) - 3} more")
            for t in r["failed"]:
                name = t.split("::")[-1].split("[")[0]
                killed_by.setdefault((t.split("::")[0], name), set()).add(r["id"])
    print(f"# not killed or anchor problems: {bad}")
    if not only:
        print("\n# new test functions and the mutations that make them fail")
        for path in (V, B, P):
            for fn in functions(path):
                print(f"{path.split('/')[-1]:26} {fn:100} {', '.join(sorted(killed_by.get((path, fn), []))) or '-- NONE (control/guard?)'}")
        for path, fn in ((DP, "test_the_boot_snapshot_waits_for_the_splash_without_depending_on_plymouth"), (IR, "test_loading_the_script_leaves_no_bytecode_in_image_files")):
            print(f"{path.split('/')[-1]:26} {fn:100} {', '.join(sorted(killed_by.get((path, fn), []))) or '-- NONE'}")
    for n in range(jobs):
        shutil.rmtree(WORK / str(n), ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
