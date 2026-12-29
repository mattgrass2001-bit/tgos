"""The private keys that sign the updates are neither on GitHub nor on a PC (D-360): the tool for the two USB sticks, the key that counts only for the developer builds, and the scripts on
GitHub that publish what was signed by hand. Every key here is made for the test. That the real skopeo and bootc judge the same way: evidence/update-keys/ and lab/github-scripts-test.sh."""
from __future__ import annotations

import base64
import builtins
import fcntl
import gzip
import hashlib
import io
import json
import os
import pty
import re
import select
import shutil
import struct
import subprocess
import sys
import tarfile
import termios
import threading
import time
import urllib.error
import zipfile
from pathlib import Path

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
    return in_container(tmp_path, "sign-in-container.sh", doc, **({"SIGNING_KEY": "a passphrase\na key\n", "RUN": "77", "VER": "0.9.0",
                                                                    "PCS": '[[["0.9.0"], ["now"]], [["0.1.10", "0.1.9"], ["before"]]]'} | env))


@linux
def test_signatures_made_by_hand_are_published_without_any_key(tmp_path):
    r, log = by_hand(tmp_path, signed_by_hand())
    assert r.returncode == 0, r.stderr
    assert not [c for c in log if "--sign-by" in c] and not (tmp_path / "keys/private").exists() and "the secret" not in r.stdout
    copies = [re.sub(r"dir:\S+", "dir", c.split("--quiet ", 1)[1]) for c in log if c.startswith("copy")]
    lists = f"sha256-{'a' * 64}.sig"
    assert copies == [c for n in ti.NAMES for c in (f"dir docker://ghcr.io/somebody/{n}:{lists}", f"docker://ghcr.io/somebody/{n}@{A} docker://ghcr.io/somebody/{n}:0.9.0")]    # signatures first
    assert [re.search(r'"keyDatas":\["(\w+)', c)[1] for c in log if "--policy" in c] == ["now", "before", "eAo"] * 2                  # judged as every PC judges it
    for n in ti.NAMES:
        manifest = json.loads((tmp_path / f"pushed-{n}/manifest.json").read_text())
        assert [layer["annotations"][at.NOTE] for layer in manifest["layers"]] == [s["signature"] for s in signed_by_hand()["images"][n]["signatures"]]


@linux
@pytest.mark.parametrize("doc, env, says", [(signed_by_hand(digest=B), {}, "sign again"), (signed_by_hand(), {"UPLOADED": B}, "not the tested one"),
                                            (signed_by_hand(), {"REFUSED": '"keyDatas":["before'}, "refused by every PC that runs 0.1.10, 0.1.9"),
                                            (signed_by_hand(leaves_behind=["0.1.9"]), {"REFUSED": '"keyDatas":["before'}, "refused by every PC that runs 0.1.10, 0.1.9"),
                                            (signed_by_hand(leaves_behind=["0.9.0", "0.1.10", "0.1.9"]), {"WRONG_KEY_RC": "0"}, "the check does not work")])
def test_signatures_by_hand_that_do_not_fit_stop_the_step(tmp_path, doc, env, says):
    r, log = by_hand(tmp_path, doc, **env)
    assert r.returncode != 0 and says in r.stdout + r.stderr


@linux
def test_versions_that_are_left_behind_on_purpose_are_a_warning(tmp_path):
    r, _ = by_hand(tmp_path, signed_by_hand(leaves_behind=["0.1.9", "0.1.10"]), REFUSED='"keyDatas":["before')
    assert r.returncode == 0 and r.stdout.count("::warning::") == 2 and "0.1.10, 0.1.9, as its signatures file says on purpose" in r.stdout
    r, _ = by_hand(tmp_path / "again", signed_by_hand(leaves_behind=["0.9.0", "0.1.9", "0.1.10"]), REFUSED='"keyDatas":["now')
    assert r.returncode == 1 and "refused by every PC that runs 0.9.0" in r.stderr                                    # its own PCs are never left behind


@linux
def test_stable_names_every_pc_that_it_cuts_off(tmp_path):
    keys = json.dumps({"0.1.9": ["before"], "0.1.10": ["before"], "0.9.0": ["now"], "0.9.1": ["now"]})
    r, log = stable(tmp_path, NOW_STABLE="0.9.0", VERSION="0.9.1", KEYS=keys, REFUSED='"keyDatas":["before')
    assert r.returncode == 0 and r.stdout.count("::warning::PCs with 0.1.10 refuse tgos") == 2 and r.stdout.count("::warning::") == 2
    r, log = stable(tmp_path / "again", NOW_STABLE="0.9.0", VERSION="0.9.1", KEYS=keys)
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


@linux
def test_a_developer_build_is_signed_with_both_keys_before_latest_moves(tmp_path):
    r, log = in_container(tmp_path, "dev-in-container.sh", DEV_SIGNING_KEY="one\ndeveloper key\n", SIGNING_KEY="two\nold key\n", RUN="77", COMMIT="g0123abc", KEYS_NOW='["now"]')
    assert r.returncode == 0, r.stderr
    copies = [(m[1] if (m := re.search(r"key \S*/(\w+)\.private", c)) else "", c.rsplit(":", 1)[1]) for c in log if c.startswith("copy")]
    assert copies == [("DEV_SIGNING_KEY", "g0123abc"), ("SIGNING_KEY", "g0123abc"), ("", "latest")] * 2
    assert (tmp_path / "keys/DEV_SIGNING_KEY.pass").read_text() == "one" and (tmp_path / "keys/SIGNING_KEY.private").read_text() == "old key\n\n"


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
    (bin_ / "git").write_text('#!/usr/bin/env bash\n[[ "$1" != ls-remote ]] || { printf "%s\\trefs/heads/dev\\n" "$SHA"; exit 0; }\n[[ "$3" == fetch ]] && { echo "${@: -1}" >"$SEEN.branch"; exit 0; }\n[[ "$3" == show ]] && { f="$BRANCHES/$(sed "s,.*/,," "$SEEN.branch")"; [[ -f "$f" ]] && cat "$f"; exit; }\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    seen = tmp_path / "seen"
    e = {"PATH": f"{bin_}:{os.environ['PATH']}", "SEEN": str(seen), "BRANCHES": str(tmp_path / "branches"), "OWNER": "somebody", "RUN": "7", "TOKEN": "t", "TMPDIR": str(tmp_path),
         "GITHUB_STEP_SUMMARY": str(tmp_path / "summary")} | env
    r = subprocess.run(["bash", str(repo / ".github/scripts" / script)], env=e, capture_output=True, text=True)
    return r, seen.read_text().splitlines() if seen.exists() else None


SAME, OTHER = ({"release/tested-images.json": json.dumps({"0.1.10": {"tgos": A, "tgos-nvidia": A, "keys": ["old"]}, "0.9.0": {"tgos": A, "tgos-nvidia": A, "keys": [k]}})} for k in ("old", "new"))
BY_HAND = "release/signatures/0.9.0.json"


@linux
@pytest.mark.parametrize("files, branch, secret, how", [
    (SAME, None, "s", "secret"), (OTHER, None, "s", "stops"), (SAME, None, "", "stops"), (SAME | {BY_HAND: "tag"}, "dev", "s", "tag"), (OTHER | {BY_HAND: "tag"}, None, "", "tag"),
    (OTHER, "dev", "", "dev"), (OTHER, "main", "s", "main")])
def test_where_the_signatures_of_a_version_come_from(tmp_path, files, branch, secret, how):
    """From the tagged commit, or from today's dev or main, so that a run that came too early is only started again. The secret signs only a version with the keys of 0.1.10, whose PCs know it."""
    (tmp_path / "branches").mkdir()
    if branch:
        (tmp_path / "branches" / branch).write_text(branch)
    r, seen = on_the_host(tmp_path, "sign.sh", files, TAG="v0.9.0", SIGNING_KEY=secret)
    if how == "stops":
        assert (r.returncode, seen) == (1, None) and "is not signed yet" in r.stderr and ("TGOS_SIGNING_KEY, which could sign this version" in r.stderr) is (files == SAME)
        return
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "seen.signatures").read_text() == ("" if how == "secret" else how)
    assert ("SIGNING_KEY=s" in seen) is (how == "secret") and ("It can be deleted" in r.stdout) is (how != "secret" and secret != "")


@linux
@pytest.mark.parametrize("own, dev, old, passed", [(False, "", "old", {"SIGNING_KEY=old"}), (False, "new", "old", {"SIGNING_KEY=old"}), (False, "new", "", None), (True, "", "old", None),
                                                   (True, "new", "old", {"DEV_SIGNING_KEY=new", "SIGNING_KEY=old"}), (True, "new", "", {"DEV_SIGNING_KEY=new"})])
def test_which_key_signs_the_developer_builds(tmp_path, own, dev, old, passed):
    source = json.loads(json.dumps(WITH_D))
    if not own:
        del source["dev"]["keys"]
    r, seen = on_the_host(tmp_path, "dev.sh", {"data/update-source.json": json.dumps(source), "image/files" + D_FILE: "D"}, SHA="a" * 40, DEV_SIGNING_KEY=dev, SIGNING_KEY=old)
    assert (r.returncode == 0) is (passed is not None), r.stderr
    assert (seen and {v for v in seen if "SIGNING_KEY=" in v and not v.startswith("--preserve") and not v.endswith("=")}) == passed


# --- the tool: old key files ---------------------------------------------------------------------------------------------------------------------------------------------------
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
    """What `make`, `sign`, `check` and `finish` see. Sticks are folders; a stick that is taken out is renamed for a moment."""
    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.mp = tmp_path, monkeypatch
        self.old = {"first-main": new_key(), "first-spare": new_key()}
        monkeypatch.setattr(uk, "FIRST", {n: uk.public_text(k) for n, k in self.old.items()})
        self.folder = tmp_path / "TGOS signing keys"
        self.folder.mkdir()
        (self.folder / "github.txt").write_bytes(b"main phrase\n" + cosign_file(self.old["first-main"], b"main phrase"))
        (self.folder / "spare.private").write_bytes(cosign_file(self.old["first-spare"], b"spare phrase"))
        (self.folder / "spare passphrase.txt").write_text("spare phrase\r\n")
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
        monkeypatch.setattr(uk.time, "sleep", self.time_passes)
        monkeypatch.setattr(uk.subprocess, "run", self.program)
        monkeypatch.setattr(uk.urllib.request, "urlopen", self.web)
        for std in ("stdin", "stdout"):
            monkeypatch.setattr(f"sys.{std}.isatty", lambda: True, raising=False)
        self.out, self.wrong, self.pages, self.damage, self.cloud, self.new_stick = None, 0, {}, None, None, "working"
        self.downloads = tmp_path / "home/Downloads"
        self.downloads.mkdir()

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
        if "folder with the present keys" in question:
            return f"'{self.folder}'"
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
        self.github.append((args, kw.get("input")))
        return subprocess.CompletedProcess(args, 0, "TGOS_DEV_SIGNING_KEY\n" if kw.get("text") else b"", "" if kw.get("text") else b"")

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
    before = {f: f.read_bytes() for f in world.folder.iterdir()}
    doc = world.make()
    assert nk.proven(doc, uk) == doc["public"] and set(doc["public"]) == {"main", "spare", "first-main", "first-spare", "developer"}
    assert {f: f.read_bytes() for f in world.folder.iterdir()} == before                                              # the present folder is as it was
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
    assert "spare" not in uk.WORK and "first-spare" not in uk.WORK                                                     # whoever has the working stick has no spare
    assert (world.sticks[0] / uk.FOLDER / "to-print.txt").read_text().count("BEGIN ENCRYPTED") == 4
    everything = "\n".join(map(str, world.said))
    assert everything.count(world.papers["safe"]) == 1 and "PRIVATE" not in everything


@pytest.mark.parametrize("text", [
    lambda key: b"the phrase\r\n" + key.replace(b"\n", b"\r\n"),                                                          # the form of GitHub's secret, saved by Windows
    lambda key: b"\xef\xbb\xbfthe phrase\r\n" + key,                                                                     # Windows' editor writes a mark in front of the first line
    lambda key: ("the phrase\r\n" + key.decode()).encode("utf-16"),
    lambda key: b"TGOS update key\r\n\r\nFirst line for GitHub, then the key:\r\nPassphrase: the phrase\r\n\r\n" + key + b"\r\nKeep this file.\r\n",
    lambda key: key + b"\nthe phrase\n",
])
def test_the_present_keys_are_found_however_their_file_was_written(world, text):
    """Nobody but the maintainer may look into the real folder, so the program must not depend on one form."""
    for f in world.folder.iterdir():
        f.unlink()
    (world.folder / "a (main).txt").write_bytes(text(cosign_file(world.old["first-main"], b"the phrase")))
    (world.folder / "READ ME.txt").write_bytes(b"What these files are.\r\n" * 60)
    world.mp.setattr(builtins, "input", lambda q: pytest.fail("it asked for a passphrase"))
    found = uk.present_keys(world.folder)
    assert list(found) == ["first-main"] and uk.public_text(found["first-main"]) == uk.FIRST["first-main"]


def test_make_stops_when_a_present_key_is_missing_or_a_stick_is_damaged(world):
    (world.folder / "spare.private").rename(world.tmp / "elsewhere")
    asked = []
    world.mp.setattr(builtins, "input", lambda q: (asked.append(q), (_ for _ in ()).throw(EOFError) if len(asked) > 3 else world.answer(q))[1])
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and any("spare key: NOT FOUND" in t for t in world.said) and not list(world.sticks[0].iterdir())
    (world.tmp / "elsewhere").rename(world.folder / "spare.private")
    world.mp.setattr(builtins, "input", world.answer)
    world.damage = lambda folder: (folder / "main.key").write_bytes((folder / "main.key").read_bytes().replace(b"A", b"B"))
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "three wrong tries" in world.said[-1]
    assert not world.github and not (world.tmp / "update-keys.json").exists()                                         # nothing went out before both sticks were good


def test_make_does_not_write_over_a_stick_or_over_the_public_halves(world):
    world.make()
    first = {f: f.read_bytes() for s in world.sticks for f in s.rglob("*") if f.is_file()}
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and "is there already, from another `make`" in world.said[-1]         # its public halves may be in the project
    (world.tmp / "update-keys.json").unlink()
    world.choices = [world.sticks[0]]
    assert uk.main(["make", "--out", str(world.tmp)]) == 1 and any("never writes over keys" in t for t in world.said)
    with pytest.raises(uk.Stop, match="never writes over keys"):
        uk.write_stick(world.sticks[0])
    assert {f: f.read_bytes() for f in first} == first and not any("Tear up the papers" in t for t in world.said)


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
    assert any("Delete the folder TGOS-update-keys on the safe stick. Tear up the papers" in t for t in world.said)           # it was stopped half way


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


@pytest.mark.parametrize("where, made", [("Press Enter when the upload is complete", True), ("Passphrase of the safe", True), ("Send it now", True), ("Its number", False)])
def test_a_stop_names_everything_that_does_not_count(world, where, made):
    stick, real = one_stick(world), world.answer
    world.mp.setattr(builtins, "input", lambda q: (_ for _ in ()).throw(EOFError) if where in q else real(q))
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "stopped by you" in world.said[-1]
    assert any(re.search(rf"Delete the folder {uk.FOLDER} on the working stick and the file TGOS-safe-copy-[0-9a-f]{{6}}.zip, if it is in your cloud drive already. Tear up the papers", t) for t in world.said) == made
    assert not (world.tmp / "update-keys.json").exists() and not world.github and ("upload" not in where or not world.on_the_pc.exists())


def test_what_stops_make_with_one_stick(world):
    stick = one_stick(world)
    real = os.fsync
    world.mp.setattr(uk.os, "fsync", lambda n: (_ for _ in ()).throw(OSError(28, "No space left on device")) if "Downloads" in os.readlink(f"/proc/self/fd/{n}") else real(n))
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "No space left" in world.said[-1] and not list(world.downloads.iterdir()) and any("Tear up the papers" in t for t in world.said)
    shutil.rmtree(stick)
    world.mp.setattr(uk.os, "fsync", real)
    world.choices, world.damage = list(world.sticks), lambda folder: (folder / "main.key").write_bytes((folder / "first-main.key").read_bytes())
    assert uk.main(["make", "--one-stick", "--out", str(world.tmp)]) == 1 and "three wrong tries" in world.said[-1]      # the working stick is read back, too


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
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 1 and "three wrong tries" in world.said[-1] and not new.exists()
    world.wrong = 0
    assert uk.main(["copy", "--keys", str(world.on_the_pc)]) == 0 and "The new working stick is good" in world.said[-1] and 'Tear up the paper "working" with the earlier day' in world.said[-1], world.said[-1]
    assert "never write an installer onto it" in world.said[-1] and world.disks[world.sticks[0]].endswith("+")         # and it was read again, after it was out
    stick = uk.Stick(new)
    assert stick.kind == "working" and stick.public == public and {f.stem for f in new.glob("*.key")} == set(uk.WORK)  # no spare goes to every release
    assert world.papers["working"] != old_paper and set(stick.open(uk.as_written(world.papers["working"]))) == set(uk.WORK)
    assert stick.about["safe_file"] == ""                                                                              # nobody could compare the file, so the stick does not claim to know it
    assert world.tool(0, "check") == 0 and any("The safe copy can be read" in t for t in world.said)
    world.publish("0.9.0", public)
    assert sign(world, stick=0) == 0, world.said[-1]
    ready_to_finish(world, public)
    assert world.tool(0, "finish") == 0, world.said[-1]                                                               # with the file, although the stick does not know it byte for byte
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
    assert uk.main(["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]) == 1 and any("Delete the folder TGOS-update-keys on the NEW stick (third), and start again" in t for t in world.said)
    world.mp.setattr(builtins, "input", real)
    world.choices, world.said[:] = [world.sticks[2]] * 2, []
    assert uk.main(["copy", "--keys", str(world.sticks[0] / uk.FOLDER)]) == 1 and sum("never writes over keys" in t for t in world.said) == 2 and not any("Delete the folder" in t for t in world.said)


def ready_to_finish(world, public):
    world.publish("0.1.10", {"main": uk.FIRST["first-main"], "spare": uk.FIRST["first-spare"]}, before=("0.1.6",))
    page = "https://ghcr.io/v2/mattgrass2001-bit/tgos/manifests/"
    world.pages[page + "stable"] = world.pages[page + world.tested["0.1.10"]["tgos"]]
    world.publish("0.9.0", public, suffix="-dev")
    world.github.clear()


def test_finish_with_the_file_wants_it_from_its_place_again(world):
    stick, real = one_stick(world), world.answer
    public = world.make("--one-stick")["public"]
    ready_to_finish(world, public)
    (stick / uk.SEEN).unlink()
    assert world.on_the_pc.exists()                                                                                  # the download of `make`, which proves nothing about the cloud drive today
    given = [None, world.cloud + b"x"]

    def answer(question):
        if "Press Enter when it is downloaded" not in question:
            return real(question)
        if not given:
            raise EOFError
        if (got := given.pop(0)):
            world.download(got)
        return ""
    world.mp.setattr(builtins, "input", answer)
    assert world.tool(0, "finish") == 1 and "stopped by you" in world.said[-1] and not world.github and not (stick / uk.SEEN).exists()
    assert sum("There is no new file" in t for t in world.said) == 1 and sum("byte for byte" in t for t in world.said) == 1 and any("Or plug in the safe stick" in t for t in world.said)
    assert uk.main(["finish", "--keys", str(world.on_the_pc)]) == 1 and "runs from the working stick" in world.said[-1]
    given.append(world.cloud)
    assert world.tool(0, "finish") == 0 and [a[:4] for a, _ in world.github] == [["gh", "secret", "delete", "TGOS_SIGNING_KEY"], ["gh", "secret", "list", "--repo"]]
    assert "has to stay in the cloud drive" in world.said[-1] and "Never delete TGOS-safe-copy" in world.said[-1] and (stick / uk.SEEN).exists()


def test_finish_does_not_take_a_file_of_other_keys(world):
    """A stick that was made from the file does not know it byte for byte, so the keys are compared."""
    stick = one_stick(world)
    world.make("--one-stick")
    other, other_papers = world.cloud, dict(world.papers)
    shutil.rmtree(stick), (world.tmp / "update-keys.json").unlink()
    world.choices = list(world.sticks)
    public = world.make("--one-stick")["public"]
    (stick / "keys.json").write_text(json.dumps(uk.Stick(stick).about | {"safe_file": ""}))
    ready_to_finish(world, public)
    world.cloud, world.papers["safe"] = other, other_papers["safe"]
    assert world.tool(0, "finish") == 1 and "stopped by you" in world.said[-1] and any("The other copy of this pair is not there" in t for t in world.said) and not world.github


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
        assert [uk.good(public[k], text, s) for k, (text, s) in zip(("main", "first-main"), pairs)] == [True, True]
        assert json.loads(pairs[0][0])["critical"]["identity"]["docker-reference"] == f"{NS}/{name}:0.9.0"
    assert doc["leaves_behind"] == [] and "PRIVATE" not in json.dumps(doc)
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
    assert sign(world, "0.9.0", 1, None, "--with", "main") == 1 and "PCs with 0.1.6, 0.1.10 would refuse" in world.said[-1]
    assert sign(world, "0.9.0", 1, None, "--leave-behind", "0.1.6") == 1 and "does reach" in world.said[-1]
    world.pages[next(u for u in world.pages if "/blobs/" in u)] = b"something else"
    assert sign(world) == 1 and "the registry sent something else" in world.said[-1]
    world.publish("0.9.0", public)
    layer = next(u for u, data in world.pages.items() if "/blobs/" in u and data[:2] == b"\x1f\x8b" and len(gzip.decompress(data)) > 1024)
    good, world.pages[layer] = world.pages[layer], gzip.compress(gzip.decompress(world.pages[layer]), 1) + gzip.compress(b"")
    assert sign(world) == 1 and "the registry sent something else" in world.said[-1]                                  # a layer that can be read and is another one
    world.pages[layer] = good
    world.mp.setattr(uk.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("no route to host")))
    assert sign(world) == 1 and "no route to host" in world.said[-1]
    world.mp.setattr(uk.urllib.request, "urlopen", world.web)
    world.publish("0.9.0", public, label="0.9.1")
    assert sign(world) == 1 and "says that it is version 0.9.1" in world.said[-1]
    assert world.tool(1, "sign", "0.9.5", "a" * 64, "b" * 64) == 1 and "HTTP Error 404" in world.said[-1]
    assert not world.asked and not (world.tmp / "0.9.0.json").exists()
    world.publish("0.9.0", public)
    world.wrong = 3
    assert sign(world) == 1 and "three wrong tries" in world.said[-1] and not (world.tmp / "0.9.0.json").exists()
    assert sign(world, "0.9.0", 1, None, "--with", "main", "--leave-behind", "0.1.10", "0.1.6") == 0
    assert json.loads((world.tmp / "0.9.0.json").read_text())["leaves_behind"] == ["0.1.6", "0.1.10"]
    assert sign(world, "0.9.0", 0, None, "--with", "spare", "--with", "first-spare") == 0                             # the main keys are lost: the safe stick
    assert sign(world, "0.9.0", 1, None, "--with", "first-main", "--leave-behind", "0.9.0") == 1 and "its own PCs would refuse" in world.said[-1]
    (world.sticks[1] / uk.FOLDER / "signed.json").write_text("")
    assert sign(world) == 1 and "cannot be read" in world.said[-1]


def test_a_repair_of_0_1_10_can_be_signed_before_the_change_of_keys_and_not_after_it(world):
    """After `finish` GitHub cannot sign anymore, and the next version with new keys may be weeks away."""
    public = world.make()["public"]
    first = {"main": uk.FIRST["first-main"], "spare": uk.FIRST["first-spare"]}
    world.publish("0.1.11", first)
    assert sign(world, "0.1.11") == 0 and any("still ships the first keys" in t for t in world.said)
    assert json.loads((world.tmp / "0.1.11.json").read_text())["leaves_behind"] == []
    world.publish("0.1.11", first, change=lambda f: f.update({"etc/pki/containers/tgos-dev.pub": b"a thief's"}))
    (world.sticks[1] / uk.FOLDER / "signed.json").unlink()
    assert sign(world, "0.1.11") == 1 and "do not belong there" in world.said[-1]
    world.publish("0.9.1", first)
    world.tested["0.9.0"] = {"tgos": A, "tgos-nvidia": B, "keys": uk.as_recorded(public)}
    world.pages[f"{uk.RAW}/v0.9.1/release/tested-images.json"] = json.dumps(world.tested).encode()
    assert sign(world, "0.9.1") == 1 and "rule for updates is not the one" in world.said[-1]                          # never back to them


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


def test_finish_takes_the_old_key_from_github_only_after_both_sticks_were_good(world):
    public = world.make()["public"]
    first = {"main": uk.FIRST["first-main"], "spare": uk.FIRST["first-spare"]}
    older = world.publish("0.1.9", first, before=())
    world.publish("0.1.10", first, before=("0.1.6",))
    world.tested["0.1.9"] = older | {"keys": []}
    world.pages[f"{uk.RAW}/main/release/tested-images.json"] = json.dumps(world.tested).encode()
    page = "https://ghcr.io/v2/mattgrass2001-bit/tgos/manifests/"
    stable = lambda v: world.pages.update({page + "stable": world.pages.get(page + world.tested[v]["tgos"], b"another")})
    world.github.clear(), stable("0.1.6"), world.publish("0.9.0", public, suffix="-dev")
    assert world.tool(1, "finish") == 1 and "wait until PCs get 0.1.10" in world.said[-1]
    stable("0.1.9")
    assert world.tool(1, "finish") == 1 and "PCs get 0.1.9 today" in world.said[-1]
    stable("0.1.10"), world.publish("0.9.0", first, suffix="-dev")
    assert world.tool(1, "finish") == 1 and "developer build does not have the new keys yet" in world.said[-1]
    world.publish("0.9.0", public, suffix="-dev")
    world.wrong = 3
    assert world.tool(1, "finish") == 1 and "three wrong tries" in world.said[-1]
    spare = world.sticks[0] / uk.FOLDER / "spare.key"
    kept = spare.read_bytes()
    spare.write_bytes((world.sticks[0] / uk.FOLDER / "main.key").read_bytes())                                        # the safe stick is not what it should be
    assert world.tool(1, "finish") == 1 and "three wrong tries" in world.said[-1] and any("another key than it should be" in t for t in world.said)
    assert not world.github
    spare.write_bytes(kept)
    main = world.sticks[1] / uk.FOLDER / "main.key"                                                                  # the same for the stick that the program runs from
    kept = main.read_bytes()
    main.write_bytes(spare.read_bytes())
    assert world.tool(1, "finish") == 1 and "three wrong tries" in world.said[-1]
    main.write_bytes(kept)
    safe = world.sticks[0] / uk.FOLDER

    def nobody_brings_it(question, left=[]):
        if "leave this one in" in "".join(world.said[-2:]) and "Press Enter when it is plugged in" in question:
            left.append(1)
            if len(left) % 2 == 0:
                raise EOFError
        return world.answer(question)

    def missing():
        world.said.clear()
        world.mp.setattr(builtins, "input", nobody_brings_it)
        got = world.tool(1, "finish")
        world.mp.setattr(builtins, "input", world.answer)
        return got == 1 and any("The other copy of this pair is not there" in t for t in world.said)
    safe.rename(world.tmp / "safe kept")
    shutil.copytree(world.sticks[1] / uk.FOLDER, safe)
    assert missing()                                                                                                  # a second copy of the working stick has no spare
    shutil.rmtree(safe)
    (world.tmp / "safe kept").rename(safe)
    world.disks[world.sticks[0]], was = world.disks[world.sticks[1]], world.disks[world.sticks[0]]
    assert missing()                                                                                                  # two partitions of one stick
    del world.disks[world.sticks[0]]
    assert missing()                                                                                                  # a disk of the PC that is mounted where sticks are
    world.disks[world.sticks[0]] = was
    world.mp.setattr(builtins, "input", lambda q: "yes" if "Delete the secret" in q else world.answer(q))              # not the word that was asked for
    assert world.tool(1, "finish") == 1 and "stopped, as asked" in world.said[-1]
    world.mp.setattr(builtins, "input", world.answer)
    assert not world.github
    world.mp.setattr(uk.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError(2, "No such file", "gh")))
    assert world.tool(1, "finish") == 1 and "By hand: https://github.com/" in world.said[-1]
    for rc, left in ((0, "TGOS_DEV_SIGNING_KEY\nTGOS_SIGNING_KEY\n"), (1, "")):                                         # gh says that it is deleted, and it is still there, or nobody can tell
        world.mp.setattr(uk.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, rc if args[2] == "list" else 0, left if args[2] == "list" else "", ""))
        assert world.tool(1, "finish") == 1 and "gh could not do it" in world.said[-1]
    world.mp.setattr(uk.subprocess, "run", world.program)
    assert world.tool(1, "finish") == 0 and [a[:4] for a, _ in world.github] == [["gh", "secret", "delete", "TGOS_SIGNING_KEY"], ["gh", "secret", "list", "--repo"]]
    assert world.folder.is_dir()                                                                                     # the folder on the PC is deleted by hand
    shutil.rmtree(world.sticks[1] / uk.FOLDER)                                                                       # a copy of the safe stick in the place of a lost working one
    shutil.copytree(safe, world.sticks[1] / uk.FOLDER)
    world.papers["working"] = world.papers["safe"]
    assert world.tool(1, "finish") == 0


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
        assert world.tool(0, "check") == 0 and "NOT compared" in world.said[-1]


def on_the_screen(sent: str, width: int) -> list[str]:
    """What a terminal of that WIDTH shows after SENT. A line that is exactly full goes on in the next one only with its next letter, as in xterm and Konsole."""
    rows, y, x = [""], 0, 0
    for part in re.findall(r"\x1b\[\d*[A-Z]|.", sent, re.S):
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


@pytest.mark.parametrize("width, end", [(w, b"\n") for w in (200, 80, 40, 28, 27, 20)] + [(80, b"\x04" * 3), (40, b"\x04" * 3), (80, b"\x03"), (40, b"\x03")])
def test_a_passphrase_does_not_stay_on_the_screen(width, end):
    """On a real terminal, whatever its width is. END: Enter, Ctrl and D, Ctrl and C."""
    question = "Passphrase of the NEW working stick (KINGSTON), from the paper: "
    code = f"""if True:
        import fcntl, importlib.util, sys, termios
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        spec = importlib.util.spec_from_file_location("uk", {str(REPO / 'tools/update-keys.py')!r})
        uk = importlib.util.module_from_spec(spec); spec.loader.exec_module(uk)
        print("before")
        try:
            print("got", len(uk.typed({question!r})))
        except KeyboardInterrupt:
            print("stopped")
        """
    ours, its = pty.openpty()
    fcntl.ioctl(its, termios.TIOCSWINSZ, struct.pack("4H", 24, width, 0, 0))
    p = subprocess.Popen([sys.executable, "-I", "-c", code], stdin=its, stdout=its, stderr=its, start_new_session=True, env={k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")})
    os.close(its)
    sent, typing = "", [b"7733-8844-9955-6622-5511", end]
    while True:
        if select.select([ours], [], [], 0.3 if typing else 30)[0]:
            try:
                sent += os.read(ours, 4096).decode()
            except OSError:                                                                                          # it has ended
                break
        elif not typing:
            break
        elif {2: "from the paper: ", 1: "5511"}[len(typing)] in sent:                                                # it has asked, or shown what was typed, and waits
            os.write(ours, typing.pop(0))
    os.close(ours)
    assert p.wait(30) == 0 and "7733-8844" in sent                                                                   # it was visible while it was typed
    shown = on_the_screen(sent, width)
    assert not any(part in line for line in shown for part in ("77", "88", "99", "66", "55")), shown
    assert shown[0] == "before" and re.search("stopped$" if end == b"\x03" else "got 2[34]$", "".join(shown)), shown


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


def test_the_signatures_in_the_repository_are_good_for_every_pc():
    tested = json.loads((REPO / "release/tested-images.json").read_text())
    for f in sorted((REPO / "release/signatures").glob("*.json")):
        doc, version = json.loads(f.read_text()), f.stem
        assert doc["version"] == version and version in tested, f
        for name in ti.NAMES:
            made = at.signatures(doc, name, tested[version][name])
            for versions, keys in ti.pcs(tested, version):
                public = ["".join(base64.b64decode(k).decode().splitlines()[1:3]) for k in keys]
                assert any(uk.good(p, text, s) for p in public for text, s in made) or set(versions) <= set(doc["leaves_behind"]), (f, name, versions)
