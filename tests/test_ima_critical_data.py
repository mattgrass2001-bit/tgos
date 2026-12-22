"""D-133 part 3 (E-375): the protected entry carries `ima_policy=critical_data`, so IMA records the kernel's version as entry 1
of its list and the digest of every module loaded from memory (init_module), and K-12 can say `pass`. The word may change what
IMA measures and nothing else that the verdict reads; its records are shown by name, never by their contents."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import test_ima_seal as S
import test_kernel_modules as T
from test_boot_files import V018
from test_bootpath_r4 import vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import ima, tcg
from tgos.policy import cmdline as kcmd, kernelmodules as km
from tgos.policy.checks import PASS, VERDICT_CHECKS

REPO = Path(__file__).resolve().parents[1]
CONF = REPO / "data" / "protected-kargs.conf"
WORD = "ima_policy=critical_data"
# What such a start records besides modules (Linux v7.3: drivers/md/dm-ima.c, security/selinux/ima.c): a LUKS volume's table
# in plain text, SELinux's state in plain text, and the policy's hash (the buffer is the policy's SHA-256).
DM = b"dm_version=4.50.0;name=luks-0f0e0d0c,uuid=CRYPT-LUKS2-0f0e0d0c0b0a49098807060504030201-luks-0f0e0d0c,major=252,minor=0;"
SELINUX = b"initialized=1;enforcing=1;checkreqprot=0;network_peer_controls=1;open_perms=1;"


def protected_words() -> list[str]:
    out = []
    for line in CONF.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        out += line.split()
    return out


def critical_start() -> list:
    """The genuine 0.1.8 protected list as the kernel writes it with the word: kernel_version as entry 1, then the module files,
    a module loaded from memory, a LUKS volume's table and SELinux's state."""
    unpacked, _ = T.a_listed("unpacked")
    return T.with_entries(T.buf_entry("kernel_version", T.K736.encode()), T.buf_entry("init_module", bytes.fromhex(unpacked)),
                       T.buf_entry("dm_table_load", DM), T.buf_entry("selinux-state", SELINUX),
                       T.buf_entry("selinux-policy-hash", hashlib.sha256(b"policy").digest()), at=1)


def test_the_list_carries_the_word_once_and_no_other_ima_word():
    ws = protected_words()
    assert ws.count(WORD) == 1 and ws.index(WORD) < ws.index("tgos.mode=protected")
    assert [w for w in ws if w.split("=", 1)[0].replace("-", "_").startswith("ima")] == [WORD]
    line = kcmd.parse(" ".join(w.replace("@LSM@", "lockdown,capability,yama,selinux,bpf") for w in ws))
    assert km.ima_words(line) == []                     # K-12 does not take the image's own line as changing IMA's rules


def test_the_word_changes_no_other_check():
    """Review RV75-6: every check but K-12 gives the same result on the genuine 0.1.8 start with and without the word."""
    without, with_word = T.run(T.entries()), T.run(T.entries(), log=T.with_words(WORD))
    changed = {i: (without[i].status, with_word[i].status) for i in without
               if i not in ("K-12", "verdict") and without[i].status != with_word[i].status}
    assert not changed and with_word["verdict"]["state"] == without["verdict"]["state"], changed
    tcb = T.run(T.entries(), log=T.with_words("ima_policy=tcb"))["K-12"]                    # another IMA word does open K-12
    assert tcb.status == "unknown" and "ima_policy=tcb" in tcb.detail, tcb.detail


def test_a_start_with_the_word_passes_k12_and_keeps_the_verdict():
    c = T.run(critical_start(), log=T.with_words(WORD))
    k = c["K-12"]
    assert c["K-10"].status == PASS and c["K-6"].status == PASS and c["verdict"]["state"] == "met", c["verdict"]
    assert k.status == PASS and k.evidence["critical_data"] and k.evidence["buffers_known"] == 1, k.detail
    assert sorted(k.evidence["other_buffers"]) == ["dm_table_load", "selinux-policy-hash", "selinux-state"], k.evidence
    assert all(c[i].status == T.run(T.entries())[i].status for i in VERDICT_CHECKS), "the word changed a counted check"


def test_a_records_contents_never_reach_the_result():
    k = T.run(critical_start(), log=T.with_words(WORD))["K-12"]
    text = json.dumps(k.to_dict())
    assert "CRYPT-LUKS2" not in text and "0f0e0d0c" not in text and "enforcing" not in text


def only_kernel_version() -> list:
    """What IMA holds with the word when its module rule is not in force: boot_aggregate and kernel_version, no module file."""
    first = T.entries()[0]
    return ima.parse(S.ima_entry(first.template, first.fields, first.pcr, first.violation)
                     + T.buf_entry("kernel_version", T.K736.encode())).entries


def secure_boot_off(log: bytes) -> bytes:
    """The log with the firmware's SecureBoot variable measured as 0 (PCR 7)."""
    ev = next(e for e in tcg.parse(log).events if e.pcr == 7 and "SecureBoot".encode("utf-16-le") in e.data)
    return S.rewrite(log, replace={ev.index: S.tcg_event(7, ev.type, ev.data[:-1] + b"\x00")})


def test_rv75_1_no_module_file_recorded_is_unknown_not_pass():
    k = T.run(only_kernel_version(), log=T.with_words(WORD))["K-12"]
    assert k.evidence["files_known"] == 0 and k.evidence["critical_data"]
    assert k.status == "unknown" and "no module file" in k.detail, k.detail


def test_rv75_1_without_secure_boot_k12_judges_nothing():
    for es in (only_kernel_version(), critical_start()):
        k = T.run(es, log=secure_boot_off(T.with_words(WORD)))["K-12"]
        assert k.status == "unknown" and "Secure Boot" in k.detail, k.detail


def test_the_genuine_0_1_8_start_without_the_word_still_warns():
    assert T.run(T.entries())["K-12"].status == "warn"


def test_through_the_real_verifier(vfy):  # noqa: F811
    from test_bootpath_r4 import runtime
    from tgos.evidence import REQUIRED_BOUND_PCRS
    log = T.with_words(WORD)
    ima_bytes = S.ima_with_boot_aggregate(T.raw_of(critical_start()), S.aggregate(log))
    pcrs = S.quoted_pcrs(V018.name)
    pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    res = S.appraise(vfy, V018.name, log, pcrs, ima_bytes, runtime=runtime(V018.name))
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok", res["boot"]["boot_seal"]
    k = S.by_id(res)["K-12"]
    assert k["status"] == PASS and k["evidence"]["buffers_known"] == 1, k["detail"]
    assert res["verdicts"]["eac_linux_v2_platform_requirements"]["state"] in ("met", "met_on_virtual_tpm")
    assert "CRYPT-LUKS2" not in json.dumps(res["checks"])


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
