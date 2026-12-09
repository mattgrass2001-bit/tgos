"""Updates from GitHub: the rule in the image that only signed images of the project are accepted, the address in the installer, the helper for the user, and the workflow that may sign only what
passed the release test. Many tests come from the review of 0.1.6 (evidence/fixes/updates/review-0.1.6.md)."""
from __future__ import annotations

import importlib.machinery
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
FILES = REPO / "image" / "files"


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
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
UPDATER = "[Commands]\nsystemUpdateCommand=/usr/libexec/uupd-update\nsystemRollbackCommand=bazzite-rollback-helper rollback -y\nenabled=true\n\n[Rebase]\nenabled=true\n"
UPDATER_TGOS = UPDATER.replace("bazzite-rollback-helper rollback -y", "").replace("[Rebase]\nenabled=true", "[Rebase]\nenabled=false")
RULE = [{"type": "sigstoreSigned", "keyPaths": ["/etc/pki/containers/tgos-updates.pub", "/etc/pki/containers/tgos-updates-backup.pub"], "signedIdentity": {"type": "matchRepository"}}]
linux = pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None or shutil.which("jq") is None, reason="needs bash and jq on Linux")


# --- in the image -----------------------------------------------------------------------------------------------------------------------------------------------------------
def test_every_image_of_the_namespace_needs_the_projects_signature_and_nothing_else_changes():
    """One rule for the whole namespace (second review, GH-4): Bazzite's `ujust toggle-nvk` derives names such as tgos-nvidia-open, which a rule for two exact names left to the
    rule that accepts anything."""
    out = us.with_rules(BAZZITE, SRC)
    assert out["transports"]["docker"].pop(SRC["namespace"]) == RULE and out == BAZZITE
    assert SRC["namespace"].count("/") == 1 and all(SRC[v].startswith(SRC["namespace"] + "/") for v in ("desktop", "nvidia-open"))


@pytest.mark.parametrize("change", [lambda s: s.update(namespace="ghcr.io"), lambda s: s.update(desktop="ghcr.io/someone-else/tgos")])
def test_both_addresses_are_under_the_namespace(tmp_path, change):
    src = json.loads((REPO / "data/update-source.json").read_text())
    change(src)
    (tmp_path / "s.json").write_text(json.dumps(src))
    with pytest.raises(SystemExit):
        us.load_source(tmp_path / "s.json")


@pytest.mark.parametrize("change", [
    lambda p: p.update(default=ANY), lambda p: p.pop("default"),
    lambda p: p["transports"]["docker"].update({SRC["desktop"]: ANY}), lambda p: p["transports"]["docker"].update({SRC["desktop"].rsplit("/", 1)[0]: ANY}),
    lambda p: p["transports"]["docker"].update({SRC["desktop"] + ":stable": ANY}), lambda p: p["transports"]["docker"].update({"ghcr.io": ANY})])
def test_a_base_with_other_rules_stops_the_build(change):
    """A rule for "…/tgos:stable" in the base would win over ours for the namespace: the most specific scope counts."""
    policy = json.loads(json.dumps(BAZZITE))
    change(policy)
    with pytest.raises(SystemExit):
        us.with_rules(policy, SRC)


@pytest.mark.parametrize("variant", ["desktop", "nvidia-open"])
def test_what_the_build_writes(tmp_path, variant, monkeypatch, capsys):
    for d in ("etc/containers/registries.d", "etc/pki/containers", "etc/bazzite-updater", "usr/share/tgos"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps(BAZZITE))
    (tmp_path / "etc/bazzite-updater/config.ini").write_text(UPDATER)
    (tmp_path / "usr/share/tgos/image-info.json").write_text('{"name": "TGOS"}')
    for k in SRC["keys"]:
        shutil.copy(FILES / k.lstrip("/"), tmp_path / "etc/pki/containers")
    monkeypatch.setattr("sys.argv", ["update-source.py", "--source", str(REPO / "data/update-source.json"), "--variant", variant, "--root", str(tmp_path)])
    assert us.main() == 0
    read = lambda f: json.loads((tmp_path / f).read_text())
    assert read("usr/share/tgos/image-info.json") == {"name": "TGOS", "variant": variant, "update_source": f"{SRC[variant]}:stable"}
    assert yaml.safe_load((tmp_path / "etc/containers/registries.d/tgos.yaml").read_text()) == {"docker": {SRC["namespace"]: {"use-sigstore-attachments": True}}}
    assert read("etc/containers/policy.json") == us.with_rules(BAZZITE, SRC) and read("usr/share/tgos/update-rules.json") == us.rules_for(SRC)
    assert (tmp_path / "etc/bazzite-updater/config.ini").read_text() == UPDATER_TGOS


@pytest.mark.parametrize("change", [lambda c: c.replace("[Rebase]", "[Other]"), lambda c: c.replace("systemRollbackCommand=bazzite-rollback-helper rollback -y\n", "")])
def test_two_pages_of_bazzites_updater_are_off(change):
    """Review PC-5: the rebase page's "older version" is one of Bazzite. Second review: "Rollback Last Update" only swaps two versions, and the updater installs the bad one again
    the next day; an empty command hides the card. A base whose updater looks different stops the build."""
    assert us.without_rebase(UPDATER) == UPDATER_TGOS and "systemRollbackCommand=\n" in UPDATER_TGOS and "[Rebase]\nenabled=false" in UPDATER_TGOS
    with pytest.raises(SystemExit):
        us.without_rebase(change(UPDATER))


def test_both_public_keys_are_there_and_no_private_one():
    """The second key is the spare: if the first one is lost or stolen, installed systems still accept an update that is signed with the second."""
    keys = [load_pem_public_key((FILES / k.lstrip("/")).read_bytes()) for k in SRC["keys"]]
    assert len(keys) == 2 and all(isinstance(k.curve, ec.SECP256R1) for k in keys) and keys[0].public_numbers() != keys[1].public_numbers()
    for top in ("image", "data", "lab", "tools", "release", ".github", "src", "packaging"):
        for f in (REPO / top).rglob("*"):
            if f.is_file() and f.suffix != ".iso":
                assert b"PRIVATE KEY-----" not in f.read_bytes(), f


def test_the_build_passes_the_variant_on_and_the_image_has_its_own_date():
    """Review PC-3: Bazzite's updater warns every day that there was no update for a month, if the label "created" is older. It came from the base, so every TGOS was as old as its Bazzite."""
    containerfile, build = (REPO / "image/Containerfile").read_text(), (REPO / "image/build/build.sh").read_text()
    assert 'TGOS_VARIANT="${TGOS_VARIANT}"' in containerfile and "TGOS_VARIANT=${TGOS_VARIANT:?}" in build and '--variant "$TGOS_VARIANT"' in build
    assert build.index("branding.py") < build.index("image/build/update-source.py") and build.index("$CTX/image/files/$f") < build.index("image/build/update-source.py")
    assert re.search(r"^ARG TGOS_RELEASED=20\d\d-[01]\d-[0-3]\dT00:00:00Z$", containerfile, re.M) and 'org.opencontainers.image.created="${TGOS_RELEASED}"' in containerfile


# --- at every start: the rule is still there (review PC-1 and UY-10) ----------------------------------------------------------------------------------------------------------
def rule(tmp_path: Path, policy, monkeypatch, default=None):
    m = module("update_rule", FILES / "usr/libexec/tgos/tgos-update-rule")
    (tmp_path / "etc").mkdir()
    (tmp_path / "rules.json").write_text(json.dumps(us.rules_for(SRC)))
    if policy is not None:
        (tmp_path / "etc/policy.json").write_text(policy if isinstance(policy, str) else json.dumps(policy))
    if default is not None:
        (tmp_path / "default.json").write_text(json.dumps(default))
    for name, f in (("RULES", "rules.json"), ("POLICY", "etc/policy.json"), ("FROM_IMAGE", "default.json")):
        monkeypatch.setattr(m, name, tmp_path / f)
    before = (tmp_path / "etc/policy.json").stat().st_ino if policy is not None else None
    rc = m.main()
    after = tmp_path / "etc/policy.json"
    return rc, after.read_text() if after.exists() else None, after.exists() and after.stat().st_ino != before


def test_a_file_that_is_right_is_not_written(tmp_path, monkeypatch, capsys):
    rc, _, written = rule(tmp_path, us.with_rules(BAZZITE, SRC), monkeypatch)
    assert rc == 0 and not written and "only with TGOS's signature" in capsys.readouterr().out


OWN = {"registry.example.org": ANY}                                                                                 # a rule that the owner of the PC has added
OLD_KEY = [{"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/old.pub", "signedIdentity": {"type": "matchRepository"}}]


@pytest.mark.parametrize("rules", [{}, {SRC["namespace"]: OLD_KEY}, {SRC["namespace"]: ANY}, {SRC["desktop"]: OLD_KEY}, {SRC["desktop"]: ANY, SRC["nvidia-open"]: ANY},
                                   {SRC["namespace"]: RULE, SRC["nvidia-open"] + "-open:stable": ANY}, {SRC["namespace"]: RULE, SRC["desktop"] + "@" + "sha256:" + "a" * 64: ANY}])
def test_a_changed_file_gets_the_rule_of_this_version_back(tmp_path, monkeypatch, capsys, rules):
    """An update keeps a changed /etc/containers/policy.json, so the rule of a new version, or its new keys, would never arrive. A rule for one repository, tag or digest under the
    namespace would win over TGOS's rule for the namespace, so it is removed as well."""
    policy = json.loads(json.dumps(BAZZITE))
    policy["transports"]["docker"] |= OWN | rules
    rc, text, written = rule(tmp_path, policy, monkeypatch)
    docker = json.loads(text)["transports"]["docker"]
    assert rc == 0 and written and "put back" in capsys.readouterr().out
    assert docker.pop(SRC["namespace"]) == RULE and docker == BAZZITE["transports"]["docker"] | OWN                    # and the owner's own rule is still there


def test_a_missing_file_comes_back_and_a_broken_one_is_left_alone(tmp_path, monkeypatch, capsys):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    rc, text, _ = rule(tmp_path / "a", None, monkeypatch, default=us.with_rules(BAZZITE, SRC))
    assert rc == 0 and json.loads(text) == us.with_rules(BAZZITE, SRC)
    rc, text, written = rule(tmp_path / "b", "{ not json", monkeypatch)
    assert rc == 1 and text == "{ not json" and not written and "cannot be read" in capsys.readouterr().out          # containers/image cannot read it either and loads nothing


def test_a_rule_that_would_win_is_named_in_the_journal(tmp_path, monkeypatch, capsys):
    policy = us.with_rules(BAZZITE, SRC)
    policy["transports"]["docker"][SRC["desktop"] + ":stable"] = ANY
    assert rule(tmp_path, policy, monkeypatch)[0] == 0 and f"removed the rule for {SRC['desktop']}:stable" in capsys.readouterr().out


def test_the_service_runs_at_every_start_before_the_updater():
    unit, build = (FILES / "usr/lib/systemd/system/tgos-update-rule.service").read_text(), (REPO / "image/build/build.sh").read_text()
    assert "Before=uupd.service uupd-manual.service" in unit and "ReadWritePaths=/etc/containers" in unit and "ProtectSystem=strict" in unit
    assert re.search(r"^for u in .*\btgos-update-rule\.service\b.*; do$", build, re.M)


# --- in the installer -------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_installed_system_follows_the_signed_address():
    ks = (REPO / "image/installer/update-source.ks").read_text()
    script = re.search(r"^%post (.*?)\n(.*?)^%end$", ks, re.M | re.S)
    assert "--erroronfail" in script[1] and len(re.findall(r"^%post", ks, re.M)) == 1
    assert 'bootc switch --mutate-in-place --transport registry --enforce-container-sigpolicy "$SRC"' in script[2] and "update_source" in script[2]
    iso = (REPO / "lab/image-iso.sh").read_text()
    assert iso.count('"$KS/protected-kargs.ks" "$KS/update-source.ks" "$KS/interactive.ks"') == 2                   # the delivered ISO and the one of the automatic test


# --- for the user -----------------------------------------------------------------------------------------------------------------------------------------------------------
@linux
@pytest.mark.parametrize("argument, variant, local, queued, answer, want", [
    ("", "desktop", {}, False, "", "tgos:stable"), ("", "nvidia-open", {}, False, "", "tgos-nvidia:stable"), ("nvidia", "desktop", {}, False, "", "tgos-nvidia:stable"),
    ("desktop", "nvidia-open", {}, False, "", "tgos:stable"), ("hold", "desktop", {}, False, "", "tgos:0.1.6"), ("hold", "nvidia-open", {}, False, "", "tgos-nvidia:0.1.6"),
    ("hold", "desktop", {}, True, "", None), ("hold", "desktop", {}, True, "n\n", None), ("hold", "desktop", {}, True, "y\n", "tgos:0.1.6"),
    ("hold", "nvidia-open", {"requested-packages": ["cowsay"]}, True, "y\ny\n", "tgos-nvidia:0.1.6"), ("", "desktop", {}, True, "", "tgos:stable"),
    ("", "desktop", {"requested-packages": ["cowsay"]}, False, "y\n", "tgos:stable"), ("", "desktop", {"requested-packages": ["cowsay"]}, False, "n\n", None),
    ("hold", "desktop", {"requested-base-removals": ["firefox"]}, False, "n\n", None), ("", "desktop", {"requested-base-remote-replacements": ["mesa-26.1"]}, False, "n\n", None),
    ("", "desktop", {"requested-modules": ["nodejs:24"]}, False, "n\n", None), ("", "desktop", {"regenerate-initramfs": True}, False, "n\n", None),
    ("", "desktop", {"regenerate-initramfs": False, "requested-packages": []}, False, "", "tgos:stable"), ("other", "desktop", {}, False, "", None)])
def test_the_helper_for_updates(tmp_path, argument, variant, local, queued, answer, want):
    """`ujust tgos-updates`: "hold" is the way to stay on an older version. After a plain `bootc rollback` the updater installs the bad version again the next day (review PC-2, UY-1).
    "hold" keeps the running version. When the next start would run another one, that one is removed at the restart: right when the good version was started once from the boot
    menu, wrong when the bad one runs after a rollback (second review). So the helper shows both versions and asks. `bootc switch` drops every local rpm-ostree change, so the
    helper names them and asks (PC-4, UY-8)."""
    body = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    (tmp_path / "info.json").write_text(json.dumps({"variant": variant, "tgos_version": "0.1.6"}))
    booted = {"booted": True, "version": "45.20261125-tgos.0.1.6"} | local
    other = {"booted": False, "version": "45.20261207-tgos.0.1.7", "requested-packages": ["earlier"], "regenerate-initramfs": True}
    (tmp_path / "status.json").write_text(json.dumps({"deployments": [other, booted] if queued else [booted, other]}))
    for a, b in (("{{ WHAT }}", argument), ("/usr/share/tgos/image-info.json", f"'{tmp_path}/info.json'"), ("/usr/lib/tgos/data/update-source.json", f"'{REPO}/data/update-source.json'")):
        assert body.count(a) == 1
        body = body.replace(a, b)
    (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    (tmp_path / "bin").mkdir()
    for name, text in (("pkexec", 'echo "AS ROOT: $*"'), ("rpm-ostree", f"cat '{tmp_path}/status.json'")):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run(["bash", str(tmp_path / "recipe")], input=answer, capture_output=True, text=True, env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
    changed = [v for v in local.values() if v]
    assert ("local changes" in r.stdout) is bool(changed) and "earlier" not in r.stdout and ("initramfs" in r.stdout) is ("regenerate-initramfs" in local and bool(changed))
    assert all(v is True or v[0].split(":")[0] in r.stdout for v in changed)
    asked = queued and argument == "hold"
    assert ("You run version 45.20261125-tgos.0.1.6. Without hold, the next start would run version 45.20261207-tgos.0.1.7." in r.stdout) is asked
    assert ("Nothing changed" in r.stdout) is (asked and answer == "n\n")
    if want is None:
        assert "AS ROOT" not in r.stdout and r.returncode == (2 if argument == "other" else 1 if queued else 0), r.stdout + r.stderr
    else:
        assert r.returncode == 0 and f"AS ROOT: bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/{want}\n" in r.stdout, r.stdout + r.stderr
        assert ("stays on version 0.1.6" in r.stdout) is (argument == "hold")


# --- the tested images ------------------------------------------------------------------------------------------------------------------------------------------------------
A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64


def test_the_list_of_tested_images(tmp_path, capsys):
    f = tmp_path / "t.json"
    out = lambda *a: (ti.main(list(a), f), capsys.readouterr().out.strip())
    assert out("show", "0.1.6", "tgos") == (0, "") and out("keys", "0.1.6") == (0, "") and out("before", "0.1.6") == (0, "")
    assert out("add", "0.1.6", f"tgos={A}", f"tgos-nvidia={B}")[0] == 0
    assert out("show", "0.1.6", "tgos-nvidia") == (0, B) and json.loads(out("keys", "0.1.6")[1]) == ti.shipped_keys()
    assert out("add", "0.1.6", f"tgos={A}", f"tgos-nvidia={B}")[0] == 0                                             # the same again is fine
    assert out("add", "0.1.6", f"tgos={B}", f"tgos-nvidia={B}")[0] == 1                                             # a published version never changes
    for bad in (["add", "0.1.7", f"tgos={A}"], ["add", "0.1.7", f"tgos={A}", "tgos-nvidia=latest"], ["add", "next", f"tgos={A}", f"tgos-nvidia={B}"], ["add"], []):
        assert ti.main(bad, f) == 2
    for v in ("0.1.10", "0.1.9"):
        assert out("add", v, f"tgos={A}", f"tgos-nvidia={B}")[0] == 0
    assert [out("before", v)[1] for v in ("0.1.11", "0.1.10", "0.1.9", "0.1.6")] == ["0.1.10", "0.1.9", "0.1.6", ""]      # by number, not by letter


def test_the_recorded_keys_are_those_of_the_image():
    doc = json.loads(ti.FILE.read_text()) if ti.FILE.exists() else {}
    version = re.search(r'__version__ = "(.*)"', (REPO / "src/tgos/__init__.py").read_text())[1]
    assert version not in doc or doc[version]["keys"] == ti.shipped_keys()


# --- the workflow on GitHub -------------------------------------------------------------------------------------------------------------------------------------------------
WORKFLOW = yaml.safe_load((GITHUB / "workflows/image.yml").read_text())
JOBS = WORKFLOW["jobs"]


def test_the_workflow_gives_away_as_little_as_possible():
    on = WORKFLOW[True]                                                                                             # YAML 1.1 reads the key "on" as true
    assert set(on) == {"push", "workflow_dispatch"} and set(on["push"]) == {"tags"} and WORKFLOW["permissions"] == {}
    for job in JOBS.values():
        assert job["permissions"] == {"contents": "read", "packages": "write"}
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", step["uses"]) and step["with"] == {"persist-credentials": False}
            assert "${{" not in step.get("run", "")                                                                 # values reach the scripts through the environment only
    assert [j for j, job in JOBS.items() if "secrets." in json.dumps(job)] == ["sign"]


def test_a_trial_run_uploads_nothing_and_only_a_person_gives_a_version_to_all_pcs():
    """Review UY-2: a run by hand on an old tag published that version and moved "stable" back to it on every PC."""
    push = "github.event_name == 'push'"
    assert JOBS["sign"]["if"] == push and JOBS["sign"]["needs"] == "build"
    assert [s.get("if") for s in JOBS["build"]["steps"] if "upload.sh" in s.get("run", "")] == [push]
    assert JOBS["stable"]["if"] == "github.event_name == 'workflow_dispatch' && inputs.version != ''" and "needs" not in JOBS["stable"]
    assert JOBS["build"]["if"] == "github.event_name == 'push' || inputs.version == ''"
    moves = [f.name for f in (GITHUB / "scripts").glob("*.sh") if re.search(r'"docker://\S+:stable"\s*$', f.read_text(), re.M)]
    assert moves == ["stable-in-container.sh"]


def test_the_workflow_publishes_where_the_image_looks():
    owner = SRC["desktop"].split("/")[1]
    matrix = JOBS["build"]["strategy"]["matrix"]["include"]
    assert [f"ghcr.io/{owner}/{m['name']}" for m in matrix] == [SRC["desktop"], SRC["nvidia-open"]] and [m["variant"] for m in matrix] == ["desktop", "nvidia-open"]
    assert list(ti.NAMES) == [SRC[v].rsplit("/", 1)[1] for v in ("desktop", "nvidia-open")]
    assert 'TOOLS="$DESKTOP_BASE"' in (GITHUB / "scripts/common.sh").read_text()                                     # the tools are pinned with the base
    assert len(re.findall(r"@sha256:[0-9a-f]{64}\b", (REPO / "lab/bases.sh").read_text())) == 2
    assert f"DESKTOP_BASE={re.search(r'^ARG BASE_IMAGE=(.*)$', (REPO / 'image/Containerfile').read_text(), re.M)[1]}\n" in (REPO / "lab/bases.sh").read_text()


def test_every_variable_reaches_the_container_and_no_secret_is_on_a_command_line():
    """sudo drops the environment: a variable that is passed on with "-e NAME" has to be in the list of common.sh."""
    kept = re.search(r"--preserve-env=(\S+)", (GITHUB / "scripts/common.sh").read_text())[1].split(",")
    for name in ("build.sh", "upload.sh", "sign.sh", "stable.sh"):
        text = (GITHUB / "scripts" / name).read_text()
        passed = re.findall(r" -e ([A-Z_]+)(?= |$)", text, re.M)
        assert passed and set(passed) <= set(kept), name
        assert not re.search(r"-e (TOKEN|SIGNING_KEY)=", text)
    steps = [s for job in JOBS.values() for s in job["steps"] if "env" in s]
    assert {k for s in steps for k in s["env"]} - {"MUST_MATCH", "TAG", "VERSION"} <= set(kept)


KEYS = json.dumps(["a key"])
SKOPEO = """#!/usr/bin/env bash
# stand-in: writes down what it was asked to do (with the keys of the rule in use), and answers like a registry that holds $UPLOADED
policy=""; [[ "$1" == --policy ]] && policy=" [$(grep -o '"keyDatas":[^]]*' "$2")]"
echo "$*$policy" >>"$LOG"
case "$*$policy" in
  *inspect*--no-creds*) [[ "$PRIVATE" != 1 ]] || { echo denied >&2; exit 1; }; echo "$UPLOADED" ;;
  *inspect*io.tgos.version*) [[ -n "$NOW_STABLE" ]] || exit 1; echo "$NOW_STABLE" ;;
  *inspect*) echo "$UPLOADED" ;;
  generate-sigstore-key*) echo x >"$TMP_KEYS/other.pub" ;;
  login*) cat >/dev/null ;;
  *"[$REFUSED"*) exit 1 ;;
  *'"keyDatas":["eAo='*) exit "${WRONG_KEY_RC:-1}" ;;
esac
"""


def in_container(tmp_path: Path, script: str, **env) -> tuple[subprocess.CompletedProcess, list[str]]:
    keys = tmp_path / "keys"
    keys.mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/skopeo").write_text(SKOPEO)
    (tmp_path / "bin/skopeo").chmod(0o755)
    for name in (script, "registry.sh"):
        text = (GITHUB / "scripts" / name).read_text().replace("/keys", str(keys)).replace("/etc/containers/registries.d", str(tmp_path)).replace("source /registry.sh", f"source '{tmp_path}/registry.sh'")
        (tmp_path / name).write_text(text)
    e = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "TMP_KEYS": str(keys), "UPLOADED": A, "TOKEN": "t", "OWNER": "somebody", "REGISTRY": "ghcr.io",
         "PRIVATE": "0", "NOW_STABLE": "", "REFUSED": "nothing", "D_tgos": A, "D_nvidia": A} | env
    r = subprocess.run(["bash", str(tmp_path / script)], env=e, capture_output=True, text=True)
    return r, (tmp_path / "log").read_text().splitlines() if (tmp_path / "log").exists() else []


def sign(tmp_path, **env):
    return in_container(tmp_path, "sign-in-container.sh", **({"SIGNING_KEY": "the passphrase\nline 1 of the key\nline 2\n", "RUN": "77", "VER": "0.1.7", "KEYS_NOW": '["now"]', "BEFORE": "0.1.6", "KEYS_BEFORE": '["before"]'} | env))


def stable(tmp_path, **env):
    return in_container(tmp_path, "stable-in-container.sh", **({"VERSION": "0.1.7", "KEYS": json.dumps({"0.1.6": ["six"], "0.1.7": ["seven"], "0.1.8": ["eight"]})} | env))


@linux
def test_the_signing_step_signs_the_tested_digest_and_moves_nothing(tmp_path):
    r, log = sign(tmp_path)
    assert r.returncode == 0, r.stderr
    signed = [c for c in log if "--sign-by-sigstore-private-key" in c]
    assert [c.split("docker://", 1)[1] for c in signed] == [f"ghcr.io/somebody/{n}@{A} docker://ghcr.io/somebody/{n}:0.1.7" for n in ("tgos", "tgos-nvidia")]
    assert not [c for c in log if ":stable" in c]
    checks = [re.search(r'"keyDatas":\["(\w+)', c)[1] for c in log if "--policy" in c]
    assert checks == ["now", "before", "eAo"] * 2                                                                    # like a PC with this version, like one with the version before, and with a key that did not sign
    assert (tmp_path / "keys/pass").read_text() == "the passphrase" and (tmp_path / "keys/private").read_text() == "line 1 of the key\nline 2\n\n"


@linux
def test_the_first_version_has_no_version_before(tmp_path):
    r, log = sign(tmp_path, BEFORE="", KEYS_BEFORE="")
    assert r.returncode == 0 and len([c for c in log if "--policy" in c]) == 4


@linux
@pytest.mark.parametrize("env, signs", [({"UPLOADED": B}, False), ({"D_tgos": ""}, False), ({"D_nvidia": "stable"}, True), ({"D_nvidia": B}, True), ({"WRONG_KEY_RC": "0"}, True),
                                        ({"REFUSED": '"keyDatas":["now'}, True), ({"REFUSED": '"keyDatas":["before'}, True)])
def test_the_signing_step_fails_if_anything_is_wrong(tmp_path, env, signs):
    """Another image in the registry, a digest that is missing or none, the second image wrong, a check that accepts every key, a secret that is none of the keys in the image, or a new key that
    no installed PC knows (review UY-5: every check was green, and every PC would have refused the update)."""
    r, log = sign(tmp_path, **env)
    assert r.returncode != 0 and bool([c for c in log if "--sign-by-sigstore-private-key" in c]) is signs
    if "before" in env.get("REFUSED", ""):
        assert "refused by every PC that runs 0.1.6" in r.stderr


@linux
@pytest.mark.parametrize("now, checked_with", [("", ["seven"]), ("0.1.6", ["seven", "six"]), ("0.1.8", ["seven", "eight"])])
def test_a_version_for_all_pcs_forwards_and_back(tmp_path, now, checked_with):
    r, log = stable(tmp_path, NOW_STABLE=now)
    assert r.returncode == 0, r.stderr
    assert [re.search(r'"keyDatas":\["(\w+)', c)[1] for c in log if "--policy" in c] == checked_with * 2
    moved = [i for i, c in enumerate(log) if c.endswith(":stable") and c.startswith("copy")]
    assert moved == [len(log) - 2, len(log) - 1] and "--sign-by" not in " ".join(log)                                 # the very last steps, for both images, and without the signing key


@linux
@pytest.mark.parametrize("env, says", [({"PRIVATE": "1"}, "still private"), ({"UPLOADED": B}, "not the tested image"), ({"REFUSED": '"keyDatas":["seven'}, "no valid signature"),
                                       ({"NOW_STABLE": "0.1.6", "REFUSED": '"keyDatas":["six'}, "PCs with 0.1.6 would refuse"), ({"D_nvidia": ""}, "not a digest")])
def test_stable_does_not_move_if_a_pc_could_not_take_the_version(tmp_path, env, says):
    """Review PC-6 and UY-4: the check was logged in. A package is private at first, and then no PC can load it, although the workflow says "published"."""
    r, log = stable(tmp_path, **env)
    assert r.returncode != 0 and says in r.stderr and not [c for c in log if c.startswith("copy") and c.endswith(":stable")]


@linux
def test_the_scripts_are_valid_and_use_unix_line_ends():
    for f in (GITHUB / "scripts").glob("*.sh"):
        assert "docker run" not in f.read_text(), "docker refuses images with more than 127 layers"
        assert b"\r" not in f.read_bytes() and subprocess.run(["bash", "-n", str(f)]).returncode == 0, f


# --- the release run (second review of 0.1.6) ---------------------------------------------------------------------------------------------------------------------------------
def test_every_build_gives_the_context_the_same_times_and_the_lab_checks_other_times():
    """GH-1: --rewrite-timestamp lowers only times later than the base's date. A context file older than that kept its time in the lab, while GitHub's checkout is always newer and
    was lowered: the first release on a newer Bazzite base would have stopped on GitHub. The lab's reproducibility check starts from other times, so it would see such a difference."""
    build = (REPO / "lab/image-build.sh").read_text()
    fn = build[build.index("\nbuild() {"):build.index("\n}\n", build.index("\nbuild() {"))]
    assert fn.index('find "$CTX" -exec touch -h -d "@$SDE" {} +') < fn.index("podman build")
    repro = build[build.index("if (( REPRO )); then"):]
    assert repro.index('touch -h -d "@$((SDE - 30 * 86400))"') < repro.index('build "$TAG-repro"')


def test_steps_3_to_6_run_only_on_the_images_that_passed_step_2():
    """GH-2: step 2 tests the copies in the lab registry, steps 3 to 6 use the storage, and running step 1's script again rewrites the registry and release.txt as well. So step 2
    leaves a record of what passed, and GitHub may sign only that."""
    rel = (REPO / "lab/release-all.sh").read_text()
    assert rel.index('rm -f "$TESTED"') < rel.index('"$L/release-build.sh"') < rel.index('"$L/release-test.sh"') < rel.index('ids > "$TESTED"') < rel.index("3. ISOs")
    assert re.search(r'^case "\$START" in 1\) ;; 2\) same_as_built ;; \*\) same_as_tested ;; esac$', rel, re.M)
    six = rel[rel.index("6. the digests for GitHub"):]
    assert six.index("same_as_tested") < six.index('tested-images.py" add')


def test_the_test_of_the_real_way_judges_what_it_sees():
    """LAB-PKEXEC: over ssh, pkexec has no agent and no terminal, so the helper runs as root; and every step is judged."""
    t = (REPO / "lab/github-update-test.sh").read_text()
    assert "| ujust" not in t and t.count("| sudo ujust tgos-updates") == 4 and t.count("\nexpect ") >= 18
    assert t.rstrip().endswith('| tee -a "$EV/github-update.txt"') and "RESULT: FAIL" in t
