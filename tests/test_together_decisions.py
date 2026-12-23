"""What is decided about one PC, by whom and on what evidence: two games that ask at once, rules that change while the PC sleeps, and a setting that was requested, reported or proven (cases 07, 08 and 09 of
evidence/together/README.md).

The real agent, verifier, `tgos` and root helper run as processes against a software TPM (tests/softpc.py), so no verdict here is better than met_on_virtual_tpm. A "game" is a relying party that reads a signed result
with `tgos verify-result` and its own requirements (docs/attestation-protocol.md); no game and no anti-cheat is in it.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import softpc
from measuring_pc import RELEASE, MeasuringPC, tree_with_a_measuring_initrd, view
from test_edge_attestation import VIRTUAL, Network, attest, maker, net, pc, pcs, saved, state, verifier  # noqa: F401  (fixtures)
from test_measured_state import changed
from test_pin_initrd_scripts import HEALTHY_POSTURE

pytestmark = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")

NEWER = "0.1.10"                                        # every PC here runs RELEASE, which is older


def eac(signed: dict) -> dict:
    return signed["result"]["verdicts"]["eac_linux_v2_platform_requirements"]


# --- case 07: two games ask at the same time ----------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("verifiers", [1, 2], ids=["at one verifier", "each at its own"])
def test_two_games_that_ask_at_the_same_time_get_two_decisions(pc, maker, tmp_path, verifiers):  # noqa: F811
    """Each relying party has a challenge of its own. One takes TGOS 0.1.8 or later, which this PC runs, the other 0.1.10 or later. Neither answer leaves before both are judged. The easy one approves; the strict one names
    the release as its only reason; and the other party's result is an answer to neither."""
    made = [softpc.SoftVerifier(tmp_path / f"v{i}", maker).start() for i in range(verifiers)]
    nets = [Network(v.url) for v in made]
    both = threading.Barrier(2)
    for n in nets:
        n.after = lambda path, _body: both.wait(60) and None if path.endswith("/evidence") else None
    pc.state_file()
    for tool in (pc.base / "tools").iterdir():          # one program at a time has the TPM, as /dev/tpmrm0 keeps two programs apart
        tool.write_text(tool.read_text().replace("\n", f"\nexec 9>{pc.base}/tpm.lock; flock 9\n", 1))
    parties = [SimpleNamespace(url=nets[i % verifiers].url, key=made[i % verifiers].key, challenge=f"{i + 10:02x}" * 16, floor=floor, file=tmp_path / f"result-{i}.json") for i, floor in enumerate((RELEASE, NEWER))]

    def decide(p, file, floor=None):
        r = pc.tgos("verify-result", str(file), "--public-key", p.key, "--challenge", p.challenge, "--require-min-release", floor or p.floor)
        return r.returncode, r.stdout
    try:
        asked = [subprocess.Popen(pc.command("tgos", "attest", "--verifier", p.url, "--json", "--verifier-key", p.key, "--allow-insecure-http", "--challenge", p.challenge), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for p in parties]
        for p, process in zip(parties, asked):
            out, err = process.communicate(timeout=60)
            assert state(SimpleNamespace(stdout=out)) == VIRTUAL, err
            p.file.write_text(out)
        easy, strict = parties
        assert decide(easy, easy.file)[0] == 0
        assert decide(strict, strict.file, RELEASE)[0] == 0, "the strict party's own result is sound: only its floor refuses the PC"
        code, said = decide(strict, strict.file)
        assert code == 1 and f"older than the required {NEWER}" in said and "mismatch" not in said, said
        for p, other in ((easy, strict), (strict, easy)):
            code, said = decide(p, other.file, RELEASE)
            assert code == 1 and ("challenge mismatch" if verifiers == 1 else "SIGNATURE INVALID") in said, said
        assert decide(easy, easy.file)[0] == 0
    finally:
        for v, n in zip(made, nets):
            v.kill()
            n.server.shutdown()
            n.server.server_close()


# --- case 08: the rules for new sessions become stricter while the PC sleeps --------------------------------------------------------------------------------------------------------
# What holds is written in docs/attestation-protocol.md: a result may be relied on until `expires_at` (600 s) and never afterwards, a result belongs to one session (and to one challenge of a relying party), and "the
# verifier cannot be reached" has another exit code (2) than "a check failed" (1).

STRICTER = ("--require-physical",)                      # the verifier's new minimum; this PC's TPM is a software one, so it cannot meet it


def sleep(pc, verifier, seconds: int, rules: tuple = ()) -> None:  # noqa: F811
    """The PC sleeps for `seconds` (S3: the kernel saves the TPM's state, the firmware resumes it). The verifier gets new rules meanwhile and is not reachable when the PC wakes."""
    pcrs = pc._tool("tpm2_pcrread", "sha256")           # noqa: F811
    pc._tool("tpm2_shutdown")
    pc.power_off()
    pc.sock.unlink(missing_ok=True)
    pc.proc = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={pc.tpm}", "--server", f"type=unixio,path={pc.sock}", "--ctrl", f"type=unixio,path={pc.sock}.ctrl", "--flags", "startup-state"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(500):
        if pc.sock.exists():
            break
        time.sleep(0.01)
    assert pc._tool("tpm2_pcrread", "sha256") == pcrs, "the start's measurements did not survive the sleep"
    verifier.kill()
    verifier.options = rules
    pc.time_offset += seconds
    verifier.time_offset += seconds


def saved_file(pc) -> Path:  # noqa: F811
    return pc.disk / "var" / "attestation" / "latest.json"


def last_try(pc) -> dict:  # noqa: F811
    return json.loads((pc.run_dir / "attest-last.json").read_text())


def verify(pc, key: str, *options: str):  # noqa: F811
    return pc.tgos("verify-result", str(saved_file(pc)), "--public-key", key, *options)


def test_a_pc_wakes_offline_and_the_verifier_has_stricter_rules(pc, verifier, net):  # noqa: F811
    """Two hours asleep, then awake without a network, then online again. Offline the PC keeps the earlier decision, byte for byte, shows it as history, and calls no check failed. Online the new rule is applied before
    anything is approved, and it is named. With rules that the PC meets, normal use returns."""
    key = verifier.key
    pc.config(net.url, key)
    assert pc.helper("attest").returncode == 0
    old = saved_file(pc).read_bytes()
    assert eac(pc.latest())["state"] == VIRTUAL and view(pc, net.url, key).attestation.current is True

    sleep(pc, verifier, 2 * 3600, STRICTER)
    # awake and offline: tgos-status.service checks the PC again by itself, and the person asks for a new attestation
    assert pc.helper("status").returncode == 0
    tried, by_hand = pc.helper("attest"), attest(pc, net.url, key)
    assert tried.returncode == 1 and by_hand.returncode == 2 and state(by_hand) is None
    assert "verifier unreachable" in by_hand.stderr and "verifier unreachable" in last_try(pc)["error"] and last_try(pc)["state"] is None
    assert saved_file(pc).read_bytes() == old, "a try that reached nobody must leave the earlier decision as it was"
    snap = pc.snapshot()
    assert (snap["verdict"]["state"], snap["verdict"]["failing"]) == (VIRTUAL, []), "no network is not a fault of the PC"
    assert snap["last_attestation_check"]["current"] is False and "EXPIRED" in snap["last_attestation_check"]["lifetime_text"]
    seen = view(pc, net.url, key)
    assert seen.attestation.current is False and "EXPIRED" in seen.attestation.headline and seen.attestation.failing == []
    assert seen.remote.look == "warn" and "EXPIRED" in seen.remote.text and "verifier unreachable" in seen.remote.text
    refused = verify(pc, key)
    assert refused.returncode == 1 and "EXPIRED" in refused.stdout

    verifier.start()                                    # the network is back
    done = attest(pc, net.url, key)
    assert done.returncode == 1 and state(done) == "not_met", done.stderr
    result = pc.latest()["result"]
    assert eac(pc.latest())["failing"] == ["TPM-1"] and "Policy requires a physical TPM" in next(c for c in result["checks"] if c["id"] == "TPM-1")["detail"]
    assert result["session_id"] != json.loads(old)["result"]["session_id"]
    assert result["quote"]["counters_tag"] != json.loads(old)["result"]["quote"]["counters_tag"]                 # the TPM was resumed, and the relying party can see it
    assert pc.helper("attest").returncode == 0 and last_try(pc)["error"] == "" and last_try(pc)["state"] == "not_met"
    seen = view(pc, net.url, key)
    assert seen.remote.look == "fail" and "TPM-1" in seen.remote.text and "verifier unreachable" not in seen.remote.text

    verifier.kill()
    verifier.options = ()
    verifier.start()
    assert pc.helper("attest").returncode == 0 and eac(pc.latest())["state"] == VIRTUAL and saved(pc)["current"] is True


@pytest.mark.parametrize("when", ["before the evidence arrives", "after the answer"])
def test_the_rules_change_in_the_middle_of_a_session(pc, verifier, net, when):  # noqa: F811
    """A session that was opened under the old rules. Its evidence is never judged by the old ones once the new ones are in force; a decision that was already made stays what it was, for that session."""
    key = verifier.key
    assert state(attest(pc, net.url, key)) == VIRTUAL
    old = saved_file(pc).read_bytes()

    def change(path, _body):
        if path.endswith("/evidence") and verifier.options != STRICTER:
            verifier.kill()
            verifier.options = STRICTER
            verifier.start()
    setattr(net, "before" if when.startswith("before") else "after", change)
    done = attest(pc, net.url, key)
    assert verifier.options == STRICTER
    if when.startswith("before"):
        assert done.returncode == 2 and "unknown, expired or already used session" in done.stderr and saved_file(pc).read_bytes() == old
    else:
        assert done.returncode == 3 and state(done) == VIRTUAL and saved_file(pc).read_bytes() != old
    done = attest(pc, net.url, key)                     # the next session, in both cases
    assert done.returncode == 1 and state(done) == "not_met" and eac(pc.latest())["failing"] == ["TPM-1"]


def test_a_relying_party_raises_its_minimum_while_the_pc_sleeps(pc, verifier, net):  # noqa: F811
    """A short sleep: the old result is still inside its ten minutes. The relying party asks for each session with a new challenge, and applies its own rule to what it is given (D-131). The old result is no answer to the
    new session, and does not meet the new minimum either: two reasons, and each is given for itself."""
    key, first, second = verifier.key, os.urandom(16).hex(), os.urandom(16).hex()

    def ask(challenge):
        return pc.attest(net.url, key, "--allow-insecure-http", "--challenge", challenge)
    assert ask(first).returncode == 3
    met = verify(pc, key, "--challenge", first, "--require-min-release", RELEASE)
    assert met.returncode == 0, met.stdout

    sleep(pc, verifier, 120)
    assert verify(pc, key, "--challenge", first).returncode == 0
    replay, below = verify(pc, key, "--challenge", second), verify(pc, key, "--challenge", first, "--require-min-release", NEWER)
    assert replay.returncode == 1 and "relying-party challenge mismatch" in replay.stdout and "older than" not in replay.stdout
    assert below.returncode == 1 and f"older than the required {NEWER}" in below.stdout and "mismatch" not in below.stdout
    offline = ask(second)
    assert offline.returncode == 2 and "verifier unreachable" in offline.stderr
    assert "relying-party challenge mismatch" in verify(pc, key, "--challenge", second).stdout, "nothing new came while it was offline"

    verifier.start()
    assert ask(second).returncode == 3
    asked = verify(pc, key, "--challenge", second, "--require-min-release", NEWER)
    assert asked.returncode == 1 and f"older than the required {NEWER}" in asked.stdout and "mismatch" not in asked.stdout
    assert verify(pc, key, "--challenge", second, "--require-min-release", RELEASE).returncode == 0


# --- case 09: memory protection (IO-1) that was requested, reported or proven -------------------------------------------------------------------------------------------------------

ON = {"iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6, "dmar_or_ivrs_present": True}       # what every PC here reports
RECORDED = {
    "only reported": None,                                      # 0.1.8 as it was published: its initrd records nothing
    "proven": HEALTHY_POSTURE,                                  # this one and the next two start an initrd that records the state in PCR 11, as those since 0.1.9 do
    "evidence missing": changed(iommus="?"),                    # it looked and could not read it
    "contradicted": changed(iommus="0", groups="none"),         # the IOMMU is off in the firmware, and the report is wrong
}


def look_at(pc, verifier) -> SimpleNamespace:  # noqa: F811
    """One attestation as the dashboard's button makes it, and then what each reader says about it."""
    pc.config(verifier.url, verifier.key)
    done = pc.helper("attest")
    assert done.returncode == 0, done.stdout + done.stderr      # the verifier gave a signed answer, whatever it says
    signed = pc.latest()["result"]
    asked = {o: pc.verify(verifier.key, *(w for c in o.split() for w in ("--require-pass", c))) for o in ("IO-1", "IO-1 K-13")}
    return SimpleNamespace(signed={c["id"]: c for c in signed["checks"]}, verdict=signed["verdicts"]["eac_linux_v2_platform_requirements"], asked=asked, local={c["id"]: c for c in pc.snapshot()["checks"]},
                           text=pc.tgos("status").stdout, view=view(pc, verifier.url, verifier.key))


def test_a_result_says_whether_memory_protection_was_requested_reported_or_proven():
    """Four PCs ask for the IOMMU in the same words and give the same report, "the IOMMU is on". They differ in what the start left in the TPM's PCR 11 (D-180, D-219, D-331), and only that makes the difference between
    their results. Read are the signed result, `tgos verify-result`, `tgos status`, the root helper's snapshot, and the dashboard's detailed and simple pages."""
    base = Path(tempfile.mkdtemp(prefix="tgos-", dir="/tmp"))   # short: a TPM's socket has at most 107 characters
    pcs, verifiers = {}, []                                     # noqa: F811
    try:
        src, maker = tree_with_a_measuring_initrd(base / "tree"), softpc.Maker(base / "ca")      # noqa: F811
        for lists in (softpc.SRC, src):                         # what their lists say of the initrd of 0.1.8: it records nothing, and it records the state
            verifiers.append(softpc.SoftVerifier(base / f"verifier{len(verifiers)}", maker, src=lists))
            verifiers[-1].start()
        published, marked = verifiers
        said = {}
        for n, (name, word) in enumerate(RECORDED.items()):
            pc = pcs[name] = MeasuringPC(base / f"pc{n}", maker)          # noqa: F811
            pc.src, pc.runtime = src if word else softpc.SRC, dict(ON)
            pc.start(word) if word else pc.power_on()
            said[name] = look_at(pc, marked if word else published)

        # the signed result says what is known and what the pass rests on, and the dashboard repeats it
        expected = {"only reported": ("pass", "measured+attester-reported"), "proven": ("pass", "measured"), "evidence missing": ("unknown", "measured+attester-reported"), "contradicted": ("fail", "measured")}
        for name, s in said.items():
            io1, row = s.signed["IO-1"], next(r for r in s.view.attestation.checks if r.id == "IO-1")
            assert "requests DMA remapping with translation" in io1["detail"] and "6 IOMMU groups" in io1["detail"] and s.signed["K-10"]["status"] == "pass", name
            assert (io1["status"], io1["basis"]) == expected[name] and s.view.attestation.current is True, name
            assert (row.status, row.basis_label, row.detail) == (io1["status"], io1["basis"].replace("+", " + ").upper(), io1["detail"]), name
            for only, says in (("only reported", "Not proven by this: that the hardware IOMMU is active"), ("proven", "does not rest on the attester's report"),
                               ("evidence missing", "its record does not show it: the initrd could not read the IOMMUs"), ("contradicted", "no IOMMU was running")):
                assert (says in io1["detail"]) is (name == only), io1["detail"]

        # what is not known does not count as met, and the reason is the state that is missing or wrong
        assert {name: (s.verdict["state"], s.verdict["failing"], s.verdict["unverified"]) for name, s in said.items()} == {
            "only reported": (VIRTUAL, [], []), "proven": (VIRTUAL, [], []), "evidence missing": ("not_met", [], ["IO-1"]), "contradicted": ("not_met", ["IO-1"], [])}
        # K-13, the record itself, is never in the verdict. A relying party that asks for it too gets no yes on the report alone, and is told what is missing
        assert {name: s.signed["K-13"]["status"] for name, s in said.items()} == {"only reported": "unknown", "proven": "pass", "evidence missing": "unknown", "contradicted": "fail"}
        assert {name: tuple(r.returncode for r in s.asked.values()) for name, s in said.items()} == {"only reported": (0, 1), "proven": (0, 0), "evidence missing": (1, 1), "contradicted": (1, 1)}
        assert "K-13 is 'unknown', not 'pass'" in said["only reported"].asked["IO-1 K-13"].stdout and "IO-1 is" not in said["only reported"].asked["IO-1 K-13"].stdout
        assert "IO-1 is 'unknown', not 'pass'" in said["evidence missing"].asked["IO-1"].stdout and "IO-1 is 'fail', not 'pass'" in said["contradicted"].asked["IO-1"].stdout

        # the PC's own pages may ask the running kernel too; they agree with each other
        for name, s in said.items():
            good, local = name != "contradicted", s.local["IO-1"]
            assert (local["status"], local["basis"]) == (("pass", "measured+runtime") if good else ("fail", "measured")), name
            line, = [ln.strip() for ln in s.text.splitlines() if " IO-1 " in ln and "[" in ln]
            assert line.startswith("[PASS] IO-1" if good else "[FAIL] IO-1") and line.endswith(f"({local['basis']})"), line
            assert s.view.memory.look == ("pass" if good else "fail") and ("IO-1" in [x.code for x in s.view.simple.attention]) is (not good), name

        # the report of 0.1.8 alone counts until a day that the result names; the same PC, judged on that day
        assert "From 2027-01-21 on this report alone no longer counts" in said["only reported"].signed["IO-1"]["detail"]
        published.kill()
        published.today = "2027-01-21"
        later = look_at(pcs["only reported"], published.start())
        assert (later.signed["IO-1"]["status"], later.verdict["state"], later.verdict["failing"], later.verdict["unverified"]) == ("unknown", "not_met", [], ["K-5", "IO-1"])
        assert "since 2027-01-21 that is no longer accepted" in later.signed["IO-1"]["detail"] and later.asked["IO-1"].returncode == 1

        # the person follows the advice: the setting in the firmware, then a new start. The old result does not speak for the new start, and the new one is good
        assert "firmware" in said["contradicted"].signed["IO-1"]["remediation"].lower()
        pc = pcs["contradicted"]
        pc.start(HEALTHY_POSTURE)
        assert saved(pc)["current"] is False
        now = look_at(pc, marked)
        assert (now.verdict["state"], now.signed["IO-1"]["status"], now.signed["IO-1"]["basis"], now.asked["IO-1 K-13"].returncode, now.view.memory.look) == (VIRTUAL, "pass", "measured", 0, "pass")
    finally:
        for v in verifiers:
            v.kill()
        for pc in pcs.values():
            pc.power_off()
        shutil.rmtree(base)
