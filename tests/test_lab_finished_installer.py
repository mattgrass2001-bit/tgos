"""The installer of a version as people get it, for the lab on GitHub's machines (lab/github/run.sh, finished_installer): from the release page in as many parts as there are, or from
the release run that made it. UNIT level: the function runs with a stand-in for curl; GitHub itself is not asked."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RUN = (REPO / "lab/github/run.sh").read_text()
FUNCTION = re.search(r"^finished_installer\(\) \{.*?^\}\n", RUN, re.S | re.M)[0]
WORKFLOW = (REPO / ".github/workflows/lab.yml").read_text()
NAME = "tgos-45.1-tgos.9.8.7-x86_64-installer.iso"
WHOLE = b"".join(bytes([i]) * 1000 for i in range(4))
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")

CURL = """#!/bin/bash
echo "$*" >>"$SITE/asked"; out=""
while (($#)); do case $1 in -o) out=$2; shift ;; https://*) url=$1 ;; esac; shift; done
[[ -f $SITE/${url##*/} ]] || { echo "curl: (22) 404" >&2; exit 22; }
if [[ -n $out ]]; then cat "$SITE/${url##*/}" >"$out"; else cat "$SITE/${url##*/}"; fi
"""


def fetch(tmp_path: Path, *words: str, parts=(0, 1, 2, 3)):
    site, w = tmp_path / "site", tmp_path / "w"
    for d in (site, w, tmp_path / "bin", tmp_path / "repo/release"):
        d.mkdir(parents=True)
    pieces = {f"{NAME}.part{i + 1}": WHOLE[i * 1000:(i + 1) * 1000] for i in parts}
    for name, data in pieces.items():
        (site / name).write_bytes(data)
    (site / "artifacts").write_text('{"artifacts": [{"name": "records-run", "id": 5}, {"name": "installer", "id": 7}]}')
    with zipfile.ZipFile(site / "zip", "w") as z:
        for name, data in reversed(pieces.items()):
            z.writestr(name, data)
        z.writestr(f"{NAME}.sha256", "not asked")
    (tmp_path / "repo/release" / f"{NAME}.sha256").write_text(f"{hashlib.sha256(WHOLE).hexdigest()}  {NAME}\n")
    (tmp_path / "bin/curl").write_text(CURL)
    (tmp_path / "bin/curl").chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "SITE": str(site), "REPO": str(tmp_path / "repo"), "W": str(w), "LAB_ROOT": str(w / "lab"), "GH_TOKEN": "a-token"}
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", FUNCTION + 'finished_installer "$@"', "x", *words], capture_output=True, text=True, env=env)
    return r, w / "lab/images/tgos" / NAME, (site / "asked").read_text()


def test_the_published_installer_in_as_many_parts_as_there_are(tmp_path):
    """0.1.8 came in three parts, 0.1.9 in four; three were asked for."""
    r, iso, asked = fetch(tmp_path, "9.8.7")
    assert r.returncode == 0 and iso.read_bytes() == WHOLE, r.stdout + r.stderr
    assert "/releases/download/v9.8.7/" in asked and "a-token" not in asked


def test_the_installer_of_a_release_run_before_it_is_published(tmp_path):
    r, iso, asked = fetch(tmp_path, "9.8.7", "123")
    assert r.returncode == 0 and iso.read_bytes() == WHOLE, r.stdout + r.stderr
    assert "/actions/runs/123/artifacts" in asked and "/actions/artifacts/7/zip" in asked and not (tmp_path / "w/installer.zip").exists()
    assert len(asked.splitlines()) == 2 and all("Authorization: Bearer a-token" in line for line in asked.splitlines())           # GitHub gives an artifact only to somebody who is signed in


@pytest.mark.parametrize("words, asks", [("9.8.7", "9.8.7"), ("9.8.7-of-run-123", "9.8.7 123")])
def test_the_word_of_a_case_names_the_version_and_the_run(tmp_path, words, asks):
    """"installs-VERSION-of-run-ID" in a request gives "VERSION-of-run-ID" to installer()."""
    head = re.search(r"^installer\(\) \{.*?(?=^  step \"what lab/image-iso.sh needs\")", RUN, re.S | re.M)[0] + "}\n"
    stand_ins = 'W=/nowhere; image() { :; }; step() { :; }; finished_installer() { echo "asks: $*"; }\n'
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", stand_ins + head + 'installer "$1"', "x", words], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == f"asks: {asks}\n", r.stdout + r.stderr


@pytest.mark.parametrize("word, does", [("installs", "image latest\nstep what lab/image-iso.sh needs\n"), ("installs-on-this-build", "image this-build\nstep what lab/image-iso.sh needs\n"),
                                        ("installs-9.8.7", "image 9.8.7\nstep the published installer of 9.8.7\nfinished 9.8.7\n")])
def test_the_word_of_a_case_says_which_image_the_installer_carries(word, does):
    """An installer of a branch is made from the image that the machine built from it."""
    whole = re.search(r"^installer\(\) \{.*?^\}\n\nready\(\) \{.*?^\}\n", RUN, re.S | re.M)[0]
    stand_ins = 'W=/nowhere; image() { echo "image $1"; }; step() { echo "step $*"; [[ $* != "what lab"* ]] || exit 0; }; finished_installer() { echo "finished $*"; }\n'
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", stand_ins + whole + 'ready latest "$1"', "x", word], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == does, r.stdout + r.stderr


def test_the_workflow_reads_only_and_gives_its_token_only_to_that_case():
    assert re.search(r"^permissions:\n  contents: read\n  actions: read +#.*\n\njobs:", WORKFLOW, re.M) and "secrets." not in WORKFLOW
    assert re.findall(r"^.*github\.token.*$", WORKFLOW, re.M) == ["          GH_TOKEN: ${{ contains(matrix.machine.cases, '-of-run-') && github.token || '' }}"]
    assert re.findall(r"^ +run: (.*GH_TOKEN.*)$", WORKFLOW, re.M) == ['sudo --preserve-env=GH_TOKEN bash lab/github/run.sh ready "$TAG" $CASES']


@pytest.mark.parametrize("words", [("9.8.7",), ("9.8.7", "123")])
def test_an_installer_with_a_part_missing_is_refused(tmp_path, words):
    r, _, _ = fetch(tmp_path, *words, parts=(0, 1, 3))
    assert r.returncode != 0
