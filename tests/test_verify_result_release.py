"""E-266: `tgos verify-result --require-min-release VERSION` (D-131).

K-10 accepts the kernel and initrd of every published TGOS release that is not withdrawn (D-106). A PC started from an older
release's files passes it, also after a newer release fixed a hole in that kernel (threat model: a rollback to an old signed
TGOS, "BYOVK"). Withdrawing an entry reaches only verifiers that update their list. The relying party can now set its own
floor: K-10 must have passed, once, on its measured basis, and matched the kernel and initrd of VERSION or a later release.
The release names come from the signed result (K-10's evidence, `matched.releases`), so they are the verifier's words.

UNIT: results signed by a test key, and results of the real Verifier on the genuine 0.1.8 boot vectors (a simulated TPM,
VIRTUAL vectors; 0.1.8's entry names one release, and the published list's 0.1.6/0.1.7 entry two). FAILS on dev ea38a34 (the option does not exist; argparse
exits 2); that the rules themselves are tested is shown by planted faults (evidence/fixes/require-min-release/).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_bootpath_r4 import runtime, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from test_verify_result_require import PIN, check, result, run, signed_of, write, write_signed, _no_config  # noqa: F401


def k10(releases, status: str = "pass", basis: str = "measured", evidence: dict | None = None) -> dict:
    c = check("K-10", status, basis)
    c["evidence"] = evidence if evidence is not None else {
        "applies": True, "matched": {"image": "tgos", "kernel_version": "7.3.6", "releases": releases,
                                     "pins_deployment": False}}
    return c


def signed(tmp_path: Path, *checks: dict, **kw) -> str:
    return write(tmp_path, result(checks=[check("PM-1"), *checks], **kw))


@pytest.mark.parametrize("releases, floor", [(["0.1.9"], "0.1.9"), (["0.1.10"], "0.1.9"), (["0.1.8", "0.1.9"], "0.1.9"),
                                             (["0.2.0"], "0.1.99"), (["1.0.0"], "0.9.9"), (["0.1.9", "dev"], "0.1.9"),
                                             (["0.1.9", "0.1.8"], "0.1.9"), (["0.1.9", {"x": 1}], "0.1.9"),
                                             (["0.1.9", "0.1.9"], "0.1.9")])
def test_the_files_of_the_floor_or_a_later_release_satisfy_it(tmp_path, capsys, releases, floor):
    """Compared as numbers: as text, "0.1.10" sorts before "0.1.9". An entry that several releases shipped counts by its
    latest one: the files are the same."""
    code, out = run(capsys, signed(tmp_path, k10(releases)), *PIN, "--require-min-release", floor)
    assert code == 0, out
    assert f"required: the kernel and initrd of {floor} or later (K-10)" in out


@pytest.mark.parametrize("releases, said", [(["0.1.8"], "0.1.8"), (["0.1.6", "0.1.7", "0.1.8"], "0.1.6, 0.1.7, 0.1.8"),
                                            (["0.0.99"], "0.0.99"), (["0.1.8", "0.1.7"], "0.1.7, 0.1.8"),
                                            (["dev", "0.1.8"], "0.1.8"),
                                            (["0.1.1", "0.1.5", "0.1.3", "0.1.2", "0.1.4"], "0.1.3, 0.1.4, 0.1.5 (and 2 older)")])
def test_an_older_releases_files_are_refused(tmp_path, capsys, releases, said):
    """Review RM-2: the latest name counts wherever it stands in the list; review RM-6: at most three names are shown."""
    code, out = run(capsys, signed(tmp_path, k10(releases)), *PIN, "--require-min-release", "0.1.9")
    assert code == 1, out
    assert f"K-10 matched the kernel and initrd of {said}, older than the required 0.1.9" in out


@pytest.mark.parametrize("releases", [[], None, "0.1.9", ["dev"], ["0.1.9 "], ["v0.1.9"], ["0.1.09"], [9], [["0.1.9"]],
                                      ["0.1.9-rc1"], ["０.1.9"], ["0.1.1０"], ["0.1"]])
def test_a_match_without_a_release_name_is_refused(tmp_path, capsys, releases):
    code, out = run(capsys, signed(tmp_path, k10(releases)), *PIN, "--require-min-release", "0.1.9")
    assert code == 1, out
    assert "names no release" in out or "older than" in out, out


@pytest.mark.parametrize("evidence", [{}, {"matched": None}, {"matched": "0.1.9"}, {"matched": {}}, None])
def test_a_k10_without_its_match_is_refused(tmp_path, capsys, evidence):
    c = k10(["0.1.9"])
    c["evidence"] = evidence if evidence is not None else "matched 0.1.9"
    code, out = run(capsys, signed(tmp_path, c), *PIN, "--require-min-release", "0.1.9")
    assert code == 1 and "names no release" in out, out


@pytest.mark.parametrize("basis", ["measured", "tpm", "measured+attester-reported"])
def test_every_basis_the_tpm_binds_satisfies_the_floor(tmp_path, capsys, basis):
    """Review RM-4: the same bases as --require-pass (D-128); K-10 itself is 'measured'."""
    assert run(capsys, signed(tmp_path, k10(["0.1.9"], "pass", basis)), *PIN, "--require-min-release", "0.1.9")[0] == 0


def test_a_direct_caller_with_a_bad_floor_is_refused_not_crashed():
    """Review RM-6: the command line refuses such a floor (exit 2); the function itself must not raise."""
    from tgos import cli
    problems = cli._requirement_problems(result(checks=[k10(["0.1.9"])]), False, [], "0.1")
    assert problems == ["--require-min-release '0.1' is not a release name"]


@pytest.mark.parametrize("status, basis, said", [("fail", "measured", "it is 'fail'"), ("n/a", "measured", "it is 'n/a'"),
                                                 ("warn", "measured", "it is 'warn'"), ("PASS", "measured", "it is 'PASS'"),
                                                 ("pass", "attester-reported", "does not bind"),
                                                 ("pass", "runtime", "does not bind"), ("pass", None, "does not bind"),
                                                 ("pass", ["measured"], "does not bind"), ("pass", "", "does not bind")])
def test_the_floor_needs_k10_passed_on_its_measured_basis(tmp_path, capsys, status, basis, said):
    """A failed K-10 still carries no match; a K-10 the attester reported would be the attester's own word (D-023)."""
    code, out = run(capsys, signed(tmp_path, k10(["0.1.9"], status, basis)), *PIN, "--require-min-release", "0.1.9")
    assert code == 1 and said in out, out


@pytest.mark.parametrize("checks", [[], [k10(["0.1.9"]), k10(["0.1.9"])], [k10(["0.1.8"]), k10(["0.1.9"])]])
def test_the_floor_needs_k10_once(tmp_path, capsys, checks):
    """Two copies: a reader that keeps the first and one that keeps the last would disagree (as D-128's checks)."""
    code, out = run(capsys, signed(tmp_path, *checks), *PIN, "--require-min-release", "0.1.9")
    assert code == 1 and f"K-10 is in the result {len(checks)} times" in out, out


@pytest.mark.parametrize("value", ["", " ", "0.1", "0.1.9.1", "v0.1.9", "0.1.9 ", " 0.1.9", "01.1.9", "0.1.09", "0.1.9-rc1",
                                   "０.1.9", "0.1.1０", "0.1.99999", "latest", "0,1,9"])
def test_a_floor_that_is_not_a_release_name_is_unusable_input(tmp_path, capsys, value):
    code, _ = run(capsys, signed(tmp_path, k10(["0.1.9"])), *PIN, "--require-min-release", value)
    assert code == 2


def test_the_floor_is_read_only_after_the_signature(tmp_path, capsys):
    path = signed(tmp_path, k10(["0.1.8"]))
    s = json.loads(Path(path).read_text())
    s["result"]["checks"][1]["evidence"]["matched"]["releases"] = ["0.1.9"]
    Path(path).write_text(json.dumps(s))
    code, out = run(capsys, path, *PIN, "--require-min-release", "0.1.9")
    assert code == 1 and "SIGNATURE INVALID" in out, out
    assert run(capsys, signed(tmp_path, k10(["0.1.9"])), "--require-min-release", "0.1.9")[0] == 5      # nothing pinned


def test_the_floor_says_nothing_about_the_tpm_and_the_output_says_so(tmp_path, capsys):
    path = signed(tmp_path, k10(["0.1.9"]), state="not_met", trust="untrusted")
    code, out = run(capsys, path, *PIN, "--require-min-release", "0.1.9")
    assert code == 0 and "--require-min-release does not ask for the TPM (add --require-met)" in out, out
    code, out = run(capsys, path, *PIN, "--require-pass", "PM-1", "--require-min-release", "0.1.9")
    assert code == 0 and "--require-pass and --require-min-release do not ask for the TPM" in out, out
    assert run(capsys, path, *PIN, "--require-met", "--require-min-release", "0.1.9")[0] == 1


def test_every_requirement_is_named_together(tmp_path, capsys):
    path = signed(tmp_path, k10(["0.1.8"]), state="not_met")
    code, out = run(capsys, path, *PIN, "--require-met", "--require-pass", "K-10", "--require-min-release", "0.1.9")
    assert code == 1 and "--require-met" in out and "older than the required 0.1.9" in out, out


def test_the_published_list_has_an_entry_that_two_releases_shipped_and_it_counts_by_the_later_one(tmp_path, capsys):
    """data/reference/boot-files.json: 0.1.6 and 0.1.7 shipped the same kernel and initrd. Their files are 0.1.7's, so a
    floor of 0.1.7 holds and 0.1.8 refuses them (the K-10 evidence carries the entry's names as the verifier writes them)."""
    import json as _json
    doc = _json.loads((Path(__file__).resolve().parents[1] / "data/reference/boot-files.json").read_text())
    entries = doc.get("entries", doc) if isinstance(doc, dict) else doc
    shared = [e["releases"] for e in entries if e.get("image") == "tgos" and len(e.get("releases", [])) > 1]
    assert shared == [["0.1.6", "0.1.7"]], shared
    path = signed(tmp_path, k10(shared[0]))
    assert run(capsys, path, *PIN, "--require-min-release", "0.1.7")[0] == 0
    code, out = run(capsys, path, *PIN, "--require-min-release", "0.1.8")
    assert code == 1 and "matched the kernel and initrd of 0.1.6, 0.1.7, older than the required 0.1.8" in out, out


# === the real verifier on the genuine 0.1.8 boots ========================================================================
def test_the_real_verifier_names_the_release_of_the_0_1_8_protected_boot(vfy, tmp_path, capsys):  # noqa: F811
    """Its K-10 matched 0.1.8's kernel and initrd: a floor of 0.1.8 holds, 0.1.9 refuses the PC."""
    s = signed_of(vfy, "tgos-0.1.8-protected")
    k = next(c for c in s["result"]["checks"] if c["id"] == "K-10")
    assert k["status"] == "pass" and "0.1.8" in k["evidence"]["matched"]["releases"], k
    path, pin = write_signed(tmp_path, s, "protected"), ["--public-key", vfy[1].public_key_b64]
    assert run(capsys, path, *pin, "--require-min-release", "0.1.8")[0] == 0
    assert run(capsys, path, *pin, "--require-min-release", "0.1.7")[0] == 0
    code, out = run(capsys, path, *pin, "--require-min-release", "0.1.9")
    assert code == 1 and "older than the required 0.1.9" in out, out


def test_the_real_verifier_on_a_general_boot_gives_no_release(vfy, tmp_path, capsys):  # noqa: F811
    s = signed_of(vfy, "tgos-0.1.8-general")
    path, pin = write_signed(tmp_path, s, "general"), ["--public-key", vfy[1].public_key_b64]
    code, out = run(capsys, path, *pin, "--require-min-release", "0.1.7")
    assert code == 1 and "it is 'unknown'" in out, out
