"""Independent review of E-375 (ima_policy=critical_data). Failing tests state expected behaviour; passing ones record a check."""
from __future__ import annotations

from pathlib import Path

import test_ima_seal as S
import test_kernel_modules as T
from test_ima_critical_data import DM, WORD, critical_start
from tgos import bootentries as be
from tgos.eventlog import ima, tcg
from tgos.policy import cmdline as kcmd, measured
from tgos.policy.checks import FAIL, PASS

REPO = Path(__file__).resolve().parents[1]
DOC = lambda n: (REPO / "docs" / n).read_text()  # noqa: E731


def only_kernel_version() -> list:
    """What IMA holds with the word when the arch policy is absent (kernel sees Secure Boot off, e.g. mokutil
    --disable-validation): no MODULE_CHECK rule, so no module file; only boot_aggregate and kernel_version."""
    first = T.entries()[0]
    return ima.parse(S.ima_entry(first.template, first.fields, first.pcr, first.violation)
                     + T.buf_entry("kernel_version", T.K736.encode())).entries


def test_rv75_1_no_pass_when_not_one_module_file_was_recorded():
    k = T.run(only_kernel_version(), log=T.with_words(WORD))["K-12"]
    assert k.evidence["files_known"] == 0
    assert k.status != PASS, k.detail


def test_rv75_2_docs_do_not_say_nothing_new_is_sent():
    assert "nothing new is sent" not in DOC("attestation-protocol.md")


def test_rv75_2_privacy_section_names_the_device_mapper_records():
    text = DOC("threat-model.md")
    sec = text[text.index("### 4.7 Privacy"):text.index("## 5. Residual")]
    assert "device-mapper" in sec or "dm_table_load" in sec or "LUKS" in sec


def test_rv75_3_no_document_still_says_no_start_sets_the_word():
    stale = {"status.md": "no start records modules loaded from memory yet",
             "anti-cheat-trust-gap.md": "which no start sets yet",
             "vendor-submission.md": "which no start sets yet"}
    assert not [n for n, s in stale.items() if s in DOC(n)]


def test_rv75_3_the_new_row_is_marked_untested():
    row = next(line for line in DOC("protected-gaming-mode.md").splitlines() if line.startswith(f"| `{WORD}`"))
    assert "[UNTESTED]" in row


def test_rv75_3_the_experiment_has_a_row():
    assert "| E-375 |" in (REPO / "DEVELOPMENT.md").read_text()


def test_rv75_5_note_a_kexec_record_comes_after_the_kernel_file_so_the_result_is_fail():
    """kimage_file_alloc_init reads (and IMA measures) the kernel before ima_add_kexec_buffer records kexec_load."""
    es = T.with_entries(T.file_entry(bytes(range(32)), "/boot/vmlinuz"), T.buf_entry("kexec_load", b"x"))
    assert T.run(es)["K-12"].status == FAIL


def test_rv75_6_note_the_seal_test_cannot_tell_ima_words_apart():
    """test_the_word_weakens_nothing_the_seal_reads passes for ima_policy=tcb as well: it proves nothing about the word."""
    for word in ("ima_policy=tcb", "ima_policy=nonsense"):
        seal = measured.ima_seal_params(kcmd.parse(f"root=UUID=x ro {word} tgos.mode=protected"))
        assert not (seal.disables or seal.weakens or seal.protected_only)


def test_checked_general_entry_drops_the_word_and_keeps_a_users_own():
    ps = be.load_canonical()
    options, removed = be.general_options(f"rw {WORD} ima_policy=tcb tgos.mode=protected", ps)
    assert WORD in removed and "ima_policy=tcb" in options and WORD not in options


def test_checked_appended_records_cannot_turn_fail_into_pass_or_warn():
    bad = T.file_entry(bytes(32))
    for extra in ("ima_policy_written", "kexec_load", "kexec_execute"):
        es = T.with_entries(bad, T.buf_entry(extra, b"x"))
        assert T.run(es, log=T.with_words(WORD))["K-12"].status == FAIL
