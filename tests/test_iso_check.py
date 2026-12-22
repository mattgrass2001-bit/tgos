"""The check before the attestation of a published installer ISO (.github/scripts/iso-check.sh, workflow iso.yml, D-100).

The script must attest nothing unless the parts that the release serves, joined in order, give the SHA-256 that release/ on main
and the release run's record at the tag both name. A stand-in `gh` serves the API answers and the parts from files.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github/scripts/iso-check.sh"
WORKFLOW = ROOT / ".github/workflows/iso.yml"
NAME = "tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso"
TAG = "v0.1.8"

pytestmark = pytest.mark.skipif(not shutil.which("jq") or not shutil.which("sha256sum"), reason="needs jq and sha256sum")

GH = r"""#!/usr/bin/env bash
# Stand-in for gh: API answers are JSON files shaped like GitHub's, filtered with the real jq as gh's --jq does; logs every call.
echo "$*" >>"$FAKE/calls"
if [[ $1 == api ]]; then
  case $2 in
    repos/owner/tgos/contents/evidence/M4/0.1.8/iso/artifacts.txt\?ref=refs/tags/v0.1.8) f=$FAKE/contents.json ;;
    repos/owner/tgos/releases/tags/v0.1.8) f=$FAKE/release.json ;;
    *) echo "stand-in gh: unexpected call: $*" >&2; exit 9 ;;
  esac
  [[ -f $f ]] || { echo "HTTP 404" >&2; exit 1; }
  if [[ ${3:-} == --jq ]]; then jq -r "$4" "$f"; else cat "$f"; fi
  exit
fi
if [[ $1 == release && $2 == download && $3 == v0.1.8 && $4 == --repo && $5 == owner/tgos && $6 == --pattern && $8 == --output && $9 == - ]]; then
  [[ -f $FAKE/parts/$7 ]] || exit 1; cat "$FAKE/parts/$7"; exit 0
fi
echo "stand-in gh: unexpected call: $*" >&2; exit 9
"""

ISO = bytes(range(256)) * 300 + b"end of the test ISO"
SHA = hashlib.sha256(ISO).hexdigest()


def artifacts(sha: str = SHA, name: str = NAME) -> str:
    return (
        "# 2026-12-15T11:05:55Z lab/image-iso.sh: ...\n"
        f"iso-interactive  /srv/tgos-lab/images/tgos/{name}\n"
        f"  sha256 {sha}\n  size   {len(ISO)} bytes\n"
        "iso-unattended   /srv/tgos-lab/images/tgos/tgos-45.20261207-tgos.0.1.8-x86_64-LAB-unattended.iso\n"
        f"  sha256 {'e' * 64}\n"
    )


def split(data: bytes, n: int) -> list[bytes]:
    k = -(-len(data) // n)
    return [data[i * k:(i + 1) * k] for i in range(n)]


def setup(tmp_path: Path, *, parts: list[bytes] | None = None, assets: list[str] | None = None, release_sha: str = SHA,
          record: str | None = None, extra_sums: list[str] = ()) -> Path:
    work, fake = tmp_path / "work", tmp_path / "fake"
    (work / "release").mkdir(parents=True)
    (fake / "parts").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/gh").write_text(GH)
    (tmp_path / "bin/gh").chmod(0o755)
    (work / "release" / f"{NAME}.sha256").write_text(f"{release_sha}  {NAME}\n")
    for other in extra_sums:
        (work / "release" / f"{other}.sha256").write_text(f"{SHA}  {other}\n")
    write_record(fake, artifacts() if record is None else record)
    parts = split(ISO, 3) if parts is None else parts
    for i, p in enumerate(parts, 1):
        (fake / "parts" / f"{NAME}.part{i}").write_bytes(p)
    names = [f"{NAME}.part{i}" for i in range(1, len(parts) + 1)] if assets is None else assets
    assets_json = [{"name": a, "size": 1, "state": "uploaded"} for a in ["SHA256SUMS", *names]]
    (fake / "release.json").write_text(json.dumps({"tag_name": TAG, "draft": False, "assets": assets_json}))
    return tmp_path


def write_record(fake: Path, text: str) -> None:
    """The contents API's answer: base64 with a line break every 60 characters, as GitHub sends it."""
    b = base64.b64encode(text.encode()).decode()
    (fake / "contents.json").write_text(json.dumps({"type": "file", "encoding": "base64",
                                                    "content": "\n".join(b[i:i + 60] for i in range(0, len(b), 60)) + "\n"}))


def run(tmp: Path, tag: str = TAG) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    out = tmp / "github_output"
    out.write_text("")
    env = dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}", FAKE=str(tmp / "fake"), GITHUB_REPOSITORY="owner/tgos",
               GITHUB_OUTPUT=str(out), RUNNER_TEMP=str(tmp), GH_TOKEN="x")
    r = subprocess.run(["bash", str(SCRIPT), tag], cwd=tmp / "work", env=env, capture_output=True, text=True, timeout=60)
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)
    return r, outputs


def test_parts_that_join_to_the_tested_iso_pass_and_give_the_attestations_subject(tmp_path):
    r, o = run(setup(tmp_path))
    assert r.returncode == 0, r.stderr
    assert o["name"] == NAME and o["sha256"] == SHA
    pred = json.loads(Path(o["predicate"]).read_text())
    assert pred["sha256"] == SHA and pred["tag"] == TAG and pred["iso"] == NAME
    assert pred["parts_joined_in_order"] == [f"{NAME}.part{i}" for i in (1, 2, 3)]
    calls = (tmp_path / "fake/calls").read_text().splitlines()
    downloads = [c for c in calls if c.startswith("release download")]
    assert [c.split()[6] for c in downloads] == [f"{NAME}.part{i}" for i in (1, 2, 3)]


@pytest.mark.parametrize("n", [1, 2, 4, 11])
def test_any_number_of_parts_is_joined_in_numeric_order(tmp_path, n):
    r, o = run(setup(tmp_path, parts=split(ISO, n)))
    assert r.returncode == 0, r.stderr
    assert o["sha256"] == SHA


def test_parts_in_the_wrong_order_fail(tmp_path):
    p = split(ISO, 3)
    r, o = run(setup(tmp_path, parts=[p[1], p[0], p[2]]))
    assert r.returncode == 1 and o == {}
    assert "joined give" in r.stderr


def test_a_changed_byte_in_a_part_fails(tmp_path):
    p = split(ISO, 3)
    p[2] = p[2][:-1] + b"X"
    r, o = run(setup(tmp_path, parts=p))
    assert r.returncode == 1 and o == {}


def test_a_missing_part_fails_even_if_the_others_are_there(tmp_path):
    r, o = run(setup(tmp_path, assets=[f"{NAME}.part1", f"{NAME}.part3"]))
    assert r.returncode == 1 and o == {}
    assert "not " + f"{NAME}.part2" in r.stderr


def test_a_release_that_does_not_exist_fails(tmp_path):
    tmp = setup(tmp_path)
    (tmp / "fake/release.json").unlink()
    r, o = run(tmp)
    assert r.returncode == 1 and o == {}
    assert "no release" in r.stderr


def test_a_record_with_windows_line_ends_still_matches(tmp_path):
    r, o = run(setup(tmp_path, record=artifacts().replace("\n", "\r\n")))
    assert r.returncode == 0, r.stderr


def test_a_release_without_parts_fails(tmp_path):
    r, o = run(setup(tmp_path, assets=[NAME + ".zip", "other.part1"]))
    assert r.returncode == 1 and o == {}
    assert "has no parts" in r.stderr


def test_a_part_that_cannot_be_downloaded_fails(tmp_path):
    tmp = setup(tmp_path)
    (tmp / "fake/parts" / f"{NAME}.part2").unlink()
    r, o = run(tmp)
    assert r.returncode == 1 and o == {}
    assert "could not download" in r.stderr


def test_release_folder_and_the_release_runs_record_must_agree(tmp_path):
    r, o = run(setup(tmp_path, release_sha="a" * 64))
    assert r.returncode == 1 and o == {}
    assert "the release run recorded" in r.stderr


def test_the_record_of_the_unattended_lab_iso_is_never_taken(tmp_path):
    # Only an entry iso-unattended names this file with the tested checksum; there is no iso-interactive entry for it.
    rec = f"iso-unattended   /srv/tgos-lab/images/tgos/{NAME}\n  sha256 {SHA}\n"
    r, o = run(setup(tmp_path, record=rec))
    assert r.returncode == 1 and o == {}


def test_the_record_of_another_interactive_iso_is_never_taken(tmp_path):
    rec = f"iso-interactive  /srv/tgos-lab/images/tgos/tgos-45.20261207-tgos.0.1.8-x86_64-other.iso\n  sha256 {SHA}\n"
    r, o = run(setup(tmp_path, record=rec))
    assert r.returncode == 1 and o == {}


def test_no_record_at_the_tag_fails(tmp_path):
    tmp = setup(tmp_path)
    (tmp / "fake/contents.json").unlink()
    r, o = run(tmp)
    assert r.returncode == 1 and o == {}


def test_two_checksum_files_for_one_version_fail(tmp_path):
    r, o = run(setup(tmp_path, extra_sums=["tgos-45.20261208-tgos.0.1.8-x86_64-installer.iso"]))
    assert r.returncode == 1 and o == {}
    assert "not one" in r.stderr


def test_a_checksum_file_that_names_another_iso_fails(tmp_path):
    # Everything else would fit the other name: its record at the tag and its parts on the release.
    other = "tgos-45.20261207-tgos.0.1.8-x86_64-other.iso"
    tmp = setup(tmp_path, record=artifacts(name=other), assets=[f"{other}.part{i}" for i in (1, 2, 3)])
    (tmp / "work/release" / f"{NAME}.sha256").write_text(f"{SHA}  {other}\n")
    for i, p in enumerate(split(ISO, 3), 1):
        (tmp / "fake/parts" / f"{other}.part{i}").write_bytes(p)
    r, o = run(tmp)
    assert r.returncode == 1 and o == {}
    assert "is not one line" in r.stderr


@pytest.mark.parametrize("tag", ["", "0.1.8", "v0.1", "v0.1.8-rc1", "v0.1.8; true", "main"])
def test_only_a_version_tag_is_accepted(tmp_path, tag):
    r, o = run(setup(tmp_path), tag=tag)
    assert r.returncode == 2 and o == {}


def test_the_workflow_runs_only_from_main_with_the_least_rights_and_pinned_actions():
    text = WORKFLOW.read_text()
    assert "workflow_dispatch:" in text and "push:" not in text and "pull_request" not in text
    assert "if: github.ref == 'refs/heads/main'" in text
    assert "permissions: {}" in text
    job = text.split("jobs:", 1)[1]
    perms = job.split("permissions:", 1)[1].split("steps:", 1)[0]
    assert sorted(line.strip() for line in perms.strip().splitlines()) == ["attestations: write", "contents: read", "id-token: write"]
    assert "secrets." not in text, "the ISO is never signed with a key of the project"
    for line in text.splitlines():
        if "uses:" in line:
            ref = line.split("@", 1)[1].split()[0]
            assert len(ref) == 40 and all(c in "0123456789abcdef" for c in ref), line
    assert 'bash .github/scripts/iso-check.sh "$TAG"' in text and "${{ inputs.tag }}" not in text.split("run:", 1)[1].split("\n", 1)[0]
