"""Updates from GitHub: the rule in the image that only signed images of the project are accepted, the address in the installer, and the workflow that may sign only what passed the release test."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_public_key

REPO = Path(__file__).resolve().parents[1]
GITHUB = REPO / ".github"


def module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


us = module("update_source", REPO / "image" / "build" / "update-source.py")
ti = module("tested_images", REPO / "tools" / "tested-images.py")
SRC = us.load_source(REPO / "data" / "update-source.json")
ANY = [{"type": "insecureAcceptAnything"}]
# /etc/containers/policy.json of Bazzite 45.20261125, shortened to one rule of each kind
BAZZITE = {"default": [{"type": "reject"}], "transports": {
    "docker": {"registry.redhat.io": [{"type": "signedBy", "keyType": "GPGKeys", "keyPath": "/etc/pki/rpm-gpg/RPM-GPG-KEY-redhat-release"}],
               "ghcr.io/ublue-os": [{"type": "sigstoreSigned", "keyPaths": ["/etc/pki/containers/ublue-os.pub", "/etc/pki/containers/ublue-os-backup.pub"],
                                     "signedIdentity": {"type": "matchRepository"}}], "": ANY},
    "containers-storage": {"": ANY}, "oci": {"": ANY}}}


# --- in the image -----------------------------------------------------------------------------------------------------------------------------------------------------------
def test_both_repositories_need_the_projects_signature_and_nothing_else_changes():
    out = us.with_rules(BAZZITE, SRC)
    docker = out["transports"]["docker"]
    for v in ("desktop", "nvidia-open"):
        assert docker.pop(SRC[v]) == [{"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/tgos-updates.pub", "signedIdentity": {"type": "matchRepository"}}]
    assert out == BAZZITE


@pytest.mark.parametrize("change", [
    lambda p: p.update(default=ANY), lambda p: p.pop("default"),
    lambda p: p["transports"]["docker"].update({SRC["desktop"]: ANY}), lambda p: p["transports"]["docker"].update({SRC["desktop"].rsplit("/", 1)[0]: ANY}),
    lambda p: p["transports"]["docker"].update({SRC["desktop"] + ":stable": ANY})])
def test_a_base_with_other_rules_stops_the_build(change):
    """A rule for "…/tgos:stable" in the base would win over ours for "…/tgos": the most specific scope counts."""
    policy = json.loads(json.dumps(BAZZITE))
    change(policy)
    with pytest.raises(SystemExit):
        us.with_rules(policy, SRC)


@pytest.mark.parametrize("variant", ["desktop", "nvidia-open"])
def test_what_the_build_writes(tmp_path, variant, monkeypatch, capsys):
    for d in ("etc/containers/registries.d", "etc/pki/containers", "usr/share/tgos"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps(BAZZITE))
    (tmp_path / "usr/share/tgos/image-info.json").write_text('{"name": "TGOS"}')
    shutil.copy(REPO / "image/files/etc/pki/containers/tgos-updates.pub", tmp_path / "etc/pki/containers")
    monkeypatch.setattr("sys.argv", ["update-source.py", "--source", str(REPO / "data/update-source.json"), "--variant", variant, "--root", str(tmp_path)])
    assert us.main() == 0
    assert json.loads((tmp_path / "usr/share/tgos/image-info.json").read_text()) == {"name": "TGOS", "variant": variant, "update_source": f"{SRC[variant]}:stable"}
    assert yaml.safe_load((tmp_path / "etc/containers/registries.d/tgos.yaml").read_text()) == {"docker": {SRC[v]: {"use-sigstore-attachments": True} for v in ("desktop", "nvidia-open")}}
    assert json.loads((tmp_path / "etc/containers/policy.json").read_text()) == us.with_rules(BAZZITE, SRC)


def test_the_public_key_is_there_and_the_private_one_is_not():
    pem = (REPO / "image/files/etc/pki/containers/tgos-updates.pub").read_bytes()
    assert isinstance(load_pem_public_key(pem).curve, ec.SECP256R1) and SRC["key"] == "/etc/pki/containers/tgos-updates.pub"
    for top in ("image", "data", "lab", "tools", "release", ".github", "src", "packaging"):
        for f in (REPO / top).rglob("*"):
            if f.is_file() and f.suffix != ".iso" and f.name != "test_update_source.py":
                assert b"PRIVATE KEY-----" not in f.read_bytes(), f


def test_the_build_passes_the_variant_on():
    containerfile, build = (REPO / "image/Containerfile").read_text(), (REPO / "image/build/build.sh").read_text()
    assert 'TGOS_VARIANT="${TGOS_VARIANT}"' in containerfile and "TGOS_VARIANT=${TGOS_VARIANT:?}" in build and '--variant "$TGOS_VARIANT"' in build
    assert build.index("branding.py") < build.index("image/build/update-source.py") and build.index("$CTX/image/files/$f") < build.index("image/build/update-source.py")


# --- in the installer -------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_installed_system_follows_the_signed_address():
    ks = (REPO / "image/installer/update-source.ks").read_text()
    script = re.search(r"^%post (.*?)\n(.*?)^%end$", ks, re.M | re.S)
    assert "--erroronfail" in script[1] and ks.count("%post") == ks.count("%post --erroronfail") + 1                # one script; the comment names bootc-image-builder's
    assert 'bootc switch --mutate-in-place --transport registry --enforce-container-sigpolicy "$SRC"' in script[2] and "update_source" in script[2]
    iso = (REPO / "lab/image-iso.sh").read_text()
    assert iso.count('"$KS/protected-kargs.ks" "$KS/update-source.ks" "$KS/interactive.ks"') == 2                   # the delivered ISO and the one of the automatic test


# --- the tested images ------------------------------------------------------------------------------------------------------------------------------------------------------
A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64


def test_the_list_of_tested_images(tmp_path, capsys):
    f = tmp_path / "t.json"
    assert ti.main(["show", "0.1.6", "tgos"], f) == 0 and capsys.readouterr().out == "\n"
    assert ti.main(["add", "0.1.6", f"tgos={A}", f"tgos-nvidia={B}"], f) == 0
    assert ti.main(["show", "0.1.6", "tgos-nvidia"], f) == 0 and capsys.readouterr().out == B + "\n"
    assert ti.main(["add", "0.1.6", f"tgos={A}", f"tgos-nvidia={B}"], f) == 0                                      # the same again is fine
    assert ti.main(["add", "0.1.6", f"tgos={B}", f"tgos-nvidia={B}"], f) == 1                                      # a published version never changes
    for bad in (["add", "0.1.7", f"tgos={A}"], ["add", "0.1.7", f"tgos={A}", "tgos-nvidia=latest"], ["add", "next", f"tgos={A}", f"tgos-nvidia={B}"], ["add"], []):
        assert ti.main(bad, f) == 2
    assert json.loads(f.read_text()) == {"0.1.6": {"tgos": A, "tgos-nvidia": B}}


# --- the workflow on GitHub -------------------------------------------------------------------------------------------------------------------------------------------------
WORKFLOW = yaml.safe_load((GITHUB / "workflows/image.yml").read_text())


def test_the_workflow_gives_away_as_little_as_possible():
    on = WORKFLOW[True]                                                                                             # YAML 1.1 reads the key "on" as true
    assert set(on) == {"push", "workflow_dispatch"} and set(on["push"]) == {"tags"} and WORKFLOW["permissions"] == {}
    for job in WORKFLOW["jobs"].values():
        assert job["permissions"] == {"contents": "read", "packages": "write"}
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", step["uses"]) and step["with"] == {"persist-credentials": False}
            assert "${{" not in step.get("run", "")                                                                 # values reach the scripts through the environment only
    with_key = [(j, s["name"]) for j, job in WORKFLOW["jobs"].items() for s in job["steps"] if "secrets." in json.dumps(s)]
    assert [j for j, _ in with_key] == ["sign"] and "secrets." not in json.dumps(WORKFLOW["jobs"]["build"])
    assert WORKFLOW["jobs"]["sign"]["needs"] == "build" and WORKFLOW["jobs"]["sign"]["if"] == "github.ref_type == 'tag'"


def test_the_workflow_publishes_where_the_image_looks():
    owner = SRC["desktop"].split("/")[1]
    assert [f"ghcr.io/{owner}/{m['name']}" for m in WORKFLOW["jobs"]["build"]["strategy"]["matrix"]["include"]] == [SRC["desktop"], SRC["nvidia-open"]]
    assert [m["variant"] for m in WORKFLOW["jobs"]["build"]["strategy"]["matrix"]["include"]] == ["desktop", "nvidia-open"]
    assert [n for n in ti.NAMES] == [SRC[v].rsplit("/", 1)[1] for v in ("desktop", "nvidia-open")]
    common = (GITHUB / "scripts/common.sh").read_text()
    assert len(re.findall(r"^[A-Z]+_IMAGE=\S+@sha256:[0-9a-f]{64}\b", common, re.M)) == 2
    assert f"DESKTOP_BASE={re.search(r'^ARG BASE_IMAGE=(.*)$', (REPO / 'image/Containerfile').read_text(), re.M)[1]}\n" in (REPO / "lab/bases.sh").read_text()


SKOPEO = """#!/usr/bin/env bash
# stand-in: writes down what it was asked to do, and answers like a registry that holds $UPLOADED for every build
echo "$*" >>"$LOG"
case "$*" in
  inspect*) echo "$UPLOADED" ;;
  generate-sigstore-key*) echo x >"$TMP_KEYS/other.pub" ;;
  login*) cat >/dev/null ;;
  *wrong.json*) exit "${WRONG_KEY_RC:-1}" ;;
esac
"""


def sign(tmp_path: Path, uploaded: str = A, **env) -> tuple[subprocess.CompletedProcess, list[str]]:
    keys = tmp_path / "keys"
    keys.mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/skopeo").write_text(SKOPEO)
    (tmp_path / "bin/skopeo").chmod(0o755)
    text = (GITHUB / "scripts/sign-in-container.sh").read_text().replace("/keys", str(keys)).replace("/etc/containers/registries.d", str(tmp_path))
    (tmp_path / "sign.sh").write_text(text)
    e = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "TMP_KEYS": str(keys), "UPLOADED": uploaded, "SIGNING_KEY": "the passphrase\nline 1 of the key\nline 2\n", "TOKEN": "t",
         "OWNER": "somebody", "REGISTRY": "ghcr.io", "RUN": "77", "VER": "0.1.6", "D_tgos": A, "D_nvidia": A} | env
    r = subprocess.run(["bash", str(tmp_path / "sign.sh")], env=e, capture_output=True, text=True)
    return r, (tmp_path / "log").read_text().splitlines() if (tmp_path / "log").exists() else []


bash = pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="needs bash on Linux")


@bash
def test_the_signing_step_signs_the_tested_digest_and_then_moves_stable(tmp_path):
    r, log = sign(tmp_path)
    assert r.returncode == 0, r.stderr
    signed = [c for c in log if "--sign-by-sigstore-private-key" in c]
    assert [c.split("docker://", 1)[1] for c in signed] == [f"ghcr.io/somebody/{n}@{A} docker://ghcr.io/somebody/{n}:0.1.6" for n in ("tgos", "tgos-nvidia")]
    stable = [i for i, c in enumerate(log) if c.endswith(":stable")]
    assert len(stable) == 2 and min(stable) > max(i for i, c in enumerate(log) if c not in (log[j] for j in stable))     # the very last steps
    assert (tmp_path / "keys/pass").read_text() == "the passphrase" and (tmp_path / "keys/private").read_text() == "line 1 of the key\nline 2\n\n"
    policy = json.loads((tmp_path / "keys/policy.json").read_text())
    assert policy["default"] == [{"type": "reject"}] and policy["transports"]["docker"]["ghcr.io/somebody"][0]["type"] == "sigstoreSigned"


@bash
@pytest.mark.parametrize("env", [{"uploaded": B}, {"D_tgos": ""}, {"D_nvidia": "stable"}, {"D_nvidia": B}, {"WRONG_KEY_RC": "0"}])
def test_the_signing_step_stops_before_it_moves_stable(tmp_path, env):
    """Another image in the registry, a digest that is missing or none, the second image wrong, or a check that accepts every key: no PC may get anything."""
    r, log = sign(tmp_path, **env)
    assert r.returncode != 0 and not [c for c in log if c.endswith(":stable")]
    if env.get("D_tgos", A) != A or env.get("uploaded", A) != A:
        assert not [c for c in log if "--sign-by-sigstore-private-key" in c]


@bash
def test_the_scripts_are_valid_and_use_unix_line_ends():
    for f in (GITHUB / "scripts").glob("*.sh"):
        assert b"\r" not in f.read_bytes() and subprocess.run(["bash", "-n", str(f)]).returncode == 0, f
