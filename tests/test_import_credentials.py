"""KI-146, D-122, E-241: the protected entry turns systemd's import of system credentials off.

systemd imports system credentials from the SMBIOS type 11 OEM strings on every PC (only confidential VMs refuse them), from
qemu's fw_cfg, from the kernel command line and from the initrd (src/core/import-creds.c import_credentials()), and the credentials
systemd.extra-unit.* and systemd.unit-dropin.* define units and drop-ins, in the initrd too. Firmware writes the OEM strings and the
kernel command line does not show them, so K-6 could not see such a unit. TGOS 0.1.9 puts systemd.import_credentials=no on the
protected entry (data/protected-kargs.conf); K-6 counts every word on a protected line that switches the import back on, and does
not count the absence of the word yet, because entries of 0.1.8 and before lack it.

The measured lines are the genuine GRUB vector with GRUB's PCR 8 measurements redone for each argv (test_cmdline_semantics), and
every verdict here comes from the real evaluation, remotely and locally.
"""
from __future__ import annotations

import shlex
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
from tgos import bootentries as be
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL, PASS

REPO = Path(__file__).resolve().parents[1]
WORD = "systemd.import_credentials=no"
MODES = ("remote", "local")


def systemd_reading(argv: list[str]) -> list[tuple[str, str | None]]:
    """(name, value) of every import_credentials word as systemd reads /proc/cmdline."""
    cmd = kcmd.parse(" ".join(argv))
    return [(k, v) for k, v, _, reader in cmd.userspace_tokens
            if reader == "systemd" and k.removeprefix("rd.") == "systemd.import_credentials"]


def test_the_protected_list_turns_the_import_off():
    words = [ln.split("#", 1)[0].strip() for ln in (REPO / "data/protected-kargs.conf").read_text().splitlines()]
    assert words.count(WORD) == 1 and WORD in cs.PROTECTED
    assert systemd_reading(cs.STOCK_ARGV + cs.PROTECTED) == [("systemd.import_credentials", "no")]
    assert kcmd.parse(" ".join(cs.STOCK_ARGV + cs.PROTECTED)).protected


@pytest.mark.parametrize("mode", MODES)
def test_a_protected_boot_with_the_word_is_met(mode):
    _, c, v = cs.appraise(cs.STOCK_ARGV + cs.PROTECTED, mode)
    assert c["K-6"].status == PASS and v["state"] == "met", (c["K-6"].detail, v)


@pytest.mark.parametrize("mode", MODES)
def test_an_entry_of_0_1_8_without_the_word_keeps_k6(mode):
    """D-122: the absence does not count yet; a PC that has not updated its entry keeps its verdict."""
    _, c, v = cs.appraise(cs.STOCK_ARGV + cs.without("systemd.import_credentials"), mode)
    assert c["K-6"].status == PASS and v["state"] == "met", (c["K-6"].detail, v)


ON = ["systemd.import_credentials", "systemd.import_credentials=yes", "systemd.import_credentials=1",
      "systemd.import_credentials=on", "systemd.import_credentials=YES", "systemd.import_credentials=true",
      "systemd.import_credentials=t", "systemd.import_credentials=y", "systemd.import-credentials=yes",
      "systemd.import_credentials=", "systemd.import_credentials=maybe", "rd.systemd.import_credentials=1",
      "rd.systemd.import-credentials"]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("word", ON)
def test_a_word_that_switches_the_import_back_on_counts(word, mode):
    """A bare word is true and a value that parse_boolean() refuses is ignored (the import goes on), so both count, in every
    spelling: '-' equals '_', and the rd. form counts in the initrd."""
    argv = cs.STOCK_ARGV + cs.PROTECTED + [word]
    _, c, v = cs.appraise(argv, mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met" and "K-6" in v["failing"], (word, c["K-6"].detail)
    hit = [f for f in c["K-6"].evidence["counted"] if f.startswith(word + ": ")]
    assert len(hit) == 1 and "KI-146" in hit[0] and "SMBIOS type 11" in hit[0], c["K-6"].evidence["counted"]
    assert ("(initrd form)" in hit[0]) == word.startswith("rd."), hit
    assert "rpm-ostree kargs --delete=" + shlex.quote(word) in c["K-6"].remediation, c["K-6"].remediation


@pytest.mark.parametrize("extra", [["systemd.import_credentials=yes", WORD], ["--", "systemd.import_credentials=1"],
                                   [WORD, "systemd.import_credentials"], ["systemd.import_credentials=0", "systemd.import_credentials=yes"],
                                   ["rd.systemd.import_credentials=no", "systemd.import_credentials=yes"],
                                   ['systemd.import_credentials="yes"']])     # (any quote fails a protected line anyway)
def test_order_and_inits_words_do_not_hide_it(extra):
    """Which of several words systemd takes is not modelled (fail closed): a word that switches it on counts even where a later
    =no wins in systemd. systemd reads the words after '--' from /proc/cmdline too."""
    _, c, v = cs.appraise(cs.STOCK_ARGV + cs.PROTECTED + extra)
    assert c["K-6"].status == FAIL and v["state"] == "not_met", (extra, c["K-6"].detail)
    # review RV41-6: a bare word after =no keeps =no in systemd (it only marks the key found), and is counted all the same
    assert any("systemd.import_credentials" in f and "KI-146" in f for f in c["K-6"].evidence["counted"]), c["K-6"].evidence["counted"]


OFF = ["systemd.import_credentials=0", "systemd.import_credentials=No", "systemd.import_credentials=OFF",
       "systemd.import_credentials=f", "systemd.import_credentials=false", "systemd.import_credentials=n",
       "rd.systemd.import_credentials=no", "systemd.import-credentials=no",
       # systemd compares key names with case (proc_cmdline_key_streq()): this is another key, which nothing reads
       "Systemd.Import_Credentials=yes"]


@pytest.mark.parametrize("word", OFF)
def test_a_word_that_keeps_it_off_is_not_counted(word):
    """[control] parse_boolean()'s false values, compared without case."""
    _, c, v = cs.appraise(cs.STOCK_ARGV + cs.PROTECTED + [word])
    assert c["K-6"].status == PASS and v["state"] == "met", (word, c["K-6"].detail)


def test_other_lines_are_not_judged():
    """As for the other unit-control words (IMG-1): a distribution's own entry may import credentials."""
    general = cs.without("tgos.mode") + ["systemd.import_credentials=yes"]
    assert not kcmd.parse(" ".join(general)).protected
    _, c, _ = cs.appraise(cs.STOCK_ARGV + general)
    assert c["K-6"].status == PASS, c["K-6"].detail


def test_the_general_entry_drops_the_word():
    """The General (developer) entry is the protected one without the protected words: there the import goes on as before."""
    protected = be.load_canonical(REPO / "data/protected-kargs.conf")
    options, removed = be.general_options(" ".join(cs.STOCK_ARGV[1:] + cs.PROTECTED), protected)
    assert WORD in removed and "systemd.import_credentials" not in options


def test_the_reviewed_userspace_keys_say_counted():
    for name in ("userspace-keys-tgos-0.1.1.tsv", "userspace-keys-tgos-0.1.8.tsv"):
        rows = {r.split("\t")[0]: r.split("\t")[1] for r in (REPO / "tests/fixtures/kernel" / name).read_text().splitlines()
                if r and not r.startswith("#")}
        assert rows["systemd.import_credentials"] == "counted", name


def test_the_rule_is_not_shadowed():
    """Review RV41-3: unit_control_params() tries UNIT_CONTROL first; the word there would make the value rule dead code."""
    assert kcmd.CREDENTIAL_IMPORT not in kcmd.UNIT_CONTROL and kcmd.CREDENTIAL_IMPORT not in kcmd.INIT_ENVIRONMENT
