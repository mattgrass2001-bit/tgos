"""E-256 (D-127): every kernel that K-10 accepts in a released list has been examined.

K-6 is a reject list: a command-line word TGOS has not reviewed passes (docs/requirements-matrix.md, TGOS-K-6). The list rests on
three examinations of the kernel itself, kept as fixtures in tests/fixtures/kernel/ and read by the completeness tests:

  early-words-<kver>.tsv    words the kernel looks up outside its parameter tables (tests/test_round4c.py, test_policy_honesty.py)
  initcalls-<kver>.tsv      its initcalls, for initcall_blacklist= (tests/test_bootpath_r4b.py)
  param-effects-<kver>.tsv  every parameter that changed a protection in the sweep (tests/test_param_effects.py, test_policy_honesty.py)

Those tests run over the fixtures that exist. Before this file, a kernel listed in data/reference/boot-files.json (which K-10 then
accepts) needed none of them, so a base change to a new kernel would have dropped K-6's completeness checks for that kernel without a
failing test. The rule here: every entry that is not withdrawn (K-10 refuses those) has all three fixtures for its kernel, unless every
release it names is a well-formed version (N.N.N) that release/tested-images.json does not hold yet. K-10 does not read `releases`
when it accepts a kernel (it matches the PCR 4 digest), so an entry with no release name, or a name that is not a version, is held to
the rule (review RK-1). The exemption lets a base change land on dev before the kernel is examined; the version cannot then be added
to tested-images.json, and so cannot be released, without the fixtures. That the fixtures describe the listed kernel rests on their
headers: the early-words header names the listed vmlinuz SHA-256, the initcalls header the same System.map SHA-256 as the early-words
header, and the param-effects header the kernel's version. Whether a fixture still matches the kernel's machine code is checked in the
lab only (test_round4c.py, test_cover_early_words_fixture_matches_the_kernel). How to make the fixtures: docs/build-and-test.md,
"Changing the base".
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FIX = REPO / "tests" / "fixtures" / "kernel"
LIST = REPO / "data" / "reference" / "boot-files.json"
TESTED = REPO / "release" / "tested-images.json"

# kind -> (fields per data row, the fewest data rows a real examination gives); the counts are well under the 7.3.5 and 7.3.6
# fixtures (42 early words, 991 initcalls, 101 and 151 parameter effects), so that an empty or cut-off file cannot stand in.
KINDS = {"early-words": ((3, 4), 20), "initcalls": ((4,), 500), "param-effects": ((3,), 50)}
_DIGEST = r"([0-9a-f]{64})"


def _tested_versions(tested: dict | list) -> set[str]:
    rows = tested.get("versions", tested) if isinstance(tested, dict) else tested
    return set(rows) if isinstance(rows, dict) else {r["version"] for r in rows}


def _header(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    return " ".join(ln.lstrip("# ") for ln in lines if ln.startswith("#"))


def _rows(path: Path) -> list[list[str]]:
    return [ln.split("\t") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def _is_version(name) -> bool:
    return isinstance(name, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", name) is not None


def held_to_the_rule(entry: dict, tested: set[str]) -> bool:
    """K-10 accepts every entry that is not withdrawn; only an entry whose every release name is a version not tested yet waits."""
    if entry.get("withdrawn"):
        return False
    releases = entry.get("releases")
    if not isinstance(releases, list) or not releases or not all(_is_version(r) for r in releases):
        return True
    return any(r in tested for r in releases)


def examination_problems(boot_files: dict, tested: set[str], fixtures: Path) -> list[str]:
    """Why a kernel that K-10 accepts in a released list is not examined (empty: every one is)."""
    kernels: dict[str, list[dict]] = {}
    problems = []
    for n, e in enumerate(boot_files["entries"]):
        if not held_to_the_rule(e, tested):
            continue
        kver = e.get("kernel_version")
        if not isinstance(kver, str) or not re.fullmatch(r"[0-9A-Za-z._+~-]{1,128}", kver):
            problems.append(f"entry {n} ({e.get('image')}): kernel_version {kver!r} cannot name a fixture")
            continue
        kernels.setdefault(kver, []).append(e)
    for kver, entries in sorted(kernels.items()):
        named = sorted({str(r) for e in entries for r in (e.get("releases") if isinstance(e.get("releases"), list) else [])})
        name = f"{kver} ({', '.join(named) or 'no release named'})"
        files = {kind: fixtures / f"{kind}-{kver}.tsv" for kind in KINDS}
        missing = [kind for kind, p in files.items() if not p.is_file() or p.is_symlink()]
        if missing:
            problems.append(f"{name}: no {', '.join(f'{k}-{kver}.tsv' for k in missing)} in {fixtures.name}/")
            continue
        for kind, path in files.items():
            fields, fewest = KINDS[kind]
            rows = _rows(path)
            bad = [r for r in rows if len(r) not in fields]
            if bad:
                problems.append(f"{name}: {path.name} has a row with {len(bad[0])} fields: {bad[0][:2]}")
            if len(rows) < fewest:
                problems.append(f"{name}: {path.name} has {len(rows)} rows, fewer than {fewest}")
        early, initcalls = _header(files["early-words"]), _header(files["initcalls"])
        vmlinuz = re.findall(r"vmlinuz SHA-256 " + _DIGEST, early)
        if len(vmlinuz) != 1:
            problems.append(f"{name}: the early-words header names {len(vmlinuz)} vmlinuz SHA-256 values, not one")
        else:
            for e in entries:
                if e.get("vmlinuz_sha256") != vmlinuz[0]:
                    problems.append(f"{name}: {e.get('image')} lists vmlinuz {e.get('vmlinuz_sha256')}, but the fixtures were "
                                    f"made from vmlinuz {vmlinuz[0]}; a kernel rebuilt under the same version needs new fixtures")
        maps = [re.findall(r"System\.map SHA-256 " + _DIGEST, h) for h in (early, initcalls)]
        if any(len(m) != 1 for m in maps) or maps[0] != maps[1]:
            problems.append(f"{name}: the early-words and initcalls headers do not name one and the same System.map SHA-256 "
                            f"({maps[0]} and {maps[1]})")
        version = re.escape(kver.removesuffix(".x86_64")) + r"(\.x86_64)?"
        if not re.search(r"(?<![\w.+~-])" + version + r"(?![\w.+~-])", _header(files["param-effects"])):
            problems.append(f"{name}: the param-effects header does not name the kernel {kver}")
    return problems


def _load():
    return json.loads(LIST.read_text(encoding="utf-8")), _tested_versions(json.loads(TESTED.read_text(encoding="utf-8")))


def test_every_kernel_of_a_tested_release_is_examined():
    boot_files, tested = _load()
    assert tested, "release/tested-images.json names no version"
    assert examination_problems(boot_files, tested, FIX) == []


def test_the_rule_reaches_every_tested_release():
    """The rule is not vacuous: each tested version is listed for a kernel, and each such kernel has its fixtures."""
    boot_files, tested = _load()
    listed = {r for e in boot_files["entries"] if not e.get("withdrawn") for r in e.get("releases", [])}
    assert tested <= listed, sorted(tested - listed)
    kernels = {e["kernel_version"] for e in boot_files["entries"] if set(e.get("releases", [])) & tested}
    assert kernels and all((FIX / f"{k}-{v}.tsv").is_file() for v in kernels for k in KINDS), kernels


# --- the rule catches what it is for (copies in tmp_path; the tree is not changed) ---------------------------------------------

BEFORE_019 = ("0.1.6", "0.1.7", "0.1.8")


@pytest.fixture
def tree(tmp_path):
    fixtures = tmp_path / "kernel"
    fixtures.mkdir()
    for p in FIX.glob("*.tsv"):
        shutil.copy(p, fixtures / p.name)
    boot_files, tested = _load()
    # The state before 0.1.9 was tested, whatever has been released since: the tests below use 0.1.9 as the version that is not
    # tested yet and expect the names of the releases before it. Found when 0.1.9's digests came into tested-images.json (E-286).
    assert set(BEFORE_019) <= tested
    return boot_files, set(BEFORE_019), fixtures


def _new_kernel(boot_files: dict, release: str, kver: str = "7.4.1-ogc1.1.fc45.x86_64", digest: str = "ab" * 32) -> None:
    for image in ("tgos", "tgos-nvidia"):
        boot_files["entries"].append({"image": image, "kernel_version": kver, "vmlinuz_sha256": digest,
                                      "vmlinuz_authenticode_sha256": "cd" * 32, "vmlinuz_size": 1, "initrd": [],
                                      "releases": [release], "published_images": [], "withdrawn": ""})


def test_a_tested_release_with_an_unexamined_kernel_fails(tree):
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.9")
    problems = examination_problems(boot_files, tested | {"0.1.9"}, fixtures)
    assert len(problems) == 1 and "7.4.1-ogc1.1.fc45.x86_64 (0.1.9): no early-words-" in problems[0], problems
    assert "initcalls-7.4.1" in problems[0] and "param-effects-7.4.1" in problems[0]


def test_a_base_change_on_dev_is_not_blocked(tree):
    """An entry that names only a version not yet in tested-images.json (a base change on dev) needs no fixtures yet."""
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.9")
    assert "0.1.9" not in tested and examination_problems(boot_files, tested, fixtures) == []


def test_a_withdrawn_kernel_needs_nothing(tree):
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.9")
    for e in boot_files["entries"][-2:]:
        e["withdrawn"] = "test"
    assert examination_problems(boot_files, tested | {"0.1.9"}, fixtures) == []


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_each_missing_fixture_fails(tree, kind):
    boot_files, tested, fixtures = tree
    (fixtures / f"{kind}-7.3.6-ogc4.1.fc45.x86_64.tsv").unlink()
    problems = examination_problems(boot_files, tested, fixtures)
    assert problems == [f"7.3.6-ogc4.1.fc45.x86_64 (0.1.8): no {kind}-7.3.6-ogc4.1.fc45.x86_64.tsv in kernel/"], problems


def test_fixtures_of_another_kernel_under_the_listed_name_fail(tree):
    """A release names a rebuilt kernel under an examined kernel's version: the listed vmlinuz is not the examined one."""
    boot_files, tested, fixtures = tree
    for e in boot_files["entries"]:
        if e["kernel_version"].startswith("7.3.6") and e["image"] == "tgos-nvidia":
            e["vmlinuz_sha256"] = "ef" * 32
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and "tgos-nvidia lists vmlinuz efef" in problems[0], problems


def test_copied_fixtures_fail(tree):
    """Fixtures copied from the 7.3.6 kernel under a new kernel's name do not pass: their header names 7.3.6's vmlinuz."""
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.9")
    for kind in KINDS:
        shutil.copy(fixtures / f"{kind}-7.3.6-ogc4.1.fc45.x86_64.tsv", fixtures / f"{kind}-7.4.1-ogc1.1.fc45.x86_64.tsv")
    problems = examination_problems(boot_files, tested | {"0.1.9"}, fixtures)
    assert any("lists vmlinuz abab" in p and "made from vmlinuz bdf8e89d" in p for p in problems), problems
    assert any("param-effects header does not name the kernel 7.4.1" in p for p in problems), problems


def test_a_header_naming_two_kernels_fails(tree):
    """A header that names two vmlinuz digests does not say which kernel was read."""
    boot_files, tested, fixtures = tree
    path = fixtures / "early-words-7.3.6-ogc4.1.fc45.x86_64.tsv"
    path.write_text("# vmlinuz SHA-256 " + "ef" * 32 + "\n" + path.read_text())
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and "names 2 vmlinuz SHA-256 values" in problems[0], problems


def test_initcalls_of_another_build_fail(tree):
    boot_files, tested, fixtures = tree
    shutil.copy(fixtures / "initcalls-7.3.5-ogc3.1.fc45.x86_64.tsv", fixtures / "initcalls-7.3.6-ogc4.1.fc45.x86_64.tsv")
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and "System.map" in problems[0] and "0.1.8" in problems[0], problems


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_an_emptied_fixture_fails(tree, kind):
    boot_files, tested, fixtures = tree
    path = fixtures / f"{kind}-7.3.5-ogc3.1.fc45.x86_64.tsv"
    path.write_text("\n".join(ln for ln in path.read_text().splitlines() if ln.startswith("#")) + "\n")
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and "has 0 rows" in problems[0] and "(0.1.6, 0.1.7)" in problems[0], problems


def test_a_malformed_row_fails(tree):
    boot_files, tested, fixtures = tree
    path = fixtures / "initcalls-7.3.6-ogc4.1.fc45.x86_64.tsv"
    path.write_text(path.read_text() + "0\tonly-two-fields\n")
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and "a row with 2 fields" in problems[0], problems


def test_a_linked_fixture_fails(tree):
    """A symbolic link is not an examination of this kernel (it could point at any file)."""
    boot_files, tested, fixtures = tree
    path = fixtures / "param-effects-7.3.6-ogc4.1.fc45.x86_64.tsv"
    path.unlink()
    path.symlink_to(fixtures / "param-effects-7.3.5-ogc3.1.fc45.x86_64.tsv")
    problems = examination_problems(boot_files, tested, fixtures)
    assert problems == ["7.3.6-ogc4.1.fc45.x86_64 (0.1.8): no param-effects-7.3.6-ogc4.1.fc45.x86_64.tsv in kernel/"], problems


@pytest.mark.parametrize("releases", [[], None, ["0.1.9 "], ["v0.1.8"], ["0.1.9", "next"], "0.1.9", [9]],
                         ids=["empty", "no-key", "trailing-space", "v-prefix", "one-not-a-version", "a-string", "a-number"])
def test_an_entry_without_a_proper_untested_version_is_held_to_the_rule(tree, releases):
    """Review RK-1: K-10 accepts an entry whatever its release names (it matches the PCR 4 digest), so only an entry whose every
    name is a version not tested yet may wait for its fixtures."""
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.9")
    for e in boot_files["entries"][-2:]:
        if releases is None:
            del e["releases"]
        else:
            e["releases"] = releases
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 1 and problems[0].startswith("7.4.1-ogc1.1.fc45.x86_64 (") and ": no early-words-" in problems[0], problems


def test_a_kernel_version_that_cannot_name_a_file_fails(tree):
    boot_files, tested, fixtures = tree
    _new_kernel(boot_files, "0.1.8", kver="../kernel/7.3.6-ogc4.1.fc45.x86_64")
    problems = examination_problems(boot_files, tested, fixtures)
    assert len(problems) == 2 and all("cannot name a fixture" in p for p in problems), problems


def test_the_param_effects_header_must_name_the_kernel_exactly(tree):
    """Review RK-3: a longer version that starts with the kernel's is not the kernel."""
    boot_files, tested, fixtures = tree
    path = fixtures / "param-effects-7.3.6-ogc4.1.fc45.x86_64.tsv"
    path.write_text(path.read_text().replace("7.3.6-ogc4.1.fc45.x86_64,", "7.3.6-ogc4.1.fc455.x86_64,", 1))
    problems = examination_problems(boot_files, tested, fixtures)
    assert problems == ["7.3.6-ogc4.1.fc45.x86_64 (0.1.8): the param-effects header does not name the kernel "
                        "7.3.6-ogc4.1.fc45.x86_64"], problems
