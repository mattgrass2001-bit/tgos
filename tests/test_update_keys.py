"""The private keys that sign the updates are neither on GitHub nor on a PC (D-360): the tool for the two USB sticks, the key that counts only for the developer builds, and the scripts on
GitHub that publish what was signed by hand. Every key here is made for the test. That the real skopeo and bootc judge the same way: evidence/update-keys/ and lab/github-scripts-test.sh."""
from __future__ import annotations

import base64
import builtins
import ctypes
import fcntl
import gzip
import hashlib
import http.client
import io
import json
import os
import pty
import re
import select
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import termios
import textwrap
import threading
import time
import urllib.error
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import poly1305, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from test_update_source import A, B, ANY, BAZZITE, FILES, GITHUB, REPO, RULE, SRC, in_container, linux, module, stable, ti, us

uk = module("update_keys", REPO / "tools/update-keys.py")
nk = module("new_update_keys", REPO / "tools/new-update-keys.py")
at = module("attach", GITHUB / "scripts/attach.py")
NS = SRC["namespace"]
new_key = lambda: ec.generate_private_key(ec.SECP256R1())


# --- the rule: the key of the developer builds counts for them and for nothing else --------------------------------------------------------------------------------------------
D_FILE = "/etc/pki/containers/tgos-dev.pub"
WITH_D = json.loads(json.dumps(SRC)) | {"dev": SRC["dev"] | {"keys": [D_FILE]}}


def test_the_developer_key_counts_only_for_the_developer_builds():
    rules = us.rules_for(WITH_D)
    assert rules[NS] == RULE and set(rules) == {NS, NS + "/tgos-dev", NS + "/tgos-nvidia-dev"}
    for scope in set(rules) - {NS}:
        assert rules[scope] == [RULE[0] | {"keyPaths": [D_FILE, *RULE[0]["keyPaths"]]}]
    without = json.loads(json.dumps(WITH_D))
    del without["dev"]["keys"]
    assert us.rules_for(without) == {NS: RULE}                                                                       # until the key is made: the rule of 0.1.6 to 0.1.10


@pytest.mark.parametrize("keys", [["/etc/pki/containers/tgos-updates.pub"], ["/etc/pki/containers/tgos-updates-backup.pub"], ["/tmp/d.pub"], [D_FILE, D_FILE + "2"]])
def test_a_key_of_a_tested_version_is_no_developer_key(tmp_path, keys):
    (tmp_path / "s.json").write_text(json.dumps(WITH_D | {"dev": WITH_D["dev"] | {"keys": keys}}))
    with pytest.raises(SystemExit, match="at most one key of their own"):
        us.load_source(tmp_path / "s.json")


def test_the_build_stops_when_two_of_the_keys_are_the_same(tmp_path, monkeypatch):
    for f in ("etc/containers/registries.d", "etc/pki/containers", "usr/share/tgos", "etc/bazzite-updater"):
        (tmp_path / f).mkdir(parents=True)
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps(BAZZITE))
    (tmp_path / "usr/share/tgos/image-info.json").write_text("{}")
    (tmp_path / "source.json").write_text(json.dumps(WITH_D))
    for k in SRC["keys"]:
        shutil.copy(FILES / k.lstrip("/"), tmp_path / "etc/pki/containers")
    shutil.copy(FILES / SRC["keys"][0].lstrip("/"), tmp_path / D_FILE.lstrip("/"))
    monkeypatch.setattr("sys.argv", ["update-source.py", "--source", str(tmp_path / "source.json"), "--variant", "desktop", "--root", str(tmp_path)])
    with pytest.raises(SystemExit, match="not all different"):
        us.main()


def test_at_every_start_the_rules_for_the_developer_builds_stay_and_narrower_ones_go():
    """Before D-360 this program removed every rule for a single repository, so it would have removed these two again right after it had put them in."""
    rule = module("update_rule", FILES / "usr/libexec/tgos/tgos-update-rule")
    want = us.rules_for(WITH_D)
    policy = us.with_rules(BAZZITE, WITH_D)
    assert rule.repair(policy, want) == ([], []) and policy == us.with_rules(BAZZITE, WITH_D)
    for scope in ("/tgos-dev:latest", "/tgos-dev@sha256:" + "a" * 64, "/tgos", "/tgos-dev/more"):
        policy["transports"]["docker"][NS + scope] = ANY
        assert rule.repair(policy, want) == ([], [NS + scope]) and policy == us.with_rules(BAZZITE, WITH_D)
    old = us.with_rules(BAZZITE, WITH_D)
    assert rule.repair(old, {NS: RULE}) == ([], [NS + "/tgos-dev", NS + "/tgos-nvidia-dev"])                          # back to a version without that key: one rule for everything again
    assert rule.repair(old, want) == ([NS + "/tgos-dev", NS + "/tgos-nvidia-dev"], []) and old == us.with_rules(BAZZITE, WITH_D)


# --- GitHub's scripts: signatures made by hand ---------------------------------------------------------------------------------------------------------------------------------
def signed_by_hand(version="0.9.0", digest=A, **more):
    def one(name, i):
        text = json.dumps({"critical": {"identity": {"docker-reference": f"{NS}/{name}:{version}"}, "image": {"docker-manifest-digest": digest}, "type": "cosign container image signature"}, "optional": {}})
        return {"key": f"k{i}", "payload": base64.b64encode(text.encode()).decode(), "signature": base64.b64encode(f"{name} {i}".encode()).decode()}
    return {"version": version, "images": {n: {"digest": digest, "signatures": [one(n, 1), one(n, 2)]} for n in ti.NAMES}} | more


def by_hand(tmp_path, doc, **env):
    return in_container(tmp_path, "sign-in-container.sh", doc, **({"SIGNING_KEY": "", "RUN": "77", "VER": "0.9.0",
                                                                    "PCS": '[[["0.9.0"], ["now"]], [["0.1.10", "0.1.9"], ["before"]]]'} | env))


@linux
def test_signatures_made_by_hand_are_published_without_any_key(tmp_path):
    r, log = by_hand(tmp_path, signed_by_hand())
    assert r.returncode == 0, r.stderr
    assert not [c for c in log if "--sign-by" in c] and not (tmp_path / "keys/private").exists() and "the secret" not in r.stdout
    copies = [re.sub(r"dir:\S+", "dir", c.split("--quiet ", 1)[1]) for c in log if c.startswith("copy")]
    lists = f"sha256-{'a' * 64}.sig"
    assert copies == [f"dir docker://ghcr.io/somebody/{n}:{lists}" for n in ti.NAMES] + [f"--remove-signatures docker://ghcr.io/somebody/{n}@{A} docker://ghcr.io/somebody/{n}:0.9.0" for n in ti.NAMES]    # signatures first
    assert [c for c in log if "--policy" in c or c.startswith("copy")][-2:] == [c for c in log if c.endswith(":0.9.0")]                                         # judged before the number is public
    assert [re.search(r'"keyDatas":\["(\w+)', c)[1] for c in log if "--policy" in c] == ["now", "before", "eAo"] * 2                  # judged as every PC judges it
    for n in ti.NAMES:
        manifest = json.loads((tmp_path / f"pushed-{n}/manifest.json").read_text())
        assert [layer["annotations"][at.NOTE] for layer in manifest["layers"]] == [s["signature"] for s in signed_by_hand()["images"][n]["signatures"]]


@linux
def test_github_signs_along_for_the_pcs_that_know_no_other_key(tmp_path):
    """D-363: first the signatures made by hand, then GitHub's, and only then the version's name. Both are made for that name."""
    r, log = by_hand(tmp_path, signed_by_hand(github_signs_for=["0.1.9", "0.1.10"]), SIGNING_KEY="a passphrase\na key\n")
    assert r.returncode == 0 and r.stdout.count("signed by hand and with the key in the secret") == 2, r.stderr
    copies = [re.sub(r"dir:\S+", "dir", c.split("--quiet ", 1)[1]) for c in log if c.startswith("copy")]
    key = lambda c: re.sub(r"\S*/keys/", "/keys/", c)
    ref = "docker://ghcr.io/somebody/"
    assert list(map(key, copies)) == [c for n in ti.NAMES for c in (
        f"dir {ref}{n}:sha256-{'a' * 64}.sig",
        f"--sign-by-sigstore-private-key /keys/private --sign-passphrase-file /keys/pass --sign-identity ghcr.io/somebody/{n}:0.9.0 {ref}{n}@{A} {ref}{n}:build-77")] + [f"--remove-signatures {ref}{n}@{A} {ref}{n}:0.9.0" for n in ti.NAMES]
    assert (tmp_path / "keys/pass").read_text() == "a passphrase"


@linux
def test_a_version_without_any_signature_is_never_published(tmp_path):
    r, log = in_container(tmp_path, "sign-in-container.sh", None, SIGNING_KEY="", RUN="77", VER="0.9.0", PCS='[[["0.9.0"], ["now"]]]')
    assert r.returncode == 1 and "no signatures and no key" in r.stderr and not [c for c in log if c.startswith("copy")]


@linux
@pytest.mark.parametrize("doc, env, says", [(signed_by_hand(digest=B), {}, "sign again"), (signed_by_hand(), {"UPLOADED": B}, "not the tested one"),
                                            (signed_by_hand(), {"REFUSED": '"keyDatas":["before'}, "refused by every PC that runs 0.1.10, 0.1.9"),
                                            (signed_by_hand(leaves_behind=["0.1.9"]), {"REFUSED": '"keyDatas":["before'}, "refused by every PC that runs 0.1.10, 0.1.9"),
                                            (signed_by_hand(leaves_behind=["0.9.0", "0.1.10", "0.1.9"]), {"WRONG_KEY_RC": "0"}, "the check does not work")])
def test_signatures_by_hand_that_do_not_fit_stop_the_step(tmp_path, doc, env, says):
    r, log = by_hand(tmp_path, doc, **env)
    assert r.returncode != 0 and says in r.stdout + r.stderr and not [c for c in log if c.endswith(":0.9.0")]          # nothing has the version's number


@linux
def test_versions_that_are_left_behind_on_purpose_are_a_warning(tmp_path):
    r, _ = by_hand(tmp_path, signed_by_hand(leaves_behind=["0.1.9", "0.1.10"]), REFUSED='"keyDatas":["before')
    assert r.returncode == 0 and r.stdout.count("::warning::") == 2 and "0.1.10, 0.1.9, as its signatures file says on purpose" in r.stdout
    r, _ = by_hand(tmp_path / "again", signed_by_hand(leaves_behind=["0.9.0", "0.1.9", "0.1.10"]), REFUSED='"keyDatas":["now')
    assert r.returncode == 1 and "refused by every PC that runs 0.9.0" in r.stderr                                    # its own PCs are never left behind


@linux
@pytest.mark.parametrize("now, version, left, rc, warnings, says", [
    ("0.9.0", "0.9.1", ["0.1.9", "0.1.10"], 0, ["PCs with 0.1.10 refuse tgos:0.9.1: as long as it is stable, they get no update"], None),
    ("0.9.0", "0.9.1", [], 1, [], "PCs with 0.1.10 would refuse ghcr.io/somebody/tgos:0.9.1, and its signatures file does not say that this is on purpose"), ("0.9.0", "0.9.1", ["0.1.10"], 1, [], "does not say that this is on purpose"),
    ("0.1.10", "0.9.0", ["0.1.9", "0.1.10"], 0, ["PCs with 0.1.10 refuse tgos:0.9.0, as its signatures file says on purpose", "PCs with 0.1.10 refuse tgos:0.9.0: as long"], None),
    ("0.1.10", "0.9.0", [], 1, [], "PCs with 0.1.10 would refuse"), ("0.1.10", "0.9.0", ["0.1.10"], 1, ["as its signatures file says on purpose"], "does not say that this is on purpose"),
    ("0.9.1", "0.9.0", [], 0, ["has a lower number than 0.9.1", "PCs with 0.1.10 refuse tgos:0.9.0: as long"], None), ("", "0.9.0", [], 1, [], "does not say that this is on purpose")])
def test_stable_cuts_nobody_off_that_the_signatures_do_not_name(tmp_path, now, version, left, rc, warnings, says):
    """D-363: when the first key is lost for good, a version that leaves 0.1.6 to 0.1.10 behind has to reach everybody else, so `stable` moves. Without those words in its file it stays, except on the way back from a
    bad version, which nothing may stop."""
    keys = json.dumps({"0.1.9": ["before"], "0.1.10": ["before"], "0.9.0": ["now"], "0.9.1": ["now"]})
    r, log = stable(tmp_path, NOW_STABLE=now, VERSION=version, KEYS=keys, LEFT=json.dumps(left), REFUSED='"keyDatas":["before')
    found = [w for w in r.stdout.splitlines() if w.startswith("::warning::") and "tgos:" in w]
    assert r.returncode == rc and len(found) == len(warnings) and all(w in f for w, f in zip(warnings, found)), r.stdout + r.stderr
    assert says is None or says in r.stderr
    assert len([c for c in log if c.startswith("copy") and c.endswith(":stable")]) == (0 if rc else 2)


@linux
def test_stable_says_nothing_when_every_pc_takes_the_version(tmp_path):
    keys = json.dumps({"0.1.9": ["before"], "0.1.10": ["before"], "0.9.0": ["now"], "0.9.1": ["now"]})
    r, log = stable(tmp_path, NOW_STABLE="0.9.0", VERSION="0.9.1", KEYS=keys)
    assert r.returncode == 0 and "::warning::" not in r.stdout


def test_the_update_helpers_test_opens_every_rule_of_the_project():
    """lab/helper-harness.sh serves unsigned test images. With a key for the developer builds the image has two longer rules, which would win over the open one (release run, step 1)."""
    if shutil.which("jq") is None:
        pytest.skip("needs jq")
    line = next(li for li in (REPO / "lab/helper-harness.sh").read_text().splitlines() if li.startswith("jq ") and "insecureAcceptAnything" in li)
    program = re.match(r"jq '([^']*)' /etc/containers/policy.json", line)[1]
    policy = {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY, "ghcr.io/ublue-os": [{"type": "reject"}]} | us.rules_for(WITH_D)}}
    got = json.loads(subprocess.run(["jq", program], input=json.dumps(policy), capture_output=True, text=True, check=True).stdout)
    assert got["transports"]["docker"] == {"": ANY, "ghcr.io/ublue-os": [{"type": "reject"}], NS: ANY}


def test_signatures_are_added_to_those_that_are_there(tmp_path):
    digest, name = A, "tgos"
    new = at.signatures(signed_by_hand(), name, digest)
    assert at.attach(tmp_path / "list", new[:1], True) == 1 and at.attach(tmp_path / "list", new, False) == 1 and at.attach(tmp_path / "list", new, False) == 0
    manifest = json.loads((tmp_path / "list/manifest.json").read_text())
    assert [layer["annotations"] for layer in manifest["layers"]] == [{at.NOTE: s} for _, s in new]
    for part in [manifest["config"], *manifest["layers"]]:
        data = (tmp_path / "list" / part["digest"].removeprefix("sha256:")).read_bytes()
        assert len(data) == part["size"] and part["digest"] == "sha256:" + hashlib.sha256(data).hexdigest()
    config = json.loads((tmp_path / "list" / manifest["config"]["digest"].removeprefix("sha256:")).read_text())
    assert config["rootfs"]["diff_ids"] == [layer["digest"] for layer in manifest["layers"]]
    for wrong in ({"name": "tgos-nvidia"}, {"digest": B}):                                                            # a text for another image, in the right place of the file
        doc = signed_by_hand()
        doc["images"][name]["signatures"] = signed_by_hand(**{k: v for k, v in wrong.items() if k == "digest"})["images"][wrong.get("name", name)]["signatures"]
        with pytest.raises(SystemExit, match="is for"):
            at.signatures(doc, name, digest)
    doc["images"][name]["signatures"] = []
    with pytest.raises(SystemExit, match="no signature"):
        at.signatures(doc, name, digest)


@linux
@pytest.mark.parametrize("now, version, rc, warned", [("0.9.0", "0.1.10", 0, True), ("0.1.10", "0.9.0", 1, False), ("0.1.10", "0.1.9", 1, False), ("0.9.0", "0.9.1", 1, False)])
def test_stable_can_go_back_past_a_change_of_keys(tmp_path, now, version, rc, warned):
    """0.1.10 has no signature of a key that 0.9.0 trusts. Back from a bad 0.9.0 it must still be possible to stop it from spreading: its PCs keep it in any case (D-304)."""
    keys = json.dumps({now: ["now"], version: ["other"]})
    r, log = stable(tmp_path, NOW_STABLE=now, VERSION=version, KEYS=keys, REFUSED='"keyDatas":["now')
    assert r.returncode == rc and ("trust other keys" in r.stdout) is warned and ("would refuse" in r.stderr) is bool(rc)
    assert len([c for c in log if c.startswith("copy") and c.endswith(":stable")]) == (0 if rc else 2)


DEV_STEP = {"DEV_SIGNING_KEY": "one\ndeveloper key\n", "SIGNING_KEY": "two\nold key\n", "RUN": "77", "COMMIT": "g0123abc", "KEYS_NOW": '["now"]', "KEYS_FIRST": '["first"]', "ONLY_WAY": "1"}


@linux
def test_a_developer_build_is_signed_with_both_keys_before_latest_moves(tmp_path):
    r, log = in_container(tmp_path, "dev-in-container.sh", **DEV_STEP)
    assert r.returncode == 0, r.stderr
    assert "::warning::" not in r.stdout
    steps = [(m[1] if (m := re.search(r"key \S*/(\w+)\.private", c)) else m[1] if (m := re.search(r'"keyDatas":\["(\w+)', c)) else "moves", re.search(r"-dev:([\w]+)( |$)", c)[1])
             for c in log if c.startswith("copy") or "--policy" in c]
    build = "g0123abc"
    assert steps == [("DEV_SIGNING_KEY", build), ("SIGNING_KEY", build), ("now", build), ("eAo", build), ("first", build), ("moves", "latest")] * 2       # every PC's view comes before "latest" moves
    assert (tmp_path / "keys/DEV_SIGNING_KEY.pass").read_text() == "one" and (tmp_path / "keys/SIGNING_KEY.private").read_text() == "old key\n\n"


@linux
@pytest.mark.parametrize("env, only_way, moves, says", [
    ({"REFUSED": '"keyDatas":["first'}, "1", False, "The secret TGOS_SIGNING_KEY is not the key that PCs with 0.1.6 to 0.1.10 know, so they refuse tgos-dev:g0123abc."),
    ({"REFUSED": '"keyDatas":["first'}, "0", True, "::warning::The secret TGOS_SIGNING_KEY is not the key that PCs with 0.1.6 to 0.1.10 know"), ({"SIGNING_KEY": ""}, "0", True, None),
    ({"REFUSED": '"keyDatas":["now'}, "0", False, "is refused by the keys that this source ships"), ({"WRONG_KEY_RC": "0"}, "0", False, "the check does not work")])
def test_the_newest_developer_build_stays_one_that_pcs_with_the_first_keys_take(tmp_path, env, only_way, moves, says):
    """Without the first key the newest developer build is the only way from 0.1.10 to the new keys, until a tested version has them. So "latest" stays where it is when somebody has replaced that key.
    Afterward it is a warning, because nothing else would show it before the next version is signed (D-363)."""
    r, log = in_container(tmp_path, "dev-in-container.sh", **DEV_STEP | {"ONLY_WAY": only_way} | env)
    assert (r.returncode == 0) is moves and len([c for c in log if c.startswith("copy") and c.endswith("-dev:latest")]) == (2 if moves else 0), r.stderr
    assert (says in r.stdout if moves else says in r.stderr and ":latest has not moved" in r.stderr or "the check does not work" in r.stderr) if says else "::warning::" not in r.stdout       # dev.sh has said that it is gone


def on_the_host(tmp_path, script, files, **env):
    """One of the scripts that start the tool container, in a small copy of the repository. Returns its result, and what the container got (the options and the variables), or None."""
    repo, bin_ = tmp_path / "repo", tmp_path / "bin"
    for f in ("tools/tested-images.py", ".github/scripts/common.sh", ".github/scripts/attach.py", ".github/scripts/" + script, "lab/bases.sh", "data/update-source.json"):
        (repo / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / f, repo / f)
    shutil.copytree(FILES / "etc/pki", repo / "image/files/etc/pki")
    for f, text in ({"src/tgos/__init__.py": '__version__ = "0.9.0"\n'} | files).items():
        (repo / f).parent.mkdir(parents=True, exist_ok=True)
        (repo / f).write_text(text)
    bin_.mkdir()
    (bin_ / "sudo").write_text('#!/usr/bin/env bash\n[[ "$1" == --preserve-env=* ]] || exit 0\nprintf "%s\\n" "$@" >"$SEEN"; env >>"$SEEN"\nfor a; do [[ "$a" != *:/signatures.json:ro ]] || cp "${a%%:*}" "$SEEN.signatures"; done\n')
    (bin_ / "git").write_text('#!/usr/bin/env bash\n[[ "$3" == fetch ]] && { echo "${@: -1}" >"$SEEN.branch"; exit 0; }\n[[ "$3" == show ]] && { f="$BRANCHES/$(sed "s,.*/,," "$SEEN.branch")"; [[ -f "$f" ]] && cat "$f"; exit; }\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    seen = tmp_path / "seen"
    e = {"PATH": f"{bin_}:{os.environ['PATH']}", "SEEN": str(seen), "BRANCHES": str(tmp_path / "branches"), "OWNER": "somebody", "RUN": "7", "TOKEN": "t", "TMPDIR": str(tmp_path),
         "GITHUB_STEP_SUMMARY": str(tmp_path / "summary")} | env
    r = subprocess.run(["bash", str(repo / ".github/scripts" / script)], env=e, capture_output=True, text=True)
    return r, seen.read_text().splitlines() if seen.exists() else None


SAME, OTHER = ({"release/tested-images.json": json.dumps({"0.1.10": {"tgos": A, "tgos-nvidia": A, "keys": ["old"]}, "0.9.0": {"tgos": A, "tgos-nvidia": A, "keys": [k]}})} for k in ("old", "new"))
BY_HAND = "release/signatures/0.9.0.json"
ALONG = lambda where: json.dumps({"from": where, "github_signs_for": ["0.1.10"]})                                      # a file that asks for GitHub's signature, too


@linux
@pytest.mark.parametrize("files, branch, secret, how, signs", [
    (SAME, None, "s", "", True), (OTHER, None, "s", "stops", False), (SAME, None, "", "stops", False), (SAME | {BY_HAND: '{"a": "tag"}'}, "{}", "s", '{"a": "tag"}', False),
    (OTHER | {BY_HAND: '{"a": "tag"}'}, None, "", '{"a": "tag"}', False), (OTHER, "dev", "", '{"a": "dev"}', False), (OTHER, "main", "s", '{"a": "main"}', False),
    (OTHER | {BY_HAND: ALONG("tag")}, None, "s", ALONG("tag"), True), (OTHER, "dev along", "s", ALONG("dev"), True), (OTHER | {BY_HAND: ALONG("tag")}, None, "", "not there", False)])
def test_where_the_signatures_of_a_version_come_from(tmp_path, files, branch, secret, how, signs):
    """From the tagged commit, or from today's dev or main, so that a run that came too early is only started again. The secret signs a version with the keys of 0.1.10, whose PCs know it, and it signs
    along when the file made by hand asks for it (D-363)."""
    (tmp_path / "branches").mkdir()
    if branch:
        name, _, along = branch.partition(" ")
        (tmp_path / "branches" / name.replace("{}", "dev")).write_text(ALONG(name) if along else json.dumps({"a": name}))
    r, seen = on_the_host(tmp_path, "sign.sh", files, TAG="v0.9.0", SIGNING_KEY=secret)
    assert not re.search("can be deleted|delete it", r.stdout + r.stderr)                                             # GitHub cannot give it back
    if how == "stops":
        assert (r.returncode, seen) == (1, None) and "is not signed yet" in r.stderr and ("TGOS_SIGNING_KEY, which could sign this version" in r.stderr) is (files == SAME)
        return
    if how == "not there":
        assert (r.returncode, seen) == (1, None) and "PCs with 0.1.10 take 0.9.0 only with a signature of the secret TGOS_SIGNING_KEY" in r.stderr and "Nothing was published" in r.stderr
        return
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "seen.signatures").read_text() == how and ("SIGNING_KEY=s" in seen) is signs


@linux
@pytest.mark.parametrize("in_the_commit, branch, left", [(None, None, "[]"), ('{"version": "0.9.0"}', "dev", "[]"), ('{"leaves_behind": ["0.1.10"]}', None, '["0.1.10"]'), (None, "dev", '["0.1.9"]'), (None, "main", '["0.1.9"]')])
def test_whom_a_version_leaves_behind_comes_from_its_signatures(tmp_path, in_the_commit, branch, left):
    """`stable` asks the same file as the step before it, in the same three places."""
    (tmp_path / "branches").mkdir()
    if branch:
        (tmp_path / "branches" / branch).write_text('{"leaves_behind": ["0.1.9"]}')
    r, seen = on_the_host(tmp_path, "stable.sh", OTHER | ({BY_HAND: in_the_commit} if in_the_commit else {}), VERSION="0.9.0")
    assert r.returncode == 0 and "LEFT=" + left in seen, r.stderr


@linux
@pytest.mark.parametrize("own, dev, old, passed", [(False, "", "old", {"SIGNING_KEY=old"}), (False, "new", "old", {"SIGNING_KEY=old"}), (False, "new", "", None), (True, "", "old", None),
                                                   (True, "new", "old", {"DEV_SIGNING_KEY=new", "SIGNING_KEY=old"}), (True, "new", "", {"DEV_SIGNING_KEY=new"})])
@pytest.mark.parametrize("version, newer, signed, only_way", [("0.9.0", {}, None, "1"), ("0.9.1", {"0.9.0": ["new"]}, "0.9.0", "0"), ("0.9.1", {"0.9.0": ["new"]}, None, "1"), ("0.9.0", {"0.9.0": ["new"]}, "0.9.0", "1"),
                                                              ("0.10.0", {"0.9.0": ["old"]}, "0.9.0", "1"), ("0.10.0", {"0.9.0": ["old"], "0.9.1": ["new"]}, "0.9.1", "0"), ("0.10.0", {"0.9.0": ["old"], "0.9.1": ["new"]}, "0.9.0", "1")])
def test_which_key_signs_the_developer_builds(tmp_path, own, dev, old, passed, version, newer, signed, only_way):
    """Without the first key nothing is published until a tested version has other keys and the source has gone on to the next number: recorded, but not published yet, it is no way for anybody. A version whose
    signatures are not here has no number, and may never get one, for example because a fault was found before its tag."""
    source = json.loads(json.dumps(WITH_D))
    if not own:
        del source["dev"]["keys"]
    files = {"data/update-source.json": json.dumps(source), "image/files" + D_FILE: "D", "src/tgos/__init__.py": f'__version__ = "{version}"\n',
             "release/tested-images.json": json.dumps({"0.1.6": {"keys": ["old"]}, "0.1.10": {"keys": ["old"]}} | {v: {"keys": k} for v, k in newer.items()})} | ({f"release/signatures/{signed}.json": "{}"} if signed else {})
    r, seen = on_the_host(tmp_path, "dev.sh", files, SHA="a" * 40, DEV_SIGNING_KEY=dev, SIGNING_KEY=old)
    if passed and not old and only_way == "1":
        assert (r.returncode, seen) == (1, None) and "The secret TGOS_SIGNING_KEY is gone" in r.stderr and "Nothing was published" in r.stderr
        return
    assert (r.returncode == 0) is (passed is not None), r.stderr
    assert (seen and {v for v in seen if "SIGNING_KEY=" in v and not v.startswith("--preserve") and not v.endswith("=")}) == passed
    assert ("::warning::The secret TGOS_SIGNING_KEY is gone" in r.stdout) is (passed is not None and not old)
    if seen:
        assert {v for v in seen if v.startswith(("KEYS_FIRST=", "ONLY_WAY="))} == {'KEYS_FIRST=["old"]', "ONLY_WAY=" + only_way}


# --- the tool: skopeo's key files ------------------------------------------------------------------------------------------------------------------------------------------------
def test_secretbox_opens_nacls_own_example():
    """The example of NaCl's tests (secretbox: "firstkey", "nonce")."""
    key, nonce = bytes.fromhex("1b27556473e985d462cd51197a9a46c76009549eac6474f206c4ee0844f68389"), bytes.fromhex("69696ee955b62b73cd62bda875fc73d68219e0036b7a0b37")
    box = bytes.fromhex("f3ffc7703f9400e52a7dfb4b3d3305d98e993b9f48681273c29650ba32fc76ce48332ea7164d96a4476fb8c531a1186ac0dfc17c98dce87b4da7f011ec48c97271d2c20f9b928fe2270d6fb863d51738b48eeee314a7"
                        "cc8ab932164548e526ae90224368517acfeabd6bb3732bc0e9da99832b61ca01b6de56244a9e88d5f9b37973f622a43d14a6599b1f654cb45a74e355a5")
    text = bytes.fromhex("be075fc53c81f2d5cf141316ebeb0c7b5228c52a4c62cbd44b66849b64244ffce5ecbaaf33bd751a1ac728d45e6c61296cdc3c01233561f41db66cce314adb310e3be8250c46f06dceea3a7fa1348057e2f6556ad6b1318a02"
                         "4a838f21af1fde048977eb48f59ffd4924ca1c60902e52f0a089bc76897040e082f937763848645e0705")
    assert uk.secretbox_open(key, nonce, box) == text
    assert uk.secretbox_open(key, nonce, box[:-1] + b"\0") is None and uk.secretbox_open(bytes(32), nonce, box) is None


def cosign_file(key, phrase: bytes) -> bytes:
    """A key file as `skopeo generate-sigstore-key` writes it, with an easy scrypt. The other direction of secretbox_open, with its rounds."""
    salt, nonce = os.urandom(32), os.urandom(24)
    der = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    k = hashlib.scrypt(phrase, salt=salt, n=1024, r=8, p=1, dklen=32)
    c, kk, n = struct.unpack("<4I", b"expand 32-byte k"), struct.unpack("<8I", k), struct.unpack("<6I", nonce)
    x = uk._salsa([c[0], *kk[:4], c[1], *n[:4], c[2], *kk[4:], c[3]])
    kk, stream = [x[i] for i in (0, 5, 10, 15, 6, 7, 8, 9)], b""
    for i in range(len(der) // 64 + 2):
        s = [c[0], *kk[:4], c[1], n[4], n[5], i, 0, c[2], *kk[4:], c[3]]
        stream += struct.pack("<16I", *((a + b) & 0xFFFFFFFF for a, b in zip(uk._salsa(s), s)))
    body = bytes(a ^ b for a, b in zip(der, stream[32:]))
    b64 = lambda b: base64.b64encode(b).decode()
    doc = {"kdf": {"name": "scrypt", "params": {"N": 1024, "r": 8, "p": 1}, "salt": b64(salt)}, "cipher": {"name": "nacl/secretbox", "nonce": b64(nonce)},
           "ciphertext": b64(poly1305.Poly1305.generate_tag(stream[:32], body) + body)}
    text = b64(json.dumps(doc).encode())
    return "\n".join([DASHES("BEGIN"), *(text[i:i + 64] for i in range(0, len(text), 64)), DASHES("END"), ""]).encode()


DASHES = lambda word: f"{'-' * 5}{word} ENCRYPTED SIGSTORE PRIVATE KEY{'-' * 5}"


@pytest.mark.skipif(shutil.which("skopeo") is None, reason="needs skopeo")
def test_a_key_file_of_the_real_skopeo_opens(tmp_path):
    (tmp_path / "pass").write_text("a phrase\n")
    subprocess.run(["skopeo", "generate-sigstore-key", "--output-prefix", str(tmp_path / "k"), "--passphrase-file", str(tmp_path / "pass")], check=True, capture_output=True)
    body = uk.COSIGN.search((tmp_path / "k.private").read_bytes())[1]
    assert uk.pem(uk.public_text(uk.open_cosign(body, b"a phrase"))) == (tmp_path / "k.pub").read_bytes() and uk.open_cosign(body, b"another") is None


def test_the_first_keys_are_those_of_the_versions_up_to_0_1_10():
    tested = json.loads((REPO / "release/tested-images.json").read_text())
    first = [base64.b64encode(uk.pem(uk.FIRST[n])).decode() for n in ("first-main", "first-spare")]
    assert all(tested[v]["keys"] == first for v in tested if uk.number(v) <= (0, 1, 10)) and "0.1.6" in tested


# --- the tool: a whole life of the keys, with a person, two sticks and GitHub as stand-ins ---------------------------------------------------------------------------------------
class World:
    """What `make`, `sign`, `check` and `copy` see. Sticks are folders; a stick that is taken out is renamed for a moment."""
    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.mp = tmp_path, monkeypatch
        monkeypatch.setattr(uk, "FIRST", {n: uk.public_text(new_key()) for n in ("first-main", "first-spare")})        # nothing here needs their private halves (D-363)
        self.sticks = [tmp_path / "safe", tmp_path / "work"]
        for s in self.sticks:
            s.mkdir()
        self.said, self.papers, self.asked, self.github, self.choices = [], {}, [], [], list(self.sticks)
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        (tmp_path / "home").mkdir()
        monkeypatch.setattr(builtins, "input", self.answer)
        monkeypatch.setattr(uk, "say", lambda t="": self.said.append(t))
        monkeypatch.setattr(uk, "drives", lambda: [s for s in self.sticks if s.exists()])
        self.disks = {s: str(n) for n, s in enumerate(self.sticks)}                                                  # which disk a folder is on; the kernel gives another number each time
        monkeypatch.setattr(uk, "usb_disk", lambda p: next((n for s, n in self.disks.items() if p == s or s in p.parents), None))
        monkeypatch.setattr(uk, "no_core_dump", lambda: None)
        monkeypatch.setattr(uk, "little_memory", lambda: None)
        self.end_like_ctrl_c = uk.end_like_ctrl_c
        monkeypatch.setattr(uk, "end_like_ctrl_c", lambda: None)                                                    # not in the process that runs all tests
        self.no_more_signals = uk.no_more_signals
        monkeypatch.setattr(uk, "no_more_signals", lambda: None)
        self.secrets = {"TGOS_SIGNING_KEY": "2026-12-09T03:47:00Z"}                                                 # what GitHub has, and since when
        monkeypatch.setattr(uk.time, "sleep", self.time_passes)
        monkeypatch.setattr(uk.subprocess, "run", self.program)
        monkeypatch.setattr(uk.urllib.request, "urlopen", self.web)
        for std in ("stdin", "stdout"):
            monkeypatch.setattr(f"sys.{std}.isatty", lambda: True, raising=False)
        self.out, self.wrong, self.pages, self.damage, self.cloud, self.new_stick = None, 0, {}, None, None, "working"
        self.downloads = tmp_path / "home/Downloads"
        self.downloads.mkdir()
        self.publish("0.9.0", {n: uk.FIRST[f"first-{n}"] for n in ("main", "spare")}, suffix="-dev")                # the newest developer build has only the first keys

    def answer(self, question):
        self.asked.append(question)
        if len(self.asked) > 300:
            raise EOFError                                                                                           # nobody goes on forever
        if m := re.search(r"Passphrase of the (?:NEW )?(\w+) (?:stick|copy)", question):
            self.wrong -= 1
            return "wrong" if self.wrong >= 0 else self.papers[m[1]].lower().replace("-", " ")
        if m := re.search(r"Type it from the (?:first |second )?paper \((\w+) (?:stick|copy)\)", question):
            self.papers[m[1]] = [re.search(r"\n {6}(\S+)\n", t)[1] for t in self.said if f"passphrase of the {m[1].upper()} " in t][-1]
            return self.papers[m[1]]
        if "Press Enter when the upload is complete" in question:
            self.cloud = self.on_the_pc.read_bytes()
        if "Press Enter when it is downloaded" in question and self.cloud:
            self.on_the_pc.unlink(missing_ok=True)
            self.download(self.cloud)
        if "Type working or safe" in question:
            return self.new_stick
        if "Look at the page" in question or "Do you see the name TGOS_SIGNING_KEY in the list?" in question:
            return "yes"
        if "Its number" in question:
            offered = [t for t in self.said[max(n for n, t in enumerate(self.said) if t.startswith("  1  ")):] if t.startswith("  ")]
            if not self.choices:
                raise EOFError
            want = self.choices.pop(0)
            return next((t.split()[0] for t in offered if f", {want})" in t), "")
        if m := re.search(r"Type (\w+) and press Enter", question):
            return m[1]
        return ""

    @property
    def on_the_pc(self):
        """The newest safe copy in the folder for downloads, whatever its name is."""
        return max(self.downloads.glob(uk.SAFE_FILE + "*.zip"), key=lambda f: f.stat().st_ctime_ns, default=self.downloads / f"{uk.SAFE_FILE}.zip")

    def download(self, data, name=f"{uk.SAFE_FILE}.zip"):
        threading.Event().wait(0.02)                                                                                 # the kernel's clock for files goes in steps
        (self.downloads / name).write_bytes(data)
        return self.downloads / name

    def time_passes(self, _):
        """The person takes the stick out, and puts it in again."""
        if self.out is None:
            self.out = next(s for s in self.sticks if s.name[:4] in self.said[-1])
            self.out.rename(self.tmp / "in the hand")
        elif (self.tmp / "in the hand").exists():
            if self.damage:
                self.damage(self.tmp / "in the hand" / uk.FOLDER)
            (self.tmp / "in the hand").rename(self.out)
            self.disks[self.out] += "+"
            self.out = None

    def program(self, args, **kw):
        if args[0] == "skopeo":
            phrase = Path(args[-1]).read_bytes().strip()
            self.developer = new_key()
            Path(args[3] + ".private").write_bytes(cosign_file(self.developer, phrase))
            return subprocess.CompletedProcess(args, 0, b"", b"")
        if args[:3] == ["gh", "secret", "list"]:
            return subprocess.CompletedProcess(args, 0, json.dumps([{"name": n, "updatedAt": t} for n, t in self.secrets.items()]) + "\n", "")
        assert args[:3] == ["gh", "secret", "set"], args                                                              # nothing else may ever be asked of GitHub
        self.github.append((args, kw.get("input")))
        self.secrets[args[3]] = f"2026-12-2{len(self.github)}T10:00:00Z"
        return subprocess.CompletedProcess(args, 0, b"", b"")

    def web(self, request, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        if url not in self.pages:
            raise urllib.error.HTTPError(url, 404, "not there", {}, None)
        return io.BytesIO(self.pages[url])

    def make(self, *more):
        assert uk.main(["make", "--out", str(self.tmp), *more]) == 0, self.said[-1]
        return json.loads((self.tmp / "update-keys.json").read_text())

    def tool(self, stick, *args):
        return uk.main([args[0], *args[1:], "--keys", str(self.sticks[stick] / uk.FOLDER)])

    def publish(self, version, public, *, label=None, change=None, before=("0.1.6", "0.1.10"), suffix=""):
        """The images of VERSION as GitHub's build uploads them, and release/tested-images.json at its tag. Returns the two digests. SUFFIX "-dev": the newest developer builds instead."""
        rules, files = uk.expected_rules(public)
        files = {"etc/containers/policy.json": json.dumps({"default": [{"type": "reject"}], "transports": {"docker": {"": ANY} | rules}}).encode(),
                 "usr/share/tgos/update-rules.json": json.dumps(rules).encode(), "etc/other": b"x"} | files
        if change:
            change(files)
        layer = io.BytesIO()
        with tarfile.open(fileobj=layer, mode="w") as t:
            for path, data in files.items():
                info = tarfile.TarInfo("./" + path)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        tested, digests = {v: {"tgos": A, "tgos-nvidia": B, "keys": [base64.b64encode(uk.pem(uk.FIRST[n])).decode() for n in ("first-main", "first-spare")]} for v in before}, {}
        for name in uk.IMAGES:
            repo = f"https://ghcr.io/v2/mattgrass2001-bit/{name}{suffix}"

            def blob(data, kind="blobs"):
                d = "sha256:" + hashlib.sha256(data).hexdigest()
                self.pages[f"{repo}/{kind}/{d}"] = data
                return {"digest": d, "size": len(data)}
            manifest = {"config": blob(json.dumps({"config": {"Labels": {"io.tgos.version": label or version, "name": name}}}).encode()),
                        "layers": [{"mediaType": "x+zstd", "digest": "sha256:base"}, {"mediaType": "x.tar+gzip", **blob(gzip.compress(layer.getvalue(), mtime=0))},
                                   {"mediaType": "x.tar+gzip", **blob(gzip.compress(b"\0" * 1024, mtime=0))}]}
            digests[name] = blob(json.dumps(manifest).encode(), "manifests")["digest"]
            self.pages[f"https://ghcr.io/token?scope=repository:mattgrass2001-bit/{name}{suffix}:pull"] = b'{"token": "t"}'
            self.pages[f"{repo}/manifests/latest"] = json.dumps(manifest).encode()
        if suffix:
            return digests
        tested[version] = digests | {"keys": [base64.b64encode(uk.pem(public[n])).decode() for n in ("main", "spare")]}
        self.pages[f"{uk.RAW}/v{version}/release/tested-images.json"] = self.pages[f"{uk.RAW}/main/release/tested-images.json"] = json.dumps(tested).encode()
        self.tested = tested
        return digests


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_make_puts_the_keys_on_two_sticks_and_deletes_nothing(world):
    doc = world.make()
    assert nk.proven(doc, uk) == doc["public"] and set(doc["public"]) == {"main", "spare", "developer"}
    assert [(a, bool(i)) for a, i in world.github] == [(["gh", "secret", "set", "TGOS_DEV_SIGNING_KEY", "--repo", "mattgrass2001-bit/tgos"], True)]       # and GitHub got one new secret
    phrase, closed = world.github[0][1].split(b"\n", 1)                                                               # in the form that dev-in-container.sh reads
    assert uk.public_text(uk.open_cosign(uk.COSIGN.search(closed)[1], phrase)) == doc["public"]["developer"]
    for i, (kind, names) in enumerate((("safe", uk.SAFE), ("working", uk.WORK))):
        folder = world.sticks[i] / uk.FOLDER
        assert {f.stem for f in folder.glob("*.key")} == set(names)
        keys = uk.Stick(folder).open(uk.as_written(world.papers[kind]))
        assert {n: uk.public_text(k) for n, k in keys.items()} == {n: doc["public"][n] for n in names}
        assert (folder / "update-keys.py").read_bytes() == (REPO / "tools/update-keys.py").read_bytes()
        with pytest.raises(uk.Stop, match="passphrase is not the one"):
            uk.Stick(folder).open(uk.as_written(world.papers["working" if kind == "safe" else "safe"]))
        for f in folder.iterdir():                                                                                    # no passphrase and no open key on a stick
            assert uk.as_written(world.papers[kind]) not in f.read_bytes().replace(b"-", b"") and b"BEGIN PRIVATE" not in f.read_bytes() and b"BEGIN EC" not in f.read_bytes()
    assert "spare" not in uk.WORK                                                                                     # whoever has the working stick has no spare
    assert (world.sticks[0] / uk.FOLDER / "to-print.txt").read_text().count("BEGIN ENCRYPTED") == 2
    assert "The secret TGOS_SIGNING_KEY stays on GitHub. Never delete or replace it" in world.said[-1] and world.secrets["TGOS_SIGNING_KEY"] == "2026-12-09T03:47:00Z"
    everything = "\n".join(map(str, world.said))
    assert everything.count(world.papers["safe"]) == 1 and "PRIVATE" not in everything


def test_make_stops_when_github_does_not_have_the_first_key(world):
    """D-363: no version with new keys would reach the PCs with 0.1.6 to 0.1.10."""
    del world.secrets["TGOS_SIGNING_KEY"]
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "GitHub does not have the secret TGOS_SIGNING_KEY" in world.said[-1] and "Nothing was made" in world.said[-1]
    assert not world.github and not world.papers and not any(list(x.iterdir()) for x in world.sticks) and not list(world.tmp.glob("update-keys*"))


@pytest.mark.parametrize("now, says", [("2026-12-29T01:00:00Z", "another one"), (None, "gone")])
def test_make_says_when_the_first_key_on_github_changed_while_it_ran(world, now, says):
    """By hand, on the page where the developer key is pasted. It cannot be undone, and the new keys are good: they are not thrown away."""
    real = world.program
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 1, b"", b"no permission") if args[:3] == ["gh", "secret", "set"] else real(args, **kw))

    def answer(question):
        if "when GitHub has it" in question:
            world.secrets["TGOS_DEV_SIGNING_KEY"] = "2026-12-29T01:00:00Z"
            world.secrets.pop("TGOS_SIGNING_KEY") if now is None else world.secrets.update(TGOS_SIGNING_KEY=now)
        return world.answer(question)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    assert f"STOP HERE: TGOS_SIGNING_KEY on GitHub is {says} since this run began. Change nothing on GitHub" in world.said[-1] and "keep every copy and every paper" in world.said[-1] and uk.GUIDE in world.said[-1]
    page = next(t for t in world.said if "By hand:" in t)
    assert "Leave TGOS_SIGNING_KEY there exactly as it is: do not open, update or delete it." in page and "empty box" in page and "/settings/secrets/actions/new , name it TGOS_DEV_SIGNING_KEY" in page


def test_make_asks_for_a_look_when_github_gives_no_last_answer(world):
    real = world.program

    def program(args, **kw):
        if args[:3] == ["gh", "secret", "list"] and world.github:
            return subprocess.CompletedProcess(args, 1, "", "no network")
        return real(args, **kw)
    world.mp.setattr(uk.subprocess, "run", program)
    world.make()
    assert "TGOS_SIGNING_KEY must be in it" in world.said[-1] and uk.SECRETS in world.said[-1] and "do not try to put it back" in world.said[-1] and "Keep every copy and every paper" in world.said[-1]


# a command that asks GitHub about secrets, or that deletes or renames a repository, as a shell line or as a list of words, also with other words in between ("gh --repo X secret delete"), and the addresses that do the same
ABOUT_SECRETS = re.compile(rb"""\bgh\b[^\n`]{0,120}?\bsecrets?\b[^\n`]{0,60}?\b(set|delete|remove|list)\b|(actions/secrets|/secrets/public-key|\bgh\b[^\n`]{0,60}?\brepo["', ]+(?:delete|rename|archive)\b)""")


@pytest.mark.parametrize("line", ["gh secret delete TGOS_SIGNING_KEY", "gh --repo a/b secret remove X", "gh secret --repo a/b set X", '["gh", "secret", "delete", NAME]',
                                  "gh api -X DELETE repos/a/b/actions/secrets/TGOS_SIGNING_KEY", "curl -X PUT https://api.github.com/repos/a/b/actions/secrets/X", "gh repo delete a/b --yes", "gh -R a/b repo rename c"])
def test_what_asks_github_about_secrets_is_found(line):
    assert ABOUT_SECRETS.search(b"# before\n  " + line.encode() + b"\n")


def test_nothing_in_the_project_can_delete_or_replace_the_first_key_on_github():
    """D-363: GitHub cannot give it back. Only tools/update-keys.py talks to GitHub about secrets: it reads their names, and sets the one for the developer builds. No document has a command
    that does more. Not looked through: tests/, whose stand-ins name such commands, and evidence/, which holds records."""
    files = [f for f in subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, text=True).stdout.split("\0") if f and not f.startswith(("evidence/", "tests/"))]
    if not files:
        pytest.skip("needs the project's git repository")
    touch = {f: found for f in files if (REPO / f).is_file() and (found := [(m[1] or m[2]).decode() for m in ABOUT_SECRETS.finditer((REPO / f).read_bytes())])}
    assert touch == {"tools/update-keys.py": ["list", "set"]}
    source = (REPO / "tools/update-keys.py").read_text()
    assert '["gh", "secret", "set", DEV_SECRET, "--repo", GITHUB]' in source and uk.DEV_SECRET == "TGOS_DEV_SIGNING_KEY"


def test_make_stops_when_a_stick_is_damaged(world):
    world.damage = lambda folder: (folder / "main.key").write_bytes((folder / "main.key").read_bytes().replace(b"A", b"B"))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "or the file is damaged. The passphrase was right, so this copy is damaged" in world.said[-1]
    assert sum("Passphrase of the safe" in q for q in world.asked) == 1                                              # it doesn't ask again for a passphrase that is right
    assert not world.github and not (world.tmp / "update-keys.json").exists()                                         # nothing went out before both sticks were good


def test_make_does_not_write_over_a_stick_or_over_the_public_halves(world):
    world.make()
    first = {f: f.read_bytes() for s in world.sticks for f in s.rglob("*") if f.is_file()}
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "is there already, from another `make`" in world.said[-1] and "Only if no version and no developer build with them is out" in world.said[-1]         # its public halves may be in the project
    (world.tmp / "update-keys.json").unlink()
    world.choices = [world.sticks[0]]
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and any("never writes over keys" in t for t in world.said)
    with pytest.raises(uk.Stop, match="never writes over keys"):
        uk.write_stick(world.sticks[0])
    assert {f: f.read_bytes() for f in first} == first and not any("Delete the folder" in t for t in world.said)            # the sticks and papers of the first run are good


@pytest.mark.parametrize("again", [False, True])
def test_two_partitions_of_one_stick_are_not_two_sticks(world, again):
    """Such a stick opens twice. Also when it was taken out and plugged in once more meanwhile, so that the kernel counts it as another disk."""
    other = world.tmp / "safe, second partition"
    other.mkdir()
    world.sticks.insert(1, other)
    world.disks[other] = "0"
    real, asked = world.answer, []

    def answer(question):
        world.disks[other] = world.disks[world.sticks[0]]
        if "Press Enter when it is plugged in and open" in question:
            asked.append(question)
            if again and len(asked) == 2:
                world.disks[world.sticks[0]] = world.disks[other] = "9"
            if len(asked) == 3:
                raise EOFError
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.sticks.remove(world.tmp / "work")
    world.choices = [world.sticks[0], other]
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and any("There is no other USB stick" in t for t in world.said) and not list(other.iterdir())
    assert any("Delete the folder TGOS-update-keys on the safe stick. Delete it with" in t and "Tear up every paper" in t for t in world.said)           # it was stopped half way


def test_two_sticks_with_one_name_can_follow_each_other(world):
    """The second one appears under the same path, when the first one was taken out."""
    kept, real = world.tmp / "the first one", world.answer

    def answer(question):
        if "Press Enter when it is plugged in and open" in question and (world.sticks[0] / uk.FOLDER).exists() and not kept.exists():
            world.sticks[0].rename(kept)
            world.sticks[0].mkdir()
            world.disks[world.sticks[0]] = "7"
            world.said.append("safe")                                                                                 # which stick World.time_passes takes out
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.mp.setattr(uk.time, "sleep", lambda _: ((world.said.__setitem__(-1, world.said[-1].replace("working", "safe").replace("stick out", "safe stick out")), world.time_passes(_))))
    world.sticks.pop()
    world.choices = [world.sticks[0], world.sticks[0]]
    assert uk.main(["make", "--out", str(world.tmp)]) == 0, world.said[-1]
    assert uk.Stick(kept / uk.FOLDER).kind == "safe" and uk.Stick(world.sticks[0] / uk.FOLDER).kind == "working"


def test_a_stick_that_cannot_be_written_is_left_empty(world):
    real = uk.write
    world.mp.setattr(uk, "write", lambda f, d: (_ for _ in ()).throw(OSError(28, "No space left on device")) if f.name == "keys.json" else real(f, d))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "No space left on device" in world.said[-1] and not list(world.sticks[0].iterdir())


def test_a_stick_that_can_only_be_read_is_not_taken(world):
    """Before anything is written: the lock on its side, or a stick that is at its end."""
    real = uk.os.statvfs

    def statvfs(path):
        there = real(path)
        locked = path == world.sticks[0] and not any("can only be read" in t for t in world.said)
        return SimpleNamespace(f_flag=there.f_flag | os.ST_RDONLY * locked, f_bavail=there.f_bavail, f_blocks=there.f_blocks, f_bfree=there.f_bfree, f_frsize=there.f_frsize)
    world.mp.setattr(uk.os, "statvfs", statvfs)
    world.choices = [world.sticks[0], *world.sticks]
    world.make()
    told = next(t for t in world.said if "can only be read" in t)
    assert told.startswith("  safe can only be read.") and "a small lock on its side" in told


def test_a_stick_that_takes_no_folder_is_left_as_it_was(world):
    real = Path.mkdir
    world.mp.setattr(Path, "mkdir", lambda self, *a, **kw: real(self, *a, **kw) if self.name != uk.FOLDER else (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "the stick safe takes nothing (No space left on device). Nothing was written on it. Take another one" in world.said[-1] and not list(world.sticks[0].iterdir())


def test_a_stick_with_keys_on_it_says_from_which_run_they_are(world):
    """Only the day and the file's name tell the person whether those keys are the good ones."""
    folder = one_stick(world)
    world.make("--one-stick")
    (world.tmp / "update-keys.json").unlink()
    name = uk.file_name(uk.Stick(folder).about["safe_file"])
    world.said.clear()
    world.choices = list(world.sticks)
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1
    told = next(t for t in world.said if "is there already" in t)
    assert f"{folder} is there already, made on {time.strftime('%Y-%m-%d')} with the file {name}. This program never writes over keys." in told and world.on_the_pc.name.startswith(uk.SAFE_FILE)
    (folder / "keys.json").write_text("")
    assert uk.made_on(folder) == ""


def one_stick(world):
    """World with one USB stick."""
    world.sticks[:] = [world.sticks[1]]
    world.choices = list(world.sticks)
    return world.sticks[0] / uk.FOLDER


def unpacked(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n.removeprefix(uk.FOLDER + "/"): z.read(n) for n in z.namelist()}


def changed(data, files):
    """The safe copy as somebody could change it in its cloud drive."""
    return uk.in_one_file(unpacked(data) | files)


def test_with_one_stick_the_safe_copy_is_a_closed_file_that_has_to_come_back(world):
    """D-361."""
    stick, real, order = one_stick(world), world.answer, []

    def answer(question):
        order.append(next((w for w in ("first paper", "second paper", "paper (working", "Its number", "Passphrase of the working", "downloaded", "upload", "Passphrase of the safe") if w in question), None))
        if "Press Enter when the upload is complete" in question:
            assert world.on_the_pc.stat().st_mode & 0o777 == 0o600
        if "Press Enter when it is downloaded" in question:
            assert not world.on_the_pc.exists()                                                                       # what counts can't be the file that never left
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    doc = world.make("--one-stick")
    assert [w for w in order if w] == ["first paper", "second paper", "paper (working", "Its number", "Passphrase of the working", "upload", "downloaded", "Passphrase of the safe"]
    assert any("take the working stick out" in t for t in world.said) and world.disks[world.sticks[0]].endswith("+")    # it was read again, after it was out
    assert nk.proven(doc, uk) == doc["public"] and [a[:3] for a, _ in world.github] == [["gh", "secret", "set"]]
    assert {f.stem for f in stick.glob("*.key")} == set(uk.WORK) and uk.Stick(stick).kind == "working" and uk.Stick(stick).about["safe_file"] == hashlib.sha256(world.cloud).hexdigest()
    files = unpacked(world.cloud)
    assert set(files) == {"keys.json", "READ-ME.txt", "to-print.txt", *(f"{k}.key" for k in uk.SAFE)}                 # no program: whoever gets in there could change it
    copy = uk.safe_file(world.on_the_pc, None)
    assert {n: uk.public_text(k) for n, k in copy.open(uk.as_written(world.papers["safe"])).items()} == {n: doc["public"][n] for n in uk.SAFE}
    with pytest.raises(uk.Stop, match="passphrase is not the one"):
        copy.open(uk.as_written(world.papers["working"]))
    for data in (*files.values(), *(f.read_bytes() for f in stick.iterdir())):
        assert b"BEGIN PRIVATE" not in data and b"BEGIN EC" not in data and not any(uk.as_written(p) in data.replace(b"-", b"") for p in world.papers.values())
    done = next(t for t in world.said if "Done." in t)
    name = f"TGOS-safe-copy-{hashlib.sha256(world.cloud).hexdigest()[:6]}.zip"
    assert f"The file {name} has to stay in the cloud drive. Do not delete it" in done and str(world.downloads) in done and "backup codes" in done and "never write an installer onto it" in done
    assert any(f"{world.downloads / name}\n" in t for t in world.said)
    assert sum("no photo" in t for t in world.said) == 2


def test_only_the_file_that_was_made_counts_and_only_when_it_came_back(world):
    stick, real = one_stick(world), world.answer
    world.make("--one-stick")
    older = world.cloud
    shutil.rmtree(stick), (world.tmp / "update-keys.json").unlink(), world.on_the_pc.unlink()
    world.choices, given = list(world.sticks), []

    def answer(question):
        if "Press Enter when the upload is complete" in question:
            world.download(world.on_the_pc.read_bytes(), "TGOS-safe-copy-kept.zip")                                    # a second copy that never leaves the PC: it is there all the time
        if "Press Enter when it is downloaded" not in question:
            return real(question)
        if not given:
            about = json.loads(unpacked(world.cloud)["keys.json"])
            swapped = json.dumps(about | {"public": about["public"] | {"spare": about["public"]["main"]}}).encode()
            given.extend([None, b"", b"PK not at all", older, world.cloud[:-40], world.cloud[:900] + bytes([world.cloud[900] ^ 1]) + world.cloud[901:], changed(world.cloud, {"to-print.txt": b"gone"}),
                          changed(world.cloud, {"keys.json": swapped, "spare.key": unpacked(world.cloud)["main.key"]}), "new", world.cloud])
        world.on_the_pc.unlink(missing_ok=True)
        got = given.pop(0)
        if isinstance(got, bytes):
            world.download(got)
        return got if isinstance(got, str) else ""
    world.mp.setattr(builtins, "input", answer)
    world.said.clear(), world.asked.clear()
    world.make("--one-stick")
    assert not given and sum("There is no new file" in t for t in world.said) == 1 and sum("is not the file with the safe copy" in t for t in world.said) == 7
    assert sum("Press Enter when the upload is complete" in q for q in world.asked) == 2                               # "new": the same file once more
    assert sum("Passphrase of the safe" in q for q in world.asked) == 1                                                # none of the others got as far as the passphrase


@pytest.mark.parametrize("where, made", [("Press Enter when the upload is complete", True), ("Passphrase of the safe", True), ("Send it now", True), ("Its number", False), ("(working stick)", False)])
def test_a_stop_names_everything_that_does_not_count(world, where, made):
    stick, real = one_stick(world), world.answer
    world.mp.setattr(builtins, "input", lambda q: (_ for _ in ()).throw(EOFError) if where in q else real(q))
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "stopped by you" in world.said[-1]
    assert any(re.search(rf"Delete the folder {uk.FOLDER} on the working stick and the file TGOS-safe-copy-[0-9a-f]{{6}}.zip, if it is in your cloud drive or in {world.downloads} already. Delete it with Shift and Delete", t) for t in world.said) == made
    assert any("its new keys are worth nothing" in t and f"Tear up every paper with {uk.STARTED} on it, only those, and start again" in t for t in world.said)
    assert not (world.tmp / "update-keys.json").exists() and not world.github and ("upload" not in where or not world.on_the_pc.exists())


def test_what_stops_make_with_one_stick(world):
    stick = one_stick(world)
    real = os.fsync
    world.mp.setattr(uk.os, "fsync", lambda n: (_ for _ in ()).throw(OSError(28, "No space left on device")) if "Downloads" in os.readlink(f"/proc/self/fd/{n}") else real(n))
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "No space left" in world.said[-1] and not list(world.downloads.iterdir()) and any("Tear up every paper" in t for t in world.said)
    shutil.rmtree(stick)
    world.mp.setattr(uk.os, "fsync", real)
    other = new_key().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(b"x"))
    world.choices, world.damage = list(world.sticks), lambda folder: (folder / "main.key").write_bytes(other)
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "so this copy is damaged" in world.said[-1]      # the working stick is read back, too


@pytest.mark.parametrize("change, seen_without_the_stick", [(f, False) for f in (lambda d: d + b"\0", lambda d: changed(d, {"READ-ME.txt": b"run update-keys.py here"}))] + [(f, True) for f in (
    lambda d: d[:900] + bytes([d[900] ^ 1]) + d[901:], lambda d: changed(d, {"update-keys.py": b"print()"}),
    lambda d: changed(d, {"../../x": b""}), lambda d: changed(d, {"/".join("a" * 9000): b""}), lambda d: changed(d, {"keys.json": b"[]"}),
    lambda d: changed(d, {"keys.json": unpacked(d)["keys.json"].replace(b'"safe"', b'"other"')}), lambda d: changed(d, {"keys.json": b'{"stick": "safe", "id": "1", "public": {}}'}), lambda d: changed(d, {"to-print.txt": b"0" * (1 << 16)}))])
def test_a_changed_file_is_never_called_good(world, change, seen_without_the_stick):
    """Whoever gets into the cloud drive can change it. With the stick any change is seen, without it each that this program would trip over."""
    stick = one_stick(world)
    world.make("--one-stick")
    file, bad = world.on_the_pc, change(world.cloud)
    world.mp.setattr(uk, "__file__", str(stick / "update-keys.py"))
    assert uk.main(["check", "--keys", str(file)]) == 0 and any("and compares them" in t for t in world.said) and any("The safe copy can be read" in t for t in world.said)
    file.write_bytes(bad)
    world.asked.clear()
    assert uk.main(["check", "--keys", str(file)]) == 1 and "is not the file with the safe copy" in world.said[-1] and not world.asked
    world.mp.setattr(uk, "__file__", str(REPO / "tools/update-keys.py"))                                               # the stick is lost
    got = uk.main(["check", "--keys", str(file)])
    if seen_without_the_stick:
        assert got == 1 and "is not the file with the safe copy" in world.said[-1] and not world.asked
    else:
        assert got == 0 and any("cannot see whether somebody has changed the file" in t for t in world.said)


def test_wrong_paths_do_not_sound_like_a_broken_copy(world):
    one_stick(world)
    world.make("--one-stick")
    assert uk.main(["check", "--keys", str(world.tmp / "nowhere.zip")]) == 1 and "That says nothing about your copy" in world.said[-1]
    assert uk.main(["sign", "0.9.0", A, B, "--keys", str(world.on_the_pc)]) == 1 and "make a stick from it first: update-keys.py copy" in world.said[-1]


def test_the_yearly_check_wants_the_file_from_its_place_again(world):
    """The download of last year says nothing about the cloud drive today."""
    stick, real = one_stick(world), world.answer
    world.make("--one-stick")
    (stick / uk.SEEN).unlink()
    given = [None, world.cloud[:-1], "skip"]

    def answer(question):
        if "Press Enter when it is downloaded" not in question:
            return real(question)
        if isinstance(got := given.pop(0), bytes):
            world.download(got, f"TGOS-safe-copy ({len(given)}).zip")
        return got if isinstance(got, str) else ""
    world.mp.setattr(builtins, "input", answer)
    world.said.clear()
    assert world.tool(0, "check") == 0 and "was NOT checked" in world.said[-1] and not (stick / uk.SEEN).exists()
    assert sum("There is no new file" in t for t in world.said) == 1 and sum("byte for byte" in t for t in world.said) == 1 and not any("The safe copy can be read" in t for t in world.said)
    given[:] = [world.cloud]
    assert world.tool(0, "check") == 0 and any("The safe copy can be read" in t for t in world.said) and (stick / uk.SEEN).exists()
    assert any("private window" in t and "phone" in t for t in world.said)


def test_every_signature_asks_for_the_safe_copy(world):
    stick = one_stick(world)
    world.publish("0.9.0", world.make("--one-stick")["public"])
    assert sign(world, stick=0) == 0 and f"was last seen good on {time.strftime('%Y-%m-%d')}" in world.said[-1] and "PLEASE LOOK" not in world.said[-1]
    for text in ("2025-01-01\n", "", "\xff", "99999-01-01", "2199-01-01"):                                            # the last one: a wrong clock
        (stick / uk.SEEN).write_text(text)
        assert sign(world, stick=0) == 0 and "PLEASE LOOK NOW" in world.said[-1]
    (stick / uk.SEEN).unlink()
    assert sign(world, stick=0) == 0 and "has not seen the safe copy" in world.said[-1]


def test_the_commands_that_it_shows_work_for_a_stick_whose_name_has_a_space(world):
    """The usual name of a stick is USB DRIVE."""
    one_stick(world)
    world.publish("0.9.0", world.make("--one-stick")["public"])
    there = world.tmp / "USB DRIVE's"
    world.sticks[0].rename(there)
    world.sticks[0], world.disks[there] = there, "9"
    (there / uk.FOLDER / uk.SEEN).write_text("2025-01-01\n")
    assert sign(world, stick=0) == 0 and "PLEASE LOOK NOW" in world.said[-1]
    assert world.said[-1].index("Leave the stick in for it") < world.said[-1].index("Then take the stick out") and uk.TAKE_OUT not in world.said[-1]     # the check needs the stick
    lines = [x.strip() for x in world.said[-1].splitlines() if x.startswith("  python3")]
    world.mp.setattr(builtins, "input", lambda q: "skip" if "downloaded" in q else world.answer(q))
    assert world.tool(0, "check") == 0
    lines += [x.strip() for x in world.said[-1].splitlines() if x.startswith("  python3")]
    program = str(there / uk.FOLDER / "update-keys.py")
    assert [subprocess.list2cmdline(shlex.split(x)) and shlex.split(x) for x in lines] == [["python3", "-I", program, "check"], ["python3", "-I", program, "copy", "--keys", str(there / uk.FOLDER)]]
    (there / uk.FOLDER / uk.SEEN).write_text(time.strftime("%Y-%m-%d"))
    world.mp.setattr(builtins, "input", world.answer)
    assert sign(world, stick=0) == 0 and world.said[-1].endswith(uk.TAKE_OUT)


@pytest.mark.parametrize("args", [["check"], ["sign", "0.9.0", A, B]])
def test_a_program_without_keys_next_to_it_says_so(world, args):
    """The program in the project, or in Downloads, is not the one on the stick. That must not sound like broken keys."""
    assert uk.main(args) == 1 and "there are no keys next to this program" in world.said[-1] and "That says nothing about your keys" in world.said[-1] and uk.FOLDER in world.said[-1]


def test_the_file_of_another_run_does_not_count_as_checked(world):
    """A stick that `copy` has made from the file does not know it byte for byte, but it knows its keys."""
    one_stick(world)
    world.make("--one-stick")
    other = world.cloud
    (world.tmp / "update-keys.json").unlink()
    shutil.rmtree(world.sticks[0] / uk.FOLDER)
    del world.secrets["TGOS_DEV_SIGNING_KEY"]
    world.choices = list(world.sticks)
    world.make("--one-stick")
    world.sticks.clear()
    new = new_stick(world, "safe", "5")
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 0 and uk.Stick(new).about["safe_file"] == "", world.said[-1]
    good, world.cloud = world.cloud, other
    assert world.tool(0, "check") == 1 and "this file has other keys than this stick" in world.said[-1] and "Delete nothing" in world.said[-1] and not (new / uk.SEEN).exists()
    world.cloud = good
    assert world.tool(0, "check") == 0 and (new / uk.SEEN).exists(), world.said[-1]


def new_stick(world, name, disk):
    world.sticks.append(world.tmp / name)
    world.sticks[-1].mkdir(exist_ok=True)
    world.disks[world.sticks[-1]], world.choices = disk, [world.sticks[-1]]
    return world.sticks[-1] / uk.FOLDER


def test_a_new_working_stick_comes_from_the_file(world):
    lost = one_stick(world)
    public, old_paper = world.make("--one-stick")["public"], world.papers["working"]
    shutil.rmtree(lost)
    world.sticks.clear()
    new, digest = new_stick(world, "safe", "5"), hashlib.sha256(world.cloud).hexdigest()
    world.wrong = 3
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 1 and world.said[-1] == "\nSTOP: three wrong tries." and not new.exists()     # `make` says what of its run counts, so nothing more here
    world.wrong = 0
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 0 and "The new working stick is good" in world.said[-1] and 'Tear up the paper "working" with the earlier day and time' in world.said[-1], world.said[-1]
    assert "never write an installer onto it" in world.said[-1] and world.disks[world.sticks[0]].endswith("+")         # and it was read again, after it was out
    stick = uk.Stick(new)
    assert stick.kind == "working" and stick.public == public and {f.stem for f in new.glob("*.key")} == set(uk.WORK)  # no spare goes to every release
    assert world.papers["working"] != old_paper and set(stick.open(uk.as_written(world.papers["working"]))) == set(uk.WORK)
    assert stick.about["safe_file"] == ""                                                                              # nobody could compare the file, so the stick does not claim to know it
    assert world.tool(0, "check") == 0 and any("The safe copy can be read" in t for t in world.said)
    world.publish("0.9.0", public)
    assert sign(world, stick=0) == 0, world.said[-1]
    world.mp.setattr(uk, "__file__", str(new / "update-keys.py"))
    (new / "keys.json").write_text(json.dumps(stick.about | {"safe_file": digest}))
    third = new_stick(world, "third", "7")
    world.time_passes, world.new_stick = None, "safe"
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, world.sticks[1]))
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 0 and uk.Stick(third).about["safe_file"] == digest, world.said[-1]      # compared, so it knows it


def out_and_in(world, stick):
    hand = world.tmp / "in the hand"
    if stick.exists():
        stick.rename(hand)
    else:
        hand.rename(stick)
        world.disks[stick] += "+"


@pytest.mark.parametrize("source, kind, spare", [(0, "safe", True), (0, "working", False), (1, "working", False)])
def test_a_new_stick_comes_from_a_stick(world, source, kind, spare):
    """With the source plugged in all the time. Taking that one out instead does not count."""
    public = world.make()["public"]
    from_, before = world.sticks[source], {f: f.read_bytes() for f in world.sticks[source].rglob("*") if f.is_file()}
    new, world.new_stick, moves = new_stick(world, "third", "7"), kind, [from_, from_, world.tmp / "third", world.tmp / "third"]
    world.sticks[:] = [from_]                                                                                        # Enter comes too early: only the source is there
    clock = iter(range(0, 10**6, 40))
    world.mp.setattr(uk.time, "monotonic", lambda: next(clock))
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, moves.pop(0)))
    real = world.answer

    def answer(question):
        if "Press Enter when it is plugged in and open" in question and any("There is no other USB stick" in t for t in world.said):
            world.sticks.append(new.parent)
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.said.clear()
    assert uk.main(["copy", "--keys", str(from_ / uk.FOLDER)]) == 0, world.said[-1]
    assert not moves and any(f"The NEW {kind} stick (third) is still plugged in" in t for t in world.said) and any("There is no other USB stick" in t for t in world.said)
    assert not any("elete" in t for t in world.said)                                                                 # nothing that could be read as: delete the copy that is left
    stick = uk.Stick(new)
    assert stick.kind == kind and stick.public == public and (new / "spare.key").exists() == spare
    assert {f: f.read_bytes() for f in before} == before
    assert set(stick.open(uk.as_written(world.papers[kind]))) == set(uk.SAFE if spare else uk.WORK)


def test_a_stop_while_a_stick_is_written_leaves_no_half_folder(world):
    world.make()
    new, real, written = new_stick(world, "third", "7"), uk.write, []
    world.mp.setattr(uk, "write", lambda f, d: (_ for _ in ()).throw(KeyboardInterrupt) if len(written) == 2 else (written.append(f), real(f, d)))
    assert uk.main(["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]) == 1 and "stopped by you" in world.said[-1] and len(written) == 2 and not new.exists()


@pytest.mark.parametrize("command, from_, kind", [("make", None, "safe"), ("copy", 0, "safe"), ("copy", 0, "working"), ("copy", 1, "working")])
@pytest.mark.parametrize("why", [OSError(30, "Read-only file system"), KeyboardInterrupt()])
def test_a_stick_that_keeps_what_was_written_is_never_called_empty(world, command, from_, kind, why):
    """RL-61: a stick that turns read-only while it is written. The keys of a `copy` are those that PCs trust. Those of a `make` that stops are worth nothing, and nobody destroys a stick for them."""
    if command == "copy":
        world.make()
    new, real, answer, written = new_stick(world, "third", "7"), uk.write, world.answer, []
    world.mp.setattr(builtins, "input", lambda q: kind if "Type working or safe" in q else answer(q))
    world.mp.setattr(uk, "write", lambda f, d: (_ for _ in ()).throw(why) if len(written) == 3 else (written.append(f) if f.parent == new else None, real(f, d)))
    rmtree = shutil.rmtree
    world.mp.setattr(uk.shutil, "rmtree", lambda f, *a, **k: rmtree(f, *a, **k) if Path(f) != new else (_ for _ in ()).throw(OSError(30, "Read-only file system")) if not k else None)
    assert uk.main(["make", "--out", str(world.tmp)] if command == "make" else ["copy", "--keys", str(world.sticks[from_] / uk.FOLDER)]) == 1
    assert len(list(new.iterdir())) == 3 and f"the NEW {kind} stick could not be written" in world.said[-1] and "deleted again" not in world.said[-1]
    assert ("So destroy the NEW stick (third)" in world.said[-1]) is (command == "copy") and ("What is in it is worth nothing, but take another stick" in world.said[-1]) is (command == "make")
    told = world.said[-2]                                                                                             # before the line with STOP
    if command == "make":
        assert f"Tear up every paper with {uk.STARTED}" in told and "keep both" not in told
    else:                                                                                                             # never the paper of the copy that is left
        assert f'is good, and so is its paper "{["safe", "working"][from_]}": keep both.' in told and (f'Tear up only the NEW paper "working", with {uk.STARTED}.' in told) is (from_ == 0 and kind == "working") and "every paper" not in told
        assert "delete nothing yet" in told and f'"The {["safe", "working"][from_]} stick can be read.' in told


def test_a_stick_that_is_pulled_out_or_empty_need_not_be_destroyed(world):
    world.make()
    new, rmtree, copy = new_stick(world, "third", "7"), shutil.rmtree, ["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]
    gone = lambda f, d: (_ for _ in ()).throw(OSError(5, "Input/output error"))

    def pulled_out(file, data):
        rmtree(world.sticks[2])
        gone(file, data)
    world.mp.setattr(uk, "write", pulled_out)
    assert uk.main(copy) == 1 and "what is on it is worth nothing. Plug the NEW stick (third) in again, with no other stick, and delete the folder TGOS-update-keys on it" in world.said[-1] and "destroy" not in world.said[-1]
    new_stick(world, "third", "7")
    world.mp.setattr(uk, "write", gone)                                                                               # read-only from the first file on
    world.mp.setattr(uk.shutil, "rmtree", lambda f, *a, **k: rmtree(f, *a, **k) if Path(f) != new else (_ for _ in ()).throw(OSError(30, "Read-only file system")))
    assert uk.main(copy) == 1 and "What is in it is worth nothing" in world.said[-1] and "destroy" not in world.said[-1], world.said[-1]


@pytest.mark.parametrize("deleting", ["fails", "seems to work", "does not get to the stick"])
@pytest.mark.parametrize("from_, at", [(1, 3), ("the file", 3), (1, 2)])
def test_a_stick_that_was_pulled_out_with_a_key_on_it_is_not_called_empty(world, deleting, from_, at):
    """On FAT the folder of a stick that was pulled out can look empty, and what is only in the PC's memory can be deleted without the stick (evidence/update-keys/out/pulled-out.txt)."""
    if from_ == "the file":
        one_stick(world)
        world.make("--one-stick")
        source = world.download(world.cloud)
    else:
        world.make()
        source = world.sticks[from_] / uk.FOLDER
    new, real, rmtree, on_disk, written = new_stick(world, "third", "7"), uk.write, shutil.rmtree, uk.on_disk, []

    def write(file, data):
        if len(written) == at:                                                                                       # 2: while the first key is written
            if deleting != "does not get to the stick":
                world.disks[new.parent] = None
            for f in new.iterdir():
                f.unlink()
            raise OSError(5, "Input/output error")
        written.append(file.name)
        real(file, data)
    world.mp.setattr(uk, "write", write)
    if deleting == "fails":
        world.mp.setattr(uk.shutil, "rmtree", lambda f, *a, **k: rmtree(f, *a, **k) if Path(f) != new else (_ for _ in ()).throw(FileNotFoundError(2, "No such file or directory")))
    if deleting == "does not get to the stick":
        world.mp.setattr(uk, "on_disk", lambda f: on_disk(f) if f != new.parent else (_ for _ in ()).throw(OSError(5, "Input/output error")))
    assert uk.main(["copy", "--keys", str(source)]) == 1
    said, told = world.said[-1], world.said[-2]
    assert written[:2] == ["READ-ME.txt", "update-keys.py"] and "keys can be on it. Plug the NEW stick (third) in again, with no other stick, and delete the folder TGOS-update-keys on it, if it is still there then." in said
    assert "If you cannot, destroy the NEW stick (third)" in said and "worth nothing" not in said and "deleted again" not in said and ("delete nothing yet" in told) is (from_ == 1)
    for sentence in re.split(r"(?<=\.) ", said + told):                                                               # the other stick can be the last copy
        assert not re.search(r"(?i)\b(delete the folder|destroy)\b", sentence) or "NEW stick" in sentence, sentence


@pytest.mark.parametrize("why", [OSError(5, "Input/output error"), KeyboardInterrupt()])
def test_nothing_stops_the_tidying_up_of_a_stick(world, why):
    """Whoever sees a stick that does not answer presses Ctrl and C, and would only read "stopped by you"."""
    done, rmtree, real = [], shutil.rmtree, uk.write
    world.mp.setattr(uk, "no_more_signals", lambda: done.append("no more signals"))
    world.mp.setattr(uk.shutil, "rmtree", lambda f, *a, **k: (done.append("deleted") if Path(f).name == uk.FOLDER else None, rmtree(f, *a, **k)))
    world.mp.setattr(uk, "write", lambda f, d: (_ for _ in ()).throw(why) if f.name == "main.key" else real(f, d))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and done == ["no more signals", "deleted"] and not list(world.sticks[0].iterdir())


def test_a_stick_that_goes_after_the_last_file_is_named(world):
    world.make()
    new, real = new_stick(world, "third", "7"), uk.write
    world.mp.setattr(uk, "write", lambda f, d: (real(f, d), f.parent == new and f.name == "keys.json" and (f.unlink(), world.disks.update({new.parent: None}))))
    assert uk.main(["copy", "--keys", str(world.sticks[1] / uk.FOLDER)]) == 1 and "keys can be on it" in world.said[-1] and "destroy the NEW stick (third)" in world.said[-1] and "stopped by you" not in world.said[-1]

def test_the_list_of_the_keys_is_written_last(world):
    real, written = uk.write, []
    world.mp.setattr(uk, "write", lambda f, d: (written.append(f.name), real(f, d)))
    world.make()
    one = written[1:written.index("keys.json") + 1]                                                                   # the first is the try of the output folder
    assert one[:2] == ["READ-ME.txt", "update-keys.py"] and set(one[2:-1]) == {"main.key", "spare.key", "to-print.txt"}


def test_a_file_is_on_the_disk_under_its_own_name(tmp_path, monkeypatch):
    """On FAT the size of a file, or its name, is lost when the stick is pulled out and not everything was written out after the change of the name."""
    seen, replace, on_disk = [], os.replace, uk.on_disk
    monkeypatch.setattr(uk.os, "replace", lambda a, b: (seen.append((a.name, b.name)), replace(a, b)))
    monkeypatch.setattr(uk, "on_disk", lambda f: (seen.append(f), on_disk(f)))
    uk.write(tmp_path / "x", b"1")
    assert seen == [("x.new", "x"), tmp_path] and (tmp_path / "x").read_bytes() == b"1" and [f.name for f in tmp_path.iterdir()] == ["x"]


def test_an_error_of_the_disk_after_the_last_step_of_make_throws_nothing_away(world):
    """syncfs also reports what another program could not write."""
    on_disk = uk.on_disk
    world.mp.setattr(uk, "on_disk", lambda f: (_ for _ in ()).throw(OSError(5, "Input/output error")) if any("DEV" in str(g) for g in world.github) else on_disk(f))
    assert world.make() and world.github


@linux
def test_an_error_while_the_disk_is_written_is_not_swallowed(tmp_path, monkeypatch):
    class Lib:
        def syncfs(self, f):
            assert os.path.samestat(os.fstat(f), os.stat(tmp_path))
            ctypes.set_errno(5)
            return -1
    monkeypatch.setattr(uk.ctypes, "CDLL", lambda *a, **k: Lib())
    with pytest.raises(OSError, match="Input/output error"):
        uk.write(tmp_path / "x", b"1")


def gives_up(world, rounds=20):
    """The person waits for some rounds after the stick is back, and presses Ctrl and C."""
    real, count = uk.time.sleep, []

    def sleep(_):
        count.append(1)
        if len(count) > rounds:
            raise KeyboardInterrupt
        if len(count) < 3:                                                                                           # out, and in again
            real(_)
    world.mp.setattr(uk.time, "sleep", sleep)


@pytest.mark.parametrize("damage", [lambda f: (f / "keys.json").write_bytes(b""), lambda f: (f / "keys.json").write_bytes(b"\0" * 40), lambda f: (f / "keys.json").unlink(), lambda f: shutil.rmtree(f)])
def test_a_stick_that_comes_back_without_what_was_written_is_named_at_once(world, damage):
    """It was taken out without Safely Remove, or it only pretends to write. The program does not know it anymore, and used to wait for half an hour without a word."""
    world.damage = damage
    gives_up(world)
    assert uk.main(["make", "--out", str(world.tmp)]) == 1
    assert sum(t.startswith(f"  safe ({world.sticks[0]}) is open now, but what was just written is not on it. If that is the safe stick: stop with Ctrl and C") and "Safely Remove" in t for t in world.said) == 1
    assert any(f"Delete the folder {uk.FOLDER} on the safe stick. Delete it with Shift" in t for t in world.said) and not world.github


def test_a_stick_that_was_in_all_the_time_is_not_taken_for_the_one_that_is_out(world):
    world.make()
    new_stick(world, "third", "7")
    world.mp.setattr(uk.time, "sleep", lambda _, n=[]: (n.append(1), world.sticks[2].rename(world.tmp / "in the hand") if len(n) == 1 else None, (_ for _ in ()).throw(KeyboardInterrupt) if len(n) == 9 else None))
    assert uk.main(["copy", "--keys", str(world.sticks[1] / uk.FOLDER)]) == 1 and any("It is out" in t for t in world.said) and not any("is open now" in t for t in world.said)


def test_half_an_hour_is_the_end(world):
    now = [0.0]
    world.mp.setattr(uk.time, "monotonic", lambda: now[0])
    world.mp.setattr(uk.time, "sleep", lambda _: (now.__setitem__(0, now[0] + 100), world.sticks[0].rename(world.tmp / "in the hand") if world.sticks[0].exists() else None))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "did not come back with what was written on it within half an hour" in world.said[-1]


def test_a_changed_project_does_not_keep_the_last_copy_from_being_doubled(world):
    """Whoever has the GitHub login can put other keys there."""
    doc = world.make()
    new, real = new_stick(world, "third", "7"), world.answer
    world.pages[f"{uk.RAW}/dev/release/update-keys.json"] = json.dumps(doc | {"public": doc["public"] | {"main": doc["public"]["spare"]}}).encode()
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, world.sticks[2]))
    world.mp.setattr(builtins, "input", lambda q: "no" if "does no harm" in q else real(q))
    assert uk.main(["copy", "--keys", str(world.sticks[1] / uk.FOLDER)]) == 1 and "stopped, as asked" in world.said[-1] and not new.exists()
    world.mp.setattr(builtins, "input", real)
    assert uk.main(["copy", "--keys", str(world.sticks[1] / uk.FOLDER)]) == 0 and any("Delete nothing and throw nothing away" in t for t in world.said) and uk.Stick(new).kind == "working"


def test_a_copy_that_stops_says_what_to_do(world):
    world.make()
    new, real = new_stick(world, "third", "7"), world.answer
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, world.sticks[2]))
    world.mp.setattr(builtins, "input", lambda q: (_ for _ in ()).throw(EOFError) if "Passphrase of the NEW" in q else real(q))
    assert uk.main(["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]) == 1 and any("Delete the folder TGOS-update-keys on the NEW stick (third). Delete it with" in t and "keep both. Then start again" in t and "delete nothing yet" in t for t in world.said)
    world.mp.setattr(builtins, "input", real)
    world.choices, world.said[:] = [world.sticks[2]] * 2, []
    assert uk.main(["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]) == 1 and sum("never writes over keys" in t for t in world.said) == 2 and not any("Delete the folder" in t for t in world.said)


def test_a_file_on_a_stick_or_behind_a_link_did_not_come_back(world):
    one_stick(world)
    world.make("--one-stick")
    digest, since = hashlib.sha256(world.cloud).hexdigest(), uk.file_time()
    world.on_the_pc.unlink()
    file = world.download(world.cloud, "TGOS-safe-copy (1).zip")
    assert uk.downloaded(digest, since).name == "safe copy" and uk.downloaded(digest, uk.file_time()) is None
    world.disks[world.downloads] = "5"                                                                        # the folder for downloads is on a stick
    assert uk.downloaded(digest, since) is None
    del world.disks[world.downloads]
    file.rename(world.tmp / "elsewhere.zip")
    file.symlink_to(world.tmp / "elsewhere.zip")
    assert uk.downloaded(digest, since) is None


@linux
def test_a_changed_key_file_does_not_take_all_memory(tmp_path):
    """A key file says itself how much work opening it takes. This one asks scrypt for 2 GB, as somebody in the cloud drive could."""
    part = lambda tag, *inside: bytes([tag, len(b"".join(inside))]) + b"".join(inside)
    oid = lambda number: part(6, bytes.fromhex(number))
    scrypt = part(0x30, oid("2b06010401da47040b"), part(0x30, part(4, b"s" * 16), part(2, (1 << 21).to_bytes(3)), part(2, b"\x08"), part(2, b"\x01")))
    der = part(0x30, part(0x30, oid("2a864886f70d01050d"), part(0x30, scrypt, part(0x30, oid("60864801650304012a"), part(4, b"i" * 16)))), part(4, b"c" * 32))
    folder = tmp_path / "k"
    folder.mkdir()
    (folder / "main.key").write_text("-----BEGIN ENCRYPTED PRIVATE KEY-----\n" + base64.encodebytes(der).decode() + "-----END ENCRYPTED PRIVATE KEY-----\n")
    (folder / "keys.json").write_text(json.dumps({"stick": "safe", "id": "1", "public": dict.fromkeys(uk.SAFE, "")}))
    p = subprocess.run([shutil.which("python3"), "-I", "-c", f"""import importlib.util, pathlib, re
spec = importlib.util.spec_from_file_location("k", {str(REPO / "tools/update-keys.py")!r}); k = importlib.util.module_from_spec(spec); spec.loader.exec_module(k)
k.little_memory()
try: k.Stick(pathlib.Path({str(folder)!r})).open(b"x")
except k.Stop as e: print("refused", int(re.search(r"VmHWM:\\s+(\\d+) kB", pathlib.Path("/proc/self/status").read_text())[1]) < 1 << 20)"""], capture_output=True, text=True)      # not ru_maxrss: it starts with the memory of the program that started this one, and pytest may hold more than 1 GB
    assert p.stdout.strip() == "refused True", p.stderr


def sign(world, version="0.9.0", stick=1, digests=None, *more):
    digests = digests or {n: world.tested[version][n] for n in uk.IMAGES}
    return world.tool(stick, "sign", version, *(digests[n] for n in uk.IMAGES), "--out", str(world.tmp), *more)


def test_a_version_is_signed_for_its_own_pcs_and_for_all_before(world):
    public = world.make()["public"]
    digests = world.publish("0.9.0", public)
    assert sign(world) == 0, world.said[-1]
    doc = json.loads((world.tmp / "0.9.0.json").read_text())
    for name in uk.IMAGES:
        pairs = at.signatures(doc, name, digests[name])                                                               # GitHub's script takes it
        assert len(pairs) == 1 and uk.good(public["main"], *pairs[0])
        assert json.loads(pairs[0][0])["critical"]["identity"]["docker-reference"] == f"{NS}/{name}:0.9.0"
    assert doc["leaves_behind"] == [] and doc["github_signs_for"] == ["0.1.6", "0.1.10"] and "PRIVATE" not in json.dumps(doc)      # GitHub's job signs along for them (D-363)
    assert "PCs with 0.1.6, 0.1.10 do not know this stick's keys. For them GitHub's job signs along with TGOS_SIGNING_KEY" in world.said[-1]
    assert sign(world) == 0                                                                                          # the same images again are fine
    world.publish("0.9.0", public, change=lambda f: f.update({"etc/other": b"changed"}))
    assert sign(world) == 1 and "OTHER images as 0.9.0 before" in world.said[-1]


@pytest.mark.parametrize("change, says", [
    (lambda f: f.update({"etc/pki/containers/tgos-updates.pub": b"a thief's"}), "another key in /etc/pki/containers/tgos-updates.pub"),
    (lambda f: f.pop("etc/pki/containers/tgos-dev.pub"), "another key in /etc/pki/containers/tgos-dev.pub"),
    (lambda f: f.update({"usr/etc/pki/containers/tgos-updates.pub": b"a thief's"}), "do not belong there"), (lambda f: f.update({"etc/pki/.wh..wh..opq": b""}), "do not belong there"),
    (lambda f: f.update({"etc/containers/policy.json": f["etc/containers/policy.json"].replace(b"tgos-dev.pub", b"tgos-updates.pub")}), "rule for updates is not the one"),
    (lambda f: f.update({"usr/share/tgos/update-rules.json": b"{}"}), "rule for updates is not the one"),
    (lambda f: f.update({"etc/containers/policy.json": f["etc/containers/policy.json"].replace(b'"reject"', b'"insecureAcceptAnything"')}), "rule for updates is not the one"),
    (lambda f: [f.pop(k) for k in ("etc/containers/policy.json", "usr/share/tgos/update-rules.json")], "form that this program does not know|no rule for updates")])
def test_an_image_that_trusts_other_keys_is_not_signed(world, change, says):
    world.publish("0.9.0", world.make()["public"], change=change)
    world.asked.clear()
    assert sign(world) == 1 and re.search(says, world.said[-1]) and not world.asked and not (world.tmp / "0.9.0.json").exists()       # not even the passphrase was asked for


def test_what_else_stops_a_signature(world):
    public = world.make()["public"]
    digests = world.publish("0.9.0", public)
    world.asked.clear()
    assert sign(world, digests={"tgos": digests["tgos"], "tgos-nvidia": B}) == 1 and "you were told" in world.said[-1]      # GitHub names another digest than the release test
    near = digests["tgos-nvidia"][:-1] + ("0" if digests["tgos-nvidia"][-1] != "0" else "1")
    assert sign(world, digests={"tgos": digests["tgos"], "tgos-nvidia": near}) == 1 and "you were told" in world.said[-1]                            # 63 of 64 are the same
    for part in (12, 31, 63):                                                                                         # 12 characters are 48 bits: another image with the same ones is found in hours
        assert sign(world, digests={"tgos": digests["tgos"], "tgos-nvidia": digests["tgos-nvidia"][:7 + part]}) == 1 and "is not a whole digest" in world.said[-1]
    assert sign(world, "0.9.0", 1, None, "--with", "spare") == 1 and "no key spare" in world.said[-1]
    for some in (["0.1.6"], ["0.9.0"], ["0.1.6", "0.1.10", "0.9.0"]):
        assert sign(world, "0.9.0", 1, None, "--leave-behind", *some) == 1 and "does reach" in world.said[-1] and "GitHub's key alone reaches 0.1.6, 0.1.10: name exactly those" in world.said[-1]
    world.pages[next(u for u in world.pages if "/blobs/" in u and "-dev/" not in u)] = b"something else"
    assert sign(world) == 1 and "the registry sent something else" in world.said[-1]
    world.publish("0.9.0", public)
    layer = next(u for u, data in world.pages.items() if "/blobs/" in u and "-dev/" not in u and data[:2] == b"\x1f\x8b" and len(gzip.decompress(data)) > 1024)
    good, world.pages[layer] = world.pages[layer], gzip.compress(gzip.decompress(world.pages[layer]), 1) + gzip.compress(b"")
    assert sign(world) == 1 and "the registry sent something else" in world.said[-1]                                  # a layer that can be read and is another one
    world.pages[layer] = good
    world.mp.setattr(uk.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("no route to host")))
    assert sign(world) == 1 and "no route to host" in world.said[-1]
    world.mp.setattr(uk.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(http.client.IncompleteRead(b"")))
    assert sign(world) == 1 and "STOP: IncompleteRead" in world.said[-1]                                              # an answer that breaks off
    world.mp.setattr(uk.urllib.request, "urlopen", world.web)
    world.publish("0.9.0", public, label="0.9.1")
    assert sign(world) == 1 and "says that it is version 0.9.1" in world.said[-1]
    assert world.tool(1, "sign", "0.9.5", "a" * 64, "b" * 64) == 1 and "HTTP Error 404" in world.said[-1]
    assert not world.asked and not (world.tmp / "0.9.0.json").exists()
    world.publish("0.9.0", public)
    world.wrong = 3
    assert sign(world) == 1 and "three wrong tries" in world.said[-1] and not (world.tmp / "0.9.0.json").exists()
    assert sign(world, "0.9.0", 1, None, "--with", "main", "--leave-behind", "0.1.10", "0.1.6") == 0
    doc = json.loads((world.tmp / "0.9.0.json").read_text())
    assert doc["leaves_behind"] == ["0.1.6", "0.1.10"] and doc["github_signs_for"] == [] and "GitHub's job signs along" not in world.said[-1]      # GitHub's key is lost
    assert sign(world, "0.9.0", 0, None, "--with", "spare") == 0                                                     # the main key is lost: the safe stick
    doc = json.loads((world.tmp / "0.9.0.json").read_text())
    assert [x["key"] for x in doc["images"]["tgos"]["signatures"]] == ["spare"] and doc["github_signs_for"] == ["0.1.6", "0.1.10"]
    (world.sticks[1] / uk.FOLDER / "signed.json").write_text("")
    assert sign(world) == 1 and "cannot be read" in world.said[-1]


@pytest.mark.parametrize("ref", ["v0.9.0", "dev", "main"])
def test_a_new_stick_does_not_sign_other_images_under_a_signed_version(world, ref):
    """RL-60: the list of what was signed is on the stick that was lost."""
    world.publish("0.9.0", world.make()["public"])
    assert sign(world) == 0, world.said[-1]
    signed, url = (world.tmp / "0.9.0.json").read_bytes(), f"{uk.RAW}/{ref}/release/signatures/0.9.0.json"
    (world.tmp / "0.9.0.json").unlink()
    new, real = new_stick(world, "third", "7"), world.time_passes
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, world.sticks[2]))
    assert uk.main(["copy", "--keys", str(world.sticks[1] / uk.FOLDER)]) == 0 and not (new / "signed.json").exists(), world.said[-1]
    world.pages[url] = signed
    assert sign(world, stick=2) == 0, world.said[-1]                                                                  # the same images again are fine
    (new / "signed.json").unlink(), (world.tmp / "0.9.0.json").unlink()
    world.publish("0.9.0", json.loads((world.tmp / "update-keys.json").read_text())["public"], change=lambda f: f.update({"etc/other": b"changed"}))
    world.asked.clear()
    assert sign(world, stick=2) == 1 and "ANOTHER tgos 0.9.0 already" in world.said[-1] and ref in world.said[-1]
    for bad in (b"[]", b"{}", b"<html>", b'{"images": {"tgos": 1}}'):
        world.pages[url] = bad
        assert sign(world, stick=2) == 1 and "cannot be read as a file with signatures" in world.said[-1]
    world.mp.setattr(uk.urllib.request, "urlopen", lambda u, timeout=None: (_ for _ in ()).throw(urllib.error.HTTPError(u, 500, "broken", {}, None)) if u == url else world.web(u))
    assert sign(world, stick=2) == 1 and "500" in world.said[-1] and not world.asked and not (world.tmp / "0.9.0.json").exists() and not (new / "signed.json").exists()


def test_versions_that_no_key_reaches_have_to_be_named(world):
    """After a second change of keys: PCs that know neither this stick's keys nor GitHub's."""
    world.publish("0.9.0", world.make()["public"])
    world.tested["0.8.0"] = {"tgos": A, "tgos-nvidia": B, "keys": [base64.b64encode(uk.pem(uk.public_text(new_key()))).decode()]}
    world.pages[f"{uk.RAW}/v0.9.0/release/tested-images.json"] = json.dumps(world.tested).encode()
    assert sign(world) == 1 and "PCs with 0.8.0 would refuse this signature and get no update anymore. If that is meant: --leave-behind 0.8.0" in world.said[-1]
    assert sign(world, "0.9.0", 1, None, "--leave-behind", "0.8.0") == 0, world.said[-1]
    doc = json.loads((world.tmp / "0.9.0.json").read_text())
    assert doc["leaves_behind"] == ["0.8.0"] and doc["github_signs_for"] == ["0.1.6", "0.1.10"]


def test_a_version_with_the_first_keys_is_not_signed_by_hand(world):
    """A repair of 0.1.10 that comes before the change of keys: GitHub's key signs it. After the change no version may have them again."""
    public = world.make()["public"]
    first = {"main": uk.FIRST["first-main"], "spare": uk.FIRST["first-spare"]}
    world.publish("0.1.11", first)
    world.asked.clear()
    assert sign(world, "0.1.11") == 1 and "GitHub's job signs such a version by itself" in world.said[-1] and not world.asked and not (world.tmp / "0.1.11.json").exists()
    world.publish("0.9.1", first)
    world.tested["0.9.0"] = {"tgos": A, "tgos-nvidia": B, "keys": uk.as_recorded(public)}
    world.pages[f"{uk.RAW}/v0.9.1/release/tested-images.json"] = json.dumps(world.tested).encode()
    assert sign(world, "0.9.1") == 1 and "ships other keys than main, so its own PCs would refuse" in world.said[-1]


@pytest.mark.parametrize("name", ["etc//containers/policy.json", "./etc/./containers/policy.json", "x/../etc/containers/policy.json"])
def test_a_file_with_an_odd_name_or_behind_the_end_of_a_layer_is_seen(world, tmp_path, name):
    """skopeo and bootc unpack such a file as etc/containers/policy.json."""
    def tar(files, end=True):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w") as t:
            for n, data in files.items():
                info = tarfile.TarInfo(n)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return out.getvalue() if end else out.getvalue()[:1024 * len(files)]
    world.pages["https://ghcr.io/token?scope=repository:mattgrass2001-bit/tgos:pull"] = b'{"token": "t"}'

    def read(data):
        digest = "sha256:" + hashlib.sha256(data := gzip.compress(data)).hexdigest()
        world.pages[f"https://ghcr.io/v2/mattgrass2001-bit/tgos/blobs/{digest}"] = data
        return uk.Registry("tgos").files(digest, uk.OF_THE_RULE)
    assert read(tar({name: b"a thief's"})) == {"etc/containers/policy.json": b"a thief's"}
    hidden = bytearray(tar({name: b"a thief's"}))
    hidden[148:156] = b"garbage!"                                                                                     # a header that tarfile cannot read ends the archive for it
    with pytest.raises(uk.Stop, match="something behind its end"):
        read(tar({"etc/other": b"x"}, end=False) + bytes(hidden))


@pytest.mark.parametrize("where, disk", [("pci0000:00/usb3/3-2/host9/block/sdb/sdb1", "17"), ("pci0000:00/usb3/3-2/host9/block/sdb", "17"), ("pci0000:00/nvme/nvme0/nvme0n1/nvme0n1p3", None)])
def test_only_a_usb_disk_counts_as_a_stick(tmp_path, monkeypatch, where, disk):
    """The kernel's own folders: a file system is on a partition or on the whole disk, and the number belongs to the disk."""
    node = tmp_path / "devices" / where
    node.mkdir(parents=True)
    whole = node
    if where[-2:] in ("b1", "p3"):
        (node / "partition").write_text("1\n")
        whole = node.parent
    (whole / "diskseq").write_text("17\n")
    dev = os.stat(tmp_path).st_dev
    (tmp_path / "block").mkdir()
    (tmp_path / "block" / f"{os.major(dev)}:{os.minor(dev)}").symlink_to(node)
    monkeypatch.setattr(uk, "BLOCK", tmp_path / "block")
    assert uk.usb_disk(tmp_path) == disk


def test_check_says_whether_the_project_has_these_keys(world):
    doc = world.make()
    assert world.tool(0, "check") == 0 and "NOT compared" in world.said[-1]
    page = f"{uk.RAW}/dev/release/update-keys.json"
    world.pages[page] = json.dumps(doc).encode()
    assert world.tool(0, "check") == 0 and "the keys that the project has" in world.said[-1]
    world.pages[page] = json.dumps(doc | {"public": doc["public"] | {"spare": doc["public"]["main"]}}).encode()
    assert world.tool(0, "check") == 1 and "OTHER keys than this stick" in world.said[-1]
    assert "Delete nothing and throw nothing away" in world.said[-1] and "somebody" in world.said[-1] and "worth nothing" not in world.said[-1]       # a stolen login can cause this
    for other in (b"[]", b"{}", b"x"):
        world.pages[page] = other
        assert world.tool(0, "check") == 0 and "NOT compared" in world.said[-1] and "worth nothing" not in world.said[-1]
    for broken in (urllib.error.URLError("no route to host"), urllib.error.HTTPError(page, 503, "busy", {}, None), http.client.IncompleteRead(b"")):       # it says nothing about these keys
        world.mp.setattr(uk.urllib.request, "urlopen", lambda *a, broken=broken, **k: (_ for _ in ()).throw(broken))
        (world.sticks[0] / uk.FOLDER / "update-keys.json").unlink(missing_ok=True)
        assert world.tool(0, "check") == 0 and "NOT compared" in world.said[-1] and "Try it again later" in world.said[-1] and "worth nothing" not in world.said[-1]


def on_the_screen(sent: str, width: int) -> list[str]:
    """What a terminal of that WIDTH shows after SENT. A line that is exactly full goes on in the next one only with its next letter, as in xterm and Konsole."""
    rows, y, x = [""], 0, 0
    for part in re.findall(r"\x1b\[\?2004[hl]|\x1b\[\d*[A-Z]|.", sent, re.S):
        if part.startswith("\x1b[?"):                                                                                 # the window marks what is pasted from here on, or stops that. Nothing is shown
            continue
        if part.startswith("\x1b"):
            number, what = int(part[2:-1] or 0), part[-1]
            if what == "A":
                y, x = max(0, y - max(1, number)), min(x, width - 1)
            elif what in "JK":
                keep = 0 if number == 2 else x
                rows[y] = rows[y][:keep]
                rows[y + 1:] = [] if what == "J" and number == 0 else rows[y + 1:]
            else:
                raise AssertionError(part)
        elif part == "\r":
            x = 0
        elif part == "\n":
            y += 1
        else:
            if x == width:
                y, x = y + 1, 0
            rows += [""] * (y + 1 - len(rows))
            rows[y] = rows[y][:x].ljust(x) + part + rows[y][x + 1:]
            x += 1
        rows += [""] * (y + 1 - len(rows))
    return rows


def at_a_terminal(code: str, width: int, typing: list[tuple[str, bytes]]) -> tuple[int, str]:
    """Run CODE, which has the program as `uk`, on a real terminal. TYPING: what the person types, and what has to be on the screen before. Returns the result and everything that the terminal got."""
    code = f"""if True:
        import fcntl, importlib.util, sys, termios, time
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        spec = importlib.util.spec_from_file_location("uk", {str(REPO / 'tools/update-keys.py')!r})
        uk = importlib.util.module_from_spec(spec); spec.loader.exec_module(uk)
        print("before")
        """ + textwrap.indent(textwrap.dedent(code), " " * 8)
    ours, its = pty.openpty()
    fcntl.ioctl(its, termios.TIOCSWINSZ, struct.pack("4H", 24, width, 0, 0))
    p = subprocess.Popen([sys.executable, "-I", "-c", code], stdin=its, stdout=its, stderr=its, start_new_session=True, env={k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")})
    os.close(its)
    sent, typing, end = "", list(typing), time.monotonic() + 60
    while time.monotonic() < end:
        if select.select([ours], [], [], 0.3 if typing else 30)[0]:
            try:
                sent += os.read(ours, 4096).decode()
            except OSError:                                                                                          # it has ended
                break
        elif not typing:
            break
        elif typing[0][0] in sent:                                                                                   # it has asked, or shown what was typed, and waits
            os.write(ours, typing.pop(0)[1])
    os.close(ours)
    return p.wait(30), sent


@pytest.mark.parametrize("width, end", [(w, b"\n") for w in (200, 80, 40, 28, 27, 20)] + [(80, b"\x04" * 3), (40, b"\x04" * 3), (80, b"\x03"), (40, b"\x03")])
def test_a_passphrase_does_not_stay_on_the_screen(width, end):
    """On a real terminal, whatever its width is. END: Enter, Ctrl and D, Ctrl and C."""
    question = "Passphrase of the NEW working stick (KINGSTON), from the paper: "
    ended, sent = at_a_terminal(f"""
        try:
            print("got", len(uk.typed({question!r})))
        except KeyboardInterrupt:
            print("stopped")
        """, width, [("from the paper: ", b"7733-8844-9955-6622-5511"), ("5511", end)])
    assert ended == 0 and "7733-8844" in sent                                                                   # it was visible while it was typed
    shown = on_the_screen(sent, width)
    assert not any(part in line for line in shown for part in ("77", "88", "99", "66", "55")), shown
    assert shown[0] == "before" and re.search("stopped$" if end == b"\x03" else "got 2[34]$", "".join(shown)), shown


@pytest.mark.parametrize("width", [80, 40])
def test_a_passphrase_that_is_typed_too_early_does_not_stay_on_the_screen(width):
    """At a question that wants something else, and while the program only waits (for the stick, or for GitHub's image)."""
    question = "Press Enter when it is plugged in and open: "
    ended, sent = at_a_terminal(f"""
        print("answered", repr(uk.answer({question!r})), repr(uk.answer("Its number: ")))
        with uk.nothing_typed():
            print("waiting")
            time.sleep(1.5)
        print("next", repr(uk.typed("Passphrase: ")))
        """, width, [(question, b"7733-8844-9955-6622-5511"), ("5511", b"\n"), ("Its number: ", b" Yes \n"), ("waiting", b"AABB-CCDD\nEEFF"), ("  > ", b"right\n")])
    shown = on_the_screen(sent, width)
    assert ended == 0 and not re.search("77|88|99|66|55", "".join(shown)) and "That looked like a passphrase, so it is gone from the screen." in " ".join("".join(shown).split())
    assert "answered '' 'yes'" in "".join(shown) and not re.search("AABB|EEFF", sent) and shown[-2:] == ["next 'right'", ""], shown      # not even in what the terminal got


def test_without_gh_the_developer_key_is_shown_from_memory_and_then_forgotten(world):
    seen, real = [], world.program
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: (_ for _ in ()).throw(FileNotFoundError(2, "No such file", "gh")) if args[0] == "gh" else real(args, **kw))
    world.mp.setattr(uk, "in_memory", lambda: world.tmp / "home")

    def answer(question):
        if "when GitHub has it" in question:
            seen.extend((f, f.read_bytes(), f.stat().st_mode & 0o777) for f in (world.tmp / "home").iterdir() if f.is_file())
        return world.answer(question)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    (file, secret, mode), = seen
    phrase, closed = secret.split(b"\n", 1)
    assert mode == 0o600 and str(file) in "".join(world.said) and uk.open_cosign(uk.COSIGN.search(closed)[1], phrase) and not [f for f in (world.tmp / "home").rglob("*") if f.is_file()]


def test_nothing_is_changed_when_the_folder_for_the_public_halves_cannot_be_written(world):
    assert uk.main(["make", "--out", str(world.tmp / "a typing mistake")]) == 1 and "No such file" in world.said[-1] and not world.github and not world.papers


@pytest.mark.parametrize("first", [False, True])
def test_by_hand_without_an_answer_from_gh_takes_a_look_at_the_page(world, first):
    """gh is not signed in, or has a smaller token, or the network was away for a moment: then the time of an earlier key says nothing."""
    real, asked = world.program, []
    world.secrets["TGOS_DEV_SIGNING_KEY"] = "2026-12-20T10:00:00Z"
    answers = [False, False, first, first, first]                                                                     # at the start of `make`, before the key goes out, after each Enter, and at the end

    def program(args, **kw):
        if args[:3] == ["gh", "secret", "set"] or args[:3] == ["gh", "secret", "list"] and not answers.pop(0):
            return subprocess.CompletedProcess(args, 1, "" if kw.get("text") else b"", "HTTP 401" if kw.get("text") else b"HTTP 401")
        return real(args, **kw)

    def answer(question):
        if "Look at the page" in question:
            asked.append(question)
            return {1: "", 2: "no"}.get(len(asked), "yes")                                                            # Enter is no answer, and after a no there is another try
        return world.answer(question)
    world.mp.setattr(uk.subprocess, "run", program)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    assert len(asked) == 3 and not answers and not world.github and any("cannot see for sure" in t and "settings/secrets/actions" in t for t in world.said)


@pytest.mark.parametrize("text", ["", "[]", "{}", "[1]", '[{"name": "x"}]', "<html>"])
def test_what_gh_says_is_read_with_care(world, text):
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 0, text, ""))
    assert uk.on_github() == ({} if text in ("", "[]", "{}") else None)


def test_a_make_that_cannot_see_the_secrets_asks_first(world):
    world.mp.setattr(uk, "on_github", lambda: None)
    for question, says in (("Do you see the name TGOS_SIGNING_KEY", "do not add that secret yourself"), ("Is TGOS_DEV_SIGNING_KEY not in the list", "stopped, as asked")):
        world.mp.setattr(builtins, "input", lambda q: "no" if question in q else world.answer(q))
        assert uk.main(["make", "--out", str(world.tmp)]) == 1 and says in world.said[-1] and not world.papers
    assert any("and only look. Leave TGOS_SIGNING_KEY there exactly as it is" in t for t in world.said)


def test_by_hand_counts_only_when_github_has_a_new_secret(world):
    """RL-37: Enter alone is no proof, and a key from an earlier run is not this one."""
    real, asked = world.program, []
    world.secrets["TGOS_DEV_SIGNING_KEY"] = "2026-12-20T10:00:00Z"
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 1, b"", b"no permission") if args[:3] == ["gh", "secret", "set"] else real(args, **kw))

    def answer(question):
        if "when GitHub has it" in question:
            asked.append(question)
            assert not (world.tmp / "update-keys.json").exists()                                                      # a power loss here must not leave it
            world.secrets.pop("TGOS_DEV_SIGNING_KEY", None)
            world.secrets |= {1: {"TGOS_DEV_SIGNING_KEY": "2026-12-20T10:00:00Z"}, 2: {}, 3: {"TGOS_DEV_SIGNING_KEY": "2026-12-24T10:00:00Z"}}[len(asked)]
        return world.answer(question)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    assert len(asked) == 3 and [t for t in world.said if "does not have it yet" in t] == [
        "  GitHub does not have it yet: gh finds the one from 2026-12-20T10:00:00Z.", "  GitHub does not have it yet: gh finds no secret with that name."]


def test_public_halves_of_a_run_that_is_stopped_at_its_last_step_do_not_stay(world):
    real = os.replace
    world.mp.setattr(uk.os, "replace", lambda a, b: (real(a, b), (_ for _ in ()).throw(KeyboardInterrupt) if Path(b).name == "update-keys.json" else None))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and world.github and not list(world.tmp.glob("update-keys*")) and any("its new keys are worth nothing" in t for t in world.said)


@linux
@pytest.mark.filterwarnings("ignore:.*fork")
@pytest.mark.parametrize("where", ["Send it now with the program gh", "when GitHub has it", "Passphrase of the working stick", "when the upload is complete"])
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM])
def test_a_window_that_is_closed_leaves_nothing_behind(world, where, number):
    """RL-37: in a process of its own, because the signal would end this one. A closed window sends it more than once, and nothing can be printed anymore."""
    one_stick(world)
    real, program, memory = world.answer, world.program, world.tmp / "memory"
    memory.mkdir()
    world.mp.setattr(uk, "in_memory", lambda: memory)
    world.mp.setattr(uk, "end_like_ctrl_c", world.end_like_ctrl_c)
    world.mp.setattr(uk, "no_more_signals", world.no_more_signals)
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: (_ for _ in ()).throw(FileNotFoundError(2, "No such file", "gh")) if args[0] == "gh" else program(args, **kw))

    def answer(question):
        if where not in question:
            return real(question)
        (world.tmp / "there").write_text("\n".join(str(f) for d in (memory, world.downloads) for f in d.iterdir()))
        world.mp.setattr(uk, "say", lambda t="": (_ for _ in ()).throw(OSError(5, "Input/output error")))
        unlink = uk.os.unlink
        world.mp.setattr(uk.os, "unlink", lambda *a, **k: (os.kill(os.getpid(), number), unlink(*a, **k))[1])         # once more, in the middle of tidying up
        os.kill(os.getpid(), number)
        time.sleep(5)
        return ""
    world.mp.setattr(builtins, "input", answer)
    if not (child := os.fork()):
        try:
            os._exit(10 + uk.main(["make", "--one-stick", "--out", str(world.tmp)]))
        finally:
            os._exit(99)
    status = os.waitpid(child, 0)[1]
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 11, status
    assert not list(world.tmp.glob("update-keys*")) and not list(memory.iterdir()) and not [f for f in world.downloads.iterdir() if "upload" in where]
    assert ("developer-key" in (world.tmp / "there").read_text()) is ("GitHub has it" in where) and (uk.SAFE_FILE in (world.tmp / "there").read_text()) is ("Passphrase" not in where)


def test_a_second_make_does_not_replace_the_key_of_the_first(world):
    """RL-38: with the first one's public halves in the project, or only its developer key on GitHub."""
    page = f"{uk.RAW}/dev/release/update-keys.json"
    world.pages[page] = json.dumps(world.make()).encode()
    (world.tmp / "update-keys.json").rename(world.tmp / "moved away")
    for s in world.sticks:
        shutil.rmtree(s / uk.FOLDER)
    world.github.clear()
    untouched = lambda: not world.github and not any(list(s.iterdir()) for s in world.sticks) and not world.papers and not (world.tmp / "update-keys.json").exists()
    world.papers.clear()
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "the project has the keys of an earlier `make` already" in world.said[-1] and "copy --keys" in world.said[-1] and "Only if no version AND no developer build with those keys is out" in world.said[-1] and untouched()
    world.mp.setattr(uk.urllib.request, "urlopen", lambda u, timeout=None: (_ for _ in ()).throw(urllib.error.HTTPError(u, 503, "busy", {}, None)))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "try again later" in world.said[-1] and untouched()
    world.mp.setattr(uk.urllib.request, "urlopen", world.web)
    del world.pages[page]                                                                                             # the project does not have them yet
    world.mp.setattr(builtins, "input", lambda q: "no" if "Replace TGOS_DEV_SIGNING_KEY" in q else world.answer(q))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "stopped, as asked" in world.said[-1] and any(world.secrets["TGOS_DEV_SIGNING_KEY"] in t for t in world.said) and untouched()
    world.mp.setattr(builtins, "input", world.answer)
    world.choices = list(world.sticks)
    world.make()                                                                                                      # with the word that was asked for
    assert world.github


def test_a_stick_that_is_left_out_is_named(world):
    """RL-62: Btrfs has no disk of its own for the kernel, and an encrypted stick is seen as something else than USB."""
    odd = world.tmp / "my old stick"
    odd.mkdir()
    world.sticks.append(odd)
    world.disks[odd] = None
    world.make()
    assert any(t.startswith(f"  Not offered: my old stick ({odd}).") and "Btrfs" in t and "encrypted" in t for t in world.said) and not list(odd.iterdir())
    world.said.clear()
    world.sticks[:] = [odd]
    (world.tmp / "update-keys.json").unlink()
    world.asked[:] = [""] * 290                                                                                       # the person gives up after some tries
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and any(f"({odd})" in t for t in world.said) and any("There is no USB stick that is open" in t for t in world.said)


# --- what a second review tried at the terminal (E-947) -------------------------------------------------------------------------------------------------------------------------
def gone_from_here(world):
    """What a whole run of `make` leaves on the PC and on its sticks is lost."""
    for s in world.sticks:
        shutil.rmtree(s / uk.FOLDER)
    (world.tmp / "update-keys.json").unlink()
    world.papers.clear(), world.github.clear(), world.said.clear()
    world.choices = list(world.sticks)


@pytest.mark.parametrize("gh", [True, False])
def test_no_second_make_once_a_developer_build_has_the_keys_of_the_first(world, gh):
    """PCs trust them from then on. New ones would replace the last key that signs for those PCs, also when both copies are lost."""
    public = world.make()["public"]
    gone_from_here(world)
    if not gh:
        world.mp.setattr(uk, "on_github", lambda: None)
    world.publish("0.9.0", public, suffix="-dev")
    since = dict(world.secrets)
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "PCs trust the keys of an earlier `make` already" in world.said[-1] and "Leave TGOS_DEV_SIGNING_KEY on GitHub as it is" in world.said[-1]
    assert uk.GUIDE in world.said[-1] and not world.papers and not world.github and world.secrets == since and not any(list(s.iterdir()) for s in world.sticks)
    latest = "https://ghcr.io/v2/mattgrass2001-bit/tgos-dev/manifests/latest"
    for why in (urllib.error.HTTPError(latest, 503, "busy", {}, None), http.client.IncompleteRead(b"")):               # no answer is no "no"
        world.mp.setattr(uk.urllib.request, "urlopen", lambda u, timeout=None, why=why: (_ for _ in ()).throw(why) if getattr(u, "full_url", u) == latest else world.web(u, timeout=timeout))
        assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "the newest developer build cannot be read" in world.said[-1] and not world.papers


def test_a_first_make_does_not_need_the_developer_build(world):
    world.pages = {}
    world.make()


@pytest.mark.parametrize("at_the_end, key, says", [(True, None, "STOP HERE: TGOS_SIGNING_KEY on GitHub is gone"), (True, "2099-01-01T00:00:00Z", "STOP HERE: TGOS_SIGNING_KEY on GitHub is another one"),
                                                   (True, "2026-12-09T03:47:00Z", None), (False, None, "One last look"), (False, "2026-12-09T03:47:00Z", "One last look")])
def test_the_last_look_also_when_gh_could_not_tell_at_the_start(world, at_the_end, key, says):
    real, sent = world.program, []

    def program(args, **kw):
        if args[0] == "gh" and not (at_the_end and sent):
            raise FileNotFoundError(2, "No such file", "gh")
        return real(args, **kw)

    def answer(question):
        if "does the list there have TGOS_DEV_SIGNING_KEY" in question:
            sent.append(world.secrets.pop("TGOS_SIGNING_KEY"))
            world.secrets |= {"TGOS_SIGNING_KEY": key} if key else {}
        return world.answer(question)
    world.mp.setattr(uk.subprocess, "run", program)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    looks = [t for t in world.said if "STOP HERE" in t or "One last look" in t]
    assert len(looks) == (says is not None) and all(says in t and t is world.said[-1] for t in looks)
    assert not looks or "STOP HERE" in looks[0] or "not updated today" in looks[0]


def test_only_a_no_means_that_github_lost_the_first_key(world):
    world.mp.setattr(uk, "on_github", lambda: None)
    said = ["", "ja", "yes, TGOS_SIGNING_KEY", "TGOS_SIGNING_KEY", "y"]
    world.mp.setattr(builtins, "input", lambda q: said.pop(0) if "Do you see the name TGOS_SIGNING_KEY" in q else world.answer(q))
    world.make()
    assert not said and sum("Please type yes or no" in t for t in world.said) == 4
    (world.tmp / "update-keys.json").unlink()
    said[:] = ["n"]
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "GitHub does not have the secret TGOS_SIGNING_KEY" in world.said[-1]


def test_another_secret_on_github_is_not_the_first_key(world):
    world.secrets = {"TGOS_DEV_SIGNING_KEY": "2026-12-20T10:00:00Z"}
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "GitHub does not have the secret TGOS_SIGNING_KEY" in world.said[-1] and not world.papers


def test_slips_at_the_passphrase_do_not_end_a_run(world):
    world.wrong = 7
    world.make()
    assert sum("That is not it. Look at the word" in t for t in world.said) == 7 and not any("three wrong tries" in t for t in world.said)


@pytest.mark.parametrize("paper", ["first paper", "second paper", "from the paper"])
def test_one_wrong_letter_on_a_paper_is_told(world, paper):
    one_stick(world)
    slips = []

    def answer(question):
        got = world.answer(question)
        if "Type it from the" in question and paper in question and not slips:
            slips.append(got)
            return got[:-1] + ("0" if got[-1] != "0" else "1")
        return got
    world.mp.setattr(builtins, "input", answer)
    world.make("--one-stick")
    assert [t for t in world.said if "That is not it. It was:" in t] == [f"  That is not it. It was:   {slips[0]}   Correct the paper."]


def test_too_many_enters_are_no_answer_to_the_next_question():
    """Held down at "Press Enter when it is downloaded": the next question is the passphrase."""
    ended, sent = at_a_terminal("""
        uk.answer("Press Enter: ")
        time.sleep(1.5)
        print("got", repr(uk.typed("Passphrase: ")))
        """, 80, [("Press Enter: ", b"\n\n\n\n"), ("  > ", b"right\n")])
    assert ended == 0 and "got 'right'" in "".join(on_the_screen(sent, 80)) and sent.count("Passphrase: ") == 1


@pytest.mark.parametrize("width", [200, 40])
def test_a_pasted_passphrase_shows_nothing_about_the_paper(width):
    """The window puts marks around what is pasted, if a program asks for them."""
    ended, sent = at_a_terminal("""
        print("got", repr(uk.typed("Type it from the paper: ")))
        """, width, [("  > ", b"\x1b[200~7733-8844-9955-6622-5511\x1b[201~"), ("201~", b"\n"), ("That was pasted", b"7733-typed\n")])
    shown = "".join(on_the_screen(sent, width))
    assert ended == 0 and shown.count("That was pasted.") == 1 and shown.endswith("got '7733-typed'") and "8844" not in shown and "~" not in shown, shown
    assert sent.count("\x1b[?2004h") == sent.count("\x1b[?2004l") == 2 and sent.rindex("\x1b[?2004l") > sent.rindex("\x1b[?2004h")
    assert "only typing shows that the paper is right" in (REPO / "tools/update-keys.py").read_text()                  # and it says so before


def test_a_stick_says_whether_its_run_got_to_the_end(world):
    stick = one_stick(world)
    real = world.answer
    world.mp.setattr(builtins, "input", lambda q: (_ for _ in ()).throw(EOFError) if "Send it now" in q else real(q))
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and not (stick / "update-keys.json").exists()
    world.said.clear()
    world.mp.setattr(builtins, "input", real)
    assert world.tool(0, "check") == 0 and sum("does not say whether the `make` that its keys come from got to its end" in t and "If that run never said Done" in t for t in world.said) == 1
    shutil.rmtree(stick)
    world.choices = list(world.sticks)
    doc = world.make("--one-stick")
    assert nk.proven(json.loads((stick / "update-keys.json").read_text()), uk) == doc["public"]
    world.said.clear()
    assert world.tool(0, "check") == 0 and sum(f"got to its end. The file that the project needs from it is {stick / 'update-keys.json'}" in t for t in world.said) == 1
    world.said.clear()
    new = new_stick(world, "third", "7")
    world.mp.setattr(uk.time, "sleep", lambda _: out_and_in(world, world.sticks[-1]))
    assert world.tool(0, "copy") == 0 and (new / "update-keys.json").read_bytes() == (stick / "update-keys.json").read_bytes(), world.said[-1]


@pytest.mark.parametrize("why", [FileNotFoundError(2, "No such file"), KeyboardInterrupt()])
@pytest.mark.parametrize("where", ["the PC", "the sticks"])
def test_nothing_after_the_last_step_makes_the_keys_worth_nothing(world, where, why):
    """A stick that is out already, or a slow one and Ctrl and C, or the window closed: GitHub has the key, and the run is at its end."""
    real, disk, tried = uk.write, uk.on_disk, []

    def fails():
        tried.append(1)
        raise why
    if where == "the PC":
        world.mp.setattr(uk, "on_disk", lambda folder: fails() if folder == world.tmp and (folder / "update-keys.json").exists() else disk(folder))
    else:
        world.mp.setattr(uk, "write", lambda f, d: fails() if f.name == "update-keys.json" and f.parent.name == uk.FOLDER else real(f, d))
    world.make()
    assert len(tried) == (1 if where == "the PC" else 2) and "Done." in world.said[-1] and not any("worth nothing. Delete" in t for t in world.said)


def test_the_stick_gets_the_program_that_was_started(world):
    program = (REPO / "tools/update-keys.py").read_bytes()
    world.mp.setattr(uk, "__file__", str(world.tmp / "another version, or gone"))
    world.make()
    assert all((s / uk.FOLDER / "update-keys.py").read_bytes() == program for s in world.sticks)


@pytest.mark.parametrize("data", [b"", b"another program"])
def test_a_program_that_comes_back_otherwise_is_noticed(world, data):
    """An empty one would "sign" without a word."""
    world.damage = lambda folder: (folder / "update-keys.py").write_bytes(data)
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "the program on the safe stick did not come back as it was written" in world.said[-1] and not any("stick is good" in t for t in world.said)


def test_a_gh_that_hangs_is_left_alone(world):
    real, limits = world.program, []

    def program(args, **kw):
        if args[0] == "gh":
            limits.append(kw.get("timeout"))
            if args[2] == "set":
                raise subprocess.TimeoutExpired(args, 60)
        return real(args, **kw)

    def answer(question):
        if "when GitHub has it" in question:
            world.secrets["TGOS_DEV_SIGNING_KEY"] = "2026-12-29T10:00:00Z"
        return world.answer(question)
    world.mp.setattr(uk.subprocess, "run", program)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    assert set(limits) == {60} and any("gh gives no answer" in t for t in world.said) and any("By hand:" in t for t in world.said)


@pytest.mark.parametrize("why", [KeyboardInterrupt(), subprocess.TimeoutExpired("gh", 60)])
def test_a_stop_at_the_last_look_does_not_sound_like_a_run_that_failed(world, why):
    real = world.program
    world.mp.setattr(uk.subprocess, "run", lambda args, **kw: (_ for _ in ()).throw(why) if args[:3] == ["gh", "secret", "list"] and world.github else real(args, **kw))
    world.make()
    assert "One last look" in world.said[-1] and "Keep every copy" in world.said[-1] and not any("STOP" in t or "worth nothing" in t.replace("worth nothing, and nobody", "") for t in world.said)


def test_a_stick_that_goes_between_the_list_and_its_number_is_asked_for_again(world):
    real, out = world.answer, []

    def answer(question):
        if "Its number" in question and not out:
            number = real(question)
            out.append(world.sticks[0].rename(world.tmp / "in the hand"))
            return number
        if "Press Enter when it is plugged in and open" in question and len(out) == 1:
            out.append(out[0].rename(world.sticks[0]))
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.choices.insert(0, world.sticks[0])
    world.make()
    assert any("A stick does not answer (No such file or directory). Plug it in again." in t for t in world.said) and sum("Type it from" in q for q in world.asked) == 2


def test_the_only_stick_whose_paper_is_lost_can_be_made_again(world):
    stick = one_stick(world)
    world.make("--one-stick")
    old, real = world.papers["working"], world.answer
    world.choices = [world.sticks[0]] * 2

    def answer(question):
        if "Press Enter when it is plugged in and open" in question and any("the stick whose paper is lost" in t for t in world.said):
            shutil.rmtree(stick, ignore_errors=True)                                                                  # with the program in it, which may be the one that runs
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.mp.setattr(uk, "__file__", str(world.tmp / "gone with the folder"))
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 0, world.said[-1]
    assert old != world.papers["working"] and set(uk.Stick(stick).open(uk.as_written(world.papers["working"]))) == {"main"}
    world.said.clear()
    assert uk.main(["make", "--out", str(world.tmp / "home")]) == 1 and not any("whose paper is lost" in t for t in world.said)       # `make` never says that


@pytest.mark.parametrize("line, there, folder", [('XDG_DOWNLOAD_DIR="$HOME/Téléchargements"', "Téléchargements", "Téléchargements"), ('XDG_DOWNLOAD_DIR="$HOME/"', None, "Downloads"), ("", None, "Downloads"),
                                                 ('XDG_DOWNLOAD_DIR="$HOME/not there"', None, "Downloads"), ('#XDG_DOWNLOAD_DIR="$HOME/no"', "no", "Downloads"), ('XDG_DOWNLOAD_DIR="relative"', "relative", "Downloads")])
def test_the_folder_for_downloads_has_the_name_that_the_desktop_gave_it(world, line, there, folder):
    home = world.tmp / "home"
    (home / ".config").mkdir()
    (home / ".config/user-dirs.dirs").write_text(f'XDG_DESKTOP_DIR="$HOME/Bureau"\n{line}\n')
    if there:
        (home / there).mkdir()
    assert uk.downloads() == home / folder
    world.downloads.rmdir()
    assert uk.downloads() == (home / folder if folder != "Downloads" else home)


def test_two_makes_in_two_windows(world):
    """Each deletes the unfinished file of the other, and a run that is stopped would take the finished file of a later one with it."""
    real, second = world.answer, []

    def answer(question):
        if ("Send it now" in question or "Press Enter when it is on paper" in question) and len(second) < 2:
            before = list(world.said)
            second.append(uk.main(["make", "--out", str(world.tmp)]))
            assert "another `make` is running, in another window" in world.said[-1]
            world.said[:] = before
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.make()
    assert second == [1, 1] and len(world.github) == 1


def test_a_stick_from_the_unpacked_file_asks_for_the_file_too(world):
    lost = one_stick(world)
    world.make("--one-stick")
    shutil.rmtree(lost)
    world.sticks.clear()
    with zipfile.ZipFile(io.BytesIO(world.cloud)) as z:
        z.extractall(world.tmp / "unpacked")
    new = new_stick(world, "safe", "5")
    assert uk.main(["copy", "--keys", str(world.tmp / "unpacked" / uk.FOLDER)]) == 0, world.said[-1]
    assert uk.Stick(new).about["safe_file"] == ""
    world.said.clear()
    assert world.tool(0, "check") == 0 and any("Now the safe copy" in t for t in world.said)


def test_a_key_file_under_the_name_of_another_is_noticed(world):
    world.publish("0.9.0", world.make()["public"])
    folder = world.sticks[0] / uk.FOLDER
    (folder / "spare.key").write_bytes((folder / "main.key").read_bytes())
    assert world.tool(0, "check") == 1 and "three wrong tries" in world.said[-1] and any("the file spare.key is another key than it should be" in t for t in world.said)
    assert sign(world, "0.9.0", 0, None, "--with", "spare") == 1 and not (world.tmp / "0.9.0.json").exists()


def test_a_version_is_noted_on_the_stick_before_its_signature_is_written(world):
    world.publish("0.9.0", world.make()["public"])
    real = uk.write
    world.mp.setattr(uk, "write", lambda f, d: (_ for _ in ()).throw(OSError(28, "No space left on device")) if f.name == "0.9.0.json" else real(f, d))
    assert sign(world) == 1 and json.loads((world.sticks[1] / uk.FOLDER / "signed.json").read_text()) == {"0.9.0": {n: world.tested["0.9.0"][n] for n in uk.IMAGES}}


def test_a_key_in_the_last_layer_of_an_image_is_seen(world):
    """The layer that is written last counts on a PC, also when it has nothing but a key."""
    public = world.make()["public"]
    world.publish("0.9.0", public)
    repo = "https://ghcr.io/v2/mattgrass2001-bit/tgos"
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w") as tar:
        info = tarfile.TarInfo("etc/pki/containers/tgos-updates.pub")
        info.size = 7
        tar.addfile(info, io.BytesIO(b"a thief"))
    data = gzip.compress(layer.getvalue(), mtime=0)
    digest = lambda b: "sha256:" + hashlib.sha256(b).hexdigest()
    manifest = json.loads(world.pages[f"{repo}/manifests/{world.tested['0.9.0']['tgos']}"])
    manifest["layers"].append({"mediaType": "x.tar+gzip", "digest": digest(data), "size": len(data)})
    text = json.dumps(manifest).encode()
    world.pages |= {f"{repo}/blobs/{digest(data)}": data, f"{repo}/manifests/{digest(text)}": text}
    world.tested["0.9.0"]["tgos"] = digest(text)
    world.pages[f"{uk.RAW}/v0.9.0/release/tested-images.json"] = json.dumps(world.tested).encode()
    assert sign(world) == 1 and "another key in /etc/pki/containers/tgos-updates.pub" in world.said[-1]


def test_a_copy_that_was_in_the_folder_all_the_time_did_not_come_back(world):
    """Laid there by the person before the PC's own file was deleted."""
    one_stick(world)
    real, asked = world.answer, []

    def answer(question):
        if "Press Enter when the upload is complete" in question:
            got = real(question)
            world.download(world.cloud, "TGOS-safe-copy (kept).zip")
            return got
        if "Press Enter when it is downloaded" in question:
            asked.append(question)
            if len(asked) == 1:
                return ""
        return real(question)
    world.mp.setattr(builtins, "input", answer)
    world.make("--one-stick")
    assert len(asked) == 2 and sum("There is no new file" in t for t in world.said) == 1


def test_the_guide_names_every_way_on():
    guide = (REPO / "docs/update-keys.md").read_text()
    make, table = guide.split("## Once: make the keys")[1].split("\n## ")[0], guide.split("## When something goes wrong")[1].split("\n## ")[0]
    assert "no version and no developer build" in make and "TGOS_DEV_SIGNING_KEY` is missing on GitHub, or signs nothing" in table and "do not run `make`" in table and "paper \"working\" is lost" in table
    crossing = next(line for line in guide.splitlines() if "ujust tgos-updates dev" in line and "tgos-dev:gCOMMIT" in line)
    assert "0.1.7" in crossing


@pytest.mark.parametrize("record, last", [("github-scripts.txt", r"RESULT: PASS \((\d+) facts\)"), ("planted-faults.txt", r"(\d+) of \1 faults were noticed")])
def test_the_record_has_the_counts_of_its_outputs(record, last):
    count = re.findall(last, (REPO / "evidence/update-keys/out" / record).read_text())[-1]
    for text in ((REPO / "evidence/update-keys/README.md").read_text(), next(line for line in (REPO / "DEVELOPMENT.md").read_text().splitlines() if line.startswith("| E-706 |"))):
        assert f"{count} of {count}" in text


@linux
def test_a_crash_writes_no_key_to_the_disk():
    p = subprocess.run([shutil.which("python3"), "-I", "-c", f"""import importlib.util, resource, ctypes
spec = importlib.util.spec_from_file_location("k", {str(REPO / "tools/update-keys.py")!r}); k = importlib.util.module_from_spec(spec); spec.loader.exec_module(k)
k.no_core_dump(); print(resource.getrlimit(resource.RLIMIT_CORE), ctypes.CDLL(None).prctl(3, 0, 0, 0, 0))"""], capture_output=True, text=True)
    assert p.stdout.strip() == "(0, 0) 0", p.stderr


def test_only_a_person_at_a_terminal(world, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "only by a person at a terminal" in world.said[-1] and not world.asked
    p = subprocess.Popen([shutil.which("python3"), "-I", str(REPO / "tools/update-keys.py"), "check", "--keys", str(world.tmp)], stdin=-1, stdout=-1, text=True)
    assert "only by a person at a terminal" in p.communicate("yes\n")[0] and p.returncode == 1


# --- what is in the repository -------------------------------------------------------------------------------------------------------------------------------------------------
def test_new_keys_go_into_the_source_only_with_a_proof(tmp_path, monkeypatch, capsys):
    keys = {n: new_key() for n in nk.FILES}
    public = {n: uk.public_text(k) for n, k in keys.items()}
    doc = {"public": public, "proofs": {n: uk.sign(k, (uk.PROOF % public[n]).encode()) for n, k in keys.items()}}
    for f in ("data/update-source.json", "tools/switch-from-bazzite.py"):
        (tmp_path / f).parent.mkdir(exist_ok=True)
        shutil.copy(REPO / f, tmp_path / f)
    (tmp_path / "image/files/etc/pki/containers").mkdir(parents=True)
    (tmp_path / "release").mkdir()
    (tmp_path / "src/tgos").mkdir(parents=True)
    (tmp_path / "src/tgos/__init__.py").write_text('__version__ = "0.1.10"')
    (tmp_path / "release/tested-images.json").write_text('{"0.1.10": {}}')
    write = lambda d: (tmp_path / "release/update-keys.json").write_text(json.dumps(d))
    write(doc | {"proofs": doc["proofs"] | {"spare": doc["proofs"]["main"]}})
    with pytest.raises(SystemExit, match="no good proof .*'spare'"):
        nk.main([], tmp_path)
    write(doc | {"public": public | {"spare": public["main"]}, "proofs": doc["proofs"] | {"spare": doc["proofs"]["main"]}})
    with pytest.raises(SystemExit, match="not all different"):
        nk.main([], tmp_path)
    assert not list((tmp_path / "image/files/etc/pki/containers").iterdir())
    write(doc)
    with pytest.raises(SystemExit, match="0.1.10 are tested and recorded"):
        nk.main([], tmp_path)
    (tmp_path / "src/tgos/__init__.py").write_text('__version__ = "0.9.0"')
    assert nk.main(["--check"], tmp_path) == 1 and nk.main([], tmp_path) == 0 and nk.main(["--check"], tmp_path) == 0
    src = us.load_source(tmp_path / "data/update-source.json")
    rules, files = uk.expected_rules(public)                                                                         # what `sign` looks for in the image is what the build writes
    assert us.rules_for(src) == rules and all((tmp_path / "image/files" / f).read_bytes() == data for f, data in files.items())
    monkeypatch.setattr(uk.sys, "dont_write_bytecode", True)
    switch = module("switch", tmp_path / "tools/switch-from-bazzite.py")
    assert switch.KEYS == {"/" + f: data.decode() for f, data in files.items() if "dev" not in f}
    assert (tmp_path / "data/update-source.json").read_text().startswith((REPO / "data/update-source.json").read_text()[:200])


def test_every_key_that_the_image_ships_exists_on_the_sticks():
    """A PC whose keys have no private half never gets an update again. The first two keys have signed versions; every later one needs its proof."""
    shipped = {n: (FILES / uk.PKI / f).read_bytes() if (FILES / uk.PKI / f).exists() else None for n, f in nk.FILES.items()}
    first = {"main": uk.pem(uk.FIRST["first-main"]), "spare": uk.pem(uk.FIRST["first-spare"]), "developer": None}
    assert shipped == first and not SRC["dev"].get("keys") or nk.main(["--check"]) == 0
    assert {f.name for f in (FILES / uk.PKI).iterdir() if "tgos" in f.name} <= set(nk.FILES.values())


def test_the_signatures_in_the_repository_are_good_for_every_pc(tmp_path):
    def judge(repo):
        tested = json.loads((repo / "release/tested-images.json").read_text())
        for f in sorted((repo / "release/signatures").glob("*.json")):
            doc, version = json.loads(f.read_text()), f.stem
            assert doc["version"] == version, f
            if version not in tested:       # step 3 of "Publishing a version" (docs/build-and-test.md) puts this file on `dev`, and the version's entry in the list comes there with the tag, in step 8
                continue
            for name in ti.NAMES:
                made = at.signatures(doc, name, tested[version][name])
                for versions, keys in ti.pcs(tested, version):
                    public = ["".join(base64.b64decode(k).decode().splitlines()[1:3]) for k in keys]
                    assert any(uk.good(p, text, s) for p in public for text, s in made) or set(versions) <= {*doc["leaves_behind"], *doc["github_signs_for"]}, (f, name, versions)
    judge(REPO)
    (tmp_path / "release/signatures").mkdir(parents=True)
    listed = {v: {"tgos": A, "tgos-nvidia": A, "keys": [base64.b64encode(uk.pem(uk.FIRST["first-main"])).decode()]} for v in ("0.1.10", "0.9.0")}
    file = lambda version: (tmp_path / f"release/signatures/{version}.json").write_text(json.dumps(signed_by_hand(version, leaves_behind=[], github_signs_for=[])))
    file("0.9.0")
    (tmp_path / "release/tested-images.json").write_text(json.dumps({"0.1.10": listed["0.1.10"]}))
    judge(tmp_path)                                                                                                 # between step 3 and step 8
    (tmp_path / "release/tested-images.json").write_text(json.dumps(listed))
    with pytest.raises(AssertionError, match=r"0\.9\.0\.json"):                                                     # from step 8 on a wrong signature is found
        judge(tmp_path)
