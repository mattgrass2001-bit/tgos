"""KI-112: what one appraisal writes stays bounded however many events a log holds (E-215).

Before, MB-2 and K-1 named each PCR 4 firmware action and boot attempt after the kernel one by one, and MB-2's evidence
listed every boot application's logged path whole: 20,000 appended "Returning from EFI Application from Boot Option"
actions (a 2.4 MB log) gave 19.3 MB of checks JSON (evidence/dbx-verifier/output-size.txt). Root on an attester can send
such a log to a verifier (evidence up to 32 MiB), which runs the same checks and signs the result.

Now measured.named() shows per-event lists: texts that differ only in their event numbers are one kind, named once with
the number of the others; at most LISTED_NAMED kinds, each cut to ITEM_LIMIT characters; one more item counts the rest.
Logged device paths are cut to TEXT_LIMIT where a text or the evidence names them. Every decision still reads the whole
lists, so the verdict does not change: these tests check both.

The independent review found the same growth in SB-2 and in the verifier's own `boot.authorities` (RB112-1: 98,000 PCR 7
authority events gave a 5.0 MB signed result); both use named() now, and the tests below run the real Verifier too.

Genuine data: the protected lab log of tests/test_dbx_verdict.py (fc45-generic re-measured for the protected command line),
with events appended. UNIT.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import struct

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

import test_dbx_verdict as T
import test_ima_seal as S
from test_bootpath_r4 import PROT, honest, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.policy.checks import FAIL

OTHER = hashlib.sha256(b"an application that is not a shim").hexdigest()
RETURN = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option")
BOUND = 22 * 1024                      # bytes of checks JSON for any of these logs (2026-12-23: the clean log's 15.4 KB, a flood's up to
                                       # 17.6 KB, a cut path in every text 20.5 KB). It grows with the checks' own texts, not with the log
RESULT_BOUND = 28 * 1024               # bytes of the real Verifier's signed result (2026-12-23: a flood's up to 24.7 KB, with K-14 and TPM-2)
STRING_BOUND = 6 * 1024                # the longest string of the checks (MB-2's detail names up to four kinds: about 4 KB)


def checks_json(c: dict) -> str:
    return json.dumps({k: x.to_dict() for k, x in c.items()})


def long_path_app(chars_per_node: int = 30_000, nodes: int = 10) -> bytes:
    """A PCR 4 application whose logged device path has nodes * (chars_per_node + 6) characters."""
    name = "\\EFI\\" + "A" * chars_per_node
    node = struct.pack("<BBH", 4, 4, 4 + 2 * len(name) + 2) + name.encode("utf-16-le") + b"\0\0"
    dp = node * nodes + b"\x7f\xff\x04\x00"
    return T.record(4, T.EV_APP, struct.pack("<QQQQ", 0, 0, 0, len(dp)) + dp, OTHER)


def authority(name: str, data: bytes) -> bytes:
    """A PCR 7 EV_EFI_VARIABLE_AUTHORITY event: an EFI_VARIABLE_DATA with the variable `name` and the payload `data`."""
    n = name.encode("utf-16-le")
    return S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, b"\x01" * 16 + struct.pack("<QQ", len(name), len(data)) + n + data)


def long_subject_certificate() -> bytes:
    """A self-signed certificate whose subject has 30 common names of 64 characters (about 4,700 bytes of DER)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "C" * 64) for _ in range(30)])
    start = dt.datetime(2026, 1, 1)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(start).not_valid_after(start + dt.timedelta(days=9)).sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER)


def floods() -> dict[str, bytes]:
    base = T.protected_log()
    room = 100_000 - len(tcg.parse(base).events) - 5           # the parser's cap is 100,000 events
    return {
        "20,000 firmware actions after the kernel": base + RETURN * 20_000,
        f"{room:,} applications with empty paths": base + T.record(4, T.EV_APP, b"", OTHER) * room,
        "one application with a 300,059-character path": base + long_path_app(),
        "20,000 PCR 7 events that cannot be evaluated": base + b"".join(
            S.tcg_event(7, tcg.EV_EFI_ACTION, b"x%d" % i) for i in range(20_000)),
        "98,000 unparseable PCR 7 authorities with distinct names (RB112-1)": base + b"".join(
            authority("V%d" % i, b"z") for i in range(98_000)),
        "500 copies of one certificate with a long subject (RB112-1)": base + authority(
            "db", b"\x02" * 16 + long_subject_certificate()) * 500,
    }


FLOODS = floods()


# =========================================================================================================================
# 1. The output is bounded, locally and in a remote result
# =========================================================================================================================
@pytest.mark.parametrize("mode", ["local", "remote"])
@pytest.mark.parametrize("case", list(FLOODS))
def test_the_checks_stay_small_and_the_verdict_fails(case, mode):
    c, v = T.appraise(FLOODS[case], mode=mode)
    text = checks_json(c)
    assert len(text) < BOUND, (case, mode, len(text))
    assert v["state"] == "not_met" and c["K-1"].status == FAIL, (case, v)
    assert (c["SB-2"] if "PCR 7 authorities" in case or "certificate" in case else c["MB-2"]).status == FAIL, (case, v)
    # no single string of the result is longer than an item may be (the cut adds its length in brackets)
    longest = max(len(s) for s in _strings([x.to_dict() for x in c.values()]))
    assert longest < STRING_BOUND, (case, longest)


@pytest.mark.parametrize("case", list(FLOODS))
def test_the_verifiers_signed_result_stays_small(vfy, case):
    """The real Verifier (quote, seal, checks, its own boot section) on each flood, as an honest TPM would quote it."""
    res = honest(vfy, PROT, FLOODS[case])
    size = len(json.dumps(res))
    assert size < RESULT_BOUND, (case, size, sorted(((k, len(json.dumps(v))) for k, v in res.items()), key=lambda kv: -kv[1])[:3])
    assert res["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met"
    assert len(res["boot"]["authorities"]) <= measured.LISTED_NAMED + 1


def test_repeated_authorities_are_one_kind_and_the_total_is_kept():
    c, _ = T.appraise(FLOODS["500 copies of one certificate with a long subject (RB112-1)"])
    ev = c["SB-2"].evidence
    assert c["SB-2"].status == FAIL and len(ev["unknown"]) == 1 and "(and 499 more like it)" in ev["unknown"][0]
    assert ev["authorities_total"] == 502 and "(and 499 more like it)" in c["SB-2"].detail


def test_control_the_remediation_does_not_change_with_the_size_of_a_flood():
    """Review RB112-4: the remediation is chosen from the whole lists, so one appended action and 20,000 give the same
    (a control: it holds on the code before the change too)."""
    one, _ = T.appraise(T.protected_log() + RETURN)
    many, _ = T.appraise(FLOODS["20,000 firmware actions after the kernel"])
    for check in ("MB-2", "K-1", "SB-2", "K-10"):
        assert (one[check].status, one[check].remediation) == (many[check].status, many[check].remediation), check


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, x in obj.items():
            yield from _strings(k)
            yield from _strings(x)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            yield from _strings(x)


def test_the_review_case_of_ki_112_is_counted_not_listed():
    """20,000 appended actions: each list names the kind once and counts the other 19,999; nothing is lost."""
    c, _ = T.appraise(FLOODS["20,000 firmware actions after the kernel"])
    mb2, k1 = c["MB-2"], c["K-1"]
    assert mb2.evidence["anomalies"] == [mb2.evidence["anomalies"][0]] and "(and 19,999 more like it)" in mb2.evidence["anomalies"][0]
    assert len(mb2.evidence["boot_path"]["problems"]) == 1 and "(and 19,999 more like it)" in mb2.evidence["boot_path"]["problems"][0]
    assert len(k1.evidence["boot_path"]["problems"]) == 1 and "(and 19,999 more like it)" in k1.evidence["boot_path"]["problems"][0]
    assert "after the kernel's PCR 4 measurement" in k1.detail and "(and 19,999 more like it)" in k1.detail
    assert len(k1.detail) < 2_000 and len(mb2.detail) < 4_000


def test_many_applications_keep_their_count_in_the_evidence():
    case = next(k for k in FLOODS if k.endswith("applications with empty paths"))
    c, _ = T.appraise(FLOODS[case])
    ev = c["MB-2"].evidence
    total = len(measured.interpret(tcg.parse(FLOODS[case])).boot_apps)
    assert len(ev["boot_apps"]) == measured.LISTED_NAMED and ev["boot_apps_total"] == total > 99_000


def test_a_long_logged_path_is_cut_where_it_is_named():
    c, _ = T.appraise(FLOODS["one application with a 300,059-character path"])
    paths = c["MB-2"].evidence["boot_apps"]
    assert max(len(p) for p in paths) < measured.TEXT_LIMIT + 40 and any("[300059 characters]" in p for p in paths)
    assert "A" * (measured.TEXT_LIMIT + 1) not in checks_json(c)


@pytest.mark.parametrize("before, where", [(31, "before shim"), (37, "between shim and GRUB")])
def test_a_long_path_on_the_boot_path_is_cut_in_every_text(before, where):
    """An application with a 300,059-character path before shim (the first-stage and pre-shim texts name it) or right
    after shim (the second-stage text names it): every text cuts the path to TEXT_LIMIT, not only the list's ITEM_LIMIT."""
    raw = S.rewrite(T.protected_log(), insert_before={before: long_path_app()})
    c, v = T.appraise(raw)
    text = checks_json(c)
    assert "A" * (measured.TEXT_LIMIT + 1) not in text and "[300059 characters]" in c["K-1"].detail, where
    assert v["state"] == "not_met" and c["K-1"].status == FAIL and len(text) < BOUND


def test_a_clean_boot_names_every_application():
    """The cap changes nothing for a real log: the protected lab boot's applications are listed whole, with their total."""
    c, v = T.appraise(T.protected_log())
    apps = measured.interpret(tcg.parse(T.protected_log())).boot_apps
    assert c["MB-2"].evidence["boot_apps"] == [a.path for a in apps] and c["MB-2"].evidence["boot_apps_total"] == len(apps)
    assert c["MB-2"].evidence["anomalies"] == [] and c["MB-2"].status != FAIL


# =========================================================================================================================
# 2. A different problem behind a flood is still named
# =========================================================================================================================
def test_another_kind_of_problem_after_a_flood_is_named():
    """The flood is one kind; a second kind (a boot application after the kernel) comes after it and is named too."""
    raw = FLOODS["20,000 firmware actions after the kernel"] + T.record(4, T.EV_APP, b"", OTHER)
    c, v = T.appraise(raw)
    problems = c["K-1"].evidence["boot_path"]["problems"]
    assert len(problems) == 2 and any("19,999 more like it" in p for p in problems)
    assert any(measured.P_APPS_AFTER_KERNEL in p and "#20111" in p for p in problems), problems
    assert measured.P_APPS_AFTER_KERNEL in c["K-1"].detail and v["state"] == "not_met"


# =========================================================================================================================
# 3. named() itself
# =========================================================================================================================
def test_named_groups_texts_that_differ_only_in_event_numbers():
    items = [f"#{i}: action after the kernel (#5)" for i in range(10, 40)] + ["#99: something else"]
    assert measured.named(items, "anomalies") == ["#10: action after the kernel (#5) (and 29 more like it)",
                                                   "#99: something else"]


def test_named_counts_the_kinds_beyond_the_limit():
    items = [f"#{i}: path '{i}'" for i in range(30)]                 # 30 kinds: the paths differ
    out = measured.named(items, "problems", limit=20)
    assert out[:20] == items[:20] and out[20] == "and 10 more problems of 10 other kind(s)" and len(out) == 21


def test_named_cuts_each_item_and_leaves_short_lists_alone():
    assert measured.named([], "x") == [] and measured.named(["a", "b"], "x") == ["a", "b"]
    long = "x" * 5_000
    assert measured.named([long], "x") == [measured.cut(long, measured.ITEM_LIMIT)] and len(measured.named([long], "x")[0]) < 1_100
    assert measured.named(["#1 a", "#2 a", "#3 b"], "x", limit=1) == ["#1 a (and 1 more like it)", "and 1 more x of 1 other kind(s)"]
