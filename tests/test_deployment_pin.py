"""K-11: the deployment a TGOS Protected Gaming Mode boot mounted, read from PCR 11 (D-115, D-121, E-240).

D-115's initrd module (a prototype until the lab has run it, E-231) measures `tgos-deployment:<mode>:cfs-sha256:<hex>`
into PCR 11 between systemd's `enter-initrd` and `leave-initrd`. K-11 replays systemd's userspace measurement log against
the TPM's PCR 11 and judges the words (tgos.policy.deployment). It is shown and not counted in the verdict.

The log records are built here as systemd 262 writes them (src/shared/tpm2-util.c tpm2_userspace_log(): RFC 7464 JSON
text sequences, "pcr", "digests", "content_type", "content" with "string", "bootId", "timestamp", "eventType"); no
real PC or lab VM has run D-115's initrd yet, so everything here is UNIT. The protected boots are the genuine Fedora 45
GRUB boot (tests/vectors/fc45-generic) with TGOS's protected parameters (test_cmdline_semantics.log_for), whose kernel
and initrd tests/conftest.py lists for K-10.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
import test_ima_seal as S
from pm2_support import enforcement_ok
from tgos.eventlog import ima, tcg
from tgos.eventlog import systemd_log as sl
from tgos.evidence import QUOTE_PCRS, REQUIRED_BOUND_PCRS, Evidence, derive_nonce
from tgos.policy import deployment as dp
from tgos.policy import measured
from tgos.policy.checks import (FAIL, NA, PASS, UNKNOWN, VERDICT_CHECKS, EvalContext, RuntimeState, eac_v2_verdict,
                                evaluate)
from tgos.policy.wellknown import WellKnownKeys
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier, VerifierError

ROOT = Path(__file__).resolve().parents[1]
CFS = hashlib.sha256(b"a deployment's .ostree.cfs").hexdigest()
OTHER_CFS = hashlib.sha256(b"another .ostree.cfs").hexdigest()
PIN = f"tgos-deployment:composefs-verity:cfs-sha256:{CFS}"
BOOT = ["enter-initrd", PIN, "leave-initrd", "sysinit", "ready"]
MEASURED_OS = "systemd.tpm2_measured_os=1"
# D-115 (review B1): the protected entry does NOT carry MEASURED_OS: systemd's measured-OS mode would also make keys
# persistent in the TPM. The barriers and the measurement run under ConditionKernelCommandLine=tgos.mode=protected.
UNMARKED = [w for w in cs.PROTECTED if w != "tgos.mode=protected"]
ARGV = cs.STOCK_ARGV + cs.PROTECTED
BOOT_ID = "8c1f6e2a4b3d4f5e9a0b1c2d3e4f5a6b"
MACHINE_ID = "0123456789abcdef0123456789abcdef"


# --- the log, as systemd writes it ----------------------------------------------------------------------------------
def sha(word: str) -> str:
    return hashlib.sha256(word.encode()).hexdigest()


def record(word: str, pcr: int | None = 11, *, digest: str | None = None, event: str = "phase", **extra) -> bytes:
    doc = {} if pcr is None else {"pcr": pcr}
    doc.update(extra)
    doc["digests"] = [{"hashAlg": "sha256", "digest": digest or sha(word)}]
    doc["content_type"] = "systemd"
    doc["content"] = {"string": word, "bootId": BOOT_ID, "timestamp": 1234567, "eventType": event}
    return b"\x1e" + json.dumps(doc, separators=(",", ":")).encode() + b"\n"


def genuine_log(words=BOOT) -> bytes:
    """PCR 11 phases interleaved with the PCR 15 and NvPCR records a boot also writes (machine ID, file system)."""
    out = [record(words[0])]
    out.append(record(f"machine-id:{MACHINE_ID}", 15, event="machine-id"))
    out += [record(w) for w in words[1:3]]
    out.append(record("file-system:/:btrfs:uuid-of-the-root-disk", 15, event="filesystem"))
    out.append(record("product-id:board-serial", None, event="product-id", nv_index=0x01d10200))
    out += [record(w) for w in words[3:]]
    return b"".join(out)


def pcr11_of(words) -> bytes:
    v = bytes(32)
    for w in words:
        v = hashlib.sha256(v + hashlib.sha256(w.encode()).digest()).digest()
    return v


def log_of(words) -> sl.Pcr11Log:
    return sl.Pcr11Log(tuple(sl.Pcr11Record(sha(w), w) for w in words))


def listing(*entries: dp.Deployment) -> dp.DeploymentList:
    return dp.DeploymentList(list(entries), "test list")


LISTED = listing(dp.Deployment("tgos", CFS, ("0.2.0",)))


def pinning_initrds(pins: bool = True, **entry):
    """The Fedora vectors' kernel and initrd (tests/conftest.py), marked as an initrd that a lab run showed to measure the
    deployment (boot-files.json 'pins_deployment'), as an explicit list. `pins` False: the initrd of an older release, which records
    nothing and whose PCs' own report still counts (D-331). `entry` sets other fields."""
    import dataclasses
    entry = {"pins_deployment": pins, **({"report_refusal": None} if pins else {}), **entry}
    from conftest import FEDORA_VECTOR_KERNELS
    from tgos.policy import bootfiles
    return bootfiles.BootFilesList([dataclasses.replace(e, **entry) for e in FEDORA_VECTOR_KERNELS.entries],
                                   "the Fedora test vectors, pinning (test only)")


def keys(reference=LISTED, pins: bool = True, **entry) -> WellKnownKeys:
    wk = WellKnownKeys.load()
    wk.deployments = reference
    wk.bootfiles = pinning_initrds(pins, **entry)
    return wk


# === 1. Reading systemd's log ========================================================================================
def test_only_pcr_11_records_are_kept_and_only_their_digest_and_word(tmp_path):
    p = tmp_path / "tpm2-measure.log"
    p.write_bytes(genuine_log())
    got = sl.read(p)
    assert got.error is None and not got.incomplete and got.unreadable_records == 0
    assert [r.string for r in got.records] == BOOT and [r.sha256 for r in got.records] == [sha(w) for w in BOOT]
    sent = json.dumps(got.to_dict())
    for private in (MACHINE_ID, "uuid-of-the-root-disk", "board-serial", BOOT_ID, "1234567", "timestamp", "bootId"):
        assert private not in sent, private


def test_the_sticky_bit_marks_the_log_incomplete(tmp_path):
    p = tmp_path / "tpm2-measure.log"
    p.write_bytes(genuine_log())
    os.chmod(p, 0o600 | stat.S_ISVTX)
    if not os.stat(p).st_mode & stat.S_ISVTX:
        pytest.skip("this file system does not keep the sticky bit on a file")
    assert sl.read(p).incomplete


@pytest.mark.parametrize("kind, error", [("missing", "missing"), ("dir", "unreadable"), ("symlink", "unreadable"),
                                         ("fifo", "unreadable"), ("large", "too-large")])
def test_a_log_that_cannot_be_read_gives_no_records_and_says_why(tmp_path, kind, error):
    p = tmp_path / "tpm2-measure.log"
    if kind == "dir":
        p.mkdir()
    elif kind == "symlink":
        (tmp_path / "real").write_bytes(genuine_log())
        p.symlink_to(tmp_path / "real")
    elif kind == "fifo":
        os.mkfifo(p)                                     # read() must not wait for a writer
    elif kind == "large":
        p.write_bytes(genuine_log() + b" " * sl.MAX_LOG_BYTES)
    got = sl.read(p)
    assert got.error == error and got.records == ()


def test_unreadable_elements_are_counted_and_lose_their_record():
    raw = record("enter-initrd") + b"\x1e{not json\n" + b"\x1e[1,2]\n" + record("leave-initrd")
    got = sl.parse(b"garbage before the first separator" + raw)
    assert [r.string for r in got.records] == ["enter-initrd", "leave-initrd"] and got.unreadable_records == 3


@pytest.mark.parametrize("pcr", [True, 11.0, "11", 10, 15, None])
def test_only_the_integer_11_is_pcr_11(pcr):
    doc = {"digests": [{"hashAlg": "sha256", "digest": sha("x")}], "content": {"string": "x"}}
    if pcr is not None:
        doc["pcr"] = pcr
    assert sl.parse(b"\x1e" + json.dumps(doc).encode() + b"\n").records == ()


def test_a_record_with_a_key_twice_is_not_read():
    """One value per key, as everywhere TGOS reads another party's JSON (strict_json_loads)."""
    raw = b'\x1e{"pcr":11,"pcr":15,"digests":[],"content":{}}\n'
    assert sl.parse(raw).records == () and sl.parse(raw).unreadable_records == 1


def test_more_than_the_limit_is_cut_and_marked():
    got = sl.parse(b"".join(record(f"w{i}") for i in range(sl.MAX_RECORDS + 3)))
    assert len(got.records) == sl.MAX_RECORDS and got.truncated


def test_a_long_word_keeps_its_digest_but_not_its_text():
    long = "x" * (sl.MAX_WORD + 1)
    (r,) = sl.parse(record(long)).records
    assert r.string is None and r.sha256 == sha(long)


def test_upper_case_hex_is_read_and_another_bank_alone_gives_no_digest():
    upper = record("ready", digest=sha("ready").upper())
    other = b'\x1e{"pcr":11,"digests":[{"hashAlg":"sha1","digest":"' + b"00" * 20 + b'"}],"content":{"string":"ready"}}\n'
    assert [r.sha256 for r in sl.parse(upper + other).records] == [sha("ready"), None]


# === 2. The evidence field ===========================================================================================
def _evidence(pcr11_log) -> Evidence:
    return Evidence(session_id="s", ek_public=b"E", ak_public=b"A", quote_message=b"M", quote_signature=b"S",
                    event_log=b"L", pcr11_log=pcr11_log)


def test_the_field_survives_a_round_trip_and_an_old_agent_sends_none():
    log = sl.parse(genuine_log())
    assert Evidence.from_json(_evidence(log).to_json()).pcr11_log == log
    old = json.loads(_evidence(None).to_json())
    assert "pcr11_log" not in old and Evidence.from_dict(old).pcr11_log is None


GOOD_RECORD = {"sha256": sha("ready"), "string": "ready"}


@pytest.mark.parametrize("field", [
    [],                                                                    # not an object
    {"records": "x"},
    {"records": [GOOD_RECORD] * (sl.MAX_RECORDS + 1)},
    {"records": ["x"]},
    {"records": [dict(GOOD_RECORD, bootId=BOOT_ID)]},                     # nothing else may travel
    {"records": [dict(GOOD_RECORD, sha256=sha("ready").upper())]},
    {"records": [dict(GOOD_RECORD, sha256="00")]},
    {"records": [dict(GOOD_RECORD, string="")]},
    {"records": [dict(GOOD_RECORD, string="x" * (sl.MAX_WORD + 1))]},
    {"records": [dict(GOOD_RECORD, string=5)]},
    {"records": [], "incomplete": "no"},
    {"records": [], "truncated": 1},
    {"records": [], "unreadable_records": True},
    {"records": [], "unreadable_records": -1},
    {"records": [], "error": "something"},
    {"records": [GOOD_RECORD], "error": "missing"},
])
def test_a_malformed_field_refuses_the_evidence(field):
    doc = json.loads(_evidence(None).to_json())
    doc["pcr11_log"] = field
    with pytest.raises(ValueError, match="pcr11_log"):
        Evidence.from_dict(doc)


# === 3. The rule =====================================================================================================
def judged(words=BOOT, *, pcr11=None, log=None, reference=LISTED) -> dp.DeploymentFinding:
    return dp.judge(pcr11_of(words) if pcr11 is None else pcr11, log or log_of(words), reference)


def test_control_an_unchanged_boot_with_a_listed_deployment_passes():
    f = judged()
    assert f.ok and f.problems == [] and f.mode == "composefs-verity" and f.cfs_sha256 == CFS
    assert f.entry.releases == ("0.2.0",) and f.words == BOOT[:1] + [PIN[:dp.SHOWN] + "..."] + BOOT[2:]


@pytest.mark.parametrize("broken", [
    {"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"], "withdrawn": 1},                  # no reason that can be read
    {"image": "tgos", "cfs_sha256": CFS.upper() + "0", "releases": ["0.2.0"], "withdrawn": "a flaw"},
    {"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"], "Withdrawn": "a flaw"},
], ids=["a-reason-that-is-no-text", "a-damaged-digest", "a-misspelled-key"])
def test_a_list_with_a_part_that_cannot_be_read_refuses_and_says_so(tmp_path, broken):
    """D-466: such a part may be the withdrawal of this very deployment."""
    p = tmp_path / "deployments.json"
    good = {"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"]}
    for entries, ok in (([good], True), ([good, broken], False), ([broken, good], False)):
        p.write_text(json.dumps({"format": dp.FORMAT, "entries": entries}))
        f = judged(reference=dp.DeploymentList.load(p))
        assert (not f.problems) == ok, f.problems
        assert ok or ("cannot be read" in f.problems[0] and "deployments.json entry" in f.problems[0]), f.problems


def test_a_deployment_list_with_a_key_twice_is_not_read(tmp_path):
    """Two readers of the same file must not see two different lists (D-466)."""
    p = tmp_path / "deployments.json"
    entry = json.dumps({"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"], "withdrawn": "a flaw"})
    p.write_text('{"format": "%s", "entries": [%s]}' % (dp.FORMAT, entry[:-1] + ', "withdrawn": null}'))
    lst = dp.DeploymentList.load(p)
    assert lst.entries == [] and "(unreadable)" in lst.label and lst.skipped


@pytest.mark.parametrize("mode", ["local", "remote"])
def test_a_damaged_deployment_list_is_unknown_and_no_failure_of_the_pc(tmp_path, mode):
    """D-466, as K-12: the list is what is wrong. A deployment that is withdrawn stays refused beside a damaged entry."""
    p = tmp_path / "deployments.json"
    good, broken = {"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"]}, {"image": "tgos", "withdrawn": 1}
    for entries, status in (([good, broken], UNKNOWN), ([good, {**good, "withdrawn": "a flaw"}, broken], FAIL)):
        p.write_text(json.dumps({"format": dp.FORMAT, "entries": entries}))
        k = appraise(mode=mode, reference=dp.DeploymentList.load(p))[0]["K-11"]
        assert k.status == status, k.detail
        assert (status == FAIL) == bool(k.remediation) and ("cannot be read" in k.detail) == (status == UNKNOWN), (k.detail, k.remediation)
    for text in (json.dumps({"format": dp.FORMAT, "entries": [broken]}), "no list"):                      # the damaged part can be this deployment's own
        p.write_text(text)
        k = appraise(mode=mode, reference=dp.DeploymentList.load(p))[0]["K-11"]
        assert k.status == UNKNOWN and k.evidence["list_unreadable"] is True and "1 part(s) that cannot be read (deployments.json" in k.detail, k.detail


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_damaged_list_hides_no_other_problem(tmp_path, mode):
    """K-11 is unknown because of its list only when nothing else is wrong."""
    p = tmp_path / "deployments.json"
    p.write_text(json.dumps({"format": dp.FORMAT, "entries": [{"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"]}, {"image": "tgos", "withdrawn": 1}]}))
    for more, status in (([], UNKNOWN), (["rd.systemd.mask=systemd-pcrphase-initrd.service"], FAIL)):
        k = appraise(ARGV + more, mode=mode, reference=dp.DeploymentList.load(p))[0]["K-11"]
        assert k.status == status and k.evidence["list_unreadable"] is (status == UNKNOWN) and "cannot be read" in k.detail, k.detail


def test_the_list_of_another_installed_version_that_is_a_link_to_nothing_is_named(tmp_path, monkeypatch):
    from tgos.policy import bootfiles
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [tmp_path / "boot-files.json"])
    assert dp.deployments_for(WellKnownKeys.load()).skipped == [], "control: none is there"
    (tmp_path / "deployments.json").symlink_to("nothing.json")
    assert dp.deployments_for(WellKnownKeys.load()).skipped == ["deployments.json: a link to nothing"]


def test_without_the_running_versions_own_list_the_others_do_not_speak_for_it(tmp_path, monkeypatch):
    """D-466, point 7: another installed version's list names this deployment, and the running version's own list, which may withdraw it, is missing."""
    from tgos.policy import bootfiles
    own, others = tmp_path / "gone.json", tmp_path / "other" / "deployments.json"
    others.parent.mkdir()
    others.write_text(json.dumps({"format": dp.FORMAT, "entries": [{"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"]}]}))
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [others.parent / "boot-files.json"])
    monkeypatch.setattr(dp, "DEFAULT_LIST", own)
    monkeypatch.setattr(dp, "pinned_or", lambda wk, name, default: default)             # as on a PC, where the default copy is the one beside the shim allowlist
    wk = keys(None)
    assert wk.deployments is None and dp.deployments_for(wk).skipped == ["gone.json: missing"]
    k = appraise(mode="local", reference=None)[0]["K-11"]
    assert k.status == UNKNOWN and "gone.json: missing" in k.detail and k.evidence["list_unreadable"], k.detail
    own.write_bytes(others.read_bytes())
    assert appraise(mode="local", reference=None)[0]["K-11"].status == PASS, "control: with its own list"


def test_what_a_list_says_of_itself_is_said_once(tmp_path):
    p = tmp_path / "deployments.json"
    p.write_text(json.dumps({"format": dp.FORMAT, "entries": [{"image": "tgos", "withdrawn": 1}]}))
    lst = dp.DeploymentList.load(p)
    assert len(lst.skipped) == 1 and dp.DeploymentList.union([lst, dp.DeploymentList.load(p)]).skipped == lst.skipped


def test_a_log_that_proves_nothing_says_nothing_about_the_list(tmp_path):
    """The advice about a damaged list stands only in a row that the record of the start speaks for (checks.take_back)."""
    p = tmp_path / "deployments.json"
    p.write_text("no list")
    k = appraise(mode="local", reference=dp.DeploymentList.load(p), log_bound=False)[0]["K-11"]
    assert k.status != PASS and "list_unreadable" not in k.evidence, (k.status, k.evidence)


@pytest.mark.parametrize("outside", [{"withdrawn": ["0.2.0"]}, {"notes": {"withdrawals": "0.2.0"}}])
def test_a_withdrawal_outside_the_deployment_lists_entries_is_named(tmp_path, outside):
    p = tmp_path / "deployments.json"
    p.write_text(json.dumps({"format": dp.FORMAT, "entries": [{"image": "tgos", "cfs_sha256": CFS, "releases": ["0.2.0"]}], **outside}))
    lst = dp.DeploymentList.load(p)
    assert len(lst.entries) == 1 and lst.skipped == ["deployments.json: a withdrawal outside the entries"]
    assert judged(reference=lst).list_unreadable


@pytest.mark.parametrize("n", [3, 4])
def test_control_a_quote_before_the_boot_ends_passes(n):
    """The agent can run before `ready` (or `sysinit`) is measured."""
    assert judged(BOOT[:n]).ok


def test_records_after_the_quoted_value_do_not_count():
    """The log is read after the quote and only grows: the shortest prefix that reproduces PCR 11 counts."""
    f = judged(pcr11=pcr11_of(BOOT), log=log_of(BOOT + ["shutdown", "anything"]))
    assert f.ok, f.problems


def test_a_log_that_does_not_replay_fails():
    f = judged(pcr11=pcr11_of(BOOT + ["extended by root"]), log=log_of(BOOT))
    assert not f.ok and "do not replay" in f.problems[0]


def test_an_incomplete_log_says_so():
    log = sl.Pcr11Log(log_of(BOOT[:3]).records, incomplete=True)
    f = judged(pcr11=pcr11_of(BOOT), log=log)
    assert not f.ok and "incomplete" in f.problems[0]


def test_an_empty_pcr_11_fails():
    f = judged(pcr11=bytes(32), log=log_of(BOOT))
    assert not f.ok and "PCR 11 is empty" in f.problems[0]


@pytest.mark.parametrize("words, why", [
    (["tgos-deployment:composefs-verity:cfs-sha256:" + CFS, "leave-initrd"], "does not begin with enter-initrd"),
    (["enter-initrd", "leave-initrd", "sysinit", "ready"], "no TGOS deployment measurement follows enter-initrd"),
    (["enter-initrd", PIN, PIN, "leave-initrd"], "in this order"),
    (["enter-initrd", PIN, "tgos-emergency", "leave-initrd"], "emergency or rescue shell"),
    (["enter-initrd", PIN, "leave-initrd", "enter-initrd", PIN, "leave-initrd"], "after leave-initrd"),
    (BOOT + ["ready"], "after leave-initrd"),
    (BOOT[:3] + ["ready"], "after leave-initrd"),                        # sysinit left out
    (BOOT + ["tgos-deployment:composefs-verity:cfs-sha256:" + OTHER_CFS], "after leave-initrd"),
    (["enter-initrd", "tgos-deployment:composefs:cfs-sha256:" + CFS, "leave-initrd"], "without fs-verity"),
    (["enter-initrd", "tgos-deployment:unpinned:not-composefs", "leave-initrd"], "unpinned (not-composefs)"),
    (["enter-initrd", "tgos-deployment:composefs-verity:sha256:" + CFS, "leave-initrd"], "not a TGOS deployment"),
    (["enter-initrd", "tgos-deployment:composefs-verity:cfs-sha256:" + CFS.upper(), "leave-initrd"],
     "not a TGOS deployment"),
    (["enter-initrd", PIN + " ", "leave-initrd"], "not a TGOS deployment"),
])
def test_any_other_sequence_fails(words, why):
    f = judged(words)
    assert not f.ok and why in "; ".join(f.problems), f.problems


def test_a_record_whose_digest_is_not_its_words_fails():
    """An HMAC'd or forged record: the word shown must be the value that was extended."""
    recs = list(log_of(BOOT).records)
    recs[1] = sl.Pcr11Record(sha(f"tgos-deployment:composefs-verity:cfs-sha256:{OTHER_CFS}"), PIN)
    pcr = bytes(32)
    for r in recs:
        pcr = hashlib.sha256(pcr + bytes.fromhex(r.sha256)).digest()
    f = judged(pcr11=pcr, log=sl.Pcr11Log(tuple(recs)))
    assert not f.ok and "record 2 is not a plain word" in f.problems[0]


def test_a_lone_surrogate_is_not_a_plain_word():
    """Review RV40-5: strict_json_loads keeps lone surrogates out; judge() must not raise if one gets in."""
    recs = list(log_of(BOOT).records)
    recs[1] = sl.Pcr11Record(recs[1].sha256, "tgos-\ud800")
    f = judged(log=sl.Pcr11Log(tuple(recs)))
    assert not f.ok and "record 2 is not a plain word" in f.problems[0]


def test_a_record_without_a_word_fails_and_without_a_digest_cannot_replay():
    recs = list(log_of(BOOT).records)
    f = judged(log=sl.Pcr11Log(tuple(recs[:1] + [sl.Pcr11Record(recs[1].sha256, None)] + recs[2:])))
    assert not f.ok and "record 2 is not a plain word" in f.problems[0]
    f = judged(log=sl.Pcr11Log(tuple(recs[:1] + [sl.Pcr11Record(None, PIN)] + recs[2:])))
    assert not f.ok and "do not replay" in f.problems[0]


def test_an_unlisted_deployment_fails_and_says_it_is_only_unlisted():
    f = judged(reference=listing(dp.Deployment("tgos", OTHER_CFS)))
    assert not f.ok and f.unlisted and "no published list names" in f.problems[0]


def test_a_withdrawal_wins_over_a_listing():
    f = judged(reference=listing(dp.Deployment("tgos", CFS, ("0.2.0",)),
                                 dp.Deployment("tgos", CFS, ("0.2.0",), "rolled back: broke Gaming Mode")))
    assert not f.ok and not f.unlisted and "withdrawn: rolled back" in f.problems[0]


@pytest.mark.parametrize("error", sl.ERRORS)
def test_a_log_error_fails(error):
    f = judged(log=sl.Pcr11Log(error=error))
    assert not f.ok and error in f.problems[0]


def test_a_shown_word_is_short_printable_ascii():
    assert dp.shown("a\x1b[2Jb‮" + "c" * 100) == "a?[2Jb?" + "c" * (dp.SHOWN - 7) + "..."


# === 4. The published list ===========================================================================================
def test_the_repositorys_list_names_what_the_release_runs_read():
    """Each listed deployment is one that the release run of its version read on a lab VM and judged (E-284, E-286), of a version
    whose images the run recorded; and both images of a listed version are there."""
    lst = dp.DeploymentList.load(dp.DEFAULT_LIST)
    assert lst.entries and lst.skipped == [] and lst.label.startswith(f"deployments.json ({len(lst.entries)} entries, SHA-256 ")
    tested = json.loads((ROOT / "release" / "tested-images.json").read_text())
    listed = set()
    for e in lst.entries:
        assert e.releases, e
        for version in e.releases:
            judged = (ROOT / "evidence" / "M5" / version / "deployments.txt").read_text()
            assert version in tested and judged.rstrip().endswith("facts)") and "RESULT: PASS" in judged.splitlines()[-1]
            assert any(ln.startswith(f"PASS  {e.image}: one .ostree.cfs digest") and f"cfs_sha256 {e.cfs_sha256} " in ln
                       for ln in judged.splitlines()), e
            assert (e.image, version) not in listed
            listed.add((e.image, version))
    assert listed == {(image, v) for _, v in listed for image in ("tgos", "tgos-nvidia")}


@pytest.mark.parametrize("change, why", [({"cfs_sha256": CFS.upper()}, "cfs_sha256"), ({"image": ""}, "image"),
                                         ({"releases": "0.2.0"}, "releases"), ({"withdrawn": 1}, "withdrawn")])
def test_a_bad_entry_is_skipped_and_named(tmp_path, change, why):
    p = tmp_path / "deployments.json"
    good = {"image": "tgos", "cfs_sha256": OTHER_CFS}
    p.write_text(json.dumps({"format": dp.FORMAT, "entries": [{**good, "cfs_sha256": CFS, **change}, good]}))
    lst = dp.DeploymentList.load(p)
    assert [e.cfs_sha256 for e in lst.entries] == [OTHER_CFS] and why in lst.skipped[0]


@pytest.mark.parametrize("content", [b"", b"{", b'{"format": "tgos-boot-files/1", "entries": []}', b"\xff"])
def test_a_list_that_cannot_be_read_lists_nothing(tmp_path, content):
    p = tmp_path / "deployments.json"
    p.write_bytes(content)
    assert dp.DeploymentList.load(p).entries == []


def test_a_verifier_uses_the_list_next_to_its_shim_allowlist(tmp_path):
    for name in ("shim-allowlist.json", "grub-allowlist.json", "boot-files.json"):
        (tmp_path / name).write_bytes((ROOT / "data" / "reference" / name).read_bytes())
    (tmp_path / "deployments.json").write_text(json.dumps(
        {"format": dp.FORMAT, "entries": [{"image": "tgos", "cfs_sha256": CFS}]}))
    wk = WellKnownKeys.load(shim_allowlist=tmp_path / "shim-allowlist.json")
    assert [e.cfs_sha256 for e in dp.deployments_for(wk).entries] == [CFS]


def test_local_appraisal_adds_every_installed_deployments_list(tmp_path, monkeypatch):
    from tgos.policy import bootfiles
    ref = tmp_path / "deploy" / "x" / "usr/lib/tgos/data/reference"
    ref.mkdir(parents=True)
    (ref / "boot-files.json").write_text('{"format": "tgos-boot-files/1", "entries": []}')
    (ref / "deployments.json").write_text(json.dumps(
        {"format": dp.FORMAT, "entries": [{"image": "tgos", "cfs_sha256": CFS}]}))
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [ref / "boot-files.json"])
    published = [e.cfs_sha256 for e in dp.DeploymentList.load(dp.DEFAULT_LIST).entries]
    got = dp.deployments_for(WellKnownKeys.load())
    assert CFS not in published
    assert [e.cfs_sha256 for e in got.entries] == [*published, CFS] and "1 installed deployment list" in got.label


# === 5. K-11 in the appraisal ========================================================================================
def appraise(argv=ARGV, mode="remote", words=BOOT, *, pcr11="replay", log="words", reference=LISTED, log_bound=True,
             pins=True, rt=None, entry=None, **context):
    wk = keys(reference, pins, **(entry or {}))
    parsed = tcg.parse(cs.log_for(argv))
    mb = measured.interpret(parsed, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    common = dict(log_bound=log_bound, mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK,
                  boot_seal="ok", pcr11=pcr11_of(words) if pcr11 == "replay" else pcr11,
                  pcr11_log=log_of(words) if log == "words" else log) | context
    ctx = (EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, **common)
           if mode == "remote" else EvalContext(mode="local", **common))
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mode == "local" else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts, **(rt or {}))), wk, ctx)
    by = {c.id: c for c in checks}
    return by, eac_v2_verdict(checks)


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_control_a_pinned_protected_boot_passes_k11(mode):
    c, v = appraise(mode=mode)
    assert c["K-10"].status == PASS and c["K-11"].status == PASS, c["K-11"].detail
    assert c["K-11"].evidence["matched"] == {"image": "tgos", "releases": ["0.2.0"]} and not c["K-11"].evidence["counted"]
    assert "Shown, not counted" in c["K-11"].detail


def test_k11_is_not_counted_in_the_verdict():
    assert "K-11" not in VERDICT_CHECKS
    good, gv = appraise()
    bad, bv = appraise(words=BOOT[:1] + BOOT[2:])
    assert good["K-11"].status == PASS and bad["K-11"].status == FAIL
    assert (gv["state"], gv["failing"], gv["unverified"]) == (bv["state"], bv["failing"], bv["unverified"])


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_k11_is_na_off_protected_boots(mode):
    c, _ = appraise(cs.STOCK_ARGV + [MEASURED_OS], mode)
    assert c["K-11"].status == NA and c["K-11"].evidence["applies"] is False


@pytest.mark.parametrize("words", [['x="y tgos.mode=protected"'], ["tgos.mode=protectedx"], ['"tgos.mode=protected'],
                                   ["tgos.mode=protected\\"], ['tgos.mode=protected"x y"']])
def test_without_systemds_own_protected_word_root_could_have_written_pcr_11_itself(words):
    """Review B1: systemd's barriers and the measurement run only where its own reading of the line has the whole word
    tgos.mode=protected (ConditionKernelCommandLine=, streq()). A line the verifier marks as protected without that word
    measured nothing: PCR 11 is zero when root gets control, and root could extend the whole sequence itself."""
    c, _ = appraise(cs.STOCK_ARGV + UNMARKED + words)
    assert c["K-11"].status == FAIL and "systemd's own reading" in c["K-11"].detail, c["K-11"].detail


@pytest.mark.parametrize("words", [[], [MEASURED_OS], ["systemd.tpm2_measured_os=0"]])
def test_control_the_measured_os_word_changes_nothing_for_k11(words):
    """K-11 no longer reads systemd.tpm2_measured_os: TGOS's units force measuring on protected starts either way."""
    c, _ = appraise(ARGV + words)
    assert c["K-11"].status == PASS, c["K-11"].detail


def test_control_a_quoted_protected_word_is_whole_in_systemds_reading():
    from tgos.policy import checks, cmdline as kcmd
    assert checks.systemd_reads_protected(kcmd.parse('BOOT_IMAGE=/vmlinuz "tgos.mode=protected" rw'))
    assert checks.systemd_reads_protected(kcmd.parse("BOOT_IMAGE=/vmlinuz rw tgos.mode=protected"))
    assert not checks.systemd_reads_protected(kcmd.parse('BOOT_IMAGE=/vmlinuz x="tgos.mode=protected rw"'))


@pytest.mark.parametrize("keep", [True, False])
def test_the_word_must_stand_in_both_of_systemds_readings(keep):
    """systemd 262 keeps escapes (EXTRACT_RETAIN_ESCAPE, the reading ConditionKernelCommandLine= uses); other versions
    drop them. A word that only one reading makes whole does not count."""
    from tgos.policy import checks, cmdline as kcmd
    line = "BOOT_IMAGE=/vmlinuz x=tgos.mode=protected " + ("tgos.mode=prot\\ected" if keep else "a\\ tgos.mode=protected")
    cmd = kcmd.parse(line)
    readings = [checks.PROTECTED_WORD in kcmd.systemd_split(cmd.proc.decode("latin-1") + "\n", retain_escape=k)
                for k in (True, False)]
    assert cmd.protected and readings.count(True) == 1, readings
    assert not checks.systemd_reads_protected(cmd)


def test_the_protected_entry_never_switches_systemds_measured_os_mode_on():
    """Review B1: with systemd.tpm2_measured_os on, systemd v262 starts systemd-tpm2-setup(-early), which makes an SRK and
    an EK persistent and allocates NV indexes on a TPM that Windows shares (CONTRIBUTING.md rule 5)."""
    text = (ROOT / "data/protected-kargs.conf").read_text()
    assert "tpm2_measured_os" not in text and "SYSTEMD_FORCE_MEASURE" not in text
    assert not any("tpm2_measured_os" in w or "tpm2-measured-os" in w for w in cs.PROTECTED)


def test_without_k10_pcr_11_proves_nothing(monkeypatch):
    """An initrd that is not a published release's may measure nothing; K-11 then fails whatever PCR 11 shows."""
    from tgos.policy import bootfiles
    monkeypatch.setattr(bootfiles, "boot_files_for", lambda wk: bootfiles.BootFilesList([], "empty"))
    c, _ = appraise()
    assert c["K-10"].status == FAIL and c["K-11"].status == FAIL and "K-10 does not pass" in c["K-11"].detail


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_published_initrd_not_shown_to_measure_proves_nothing(mode):
    """Review RV40-1: K-10 checks digests, not that the initrd measures. Boot an older published release whose initrd
    measures nothing, and root can extend the whole sequence after the boot. That is no fault of the PC, so it is unknown and not a failure (D-380)."""
    c, _ = appraise(mode=mode, pins=False)
    assert c["K-10"].status == PASS and c["K-11"].status == UNKNOWN, c["K-11"].detail
    assert "pins_deployment" in c["K-11"].detail and c["K-10"].evidence["matched"]["pins_deployment"] is False


@pytest.mark.parametrize("mode, pins, listed, status, only", [
    ("local", True, False, UNKNOWN, True), ("local", False, False, UNKNOWN, False), ("local", False, True, UNKNOWN, False),
    ("remote", True, False, FAIL, False), ("remote", False, False, FAIL, False), ("remote", False, True, UNKNOWN, False)])
def test_what_is_open_because_of_tgos_is_unknown_and_what_is_wrong_fails(mode, pins, listed, status, only):
    """D-380. A remote verifier that does not know the deployment goes on failing it: for that one, "not on my list" is an answer about this PC."""
    c, v = appraise(mode=mode, pins=pins, reference=LISTED if listed else listing())
    assert (c["K-11"].status, c["K-11"].evidence["only_unlisted"]) == (status, only) and "K-11" not in v["failing"] + v["unverified"], c["K-11"].detail
    assert ("a verifier with a later list can judge it" in c["K-11"].detail) == (mode == "local" and not listed)
    bad, _ = appraise(mode=mode, pins=pins, reference=LISTED if listed else listing(), words=BOOT[:1] + BOOT[2:])          # the deployment was not measured
    assert bad["K-11"].status == FAIL and bad["K-11"].evidence["only_unlisted"] is False


@pytest.mark.parametrize("word", ["SYSTEMD_FORCE_MEASURE=0", "systemd.mask=systemd-pcrphase-initrd.service",
                                  "rd.systemd.mask=systemd-pcrphase-initrd.service",
                                  "systemd.setenv=SYSTEMD_FORCE_MEASURE=0",
                                  # E-260: PID 1 reads $SYSTEMD_PROC_CMDLINE before /proc/cmdline (proc-cmdline.c), and
                                  # the kernel hands a dotless KEY=VALUE word to init's environment, so this word would
                                  # replace the line every ConditionKernelCommandLine= of the barriers reads.
                                  "SYSTEMD_PROC_CMDLINE=quiet", "SYSTEMD_PROC_CMDLINE=tgos.mode=protected",
                                  '"SYSTEMD_PROC_CMDLINE=tgos.mode=protected"', 'SYSTEMD_PROC_CMDLINE="quiet rw"'])
def test_a_word_that_switches_measuring_off_fails_k6_and_k11(word):
    """Review RV40-2: a word that would stop the measurements, or that the units' own SYSTEMD_FORCE_MEASURE=1 only
    outweighs: K-6 refuses each, and K-11 needs K-6. E-260: and a word that changes which line systemd reads."""
    c, _ = appraise(ARGV + [word])
    assert c["K-6"].status == FAIL and c["K-11"].status == FAIL and "K-6 does not pass" in c["K-11"].detail


def test_the_published_list_marks_no_initrd_as_pinning_yet():
    """No release ships D-115's initrd module, so no entry of boot-files.json may say it measures the deployment."""
    from tgos.policy import bootfiles
    lst = bootfiles.BootFilesList.load(bootfiles.DEFAULT_BOOT_FILES)
    assert lst.entries and not any(e.pins_deployment for e in lst.entries) and lst.skipped == []


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_pins_deployment_must_be_true_or_false(value):
    from tgos.policy import bootfiles
    raw = json.loads(bootfiles.DEFAULT_BOOT_FILES.read_text())["entries"][0]
    with pytest.raises(ValueError, match="pins_deployment"):
        bootfiles._entry(dict(raw, pins_deployment=value))


def test_an_unlisted_deployment_fails_remotely_and_is_unknown_locally():
    """A release cannot list its own deployment: `tgos status` reads the booted release's list, a verifier a later one."""
    r, _ = appraise(reference=listing())
    loc, _ = appraise(mode="local", reference=listing())
    assert r["K-11"].status == FAIL and loc["K-11"].status == UNKNOWN
    assert "cannot list its own deployment" in loc["K-11"].detail


def test_local_unknown_needs_the_unlisted_digest_to_be_the_only_problem():
    c, _ = appraise(cs.STOCK_ARGV + UNMARKED + ['x="y tgos.mode=protected"'], mode="local", reference=listing())
    assert c["K-11"].status == FAIL


@pytest.mark.parametrize("mode, pcr11, log, why", [
    ("remote", None, "words", "PCR 11 is not TPM-bound"),
    ("remote", "replay", None, "the agent sent none"),
    ("local", "replay", None, "measurement log was not read"),
    ("remote", "replay", sl.Pcr11Log(error="missing"), "log is missing"),
])
def test_without_a_bound_pcr_11_or_its_log_k11_fails(mode, pcr11, log, why):
    c, _ = appraise(mode=mode, pcr11=pcr11, log=log)
    assert c["K-11"].status == FAIL and why in c["K-11"].detail, c["K-11"].detail


def test_an_unbound_firmware_log_leaves_k11_unverified():
    """K-11 reads tgos.mode=protected, in the verifier's and in systemd's reading, from the measured line (PCR 8)."""
    c, _ = appraise(log_bound=False)
    assert c["K-11"].status == UNKNOWN and c["K-11"].detail.startswith("UNVERIFIED")


def test_the_dashboard_shows_k11_with_the_informational_checks_and_not_as_counted():
    """Not under 'Kernel integrity', whose checks all count: a K-11 failure must not colour that group on PCs whose
    release does not pin its deployment yet (every release so far)."""
    from test_dashboard_model import make
    from test_games_profile import current_status, real_games
    st = current_status()
    st["checks"].append({"id": "K-11", "title": "Deployment pinned in PCR 11 (shown, not counted)", "status": "fail",
                         "basis": "measured", "detail": "", "remediation": ""})
    m = make(st, gm=real_games())
    row = next(r for g in m.groups if g.id == "hardening" for r in g.rows if r.id == "K-11")
    kernel = next(g for g in m.groups if g.id == "kernel")
    assert not row.eac_v2 and kernel.status == "pass" and m.verdict.state == "met_on_virtual_tpm"
    assert not any(g.id == "other" for g in m.groups)


# === 6. The real verifier ============================================================================================
@pytest.fixture(scope="module")
def k11v(tmp_path_factory):
    work = tmp_path_factory.mktemp("k11")
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, keys(), work / "state")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def remote(k11v, words=BOOT, *, selection=QUOTE_PCRS, claimed11=None, log="words", body_change=None):
    """The REAL Verifier: a TPM whose PCRs are the replay of the log, IMA's seal intact, PCR 11 the replay of `words`."""
    tpm, v = k11v
    vm = "fc45-generic"
    log_bytes = cs.log_for(ARGV)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: x for p, x in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    pcrs[11] = pcr11_of(words)
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der)})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, selection)
    reported = {p: pcrs[p] for p in selection}
    if claimed11 is not None:
        reported[11] = claimed11
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": reported},
                  event_log=log_bytes, uefi_variables={n: (S.VEC / vm / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                  runtime=S.protected_runtime(cs.grub_cmdline(ARGV)), ima_log=ima_bytes,
                  pcr11_log=sl.parse(genuine_log(words)) if log == "words" else log)
    body = json.loads(ev.to_json())
    if body_change:
        body_change(body)
    return sess["session_id"], v.appraise(sess["session_id"], body)["result"]


def k11_of(result: dict) -> dict:
    return next(c for c in result["checks"] if c["id"] == "K-11")


def test_control_the_verifier_passes_a_pinned_boot(k11v):
    _, res = remote(k11v)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok"
    c = k11_of(res)
    assert c["status"] == PASS and c["evidence"]["cfs_sha256"] == CFS, c


def test_the_verifier_needs_pcr_11_in_the_quote(k11v):
    """An attester that leaves PCR 11 out of the quote can claim any value for it."""
    sel = tuple(p for p in QUOTE_PCRS if p != 11)
    _, res = remote(k11v, words=BOOT[:1] + BOOT[2:], selection=sel, claimed11=pcr11_of(BOOT))
    assert res["quote"]["ok"]
    c = k11_of(res)
    assert c["status"] == FAIL and "does not cover SHA-256 PCR 11" in c["detail"], c


def test_a_claimed_pcr_11_the_tpm_did_not_quote_breaks_the_quote(k11v):
    _, res = remote(k11v, words=BOOT[:1] + BOOT[2:], claimed11=pcr11_of(BOOT))
    assert not res["quote"]["ok"] and k11_of(res)["status"] != PASS


def test_pcr_11_counts_only_from_a_verified_quote_that_covers_it():
    """quoted_pcr11() directly: a parsed but unverified quote (bad signature, stale nonce, wrong PCR digest) binds
    nothing, whatever its selection says."""
    from tgos.tpm import quote as q
    from tgos.tpm import structures as s
    from tgos.verifier.service import quoted_pcr11
    value = pcr11_of(BOOT)
    att = s.parse_attest(_attest(QUOTE_PCRS))
    assert quoted_pcr11(q.QuoteVerification(ok=True, attest=att), {11: value}) == (value, "")
    assert quoted_pcr11(q.QuoteVerification(ok=False, attest=att), {11: value})[0] is None
    assert quoted_pcr11(q.QuoteVerification(ok=True, attest=None), {11: value})[0] is None
    no11 = s.parse_attest(_attest(tuple(p for p in QUOTE_PCRS if p != 11)))
    assert quoted_pcr11(q.QuoteVerification(ok=True, attest=no11), {11: value})[0] is None
    assert quoted_pcr11(q.QuoteVerification(ok=True, attest=att), {11: value[:20]})[0] is None


def _attest(selection) -> bytes:
    """A TPMS_ATTEST quote over `selection` (SimTPM's layout; nothing here checks its signature)."""
    import struct
    from tgos.tpm import structures as s
    def tpm2b(b: bytes) -> bytes:
        return struct.pack(">H", len(b)) + b
    return (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + tpm2b(b"\x00\x0b" + bytes(32)) +
            tpm2b(b"nonce") + struct.pack(">QIIB", 1, 0, 0, 1) + struct.pack(">Q", 0) +
            s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(selection)))]) + tpm2b(bytes(32)))


def test_the_verifier_judges_an_old_agent_without_the_log(k11v):
    _, res = remote(k11v, log=None)
    c = k11_of(res)
    assert c["status"] == FAIL and "the agent sent none" in c["detail"]


def test_a_log_for_another_boot_does_not_replay(k11v):
    """The words of a pinned boot sent with the PCR 11 of a boot whose initrd did not measure the deployment."""
    _, res = remote(k11v, words=["enter-initrd", "leave-initrd", "sysinit", "ready"], log=sl.parse(genuine_log()))
    assert k11_of(res)["status"] == FAIL and "do not replay" in k11_of(res)["detail"]


def test_a_malformed_log_is_refused_and_the_session_stays_open(k11v):
    def bad(body):
        body["pcr11_log"]["records"][0]["bootId"] = BOOT_ID
    with pytest.raises(VerifierError) as exc:
        remote(k11v, body_change=bad)
    assert "pcr11_log" in str(exc.value) and "session left open" in str(exc.value)


# === 7. Who reads the log, and when ==================================================================================
def test_the_agent_sends_the_log_read_after_the_quote(monkeypatch, tmp_path):
    from tgos.agent import agent
    from tgos.status import collectors
    order: list[str] = []
    (tmp_path / "el").write_bytes((cs.VM / "eventlog.bin").read_bytes())  # the agent parses it before sending (E-379)
    log_path = tmp_path / "tpm2-measure.log"
    log_path.write_bytes(genuine_log())
    monkeypatch.setattr(sl, "LOG_PATH", log_path)
    real_read = sl.read
    monkeypatch.setattr(sl, "read", lambda *a, **k: order.append("log") or real_read(*a, **k))
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (b"EK", None, b"AK"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, cred: b"\x11" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, nonce: order.append("quote") or (b"M", b"S", {"sha256": {}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(tmp_path / "el"))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "none"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda: RuntimeState())
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    sent: list[dict] = []

    def post(url, payload, **kw):
        sent.append(payload)
        if url.endswith("/v1/sessions"):
            return {"session_id": "sid", "credential": "AAAA"}
        raise agent.AgentError("stop here")
    monkeypatch.setattr(agent, "_post", post)
    with pytest.raises(agent.AgentError, match="stop here"):
        agent.attest("http://127.0.0.1:9", save=False, allow_insecure_http=True)
    assert order == ["quote", "log"]
    got = sent[1]["pcr11_log"]
    assert [r["string"] for r in got["records"]] == BOOT and MACHINE_ID not in json.dumps(sent[1])


def test_tgos_status_reads_pcr_11_before_the_log(monkeypatch, tmp_path):
    from tgos.status import collectors
    order: list[str] = []
    pcrs = {p: bytes(32) for p in range(24)}
    pcrs[11] = pcr11_of(BOOT)
    monkeypatch.setattr(collectors, "read_pcrs_sysfs", lambda *a, **k: order.append("pcrs") or dict(pcrs))
    log_path = tmp_path / "tpm2-measure.log"
    log_path.write_bytes(genuine_log())
    monkeypatch.setattr(sl, "LOG_PATH", log_path)
    real_read = sl.read
    monkeypatch.setattr(sl, "read", lambda *a, **k: order.append("log") or real_read(*a, **k))
    out = collectors.collect_local_measured_boot(str(cs.VM / "eventlog.bin"), ima_path=str(tmp_path / "no-ima"))
    assert order == ["pcrs", "log"] and out.context.pcr11 == pcr11_of(BOOT)
    assert [r.string for r in out.context.pcr11_log.records] == BOOT


def test_without_pcr_11_tgos_status_says_so(monkeypatch, tmp_path):
    from tgos.status import collectors
    monkeypatch.setattr(collectors, "read_pcrs_sysfs", lambda *a, **k: {p: bytes(32) for p in range(11)})
    monkeypatch.setattr(sl, "LOG_PATH", tmp_path / "missing.log")
    out = collectors.collect_local_measured_boot(str(cs.VM / "eventlog.bin"), ima_path=str(tmp_path / "no-ima"))
    assert out.context.pcr11 is None and "could not be read" in out.context.pcr11_detail
    assert out.context.pcr11_log.error == "missing"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
