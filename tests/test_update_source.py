"""Updates from GitHub: the rule in the image that only signed images of the project are accepted, the address in the installer, the helper for the user, and the workflow that may sign only what
passed the release test. Many tests come from the review of 0.1.6 (evidence/fixes/updates/review-0.1.6.md)."""
from __future__ import annotations

import base64
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import stat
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
KEY_FILES = sorted({k for rules in us.rules_for(SRC).values() for r in rules for k in r["keyPaths"]})              # with the key of the developer builds, once there is one (D-360)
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
    docker = out["transports"]["docker"]
    ours = {scope: docker.pop(scope) for scope in us.rules_for(SRC)}
    assert ours == us.rules_for(SRC) and ours[SRC["namespace"]] == RULE and out == BAZZITE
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


def base(tmp_path, monkeypatch, *updater, variant="desktop"):
    for d in ("etc/containers/registries.d", "etc/pki/containers", "usr/share/tgos", *updater):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps(BAZZITE))
    for d in updater:
        (tmp_path / d / "config.ini").write_text(UPDATER)
    (tmp_path / "usr/share/tgos/image-info.json").write_text('{"name": "TGOS"}')
    for k in KEY_FILES:
        shutil.copy(FILES / k.lstrip("/"), tmp_path / "etc/pki/containers")
    monkeypatch.setattr("sys.argv", ["update-source.py", "--source", str(REPO / "data/update-source.json"), "--variant", variant, "--root", str(tmp_path)])


@pytest.mark.parametrize("variant, updater", [("desktop", "etc/bazzite-updater"), ("nvidia-open", "usr/share/bazzite-updater")])
def test_what_the_build_writes(tmp_path, variant, updater, monkeypatch, capsys):
    """Bazzite 45.20261221 moved the updater's configuration from /etc to /usr/share (E-479)."""
    base(tmp_path, monkeypatch, updater, variant=variant)
    assert us.main() == 0
    read = lambda f: json.loads((tmp_path / f).read_text())
    assert read("usr/share/tgos/image-info.json") == {"name": "TGOS", "variant": variant, "update_source": f"{SRC[variant]}:stable"}
    assert yaml.safe_load((tmp_path / "etc/containers/registries.d/tgos.yaml").read_text()) == {"docker": {SRC["namespace"]: {"use-sigstore-attachments": True}}}
    assert read("etc/containers/policy.json") == us.with_rules(BAZZITE, SRC) and read("usr/share/tgos/update-rules.json") == us.rules_for(SRC)
    assert (tmp_path / updater / "config.ini").read_text() == UPDATER_TGOS


@pytest.mark.parametrize("updater", [(), ("etc/bazzite-updater", "usr/share/bazzite-updater"), ("usr/lib/bazzite-updater",)])
def test_a_base_whose_updater_has_no_configuration_or_two_stops_the_build(tmp_path, updater, monkeypatch):
    """With two of them the build cannot know which one the updater reads."""
    base(tmp_path, monkeypatch, *updater)
    with pytest.raises(SystemExit, match=f"there are {len([u for u in updater if 'lib' not in u])}"):
        us.main()


@pytest.mark.parametrize("change", [lambda c: c.replace("[Rebase]", "[Other]"), lambda c: c.replace("systemRollbackCommand=bazzite-rollback-helper rollback -y\n", "")])
def test_two_pages_of_bazzites_updater_are_off(change):
    """Review PC-5: the rebase page's "older version" is one of Bazzite. Second review: "Rollback Last Update" only swaps two versions, and the updater installs the bad one again
    the next day; an empty command hides the card. A base whose updater looks different stops the build."""
    assert us.without_rebase(UPDATER) == UPDATER_TGOS and "systemRollbackCommand=\n" in UPDATER_TGOS and "[Rebase]\nenabled=false" in UPDATER_TGOS
    commented = "[Rebase]\n# invalid ostree data always disables the rebase page.\n\nenabled=true"            # as in 45.20261221
    assert us.without_rebase(UPDATER.replace("[Rebase]\nenabled=true", commented)) == UPDATER_TGOS.replace("[Rebase]\nenabled=false", commented.replace("=true", "=false"))
    with pytest.raises(SystemExit):
        us.without_rebase(change(UPDATER))


def test_the_switch_for_automatic_updates_stays_in_the_updaters_settings():
    """Bazzite's testing-45.20261229 brings `allowChangingAutoUpdates=false`: the switch is gone, while the updater's page says "You can turn them on in Settings" (E-1179)."""
    newer = "\n[AutomaticUpdates]\n# gives the ability to toggle on/off automatic updates within the GUI\nallowChangingAutoUpdates=%s\nautomaticUpdateTimer=uupd.timer\n"
    assert us.without_rebase(UPDATER + newer % "false") == us.without_rebase(UPDATER + newer % "true") == UPDATER_TGOS + newer % "true"
    for other in (newer.replace("Updates=%s", "Updates = %s"), newer + newer):                  # another way to write it, or two of them
        with pytest.raises(SystemExit):
            us.without_rebase(UPDATER + other.replace("%s", "false"))


@pytest.mark.parametrize("change", [lambda d: d.update(desktop="ghcr.io/mattgrass2001-bit/tgos"), lambda d: d.update({"nvidia-open": "ghcr.io/mattgrass2001-bit/tgos-nvidia"}),
                                    lambda d: d.update(desktop="ghcr.io/someone-else/tgos-dev"), lambda d: d.update({"nvidia-open": d["desktop"]}), lambda d: d.update(tag="")])
def test_the_developer_builds_have_addresses_of_their_own(tmp_path, change):
    """A signature names its repository, and the rule of every PC (matchRepository) accepts it only for the repository it loads from. For PCs with 0.1.6 to 0.1.10, which trust one key for
    everything, that alone keeps the developer builds apart; later versions have a key of their own for them, too (D-360). So their addresses must never be those of the tested versions."""
    assert {k: v for k, v in SRC["dev"].items() if k != "keys"} == {"desktop": SRC["desktop"] + "-dev", "nvidia-open": SRC["nvidia-open"] + "-dev", "tag": "latest"}
    assert all(r["signedIdentity"] == {"type": "matchRepository"} for rules in us.rules_for(SRC).values() for r in rules)
    src = json.loads((REPO / "data/update-source.json").read_text())
    change(src["dev"])
    (tmp_path / "s.json").write_text(json.dumps(src))
    with pytest.raises(SystemExit):
        us.load_source(tmp_path / "s.json")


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
def rule(tmp_path: Path, policy, monkeypatch, default=None, skopeo="/nonexistent/skopeo"):
    m = module("update_rule", FILES / "usr/libexec/tgos/tgos-update-rule")
    monkeypatch.setattr(m, "SKOPEO", str(skopeo))
    monkeypatch.setattr(m, "ROOT_UID", os.geteuid())           # the files of the test are the test user's, as root's are on a PC (failed for any run that is not root's)
    (tmp_path / "etc").mkdir()
    (tmp_path / "rules.json").write_text(json.dumps(us.rules_for(SRC)))
    if policy is not None:
        (tmp_path / "etc/policy.json").write_text(policy if isinstance(policy, str) else json.dumps(policy))
    if default is not None:
        (tmp_path / "default.json").write_text(json.dumps(default))
    for name, f in (("RULES", "rules.json"), ("POLICY", "etc/policy.json"), ("FROM_IMAGE", "default.json"), ("ROOTS_OWN", "roots-own.json"),
                    ("ETC", "etc"), ("IMAGE_ETC", "usr-etc")):
        monkeypatch.setattr(m, name, tmp_path / f)
    for k in KEY_FILES:                                         # the keys that the rule names, the PC's and the image's (KI-101), both as shipped
        for d in ("etc", "usr-etc"):
            (tmp_path / d / k[len("/etc/"):]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(FILES / k.lstrip("/"), tmp_path / d / k[len("/etc/"):])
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
    out = capsys.readouterr().out
    put_back, narrower = any(rules.get(k) != v for k, v in us.rules_for(SRC).items()), any(k != SRC["namespace"] for k in rules)
    assert rc == 0 and written and ("put back the rule" in out) is put_back and ("would have won over TGOS's rule:" in out) is narrower   # the journal says which (F4)
    assert docker.pop(SRC["namespace"]) == RULE                                                                       # and the owner's own rule is still there
    assert docker == BAZZITE["transports"]["docker"] | OWN | {k: v for k, v in us.rules_for(SRC).items() if k != SRC["namespace"]}


def test_a_policy_in_roots_home_is_named_in_the_journal(tmp_path, monkeypatch, capsys):
    """Third review, F3: that file wins for everything root runs by hand, survives updates, and this program cannot repair it. The updater and the helper do not use it."""
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    assert rule(tmp_path / "a", us.with_rules(BAZZITE, SRC), monkeypatch)[0] == 0 and "of its own" not in capsys.readouterr().out
    (tmp_path / "b" / "roots-own.json").write_text("{}")
    rc, _, written = rule(tmp_path / "b", us.with_rules(BAZZITE, SRC), monkeypatch)
    out = capsys.readouterr().out
    assert rc == 0 and not written and "<4>root has a container policy of its own" in out and "only with TGOS's signature" in out
    unit = (FILES / "usr/lib/systemd/system/tgos-update-rule.service").read_text()
    assert "ProtectHome=read-only" in unit and "ReadWritePaths=/etc/containers" in unit


def test_a_missing_file_comes_back(tmp_path, monkeypatch):
    rc, text, _ = rule(tmp_path, None, monkeypatch, default=us.with_rules(BAZZITE, SRC))
    assert rc == 0 and json.loads(text) == us.with_rules(BAZZITE, SRC)


NO_POLICY = ["", "\0" * 300, "{ not json", json.dumps({"default": ANY})[:-4], "[]", "null", '"text"', "{}", '{"transports": {"docker": {}}}',
             *(json.dumps({"default": ANY, "transports": t}) for t in ([], None, {"docker": [1]}))]


TAKES_IT = "Error: determining manifest MIME type for dir:/nonexistent: open /nonexistent/manifest.json: no such file or directory"


def a_skopeo(tmp_path: Path, says: str, says_of_the_new_one: str = TAKES_IT) -> Path:
    """A stand-in: the words and the way out of the image's skopeo 1.25.1 (`skopeo --policy FILE copy dir:/nonexistent dir:/nonexistent`), and a note of what it was asked. It says SAYS of the PC's
    file, and SAYS_OF_THE_NEW_ONE of what would go in its place."""
    f = tmp_path / "skopeo"
    f.write_text(f"#!/bin/sh\necho \"$@\" >> {tmp_path}/asked\ncase $2 in */etc/policy.json) echo '{says}' >&2;; *) echo '{says_of_the_new_one}' >&2;; esac\nexit 1\n")
    f.chmod(0o755)
    return f


SLIPS = {"a comment": lambda p: json.dumps(p | {"comment": "mine"}), "a key twice": lambda p: json.dumps(p)[:-1] + ', "default": [{"type": "reject"}]}',
         "a wrong word": lambda p: json.dumps(p | {"default": [{"type": "rejct"}]}), "an empty list": lambda p: json.dumps(p | {"default": p["default"], "transports": p["transports"] | {"oci": {"": []}}})}


@pytest.mark.parametrize("slip", SLIPS)
def test_a_slip_that_only_the_container_tools_see_is_repaired_too(tmp_path, monkeypatch, capsys, slip):
    """The file is JSON, and yet skopeo, podman and bootc refuse all of it: every update failed, and at every start this program said that all was well (review of E-760)."""
    good, text = us.with_rules(BAZZITE, SRC), SLIPS[slip](us.with_rules(BAZZITE, SRC) | {"default": [{"type": "reject"}]})
    real = shutil.which("skopeo")                              # where there is one that knows this version's rule (1.13.3 doesn't), it judges the file itself
    (tmp_path / "good.json").write_text(json.dumps(good))
    if real and "invalid policy" in subprocess.run([real, "--policy", str(tmp_path / "good.json"), "copy", "dir:/nonexistent", "dir:/nonexistent"], capture_output=True, text=True).stderr:
        real = None
    for n, skopeo in enumerate([a_skopeo(tmp_path, 'Error: loading trust policy: invalid policy in "x": Unknown key "comment"'), *([real] if real else [])]):
        (tmp_path / str(n)).mkdir()
        rc, now, written = rule(tmp_path / str(n), text, monkeypatch, default=good, skopeo=skopeo)
        out = capsys.readouterr().out
        assert rc == 0 and written and json.loads(now) == good and "is damaged (invalid policy in " in out, out
        assert (tmp_path / str(n) / "etc/policy.json.damaged").read_text() == text
    copy = "copy dir:/nonexistent dir:/nonexistent"
    assert (tmp_path / "asked").read_text().splitlines() == [f"--policy {tmp_path}/0/etc/policy.json {copy}", *[f"--policy /dev/stdin {copy}"] * 2]


@pytest.mark.parametrize("image", [None, "{", "[]", "{}", "a slip of its own"])
def test_where_nothing_can_take_the_damaged_files_place_the_program_ends_with_an_error(tmp_path, monkeypatch, capsys, image):
    """It said that updates are accepted only with TGOS's signature, and ended with 0, while no update could be loaded."""
    good = us.with_rules(BAZZITE, SRC)
    text = SLIPS["a comment"](good)
    if image is not None:
        (tmp_path / "default.json").write_text(json.dumps(good | {"x": 1}) if image.startswith("a") else image)
    f = tmp_path / "skopeo"                                    # it knows the rule, and no key but those of a policy
    f.write_text("#!/usr/bin/env python3\nimport json, sys\np = json.load(open(sys.argv[2]))\n"
                 "sys.exit(f'Error: loading trust policy: invalid policy in \"{sys.argv[2]}\": Unknown key' if set(p) - {'default', 'transports'} else 'Error: no manifest')\n")
    f.chmod(0o755)
    rc, now, written = rule(tmp_path, text, monkeypatch, skopeo=f)
    out = capsys.readouterr().out
    assert rc == 1 and now == text and not written and "Unknown key): updates cannot be loaded. And the image's copy cannot take its place (" in out and "<3>" in out and "accepted only with" not in out
    assert not list((tmp_path / "etc").glob("policy.json.damaged*"))


def test_a_skopeo_that_refuses_the_images_copy_too_shows_no_damage(tmp_path, monkeypatch, capsys):
    """One that is too old for the rule itself calls each file invalid: the person's own rules would be gone for nothing."""
    policy = us.with_rules(BAZZITE, SRC)
    policy["transports"]["docker"] |= OWN
    no = 'Error: loading trust policy: invalid policy in "x": Unknown key "keyPaths"'
    rc, now, written = rule(tmp_path, policy, monkeypatch, default=us.with_rules(BAZZITE, SRC), skopeo=a_skopeo(tmp_path, no, no))
    assert rc == 0 and not written and json.loads(now) == policy and "damaged" not in capsys.readouterr().out and len((tmp_path / "asked").read_text().splitlines()) == 2


@pytest.mark.parametrize("says", [TAKES_IT, "Error: something else", ""])
def test_a_file_that_the_container_tools_take_or_do_not_judge_stays(tmp_path, monkeypatch, says):
    policy = us.with_rules(BAZZITE, SRC)
    policy["transports"]["docker"] |= OWN
    rc, now, written = rule(tmp_path, policy, monkeypatch, default=us.with_rules(BAZZITE, SRC), skopeo=a_skopeo(tmp_path, says))
    assert rc == 0 and not written and json.loads(now) == policy and (tmp_path / "asked").exists() and not (tmp_path / "etc/policy.json.damaged").exists()


def test_a_damaged_file_that_stays_still_gets_the_rule_and_roots_rights(tmp_path, monkeypatch, capsys):
    """Nothing can take its place, and whoever repairs it by hand finds TGOS's rule in it. Until then nobody else may write it."""
    f = a_skopeo(tmp_path, 'Error: loading trust policy: invalid policy in "x": Unknown key "comment"')
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/policy.json").write_text("")
    monkeypatch.setattr(Path, "mkdir", (lambda real: lambda self, *a, **k: real(self, *a, **k | {"exist_ok": True}))(Path.mkdir))
    (tmp_path / "etc/policy.json").chmod(0o666)
    rc, now, written = rule(tmp_path, json.dumps(BAZZITE | {"comment": 1}), monkeypatch, skopeo=f)
    assert rc == 1 and written and json.loads(now) == us.with_rules(BAZZITE, SRC) | {"comment": 1} and stat.S_IMODE((tmp_path / "etc/policy.json").stat().st_mode) == 0o644


def test_a_kept_file_that_is_a_link_to_the_damaged_one_keeps_nothing(tmp_path, monkeypatch, capsys):
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/policy.json.damaged").symlink_to("policy.json")
    monkeypatch.setattr(Path, "mkdir", (lambda real: lambda self, *a, **k: real(self, *a, **k | {"exist_ok": True}))(Path.mkdir))
    assert rule(tmp_path, "{ my own registry", monkeypatch, default=us.with_rules(BAZZITE, SRC))[0] == 0
    assert [f.read_text() for f in (tmp_path / "etc").glob("policy.json.damaged-*")] == ["{ my own registry"]


def test_no_kept_file_is_written_over_or_kept_twice(tmp_path, monkeypatch, capsys):
    """The third slip of one day took the place of the second, which was the only one with the person's own registry."""
    good, texts = us.with_rules(BAZZITE, SRC), ["", "{ my own registry", "{", "{ my own registry", ""]
    rule(tmp_path, good, monkeypatch, default=good)
    m = module("update_rule_again", FILES / "usr/libexec/tgos/tgos-update-rule")
    for name in ("RULES", "POLICY", "FROM_IMAGE", "ROOTS_OWN", "ETC", "IMAGE_ETC"):
        monkeypatch.setattr(m, name, tmp_path / {"RULES": "rules.json", "POLICY": "etc/policy.json", "FROM_IMAGE": "default.json", "ROOTS_OWN": "none", "ETC": "etc", "IMAGE_ETC": "usr-etc"}[name])
    monkeypatch.setattr(m, "ROOT_UID", os.geteuid())
    monkeypatch.setattr(m.time, "strftime", lambda _: "2026-12-24")
    for text in texts:
        m.POLICY.write_text(text)
        assert m.main() == 0 and json.loads(m.POLICY.read_text()) == good
    kept = {f.name.removeprefix("policy.json.damaged"): f.read_text() for f in (tmp_path / "etc").glob("policy.json.damaged*")}
    assert kept == {"": "", "-2026-12-24": "{ my own registry", "-2026-12-24-2": "{"}


def test_the_images_own_file_costs_no_question(tmp_path, monkeypatch):
    good = us.with_rules(BAZZITE, SRC)
    assert rule(tmp_path, good, monkeypatch, default=good, skopeo=a_skopeo(tmp_path, "x"))[0] == 0 and not (tmp_path / "asked").exists()


def test_a_second_damaged_file_does_not_destroy_the_first_one_that_was_kept(tmp_path, monkeypatch, capsys):
    """A person's own rules can be only in there, as the journal says."""
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/policy.json.damaged").write_text("my own rules")
    monkeypatch.setattr(Path, "mkdir", (lambda real: lambda self, *a, **k: real(self, *a, **k | {"exist_ok": True}))(Path.mkdir))
    for _ in range(2):
        rc, now, written = rule(tmp_path, "", monkeypatch, default=us.with_rules(BAZZITE, SRC))
        assert rc == 0 and written and json.loads(now) == us.with_rules(BAZZITE, SRC)
    assert (tmp_path / "etc/policy.json.damaged").read_text() == "my own rules"
    later, = (tmp_path / "etc").glob("policy.json.damaged-*")
    assert later.read_text() == "" and later.name in capsys.readouterr().out


@pytest.mark.parametrize("text", NO_POLICY, ids=lambda t: t[:40].replace("\0", "0"))
def test_a_damaged_file_is_replaced_by_the_images_and_is_never_less_strict(tmp_path, monkeypatch, capsys, text):
    """E-760, D-388: it was left alone before, and every update failed from then on. The container tools load nothing with such a file (the image's own skopeo refuses each of these), so whatever takes its place must refuse all that
    the image's own copy refuses (INV-16): also when the image's copy lacks TGOS's rule, or has another one."""
    for n, image in enumerate((us.with_rules(BAZZITE, SRC), BAZZITE)):
        (tmp_path / str(n)).mkdir()
        rc, now, written = rule(tmp_path / str(n), text, monkeypatch, default=image)
        assert rc == 0 and written and json.loads(now) == us.with_rules(BAZZITE, SRC) and json.loads(now)["default"] == [{"type": "reject"}]
        kept = tmp_path / str(n) / "etc/policy.json.damaged"
        assert kept.read_text() == text and stat.S_IMODE(kept.stat().st_mode) == 0o600 and stat.S_IMODE((tmp_path / str(n) / "etc/policy.json").stat().st_mode) == 0o644
        out = capsys.readouterr().out
        assert "<4>" in out and "is damaged (" in out and "put back the rule that updates must be signed (the file was damaged)" in out


@pytest.mark.parametrize("image", [None, "{", "[]"])
def test_a_damaged_file_stays_when_the_images_copy_cannot_be_read_either(tmp_path, monkeypatch, capsys, image):
    """Nothing is made up: no update is loaded then, and the journal says it."""
    if image is not None:
        (tmp_path / "default.json").write_text(image)
    rc, text, written = rule(tmp_path, "{ not json", monkeypatch)
    assert rc == 1 and text == "{ not json" and not written and "updates cannot be loaded" in capsys.readouterr().out and not (tmp_path / "etc/policy.json.damaged").exists()


def test_a_rule_that_would_win_is_named_in_the_journal(tmp_path, monkeypatch, capsys):
    policy = us.with_rules(BAZZITE, SRC)
    policy["transports"]["docker"][SRC["desktop"] + ":stable"] = ANY
    assert rule(tmp_path, policy, monkeypatch)[0] == 0 and f"removed the rule for {SRC['desktop']}:stable" in capsys.readouterr().out


def test_the_service_runs_at_every_start_before_the_updater():
    unit, build = (FILES / "usr/lib/systemd/system/tgos-update-rule.service").read_text(), (REPO / "image/build/build.sh").read_text()
    assert "Before=uupd.service uupd-manual.service" in unit and "ReadWritePaths=/etc/containers" in unit and "ProtectSystem=strict" in unit
    assert re.search(r"^for u in .*\btgos-update-rule\.service\b.*; do$", build, re.M)


@pytest.mark.parametrize("unit", ["uupd.service", "uupd-manual.service", "rpm-ostreed.service", "bootc-fetch-apply-updates.service"])
def test_the_updater_follows_the_systems_rule_and_not_one_in_roots_home(unit):
    """Third review, F3: containers/image reads ~/.config/containers/policy.json before /etc. For root that file is in /var, survives every update, and tgos-update-rule cannot
    see it. Fourth review: a PC with local rpm-ostree changes is updated by rpm-ostreed, which does not get the updater's environment."""
    conf = (FILES / f"usr/lib/systemd/system/{unit}.d/10-tgos-policy.conf").read_text()
    assert re.search(r"^\[Service\]\nEnvironment=CONTAINERS_POLICY_JSON=/etc/containers/policy\.json$", conf, re.M)


@linux
@pytest.mark.parametrize("tool, rc, says", [("works", 0, "stays as the previous version"), ("complains", 0, "stays as the previous version"),
                                            ("refuses", 1, "The order did not change (see the message above)."), ("cancelled", 126, "You closed the password window, so nothing was changed.")])
def test_the_helper_judges_the_change_of_order_by_the_order(tmp_path, tool, rc, says):
    """A tool can change the order and still report an error (bootc 1.17.1 did, when /sysroot/ostree/bootc was missing), or be refused (a canceled password dialog). The
    order decides what the helper says. It has tgos-failed-updates use `ostree admin set-default` (tests/test_way_back_approved.py): `bootc rollback` refuses when the other version has local rpm-ostree changes, and the
    `rpm-ostree rollback` that the helper once advised puts a third version first if there is one (fourth review, tried with the real programs)."""
    test_the_helper_for_updates(tmp_path, "hold", "desktop", HELD_FROM_MENU, "y\n", rc, FIRST if rc == 0 else None, [says], [SWITCH], tool=tool)


@linux
def test_a_switch_that_loads_nothing_asks_for_no_restart(tmp_path):
    """Fourth review: "Restart the computer now." after bootc's "Image specification is unchanged." sent people into a restart for nothing."""
    test_the_helper_for_updates(tmp_path, "", "desktop", NORMAL, "", 0, SWITCH + "tgos:stable", ["Nothing had to be loaded, and no restart is needed."], ["Restart the computer now."], tool="unchanged")


# --- Bazzite's rollback and rebase helper (third review, F1 and F2) ---------------------------------------------------------------------------------------------------------------
BRH = FILES / "usr/bin/bazzite-rollback-helper"


@linux
@pytest.mark.parametrize("args, rc", [(["rollback", "-y"], 1), (["rebase", "stable", "-y"], 1), (["rebase", "bazzite-gnome:stable"], 1), (["list"], 1), ([], 0), (["help"], 0)])
def test_bazzites_rollback_and_rebase_helper_explains_the_tgos_way(tmp_path, args, rc):
    """Bazzite's helper rolls back with rpm-ostree, which the daily updater undoes the next day, and rebases to stock Bazzite. The Portal runs it with "-y && reboot"."""
    r = subprocess.run(["bash", str(BRH), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert r.returncode == rc and "ujust tgos-updates hold" in r.stdout and "rpm-ostree" not in r.stderr, r.stdout + r.stderr
    assert "go back to the previous version:  run   ujust tgos-updates back   in a terminal, and restart;" in r.stdout    # E-170
    assert "A rebase to another system's image would replace TGOS." in r.stdout and "also stays" not in r.stdout


@linux
@pytest.mark.parametrize("script", ["brh rollback -y && reboot", "brh rebase stable -y && reboot", "brh rebase testing -y && reboot", "bruh moment"])
def test_the_portals_actions_stop_before_the_restart(tmp_path, script):
    """The Bazzite Portal's actions, as /usr/share/yafti/yafti.yml of Bazzite 45.20261125 has them: nothing is rolled back or rebased, and the PC is not restarted."""
    (tmp_path / "bin").mkdir()
    for name, text in (("brh", f'exec bash "{BRH}" "$@"'), ("bazzite-rollback-helper", f'exec bash "{BRH}" "$@"'),
                       ("bruh", 'if [ "$1" = moment ]; then exec bazzite-rollback-helper rollback "$@"; fi\nexec bazzite-rollback-helper "$@"'),
                       ("reboot", f"touch '{tmp_path}/rebooted'"), ("rpm-ostree", f"touch '{tmp_path}/rpm-ostree'"), ("bootc", f"touch '{tmp_path}/bootc'")):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run(["bash", "-c", script], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
    assert r.returncode != 0 and "ujust tgos-updates hold" in r.stdout and not any((tmp_path / f).exists() for f in ("rebooted", "rpm-ostree", "bootc"))


rc = module("rollback_check", REPO / "image" / "build" / "rollback-check.py")
PORTAL = """screens:
  manage:
    actions:
      - id: "rebase-bazzite-stable"
        title: "Move to the stable update track"
        script: "brh rebase stable -y && reboot"
  troubleshoot:
    actions:
      - id: "rollback-bazzite"
        title: "Rollback to the prior Bazzite deployment"
        script: "brh rollback -y && reboot"
      - id: "verify"
        script: "ujust verify-image"
"""
BRUH = '#!/bin/bash\n\n# Check for special case "bruh moment"\nif [[ "$1" == "moment" ]]; then\n  exec bazzite-rollback-helper rollback "$@"\n  exit\nfi\n\n' \
       '# Otherwise, pass all arguments to bazzite-rollback-helper\nexec bazzite-rollback-helper "$@"\n'
NVIDIA_JUST = '# Switch between Nvidia image and NVK\n[group("nvidia")]\ntoggle-nvk:\n    #!/usr/bin/bash\n    rpm-ostree rebase ${CURRENT_URI}${NEW_IMAGE}\n'
VERIFY_JUST = 'alias verify := verify-image\nset shell := ["bash", "-c"]\n\n# Verify the image\nverify-image:\n    #!/usr/bin/bash\n    if x; then\n            pkexec rpm-ostree rebase "$TARGET"\n    fi\n'
TIPS = ["Packages installed in Distrobox can be exported~[View documentation](https://distrobox.it/)",
        "*Update break something?* You can roll back and pin the previous release or rebase by build date~[View our guide](https://docs.bazzite.gg/x/rolling_back_system_updates/)",
        "**H.264 hardware acceleration is supported out of the box.** No tweaks necessary!"]
TIPS_2 = ["*Need more control over your Flatpaks?* Check out Warehouse", "The `bazzite-rollback-helper` command can guide you for rolling back or rebasing to older Bazzite builds"]
TIPS_SV = ["Paket kan exporteras", "*Orsakade en uppdatering problem?* Du kan återgå~[Visa guide](https://docs.bazzite.gg/x/rolling_back_system_updates/)"]


def bazzite_root(root: Path, tips_done: bool = True) -> Path:
    """The parts of the image that rollback-check.py reads, as they are after TGOS's files were installed."""
    for d in ("usr/bin", "usr/libexec", "usr/share/yafti", "usr/share/applications", "usr/share/ublue-os/just", "usr/share/ublue-os/motd/tips/sv", "usr/share/ublue-os/docs/html",
              "usr/lib/systemd/system", "etc/profile.d"):
        (root / d).mkdir(parents=True)
    shutil.copy(BRH, root / "usr/bin/bazzite-rollback-helper")
    (root / "usr/bin/brh").symlink_to("bazzite-rollback-helper")
    (root / "usr/bin/bruh").write_text(BRUH)
    (root / "usr/bin/some-program").write_bytes(b"\x7fELF\0\0rpm-ostree rollback\0")                                # a binary is not read
    (root / "usr/share/yafti/yafti.yml").write_text(PORTAL)
    (root / "usr/share/applications/io.github.ublue_os.yafti_gtk.desktop").write_text("[Desktop Entry]\nName=Bazzite Portal\nExec=yafti_gtk.py /usr/share/yafti/yafti.yml\n")
    (root / "usr/share/ublue-os/just/40-nvidia.just").write_text(NVIDIA_JUST)
    (root / "usr/share/ublue-os/just/92-bazzite-verify.just").write_text(VERIFY_JUST)
    shutil.copy(FILES / "usr/share/ublue-os/just/60-custom.just", root / "usr/share/ublue-os/just/60-custom.just")
    (root / "usr/share/ublue-os/docs/html/rolling_back.html").write_text("<p>Run rpm-ostree rollback and then reboot</p>")   # Bazzite's handbook is not a program
    tips = root / "usr/share/ublue-os/motd/tips"
    (tips / "10-ublue.md").write_text("\n".join(TIPS) + "\n")
    (tips / "20-bazzite.md").write_text("\n".join(TIPS_2) + "\n")
    (tips / "sv/10-ublue.md").write_text("\n".join(TIPS_SV) + "\n")
    if tips_done:
        us.tgos_tips(tips)
    return root


@linux
def test_the_image_of_today_passes_the_check_for_other_ways_back(tmp_path):
    assert rc.check(bazzite_root(tmp_path)) == []


@linux
def test_every_file_that_tgos_installs_passes_the_check_for_other_ways_back(tmp_path):
    """build.sh installs every file of image/files and then runs rollback-check.py on the whole image. The unit tests did not, and a dev
    build stopped there (2026-12-15, tgos-update-kargs). Here all of TGOS's files are checked together, as in the build."""
    root = bazzite_root(tmp_path)
    shutil.copytree(FILES, root, symlinks=True, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    assert rc.check(root) == []
    assert rc.TIP.pattern == us.TIP.pattern and set(rc.KNOWN) == {("usr/share/ublue-os/just/60-custom.just", "tgos-updates"),
                                                                 ("usr/share/ublue-os/just/40-nvidia.just", "toggle-nvk"), ("usr/share/ublue-os/just/92-bazzite-verify.just", "verify-image"),
                                                                 ("usr/libexec/tgos/tgos-failed-updates", "")}    # `ujust tgos-updates back` (E-170, D-085)


def test_the_check_for_other_ways_back_still_stops_an_unknown_program_that_moves_versions(tmp_path):
    """Listing tgos-failed-updates must not open the door for others: the same command in another program, or in TGOS's own folder under
    another name, still stops the build."""
    root = bazzite_root(tmp_path)
    shutil.copytree(FILES, root, symlinks=True, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("usr/libexec/tgos/tgos-other", "usr/bin/helper"):
        (root / name).write_text("#!/bin/sh\nostree admin set-default 1\n")
    assert sorted(f.split(" runs ")[0] for f in rc.check(root)) == ["usr/bin/helper", "usr/libexec/tgos/tgos-other"]


def portal(root, a, b):
    f = root / "usr/share/yafti/yafti.yml"
    assert a in f.read_text()
    f.write_text(f.read_text().replace(a, b))


@linux
@pytest.mark.parametrize("change, says", [
    (lambda r: portal(r, "brh rollback -y && reboot", "pkexec rpm-ostree rollback && reboot"), "usr/share/yafti/yafti.yml runs `rpm-ostree rollback`"),
    (lambda r: portal(r, "brh rebase stable -y", "run0 rpm-ostree\trebase x"), "runs `rpm-ostree rebase`"),
    (lambda r: portal(r, 'script: "brh rollback -y && reboot"', "script: |\n          rpm-ostree \\\n            rollback"), "runs `rpm-ostree rollback`"),
    (lambda r: portal(r, 'script: "brh rollback -y && reboot"', 'script: "rpm-ostree\n          rollback"'), "runs `rpm-ostree rollback`"),
    (lambda r: portal(r, "brh rebase stable -y", "pkexec bootc switch ghcr.io/ublue-os/bazzite:stable"), "runs `bootc switch`"),
    (lambda r: portal(r, "brh rollback -y", "sudo ostree admin set-default 1"), "runs `ostree admin set-default`"),
    (lambda r: (r / "usr/share/ublue-os/just/80-bazzite.just").write_text("# x\n[group('system')]\nrollback-now ARG=\"\":\n    #!/usr/bin/bash\n    rpm-ostree rollback\n"),
     "usr/share/ublue-os/just/80-bazzite.just (recipe rollback-now) runs `rpm-ostree rollback`"),
    (lambda r: (r / "usr/share/ublue-os/just/40-nvidia.just").write_text(NVIDIA_JUST + "\nother:\n    rpm-ostree rebase x\n"), "(recipe other) runs `rpm-ostree rebase`"),
    (lambda r: (r / "usr/libexec/bazzite-rollback").write_text("#!/bin/bash\nrpm-ostree rollback\n"), "usr/libexec/bazzite-rollback runs `rpm-ostree rollback`"),
    (lambda r: (r / "usr/lib/systemd/system/back.service").write_text("[Service]\nExecStart=/usr/bin/bootc rollback\n"), "usr/lib/systemd/system/back.service runs `bootc rollback`"),
    (lambda r: (r / "usr/bin/bruh").write_text("#!/bin/bash\nexec rpm-ostree rollback\n"), "usr/bin/bruh runs `rpm-ostree rollback`"),
    (lambda r: (r / "usr/bin/bruh").write_text('#!/bin/bash\nexec some-other-tool "$@"\n'), "usr/bin/bruh does more than start bazzite-rollback-helper"),
    (lambda r: (r / "usr/bin/bazzite-rollback-helper").write_text("#!/bin/bash\necho bazzite\n"), "usr/bin/bazzite-rollback-helper is not TGOS's file"),
    (lambda r: ((r / "usr/bin/brh").unlink(), (r / "usr/bin/brh").write_text("#!/bin/bash\necho other\n")), "usr/bin/brh is not a link to bazzite-rollback-helper"),
    (lambda r: (r / "usr/share/applications/io.github.ublue_os.yafti_gtk.desktop").write_text("Exec=yafti_gtk.py /usr/share/portal/actions.yml\n"),
     "names /usr/share/portal/actions.yml, which is not in the image"),
    (lambda r: ((r / "usr/share/portal").mkdir(), (r / "usr/share/portal/actions.yml").write_text(PORTAL.replace("brh rollback -y", "pkexec rpm-ostree rollback")),
                (r / "usr/share/applications/io.github.ublue_os.yafti_gtk.desktop").write_text("Exec=yafti_gtk.py /usr/share/portal/actions.yml\n")),
     "usr/share/portal/actions.yml runs `rpm-ostree rollback`"),
    (lambda r: (r / "usr/share/ublue-os/motd/tips/30-kde.md").write_text("You can rebase to older builds\n"), "usr/share/ublue-os/motd/tips/30-kde.md:1 sends people to Bazzite's way back"),
])
def test_a_later_bazzite_with_another_way_back_stops_the_build(tmp_path, change, says):
    """Fourth review, BUILD-CHECK-NARROW: the first check looked at one file for direct calls. These are the likely changes of a later Bazzite."""
    root = bazzite_root(tmp_path)
    change(root)
    found = rc.check(root)
    assert says in found[0] and len(found) == (2 if "bruh runs" in says else 1), found         # a bruh that rolls back is named twice: for the command, and for being more than a starter


@linux
def test_bazzites_tips_about_going_back_become_tgos_tip(tmp_path):
    """Fourth review, MOTD-ROLLBACK-TIP: one of these lines is shown in every new terminal. Bazzite's sends people to `rpm-ostree rollback`, which the daily update undoes."""
    root = bazzite_root(tmp_path, tips_done=False)
    tips = root / "usr/share/ublue-os/motd/tips"
    assert len(rc.check(root)) == 3 and us.tgos_tips(tips) == 3 and us.tgos_tips(tips) == 0 and rc.check(root) == []
    assert (tips / "10-ublue.md").read_text().splitlines() == [TIPS[0], us.TGOS_TIP, TIPS[2]] and (tips / "20-bazzite.md").read_text() == TIPS_2[0] + "\n"
    assert (tips / "sv/10-ublue.md").read_text() == TIPS_SV[0] + "\n" and "ujust tgos-updates hold" in us.TGOS_TIP and "\n" not in us.TGOS_TIP
    assert us.TGOS_TIP.startswith("*Update break something?* Run `ujust tgos-updates back` and restart")


@linux
def test_the_greeting_names_tgos_and_not_bazzites_address(tmp_path):
    """Hands-on session of 0.1.6 (E-055): Bazzite's greeting in every new terminal named `ghcr.io/ublue-os/bazzite:stable` as the image, which is not where TGOS's updates come
    from. The build gives it TGOS's version and the helper, in every language, and the build check stops a later Bazzite whose greeting names its image again."""
    root = bazzite_root(tmp_path)
    motd = root / "usr/share/ublue-os/motd"
    (motd / "template.md").write_text("# Welcome to Bazzite\n\U000f12e9 `${MOTD_IMAGE_NAME}:${MOTD_IMAGE_BRANCH}`\n\U000f07c0 `${MOTD_GREENBOOT}`\n")
    (motd / "template.sv.md").write_text("# Välkommen till Bazzite\n\n\U000f12e9 `${MOTD_IMAGE_NAME}:${MOTD_IMAGE_BRANCH}`\n")
    assert len(rc.check(root)) == 2
    assert us.tgos_motd(motd, "0.1.7") == 2 and us.tgos_motd(motd, "0.1.7") == 0 and rc.check(root) == []
    assert (motd / "template.md").read_text().splitlines()[1] == "\U000f12e9 `TGOS 0.1.7` · updates: `ujust tgos-updates`"
    assert "${MOTD_GREENBOOT}" in (motd / "template.md").read_text() and "MOTD_IMAGE" not in (motd / "template.sv.md").read_text()
    with pytest.raises(SystemExit):
        us.tgos_motd(motd, "0.1.7; rm -rf /")
    (motd / "template.md").write_text("\U000f12e9 `${MOTD_IMAGE_NAME}:${MOTD_IMAGE_BRANCH}`\n")
    assert us.tgos_motd(motd, "0.9.0", "dev-g1234567") == 1 and "`TGOS 0.9.0 pre-release` · updates" in (motd / "template.md").read_text()          # D-425


def test_the_build_runs_the_check_after_tgos_files_are_in_place():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index('python3 "$CTX/image/build/update-source.py"') < build.index('python3 "$CTX/image/build/rollback-check.py"\n')
    assert BRH.read_text().startswith("#!/usr/bin/bash\n") and rc.MARK in BRH.read_text()


# --- in the installer -------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_installed_system_follows_the_signed_address():
    ks = (REPO / "image/installer/update-source.ks").read_text()
    script = re.search(r"^%post (.*?)\n(.*?)^%end$", ks, re.M | re.S)
    assert "--erroronfail" in script[1] and len(re.findall(r"^%post", ks, re.M)) == 1
    assert 'bootc switch --mutate-in-place --transport registry --enforce-container-sigpolicy "$SRC"' in script[2] and "update_source" in script[2]
    iso = (REPO / "lab/image-iso.sh").read_text()
    assert iso.count('"$KS/protected-kargs.ks" "$KS/update-source.ks" "$KS/interactive.ks"') == 2                   # the delivered ISO and the one of the automatic test


# --- for the user -----------------------------------------------------------------------------------------------------------------------------------------------------------
V5, V6, V7 = "45.20261125-tgos.0.1.5", "45.20261125-tgos.0.1.6", "45.20261207-tgos.0.1.7"


def dep(version, ref, booted=False, staged=False, pinned=False, checksum=None, digest=None, **local):
    """A deployment as `rpm-ostree status --json` shows it (rpm-ostree 2026.3)."""
    return {"version": version, "container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/" + ref, "booted": booted, "staged": staged,
            "pinned": pinned, "checksum": checksum or version} | ({"container-image-reference-digest": digest} if digest else {}) | {k.replace("_", "-"): v for k, v in local.items()}


def named(version, ref):
    return f"{version} (ghcr.io/mattgrass2001-bit/{ref})"


QUEUED = [dep(V7, "tgos:stable"), dep(V6, "tgos:stable", booted=True)]                     # the good version started once from the boot menu, or after `bootc rollback`
HELD_FROM_MENU = [dep(V7, "tgos:stable"), dep(V6, "tgos:0.1.6", booted=True)]              # the version held before, started again from the boot menu (HOLD-NOOP)
NORMAL = [dep(V6, "tgos:stable", booted=True), dep(V5, "tgos:stable")]
DIGEST = "sha256:" + "d" * 64
ON_DEV = [dep(V7, "tgos-dev:latest", booted=True, digest=DIGEST), dep(V6, "tgos:stable")]                # a PC that follows the developer builds
DEV_ASKS = "before any test has run on them"
SWITCH, FIRST = "AS ROOT: env CONTAINERS_POLICY_JSON=/etc/containers/policy.json bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/", "AS ROOT: /usr/libexec/tgos/tgos-failed-updates put-first"
GOES = "The next restart removes: "
ASKED = "Without hold, the next start would run "


@linux
@pytest.mark.parametrize("argument, variant, deployments, answer, rc, want, says, never", [
    # follow, change the image, hold: nothing to ask
    ("", "desktop", NORMAL, "", 0, SWITCH + "tgos:stable", [], [ASKED, "local changes"]),
    ("", "nvidia-open", NORMAL, "", 0, SWITCH + "tgos-nvidia:stable", [], [ASKED]),
    ("nvidia", "desktop", NORMAL, "", 0, SWITCH + "tgos-nvidia:stable", [], [ASKED, FIRST]),
    ("desktop", "nvidia-open", NORMAL, "", 0, SWITCH + "tgos:stable", [], [ASKED]),
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True)], "", 0, SWITCH + "tgos:0.1.6", ["stays on version 0.1.6", "Restart the computer now."], [ASKED, GOES]),
    # hold in the newest version: the restart removes the previous one, so it asks, and names the way back if the running version is the bad one (fourth review, REV4-R2)
    ("hold", "desktop", NORMAL, "y\n", 0, SWITCH + "tgos:0.1.6", [GOES + named(V5, "tgos:stable") + ".", "This keeps TGOS 0.1.6 and stops all updates.", "Did TGOS 0.1.6 cause the trouble? Answer no and run: ujust tgos-updates back.", "stays on version 0.1.6"], [ASKED]),
    ("hold", "desktop", NORMAL, "n\n", 1, None, [GOES, "Nothing changed."], []),
    ("hold", "desktop", NORMAL, "", 1, None, ["Nothing changed."], []),
    ("hold", "nvidia-open", NORMAL, "y\n", 0, SWITCH + "tgos-nvidia:0.1.6", ["stays on version 0.1.6"], [ASKED]),
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True), dep(V5, "tgos:stable", pinned=True)], "", 0, SWITCH + "tgos:0.1.6", [], [GOES]),      # a pinned one stays: nothing to ask
    # "nvidia" and "desktop" on a held PC keep the version; from a held entry started from the boot menu, "desktop" really changes back (fourth review, REV4-R1)
    ("nvidia", "desktop", [dep(V6, "tgos:0.1.6", booted=True)], "", 0, SWITCH + "tgos-nvidia:0.1.6", ["stays on version 0.1.6"], []),
    ("desktop", "desktop", [dep(V7, "tgos-nvidia:stable"), dep(V6, "tgos:0.1.6", booted=True)], "y\n", 0, FIRST,
     ["already follows ghcr.io/mattgrass2001-bit/tgos:0.1.6", "stays on version 0.1.6", "no restart is needed"], [SWITCH]),
    ("nvidia", "desktop", [dep(V7, "tgos-dev@" + "sha256:" + "d" * 64, booted=True, digest="sha256:" + "d" * 64)], "", 0, SWITCH + "tgos-nvidia-dev:latest", ["so the hold ends"], ["stays on"]),
    # hold while another version would start next: the guide's way (boot menu), or the trap of the second review (hold in the bad version after a rollback)
    ("hold", "desktop", QUEUED, "", 1, None, [f"You run version {named(V6, 'tgos:stable')}. {ASKED}version {named(V7, 'tgos:stable')}.",
                                             f"The next restart removes: {named(V7, 'tgos:stable')}.", "Nothing changed."], []),
    ("hold", "desktop", QUEUED, "n\n", 1, None, ["Nothing changed."], []),
    ("hold", "desktop", QUEUED, "y\n", 0, SWITCH + "tgos:0.1.6", [ASKED, "stays on version 0.1.6"], ["Nothing changed", FIRST]),
    # an update is loaded for the next start (HOLD-STAGED): the question names it, and a pinned version is not removed (HOLD-MESSAGE)
    ("hold", "desktop", [dep(V7, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True), dep(V5, "tgos:stable", pinned=True)], "y\n", 0, SWITCH + "tgos:0.1.6",
     [f"{ASKED}the loaded update {named(V7, 'tgos:stable')}.", f"The next restart removes: {named(V7, 'tgos:stable')}."], [named(V5, "tgos:stable")]),
    # tgos-keep-version may keep an older version that comes after the running one (D-157), and never a newer one that comes before it
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True, digest=DIGEST), dep(V5, "tgos:stable", digest="sha256:" + "e" * 64)], "y\n", 0, SWITCH + "tgos:0.1.6",
     [f"The next restart may remove: {named(V5, 'tgos:stable')}."], [GOES]),
    ("hold", "desktop", [dep(V7, "tgos:stable", digest="sha256:" + "f" * 64), dep(V6, "tgos:stable", booted=True, digest=DIGEST), dep(V5, "tgos:stable", digest="sha256:" + "e" * 64)],
     "y\n", 0, SWITCH + "tgos:0.1.6", [f"{GOES}{named(V7, 'tgos:stable')}.\nThe next restart may also remove: {named(V5, 'tgos:stable')}."], ["cause the trouble"]),
    ("hold", "desktop", [dep(V7, "tgos:stable", booted=True, digest=DIGEST), dep(V6, "tgos:stable", digest="sha256:" + "e" * 64),
                         dep(V5, "tgos:stable", digest="sha256:" + "f" * 64, pinned=True)], "y\n", 0, SWITCH + "tgos:0.1.6", [GOES], ["may "]),   # that one is kept
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True, digest=DIGEST), dep(V6, "tgos:stable", checksum="less", digest=DIGEST),
                         dep(V5, "tgos:stable", digest="sha256:" + "e" * 64, pinned=True)], "y\n", 0, SWITCH + "tgos:0.1.6", [GOES], ["may "]),
    ("hold", "desktop", [dep(V7, "tgos:stable", digest="sha256:" + "e" * 64), dep(V6, "tgos:stable", booted=True, digest=DIGEST)], "y\n", 0, SWITCH + "tgos:0.1.6",
     [GOES + named(V7, "tgos:stable")], ["may "]),
    # the same image loaded again with a new origin (hold twice before the restart): nothing to ask
    ("hold", "desktop", [dep(V6, "tgos:0.1.6", staged=True), dep(V6, "tgos:stable", booted=True)], "", 0, SWITCH + "tgos:0.1.6", [], [ASKED]),
    # the running version already follows the address (HOLD-NOOP): bootc switch would change nothing, so the running one becomes the next start
    ("hold", "desktop", HELD_FROM_MENU, "y\n", 0, FIRST, [f"already follows ghcr.io/mattgrass2001-bit/tgos:0.1.6. The next start would run version {named(V7, 'tgos:stable')}.",
                                                             "stays as the previous version", "stays on version 0.1.6"], [SWITCH]),
    ("hold", "desktop", HELD_FROM_MENU, "n\n", 1, None, ["Nothing changed."], [SWITCH]),
    ("desktop", "desktop", [dep(V6, "tgos-nvidia:stable"), dep(V6, "tgos:stable", booted=True)], "", 0, FIRST,
     [f"{named(V6, 'tgos-nvidia:stable')} stays as the previous version"], [SWITCH, "Nothing changed"]),
    # "desktop" on a desktop PC whose other entry is another version of the same image: nothing to roll back, that is the updater's business (own reading, 2026-12-09)
    ("desktop", "desktop", QUEUED, "", 0, SWITCH + "tgos:stable", [], [FIRST, ASKED, "already follows"]),
    ("nvidia", "nvidia-open", [dep(V7, "tgos-nvidia:stable"), dep(V6, "tgos-nvidia:stable", booted=True)], "", 0, SWITCH + "tgos-nvidia:stable", [], [FIRST]),
    # a change of the same version is loaded for the next start (a kernel parameter): the switch would drop it without a trace, so it has to start first
    ("hold", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "y\n", 1, None, ["Restart the computer first", "rpm-ostree cleanup -p"], [ASKED]),
    ("nvidia", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "", 1, None, ["Restart the computer first"], []),
    ("", "desktop", [dep(V6, "tgos:0.1.6", staged=True), dep(V6, "tgos:0.1.6", booted=True)], "", 1, None, ["Restart the computer first"], []),            # held PC, "follow again"
    ("", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "", 0, SWITCH + "tgos:stable", [], ["Restart the computer first"]),  # bootc changes nothing here
    # the plain helper leaves two versions of one address alone: following new versions is what the default entry does
    ("", "desktop", QUEUED, "", 0, SWITCH + "tgos:stable", [], [ASKED, FIRST]),
    # but when the running version follows the tested versions and ANOTHER address would start next, it puts the running one first: the tested version from the boot menu
    # after a bad developer build, and the newer version from the boot menu on a held PC (fifth review, R5M-01: `bootc switch` changes nothing there)
    ("", "desktop", [dep(V7, "tgos-dev:latest"), dep(V6, "tgos:stable", booted=True)], "", 0, FIRST, ["already follows ghcr.io/mattgrass2001-bit/tgos:stable", "stays as the previous version"], [SWITCH]),
    ("", "desktop", [dep(V5, "tgos:0.1.5"), dep(V6, "tgos:stable", booted=True)], "", 0, FIRST, ["stays as the previous version", "no restart is needed"], [SWITCH, "stays on version"]),
    # the running entry is not always the second one: a pinned version between (fifth review, R5M-05 and HARN-5)
    ("hold", "desktop", [dep(V7, "tgos:stable"), dep(V5, "tgos:stable", pinned=True), dep(V6, "tgos:0.1.6", booted=True)], "y\n", 0, FIRST,
     ["stays as the previous version"], [SWITCH]),
    # two developer builds have one version number: the question names them by the start of their digest (fifth review, HARN-2)
    ("hold", "desktop", [dep(V7, "tgos-dev:latest", checksum="newer", digest="sha256:" + "b" * 64), dep(V7, "tgos-dev:latest", booted=True, checksum="older", digest=DIGEST)], "y\n", 0,
     SWITCH + "tgos-dev@" + DIGEST, [ASKED + "version " + V7 + " (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build bbbbbbbbbbbb)",
                                     "You run version " + V7 + " (ghcr.io/mattgrass2001-bit/tgos-dev:latest, build dddddddddddd)"], []),
    # local rpm-ostree changes, in the running version or loaded for the next start (PC-4, UY-8, PENDING-CHANGES)
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_packages=["cowsay"]), dep(V5, "tgos:stable", requested_packages=["earlier"])], "y\n", 0,
     SWITCH + "tgos:stable", ["local changes made with rpm-ostree: cowsay"], ["earlier"]),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_packages=["cowsay"])], "n\n", 0, None, ["cowsay", "Nothing changed."], []),
    # (a deployment with a package added has a commit of its own, so its checksum differs from the running one)
    ("nvidia", "desktop", [dep(V6, "tgos:stable", staged=True, checksum="with-vlc", requested_packages=["vlc"]), dep(V6, "tgos:stable", booted=True)], "n\n", 0, None,
     ["local changes", "vlc", "Nothing changed."], ["Restart the computer first"]),
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True, requested_base_removals=["firefox"])], "n\n", 0, None, ["removed: firefox"], []),
    # rpm-ostree 2026.3 gives remote replacements as pairs of a source and its packages, and local ones as names (read from the real daemon in the fourth review)
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_base_remote_replacements=[["repo=updates-testing", ["mesa-va-drivers", "mesa-vulkan-drivers"]]])], "n\n", 0, None,
     ["replaced from repo=updates-testing: mesa-va-drivers mesa-vulkan-drivers"], ['["']),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_base_local_replacements=["mesa-26.1-1.fc45.x86_64"])], "n\n", 0, None, ["replaced: mesa-26.1-1.fc45.x86_64"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, regenerate_initramfs=True)], "n\n", 0, None, ["initramfs settings"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, regenerate_initramfs=False, requested_packages=[])], "", 0, SWITCH + "tgos:stable", [], ["local changes"]),
    ("other", "desktop", NORMAL, "", 2, None, ["usage"], []),
    # the developer builds: a question first, then the repositories of their own; a PC stays there for "hold", "nvidia" and "desktop", and no word brings the tested versions back
    ("dev", "desktop", NORMAL, "y\n", 0, SWITCH + "tgos-dev:latest", [DEV_ASKS, "brings the tested versions back"], [FIRST, "stays on"]),
    ("dev", "nvidia-open", [dep(V6, "tgos-nvidia:stable", booted=True)], "y\n", 0, SWITCH + "tgos-nvidia-dev:latest", [DEV_ASKS], []),
    ("dev", "desktop", NORMAL, "n\n", 1, None, [DEV_ASKS, "Nothing changed."], []),
    ("dev", "desktop", NORMAL, "", 1, None, ["Nothing changed."], []),
    ("dev", "desktop", ON_DEV, "", 0, SWITCH + "tgos-dev:latest", [], [DEV_ASKS]),
    ("hold", "desktop", ON_DEV, "y\n", 0, SWITCH + "tgos-dev@" + DIGEST, ["This keeps the developer build that runs now", "The next restart may remove: " + named(V6, "tgos:stable"),
     "Answer no and run: ujust tgos-updates (that brings the tested versions back).", "stays on this developer build until you run: ujust tgos-updates dev"], [DEV_ASKS, "stays on version", GOES]),
    ("hold", "desktop", [dep(V7, "tgos-dev:latest", booted=True), dep(V6, "tgos:stable")], "", 1, None, ["cannot be held"], []),                   # no digest in the status
    ("hold", "desktop", [dep(V6, "tgos:stable"), dep(V7, "tgos-dev@" + DIGEST, booted=True, digest=DIGEST)], "y\n", 0, FIRST,
     ["already follows ghcr.io/mattgrass2001-bit/tgos-dev@" + DIGEST, "stays on this developer build"], [SWITCH]),                                  # HOLD-NOOP for a held developer build
    ("nvidia", "desktop", ON_DEV, "", 0, SWITCH + "tgos-nvidia-dev:latest", [], [DEV_ASKS]),
    ("desktop", "nvidia-open", [dep(V7, "tgos-nvidia-dev:latest", booted=True, digest=DIGEST)], "", 0, SWITCH + "tgos-dev:latest", [], [DEV_ASKS]),
    ("", "desktop", ON_DEV, "", 0, SWITCH + "tgos:stable", [], [DEV_ASKS, "stays on"]),
    ("", "nvidia-open", [dep(V7, "tgos-nvidia-dev@" + DIGEST, booted=True, digest=DIGEST)], "", 0, SWITCH + "tgos-nvidia:stable", [], []),
])
def test_the_helper_for_updates(tmp_path, argument, variant, deployments, answer, rc, want, says, never, tool="works", source=REPO / "data/update-source.json"):
    """`ujust tgos-updates`: "hold" is the way to stay on an older version. After a plain `bootc rollback` the updater installs the bad version again the next day (review PC-2, UY-1).
    "hold" keeps the running version, and the next restart removes the others that are not pinned: if another version goes, the helper names it and asks (second to fourth
    review). When the running version already follows the address, `bootc switch` changes nothing; then the helper puts the running entry first (third review, HOLD-NOOP).
    `bootc switch` drops every local rpm-ostree change, so the helper names them and asks (PC-4, UY-8). TOOL says what the stand-in for the privileged command does."""
    body = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    (tmp_path / "info.json").write_text(json.dumps({"variant": variant, "tgos_version": "0.1.6"}))
    (tmp_path / "status.json").write_text(json.dumps({"deployments": deployments, "transaction": None}))
    after = [d for d in deployments if d["booted"]] + [d for d in deployments if not d["booted"]]                   # what `put-first` leaves: the running one first
    (tmp_path / "after.json").write_text(json.dumps({"deployments": after, "transaction": None}))
    loaded = [{"version": "loaded", "checksum": "loaded", "booted": False, "staged": True}] + [d for d in deployments if not d["staged"]]    # what `bootc switch` leaves
    (tmp_path / "loaded.json").write_text(json.dumps({"deployments": loaded, "transaction": None}))
    for a, b in (("{{ WHAT }}", argument), ("/usr/share/tgos/image-info.json", f"'{tmp_path}/info.json'"), ("/usr/lib/tgos/data/update-source.json", f"'{source}'")):
        assert body.count(a) == 1
        body = body.replace(a, b)
    (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    (tmp_path / "bin").mkdir()
    first = {"works": f"touch '{tmp_path}/first'; exit 0", "complains": f"touch '{tmp_path}/first'; exit 1", "refuses": "exit 1", "unchanged": "exit 0", "cancelled": "exit 126"}[tool]
    switch = {"unchanged": "exit 0", "refuses": "echo 'error: Switching: unauthorized'; exit 1",
              "cancelled": "echo 'Error executing command as another user: Request dismissed'; exit 126"}.get(tool, f"touch '{tmp_path}/loaded'; exit 0")
    for name, text in (("pkexec", f'echo "AS ROOT: $*"\nif [ "$2" = put-first ]; then {first}; fi\nif [ "$1" = env ]; then {switch}; fi'),
                       ("rpm-ostree", f"for f in first loaded; do if [ -e '{tmp_path}'/$f ]; then cat '{tmp_path}'/$f.json 2>/dev/null || cat '{tmp_path}/after.json'; exit 0; fi; done; cat '{tmp_path}/status.json'")):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run(["bash", str(tmp_path / "recipe")], input=answer, capture_output=True, text=True, env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
    out = r.stdout
    assert r.returncode == rc, out + r.stderr
    assert all(t in out for t in says) and not any(t in out for t in never), out
    if want is None:
        assert ("put-first" not in out and "bootc switch" not in out) or tool in ("refuses", "cancelled"), out
    else:
        assert want + ("\n" if want.startswith(SWITCH) else "") in out and out.count("AS ROOT") == 1, out
        if tool == "works":                                                                                         # a restart is asked for exactly when something was loaded
            assert ("Restart the computer now." in out) is want.startswith(SWITCH) and ("no restart is needed" in out) is (not want.startswith(SWITCH)), out


@linux
def test_the_helper_hands_back_to_the_program_before_it_reads_anything(tmp_path):
    """`ujust tgos-updates back` (E-170, D-085): the recipe starts tgos-failed-updates, which asks and acts; the recipe itself reads no
    file, runs no rpm-ostree and no pkexec for it. Any other word is not taken for it."""
    body = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    assert body.count("/usr/libexec/tgos/tgos-failed-updates back") == 1
    stand_in = tmp_path / "failed-updates"
    stand_in.write_text(f"#!/bin/sh\necho \"PROGRAM: $*\"\nexit 7\n")
    stand_in.chmod(0o755)
    (tmp_path / "bin").mkdir()
    for name in ("rpm-ostree", "pkexec", "jq"):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\necho 'CALLED {name}' >&2\nexit 1\n")
        (tmp_path / "bin" / name).chmod(0o755)
    for word, rc, says in (("back", 7, "PROGRAM: back"), ("backs", 1, "CALLED jq"), ("Back", 1, "CALLED jq")):
        text = body.replace("{{ WHAT }}", word).replace("/usr/libexec/tgos/tgos-failed-updates", str(stand_in))
        (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in text.splitlines()) + "\n")
        r = subprocess.run(["bash", str(tmp_path / "recipe")], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
        assert r.returncode == rc and says in r.stdout + r.stderr, (word, r.stdout, r.stderr)
        assert ("CALLED" in r.stderr) is (word != "back") and ("PROGRAM" in r.stdout) is (word == "back"), (r.stdout, r.stderr)
    assert "usage: ujust tgos-updates [status|back|hold|dev|nvidia|desktop]" in body


@linux
def test_status_hands_over_to_the_program_before_it_reads_anything(tmp_path):
    """`ujust tgos-updates status` (E-223, D-111): read only. The recipe starts the program at once, without a password; no word at all still
    follows the tested versions."""
    body = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    assert body.count("/usr/libexec/tgos/tgos-failed-updates status") == 1
    stand_in = tmp_path / "failed-updates"
    stand_in.write_text("#!/bin/sh\necho \"PROGRAM: $*\"\nexit 0\n")
    stand_in.chmod(0o755)
    (tmp_path / "bin").mkdir()
    for name in ("rpm-ostree", "pkexec", "jq"):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\necho 'CALLED {name}' >&2\nexit 1\n")
        (tmp_path / "bin" / name).chmod(0o755)
    for word, rc, says in (("status", 0, "PROGRAM: status"), ("Status", 1, "CALLED jq"), ("", 1, "CALLED jq")):
        text = body.replace("{{ WHAT }}", word).replace("/usr/libexec/tgos/tgos-failed-updates", str(stand_in))
        (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in text.splitlines()) + "\n")
        r = subprocess.run(["bash", str(tmp_path / "recipe")], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
        assert r.returncode == rc and says in r.stdout + r.stderr, (word, r.stdout, r.stderr)
        assert ("PROGRAM" in r.stdout) is (word == "status") and ("CALLED pkexec" not in r.stderr), (r.stdout, r.stderr)


@linux
@pytest.mark.parametrize("tool, rc, word", [("refuses", 1, "hold"), ("refuses", 1, ""), ("refuses", 1, "nvidia"), ("cancelled", 126, "hold"), ("cancelled", 126, "dev")])
def test_a_switch_that_fails_is_not_called_done(tmp_path, tool, rc, word):
    """Fifth review, R5M-02: no test let the privileged command fail, so a helper that calls a failed switch done would have passed. And the hands-on session of 0.1.6: before the
    packages were public, `hold` passed on bootc's long message and said nothing in plain words. Now: one plain sentence, the command's own status, and no word of success."""
    done = ["stays on version", "stays on this developer build", "Restart the computer now.", "no restart is needed", "starts next"]
    says, never = "You closed the password window, so nothing was changed.", "Nothing changed. The message above says why. Usual reasons: no internet connection"
    if tool == "refuses":
        says, never = never, says
    test_the_helper_for_updates(tmp_path, word, "desktop", NORMAL if word != "hold" else [dep(V6, "tgos:stable", booted=True)], "y\n", rc, None, [says], [*done, never], tool=tool)


@linux
@pytest.mark.parametrize("new_keys, word, deployments, told", [
    (True, "", ON_DEV, True), (True, "", [dep(V7, "tgos-dev:g0123abc", booted=True, digest=DIGEST)], True), (False, "", ON_DEV, False),
    (True, "dev", ON_DEV, False), (True, "nvidia", ON_DEV, False), (True, "", NORMAL, False)])
def test_a_developer_build_with_the_new_keys_names_the_way_back(tmp_path, new_keys, word, deployments, told):
    """It refuses the tested version until one is signed with its keys (D-425), and the boot menu is the way back. A PC with the earlier keys, or on its way to another address, has another problem: it must not
    read that."""
    source = json.loads((REPO / "data/update-source.json").read_text())
    source["dev"].pop("keys", None)
    if new_keys:
        source["dev"]["keys"] = ["/etc/pki/containers/tgos-dev.pub"]
    (tmp_path / "source.json").write_text(json.dumps(source))
    way = ['If it says "signature verification failed", this build has newer update keys', "in the boot menu (the line without \"pre-release\")", "Run this again when TGOS 0.1.6 is out."]
    always = ["Nothing changed. The message above says why."]
    test_the_helper_for_updates(tmp_path, word, "desktop", deployments, "", 1, None, always + way * told, [] if told else way, tool="refuses", source=tmp_path / "source.json")


def test_the_guide_says_when_a_developer_build_refuses_the_way_back():
    tested = json.loads(ti.FILE.read_text())
    part = next(p for p in (REPO / "docs/install-and-recovery.md").read_text().split("\n\n") if p.startswith("- **Developer builds**"))
    if all(v["keys"] == tested["0.1.10"]["keys"] for v in tested.values()):                                         # until a tested version has the new keys
        assert re.search(r'Until version 0\.9\.0 is out, a developer build with the \[new update keys\]\(update-keys\.md\) refuses `ujust tgos-updates` \("signature"\)', part)
        assert "go back through the boot menu" in part and part.index("Until version 0.9.0") < part.index("`sudo ostree admin pin 0`")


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
    assert json.loads(out("shipped")[1]) == ti.shipped_keys() and len(ti.shipped_keys()) == 2
    assert json.loads(out("shipped-dev")[1]) == ti.shipped_keys(dev=True) and ti.shipped_keys(dev=True)[-2:] == ti.shipped_keys()     # for the developer builds, which are not recorded
    for bad in (["add", "0.1.7", f"tgos={A}"], ["add", "0.1.7", f"tgos={A}", "tgos-nvidia=latest"], ["add", "next", f"tgos={A}", f"tgos-nvidia={B}"], ["add"], []):
        assert ti.main(bad, f) == 2
    for v in ("0.1.10", "0.1.9"):
        assert out("add", v, f"tgos={A}", f"tgos-nvidia={B}")[0] == 0
    assert [out("before", v)[1] for v in ("0.1.11", "0.1.10", "0.1.9", "0.1.6")] == ["0.1.10", "0.1.9", "0.1.6", ""]      # by number, not by letter
    assert json.loads(out("pcs", "0.1.9")[1]) == [[["0.1.9", "0.1.6"], ti.shipped_keys()]]
    f.write_text(json.dumps({v: {"keys": k} for v, k in {"0.1.9": "AB", "0.1.10": "AB", "0.9.0": "CD", "0.9.1": "CD", "1.0.0": "AB"}.items()}))
    assert json.loads(out("pcs", "0.9.1")[1]) == [[["0.9.1", "0.9.0"], "CD"], [["0.1.10", "0.1.9"], "AB"]]                 # every version before it, not only the last one; none after it


def test_the_recorded_keys_are_those_of_the_image():
    doc = json.loads(ti.FILE.read_text()) if ti.FILE.exists() else {}
    version = re.search(r'__version__ = "(.*)"', (REPO / "src/tgos/__init__.py").read_text())[1]
    assert version not in doc or doc[version]["keys"] == ti.shipped_keys()


# --- the workflow on GitHub -------------------------------------------------------------------------------------------------------------------------------------------------
WORKFLOW = yaml.safe_load((GITHUB / "workflows/image.yml").read_text())
JOBS = WORKFLOW["jobs"]


def test_the_workflow_gives_away_as_little_as_possible():
    on = WORKFLOW[True]                                                                                             # YAML 1.1 reads the key "on" as true
    assert set(on) == {"push", "workflow_dispatch"} and on["push"] == {"tags": ["v[0-9]+.[0-9]+.[0-9]+"], "branches": ["dev"]} and WORKFLOW["permissions"] == {}
    for job in JOBS.values():
        assert job["permissions"] == {"contents": "read", "packages": "write"}
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", step["uses"]) and step["with"] == {"persist-credentials": False}
            assert "${{" not in step.get("run", "")                                                                 # values reach the scripts through the environment only
    assert {j: set(re.findall(r"secrets\.(\w+)", json.dumps(job))) for j, job in JOBS.items()} == {
        "build": set(), "sign": {"TGOS_SIGNING_KEY"}, "dev": {"TGOS_DEV_SIGNING_KEY", "TGOS_SIGNING_KEY"}, "stable": set()}


def test_a_pull_request_runs_the_image_builds_checks_and_gets_nothing_else():
    """image-check.yml (E-133): the same build as image.yml's job "build", on a pull request, with read access only, no secret and no upload."""
    check = yaml.safe_load((GITHUB / "workflows/image-check.yml").read_text())
    assert set(check[True]) == {"pull_request", "push"} and check["permissions"] == {"contents": "read"} and set(check["jobs"]) == {"build"}
    job = check["jobs"]["build"]
    assert job["permissions"] == {"contents": "read"}
    assert job["if"] == "github.event_name == 'push' || github.event.pull_request.head.repo.full_name == github.repository"
    assert "secrets." not in json.dumps(check) and "github.token" not in json.dumps(check) and "TOKEN" not in json.dumps(check)
    assert job["strategy"]["matrix"] == JOBS["build"]["strategy"]["matrix"]
    runs = [s.get("run") for s in job["steps"]]
    assert runs == [s.get("run") for s in JOBS["build"]["steps"] if "upload.sh" not in s.get("run", "")] + ["bash .github/scripts/window.sh", "bash .github/scripts/console.sh"]      # E-981: the dashboard's window; the screens of console mode
    build = next(s for s in job["steps"] if "build.sh" in s.get("run", ""))
    assert job["steps"][0] == JOBS["build"]["steps"][0] and build["env"]["MUST_MATCH"] == "0" and build["env"]["DEV"] == "0"
    assert check["concurrency"]["group"].startswith("tgos-image-check-") and check["concurrency"]["cancel-in-progress"] is True
    for step in job["steps"]:
        assert "${{" not in step.get("run", "")
    assert set(check[True]["pull_request"]["branches"]) == {"dev", "main"}
    assert {"image/**", "src/**", "data/**", ".github/scripts/**"} <= set(check[True]["pull_request"]["paths"])


def test_a_release_branch_is_built_like_the_tag_and_no_push_to_dev_cancels_it():
    """A candidate for a release (a branch "release/...", pinned at a commit of dev) gets the build with every check. Before, only the dev build checked it, and every
    merge into dev canceled that build (HANDOFF-0.1.8.md, step 7), so dev had to be held still until one passed. Its group is its own, and it uploads nothing."""
    check = yaml.safe_load((GITHUB / "workflows/image-check.yml").read_text())
    assert check[True]["push"] == {"branches": ["release/**"]}                                                    # no tags, no dev, no paths: every push to such a branch
    job = check["jobs"]["build"]
    runs = {"release": {"github.event_name": "push", "github.ref": "refs/heads/release/0.1.8-candidate-2", "github.event.pull_request.head.repo.full_name": None},
            "own pull request": {"github.event_name": "pull_request", "github.ref": "refs/pull/42/merge", "github.event.pull_request.head.repo.full_name": "o/tgos"},
            "fork": {"github.event_name": "pull_request", "github.ref": "refs/pull/43/merge", "github.event.pull_request.head.repo.full_name": "someone/tgos"}}
    for name, ctx in runs.items():
        ctx = {**ctx, "github.repository": "o/tgos"}
        assert bool(gh_eval(job["if"], ctx)) is (name != "fork"), name
        group = check["concurrency"]["group"].replace("${{ github.ref }}", ctx["github.ref"])
        assert group not in (_gh("dev", WORKFLOW["concurrency"]["group"]), _gh("tag", WORKFLOW["concurrency"]["group"])), name
    build = next(s for s in job["steps"] if "build.sh" in s.get("run", ""))
    assert build["env"]["DEV"] == "0" and build["env"]["MUST_MATCH"] == "0"                                          # the build id of a release, nothing compared yet
    assert not [s for s in job["steps"] if "upload" in s.get("run", "") or "sign" in s.get("run", "")]


def test_a_trial_run_uploads_nothing_and_only_a_person_gives_a_version_to_all_pcs():
    """Review UY-2: a run by hand on an old tag published that version and moved "stable" back to it on every PC."""
    push = "github.event_name == 'push'"
    assert JOBS["sign"]["if"] == push + " && github.ref_type == 'tag'" and JOBS["sign"]["needs"] == "build"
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
    assert len(re.findall(r"@sha256:[0-9a-f]{64}\b", (REPO / "lab/bases.sh").read_text())) == 2                       # nowhere else: tests/test_base_checks.py


def test_every_variable_reaches_the_container_and_no_secret_is_on_a_command_line():
    """sudo drops the environment: a variable that is passed on with "-e NAME" has to be in the list of common.sh."""
    kept = re.search(r"--preserve-env=(\S+)", (GITHUB / "scripts/common.sh").read_text())[1].split(",")
    for name in ("build.sh", "upload.sh", "sign.sh", "stable.sh", "dev.sh"):
        text = (GITHUB / "scripts" / name).read_text()
        passed = re.findall(r" -e ([A-Z_]+)(?= |$)", text, re.M)
        assert passed and set(passed) <= set(kept), name
        assert not re.search(r"-e (TOKEN|\w*SIGNING_KEY)=", text)
    steps = [s for job in JOBS.values() for s in job["steps"] if "env" in s]
    assert {k for s in steps for k in s["env"]} - {"MUST_MATCH", "TAG", "VERSION", "BACK_FROM", "DEV", "SHA", "SUFFIX"} <= set(kept)


KEYS = json.dumps(["a key"])
REFUSAL = "Source image rejected: cryptographic signature verification failed: invalid signature when validating ASN.1 encoded signature"      # skopeo 1.25.1 (evidence/update-keys/out/github-scripts.txt)
SKOPEO = r"""#!/usr/bin/env bash
# stand-in: writes down what it was asked to do (with the keys of the rule in use), and answers like a registry that holds $UPLOADED. BROKEN: the keys at whose check the registry gives the error $SAYS
says() { echo "Error: $1" >&2; exit "${2:-1}"; }
policy=""; [[ "$1" == --policy ]] && policy=" [$(grep -o '"keyDatas":[^]]*' "$2")]"
echo "$*$policy" >>"$LOG"
[[ -z "${SIGNING_KEY:-}${DEV_SIGNING_KEY:-}" ]] || echo "A KEY IS IN THE ENVIRONMENT" >>"$LOG"
case "$*$policy" in
  *inspect*Created*tgos-nvidia:stable) echo "${STABLE_DATE_NVIDIA:-$STABLE_DATE}" ;;
  *inspect*Created*:stable) echo "$STABLE_DATE" ;;
  *inspect*--no-creds*Created*tgos-nvidia:*) echo "${NEW_DATE_NVIDIA:-$NEW_DATE}" ;;
  *inspect*--no-creds*Created*) echo "$NEW_DATE" ;;
  *inspect*--no-creds*) [[ "$PRIVATE" != 1 ]] || { echo denied >&2; exit 1; }; echo "$UPLOADED" ;;
  *inspect*--raw*) [[ -z "${BROKEN_LIST:-}" ]] || says "$BROKEN_LIST"; [[ -d "$HAS_LIST" ]] || says "parsing image name: reading manifest ${*##*:} in ghcr.io/somebody/tgos: manifest unknown" 2 ;;
  copy*"docker://"*".sig dir:"*) cp -r "$HAS_LIST" "$(sed 's/.* dir://' <<<"$*")" ;;
  copy*dir:*) cp -r "$(sed -E 's/.* dir:(\S+) .*/\1/' <<<"$*")" "$TMP_KEYS/../pushed-$(sed -E 's/.*\/(tgos[a-z-]*):.*/\1/' <<<"$*")" ;;
  *inspect*io.tgos.version*) said=$NOW_STABLE; [[ "$*" != *nvidia* ]] || said=${NOW_STABLE_NVIDIA-$NOW_STABLE}
    moved="$TMP_KEYS/moved-$(sed -E 's/.*\/(tgos[a-z-]*):stable.*/\1/' <<<"$*")"; [[ ! -e "$moved" ]] || said=${AFTER:-$VERSION}
    # what the real skopeo 1.25.1 of the base prints for a tag that is not there
    [[ -n "$said" ]] || { echo 'time="x" level=fatal msg="Error parsing image name \"docker://x:stable\": reading manifest stable in x: manifest unknown"' >&2; exit 1; }
    [[ "$said" != ERROR* ]] || { echo "time=x level=fatal msg=\"reading manifest stable in x: received unexpected HTTP status: ${said#ERROR }\"" >&2; exit 1; }; echo "$said" ;;
  copy*:stable) moved="$TMP_KEYS/moved-$(sed -E 's/.*\/(tgos[a-z-]*):stable$/\1/' <<<"$*")"
    if [[ "$*" != *"$COPY_FAILS" ]]; then touch "$moved"; else [[ -z "$MOVED_ALL_THE_SAME" ]] || touch "$moved"; echo "received unexpected HTTP status: 503 Service Unavailable" >&2; exit 1; fi ;;
  *inspect*) echo "$UPLOADED" ;;
  generate-sigstore-key*) echo x >"$TMP_KEYS/other.pub" ;;
  login*) cat >/dev/null ;;
  *"${NO_KEY:-nothing} "*) echo "not a key" >&2; exit 1 ;;
  *'"keyDatas":[]'*) says 'loading trust policy: invalid policy in "policy.json": "keyDatas" contains no entries' ;;
  *"[${BROKEN:-nothing}"*) says "$SAYS" ;;
  *"[$REFUSED"*) says "REFUSAL" ;;
  *'"keyDatas":["eAo='*) [[ "${WRONG_KEY_RC:-1}" == 0 ]] || says "REFUSAL" ;;
esac
""".replace("REFUSAL", REFUSAL)


def in_container(tmp_path: Path, script: str, signatures: dict | None = None, **env) -> tuple[subprocess.CompletedProcess, list[str]]:
    keys = tmp_path / "keys"
    keys.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/skopeo").write_text(SKOPEO)
    (tmp_path / "bin/skopeo").chmod(0o755)
    (tmp_path / "bin/sleep").write_text(f'#!/bin/bash\necho "$1" >>"{tmp_path}/slept"\n')
    (tmp_path / "bin/sleep").chmod(0o755)
    (tmp_path / "signatures.json").write_text(json.dumps(signatures) if signatures else "")
    shutil.copy(GITHUB / "scripts/attach.py", tmp_path)
    for name in (script, "registry.sh"):
        text = (GITHUB / "scripts" / name).read_text().replace("/signatures.json", str(tmp_path / "signatures.json")).replace("/attach.py", str(tmp_path / "attach.py"))
        text = text.replace("/keys", str(keys)).replace("/etc/containers/registries.d", str(tmp_path)).replace("source /registry.sh", f"source '{tmp_path}/registry.sh'")
        (tmp_path / name).write_text(text)
    e = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "TMP_KEYS": str(keys), "UPLOADED": A, "TOKEN": "t", "OWNER": "somebody", "REGISTRY": "ghcr.io",
         "PRIVATE": "0", "NOW_STABLE": "", "HAS_LIST": "", "REFUSED": "nothing", "D_tgos": A, "D_nvidia": A, "COPY_FAILS": "nothing", "MOVED_ALL_THE_SAME": ""} | env
    r = subprocess.run(["bash", str(tmp_path / script)], env=e, capture_output=True, text=True)
    return r, (tmp_path / "log").read_text().splitlines() if (tmp_path / "log").exists() else []


def dev(tmp_path, **env):
    return in_container(tmp_path, "dev-in-container.sh", **({"SIGNING_KEY": "the passphrase\nline 1 of the key\n", "RUN": "77", "COMMIT": "g0123abc", "KEYS_NOW": '["now"]'} | env))


def sign(tmp_path, **env):
    return in_container(tmp_path, "sign-in-container.sh", **({"SIGNING_KEY": "the passphrase\nline 1 of the key\nline 2\n", "RUN": "77", "VER": "0.1.7",
                                                              "PCS": '[[["0.1.7"], ["now"]], [["0.1.6", "0.1.5"], ["before"]]]'} | env))


DEC07, NOV25 = "1796618635 2026-12-07T04:43:55Z", "1795621235 2026-11-25T15:40:35Z"                                # 0.1.8's and 0.1.7's desktop images on ghcr.io


def stable(tmp_path, **env):
    """The run that a person starts. When the version that is stable now is the later one, they have said that they want to go back from it."""
    env = {"VERSION": "0.1.7", "KEYS": json.dumps({"0.1.6": ["six"], "0.1.7": ["seven"], "0.1.8": ["eight"]}), "NEW_DATE": DEC07, "STABLE_DATE": DEC07, "ATTEMPT": "1"} | env
    number = lambda v: tuple(map(int, v.split(".")))
    now = env.get("NOW_STABLE", "")
    env.setdefault("BACK_FROM", now if re.fullmatch(r"[0-9.]+", now) and number(now) > number(env["VERSION"]) else "")
    return in_container(tmp_path, "stable-in-container.sh", **env)


def moved(log) -> list[str]:
    return [re.search(r"/([\w-]+):stable$", c)[1] for c in log if c.startswith("copy") and c.endswith(":stable")]


def a_file_made_by_hand():
    text = lambda n: json.dumps({"critical": {"identity": {"docker-reference": f"ghcr.io/x/{n}:0.1.7"}, "image": {"docker-manifest-digest": A}, "type": "cosign container image signature"}, "optional": {}})
    return {"version": "0.1.7", "github_signs_for": ["0.1.6"], "images": {n: {"digest": A, "signatures": [{"key": "main", "payload": base64.b64encode(text(n).encode()).decode(), "signature": "eA=="}]}
                                                                          for n in ("tgos", "tgos-nvidia")}}


def sign_along(tmp_path, **env):
    return in_container(tmp_path, "sign-in-container.sh", a_file_made_by_hand(), **({"SIGNING_KEY": "p\nkey\n", "RUN": "77", "VER": "0.1.7", "PCS": '[[["0.1.7"], ["now"]], [["0.1.6"], ["before"]]]'} | env))


NO_ANSWER = ["initializing source docker://ghcr.io/somebody/x:y: reading manifest y in ghcr.io/somebody/x: received unexpected HTTP status: 503 Service Unavailable",
             "Source image rejected: reading manifest sha256-0.sig in ghcr.io/somebody/x: received unexpected HTTP status: 503 Service Unavailable",      # skopeo's words when the list of signatures does not come
             'Source image rejected: fetching blob: StatusCode: 403, "Signature not valid in the specified time frame"']                                  # made up: a signed address of the storage behind the registry has run out


@linux
@pytest.mark.parametrize("says", NO_ANSWER)
@pytest.mark.parametrize("step, key, env", [
    (dev, "now", {}), (dev, "eAo", {}), (dev, "first", {"ONLY_WAY": "1"}), (dev, "first", {"ONLY_WAY": "0"}), (sign, "now", {}), (sign, "before", {}), (sign, "eAo", {}), (sign_along, "before", {}),
    (stable, "seven", {}), (stable, "six", {"NOW_STABLE": "0.1.6"}), (stable, "eight", {"NOW_STABLE": "0.1.8"}), (stable, "six", {}), (stable, "six", {"LEFT": '["0.1.6"]'})])
def test_an_error_of_the_registry_ends_the_job_and_blames_no_key(tmp_path, step, key, env, says):
    """One 503 at the check for the first keys was reported as "Did somebody replace it" or as PCs that nobody had named, without the 503. At the check with the key that did not sign it even counted as the
    refusal that this check waits for. Whatever is not a refusal ends the whole job at that question, also inside a loop."""
    r, log = step(tmp_path, KEYS_FIRST='["first"]', BROKEN=f'"keyDatas":["{key}', SAYS=says, **env)
    assert r.returncode == 1 and says in r.stderr and r.stderr.count("Start a new run with the same fields" if step is stable else "Start this job again") == 1
    assert "::warning::" not in r.stdout and not re.search("another key|somebody replace|leave-behind|refuse|no valid signature|does not work", r.stdout + r.stderr)
    assert f'"keyDatas":["{key}' in log[-1]


@linux
def test_the_reason_of_a_refusal_is_shown_except_for_the_key_that_did_not_sign(tmp_path):
    for n, step in enumerate((dev, sign, sign_along, stable)):
        r, log = step(tmp_path / str(n))
        assert (r.returncode, r.stderr) == (0, "") and all("--retry-times 3 " in c for c in log if "--policy" in c or "--raw" in c)
    r, _ = dev(tmp_path / "dev", KEYS_FIRST='["first"]', ONLY_WAY="0", REFUSED='"keyDatas":["first')
    assert r.returncode == 0 and r.stderr.count(REFUSAL) == 2 and r.stdout.count("::warning::The secret TGOS_SIGNING_KEY is not the key") == 2
    r, _ = stable(tmp_path / "stable", REFUSED='"keyDatas":["six')
    assert r.returncode == 1 and REFUSAL in r.stderr and "leave-behind" in r.stderr and not re.search("Start this job again|with the same fields", r.stderr)


@linux
def test_a_version_on_stable_that_this_commit_does_not_know_is_no_error_of_the_registry(tmp_path):
    """docs/update-keys.md: the entries of a take-back have to be on `dev` and `main` before the next version. Without them that job stops, and starting it again would not help."""
    r, _ = stable(tmp_path, NOW_STABLE="0.1.9")
    assert r.returncode == 1 and "does not know that version: the commit is older. Nothing was moved" in r.stderr and not re.search("Start this job again|with the same fields", r.stderr)


@linux
def test_an_error_at_the_question_for_the_list_of_signatures_takes_none_away(tmp_path):
    """Every error counted as "there is no list", and a new one was written over it. A signature of the first key that was in it is gone then, and nobody can make it again when that key is lost."""
    r, log = sign_along(tmp_path, BROKEN_LIST="parsing image name: reading manifest sha256-0.sig in ghcr.io/somebody/tgos: received unexpected HTTP status: 503 Service Unavailable")
    assert r.returncode == 1 and "503 Service Unavailable" in r.stderr and "Nothing was published under the number 0.1.7. Start this job again" in r.stderr
    assert not [c for c in log if c.startswith("copy")]


@linux
def test_a_copy_that_only_gives_a_name_leaves_the_signatures_alone(tmp_path):
    """They belong to the digest. Without --remove-signatures skopeo reads their list and writes it again, after the checks."""
    for n, (step, names) in enumerate(((dev, "latest"), (sign, None), (sign_along, "0.1.7"), (stable, "stable"))):
        copies = [c for c in step(tmp_path / str(n))[1] if c.startswith("copy") and ".sig" not in c]
        assert copies and all(("--remove-signatures" in c) is not ("--sign-by" in c) for c in copies)
        assert [c.rsplit(":", 1)[1] for c in copies if "--remove-signatures" in c] == ([names] * 2 if names else [])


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
    r, log = sign(tmp_path, PCS='[[["0.1.7"], ["now"]]]')
    assert r.returncode == 0 and len([c for c in log if "--policy" in c]) == 4


@linux
@pytest.mark.parametrize("env, signs", [({"UPLOADED": B}, False), ({"D_tgos": ""}, False), ({"D_nvidia": "stable"}, True), ({"D_nvidia": B}, True), ({"WRONG_KEY_RC": "0"}, True),
                                        ({"REFUSED": '"keyDatas":["now'}, True), ({"REFUSED": '"keyDatas":["before'}, True), ({"PCS": "[]"}, False), ({"PCS": '[[["0.1.6"], ["before"]]]'}, False)])
def test_the_signing_step_fails_if_anything_is_wrong(tmp_path, env, signs):
    """Another image in the registry, a digest that is missing or none, the second image wrong, a check that accepts every key, a secret that is none of the keys in the image, a new key that
    no installed PC knows (review UY-5: every check was green, and every PC would have refused the update), or a list of PCs that does not begin with this version."""
    r, log = sign(tmp_path, **env)
    assert r.returncode != 0 and bool([c for c in log if "--sign-by-sigstore-private-key" in c]) is signs
    if "before" in env.get("REFUSED", ""):
        assert "refused by every PC that runs 0.1.6, 0.1.5" in r.stderr


@linux
@pytest.mark.parametrize("now, checked_with", [("", ["seven", "six"]), ("0.1.6", ["seven", "six", "six"]), ("0.1.8", ["seven", "eight", "six"])])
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
@pytest.mark.parametrize("new, now, warned", [(NOV25, DEC07, True), (DEC07, DEC07, False), (DEC07, NOV25, False), ("1796618642 2026-12-07T04:44:02Z", DEC07, False)])
def test_stable_warns_but_moves_when_the_new_version_is_dated_before_the_current_one(tmp_path, new, now, warned):
    """KI-09, E-145: a PC with added packages is updated by rpm-ostree, which refuses an image dated before the one it runs. So `stable` back from 0.1.8 to 0.1.7 reaches
    every PC except those. The move goes on (it is right for every other PC), but the run says so, and names the date floor (D-088) that would take those PCs back too."""
    r, log = stable(tmp_path, NOW_STABLE="0.1.8", NEW_DATE=new, STABLE_DATE=now)
    assert r.returncode == 0, r.stderr
    warnings = [line for line in r.stdout.splitlines() if line.startswith("::warning::")]
    assert len(warnings) == (2 if warned else 0)                                                                         # once for each image
    if warned:
        assert all(f"is dated {new.split()[1]}, before 0.1.8 ({now.split()[1]})" in w and "KI-09" in w and "IMAGE_DATE_FLOOR" in w for w in warnings)
        assert "ghcr.io/somebody/tgos:0.1.7" in warnings[0] and "ghcr.io/somebody/tgos-nvidia:0.1.7" in warnings[1]
    assert f"image date of 0.1.7 {new.split()[1]}, of 0.1.8 {now.split()[1]}" in r.stdout
    dates = [c for c in log if "Created" in c]
    assert len(dates) == 4 and all(c.endswith(":0.1.7") and "--no-creds" in c for c in dates[0::2]) and all(c.endswith(":stable") and "--authfile" in c for c in dates[1::2])
    assert [c for c in log if c.startswith("copy") and c.endswith(":stable")] == [log[-2], log[-1]]                   # moved all the same, as the very last steps


@linux
@pytest.mark.parametrize("floor, warned", [("1796618642 2026-12-07T04:44:02Z", []), ("1796618635 2026-12-07T04:43:55Z", ["tgos-nvidia"])])
def test_each_image_is_compared_with_its_own_date(tmp_path, floor, warned):
    """D-088: 0.1.8's NVIDIA image is dated 7 s after its desktop image. A take-back built with the later date as its floor reaches both; with the desktop's date,
    PCs with the NVIDIA image and added packages would still refuse it, and the run must say so for that image only."""
    r, _ = stable(tmp_path, NOW_STABLE="0.1.8", NEW_DATE=floor, STABLE_DATE=DEC07, STABLE_DATE_NVIDIA="1796618642 2026-12-07T04:44:02Z")
    assert r.returncode == 0, r.stderr
    assert [w.split("::warning::ghcr.io/somebody/")[1].split(":")[0] for w in r.stdout.splitlines() if w.startswith("::warning::")] == warned
    assert "tgos-nvidia: image date of 0.1.7 %s, of 0.1.8 2026-12-07T04:44:02Z" % floor.split()[1] in r.stdout


@linux
@pytest.mark.parametrize("new, now", [("", DEC07), (DEC07, ""), ("not a date", DEC07), ("1796618635", DEC07)])
def test_stable_warns_but_moves_when_the_dates_cannot_be_read(tmp_path, new, now):
    r, log = stable(tmp_path, NOW_STABLE="0.1.8", NEW_DATE=new, STABLE_DATE=now)
    assert r.returncode == 0, r.stderr
    assert [line for line in r.stdout.splitlines() if line.startswith("::warning::")] == \
        [f"::warning::The image dates of ghcr.io/somebody/{n}:0.1.7 and ghcr.io/somebody/{n}:stable could not be read, so it is not known whether PCs with added packages "
         "take 0.1.7 (KI-09)." for n in ("tgos", "tgos-nvidia")]
    assert [c for c in log if c.startswith("copy") and c.endswith(":stable")] == [log[-2], log[-1]]


@linux
@pytest.mark.parametrize("now, version, warned", [("0.1.11", "0.1.10", True), ("0.1.11", "0.1.9", True), ("0.2.0", "0.1.12", True), ("0.1.8", "0.1.7", False), ("0.1.10", "0.1.9", False), ("0.1.11", "0.1.12", False),
                                                   ("0.1.11", "0.1.11", False), ("", "0.1.7", False)])
def test_stable_says_that_an_older_version_does_not_come_by_itself(tmp_path, now, version, warned):
    """KI-350, D-304. The move goes on: it keeps the bad version from the PCs that do not have it yet. Numbers, not letters: 0.1.10 is newer than 0.1.9.
    PCs with 0.1.10 or an earlier version do go back, so nothing is said about those."""
    r, log = stable(tmp_path, NOW_STABLE=now, VERSION=version, KEYS=json.dumps({v: ["k"] for v in (now, version)}))
    assert r.returncode == 0, r.stderr
    said = [line for line in r.stdout.splitlines() if line.startswith("::warning::") and "(D-304)" in line]
    assert len(said) == (2 if warned else 0) and all(f":{version} has a lower number than {now}." in line and "a new version with a higher number (D-088)" in line for line in said)
    assert [c for c in log if c.startswith("copy") and c.endswith(":stable")] == [log[-2], log[-1]]


KNOWN = json.dumps({"0.1.10": ["old"], "0.9.0": ["k"], "0.9.1": ["k"]})


@linux
def test_an_old_run_that_is_started_again_does_not_take_the_newest_version_away(tmp_path):
    """D-488: 0.9.1 is stable, and somebody repeats the run that made 0.9.0 stable, or starts one on the tag v0.9.0, whose list does not know 0.9.1. It warned and moved."""
    before = json.dumps({"0.1.10": ["old"], "0.9.0": ["k"]})
    for n, (env, says) in enumerate([
            ({"KEYS": before}, "does not know that version"), ({"KEYS": before, "BACK_FROM": "0.9.1"}, "on the tag v0.9.1"),     # an old commit never moves it, also not on purpose
            ({"KEYS": before, "ATTEMPT": "2"}, "This is a run from before, started again"), ({"KEYS": KNOWN, "BACK_FROM": ""}, "0.9.1 in the field 'back_from'"),
            ({"KEYS": KNOWN, "BACK_FROM": "0.9.2"}, "0.9.1 in the field 'back_from'"),
            ({"KEYS": KNOWN, "BACK_FROM": "0.9.1", "ATTEMPT": "2"}, "Start a new run")]):                                          # the way back was right once, and 0.9.1 has come back since
        r, log = stable(tmp_path / str(n), VERSION="0.9.0", NOW_STABLE="0.9.1", **env)
        assert r.returncode != 0 and says in r.stderr and "Nothing was moved" in r.stderr and moved(log) == [], (env, r.stderr)
    r, log = stable(tmp_path / "back", VERSION="0.9.0", NOW_STABLE="0.9.1", KEYS=KNOWN, BACK_FROM="0.9.1")
    assert r.returncode == 0 and moved(log) == ["tgos", "tgos-nvidia"] and "a PC that already runs 0.9.1 keeps it" in r.stdout
    # a repeated run does not bring a version that was taken back again to everybody, either
    r, log = stable(tmp_path / "again", VERSION="0.9.1", NOW_STABLE="0.9.0", KEYS=KNOWN, ATTEMPT="3")
    assert r.returncode != 0 and moved(log) == [] and "gives 0.9.0 (desktop) and 0.9.0 (NVIDIA)" in r.stderr
    # Another run stopped halfway since then: one that gave 0.9.1 out again, and one that took it back. The old run that is pressed has the version of the NVIDIA edition, which moves second
    for n, (version, desktop, nvidia, back) in enumerate((("0.9.0", "0.9.1", "0.9.0", "0.9.1"), ("0.9.1", "0.9.0", "0.9.1", ""))):
        r, log = stable(tmp_path / f"other-{n}", VERSION=version, NOW_STABLE=desktop, NOW_STABLE_NVIDIA=nvidia, KEYS=KNOWN, BACK_FROM=back, ATTEMPT="2")
        assert r.returncode != 0 and moved(log) == [] and "This is a run from before" in r.stderr, (version, desktop, nvidia)


@linux
@pytest.mark.parametrize("version, now, back", [("0.9.1", "0.9.0", ""), ("0.9.0", "0.9.1", "0.9.1")])
def test_a_move_that_stopped_halfway_says_so_and_the_next_run_finishes_it(tmp_path, version, now, back):
    """The registry failed between the two copies, and nothing said that the NVIDIA edition had stayed behind."""
    env = {"VERSION": version, "NOW_STABLE": now, "KEYS": KNOWN, "BACK_FROM": back}
    # skopeo writes the image first and the signature after that: the copy can fail when "stable" has moved already
    for n, (fails, all_the_same, desktop, nvidia) in enumerate((("tgos:stable", "", now, now), ("tgos:stable", "1", version, now), ("tgos-nvidia:stable", "", version, now), ("tgos-nvidia:stable", "1", version, version))):
        r, log = stable(tmp_path / str(n), COPY_FAILS=fails, MOVED_ALL_THE_SAME=all_the_same, **env)
        assert r.returncode != 0 and moved(log) == ["tgos", "tgos-nvidia"][:1 + (n > 1)] and "is now" not in r.stdout.replace("tgos:stable is now", "", n > 1)
        assert f"::error::The registry failed while {fails} was moved. PCs with the desktop edition get {desktop}, and PCs with the NVIDIA edition get {nvidia}. Start a new run with the same fields" in r.stderr
    r, log = stable(tmp_path / "silent", COPY_FAILS="tgos:stable", MOVED_ALL_THE_SAME="1", AFTER="ERROR 503 Service Unavailable", **env)
    assert "PCs with the desktop edition get what the registry does not say now, and" in r.stderr
    for attempt in ("1", "2"):                                                                                              # a new run, or GitHub's "Re-run"
        r, log = stable(tmp_path / f"then-{attempt}", **env | {"NOW_STABLE": version, "NOW_STABLE_NVIDIA": now, "ATTEMPT": attempt})
        assert r.returncode == 0 and moved(log) == ["tgos", "tgos-nvidia"], r.stderr


@linux
def test_the_way_back_from_two_versions_names_the_later_one(tmp_path):
    """The move from 0.9.0 to 0.9.1 stopped halfway, and both are bad. Each edition asked for its own version in back_from, so no run was right."""
    env = {"VERSION": "0.1.10", "KEYS": json.dumps({"0.1.10": ["k"], "0.9.0": ["k"], "0.9.1": ["k"]})}
    for n, (desktop, nvidia) in enumerate((("0.9.1", "0.9.0"), ("0.9.0", "0.9.1"))):
        for back in ("0.9.0", ""):
            r, log = stable(tmp_path / f"{n}-{back}", NOW_STABLE=desktop, NOW_STABLE_NVIDIA=nvidia, BACK_FROM=back, **env)
            assert r.returncode != 0 and moved(log) == [] and "0.9.1 in the field 'back_from'" in r.stderr
        r, log = stable(tmp_path / str(n), NOW_STABLE=desktop, NOW_STABLE_NVIDIA=nvidia, BACK_FROM="0.9.1", **env)
        assert r.returncode == 0 and moved(log) == ["tgos", "tgos-nvidia"], r.stderr


@linux
@pytest.mark.parametrize("which", ["NOW_STABLE", "NOW_STABLE_NVIDIA"])
def test_a_registry_that_does_not_say_what_is_stable_now_stops_the_run(tmp_path, which):
    """A 503 counted as "no stable yet", so nobody asked whether the PCs with the present version take the new one."""
    env = {"NOW_STABLE": "0.1.6", "REFUSED": '"keyDatas":["six'}
    r, log = stable(tmp_path / "1", **env | {which: "ERROR 503 Service Unavailable"})
    assert r.returncode != 0 and moved(log) == [] and "does not say what" in r.stderr and "503 Service Unavailable" in r.stderr
    assert (tmp_path / "1/slept").read_text().split() == ["10", "20"] and len([c for c in log if "io.tgos.version" in c]) == (3 if which == "NOW_STABLE" else 4)
    for n, label in enumerate(("<no value>", "latest", "0.9")):
        r, log = stable(tmp_path / f"label-{n}", **{"NOW_STABLE": "0.1.6", which: label})
        assert r.returncode != 0 and moved(log) == [] and "does not say which version it is" in r.stderr


def on_github(tmp_path: Path, script: str, tip: str = "", **env) -> tuple[subprocess.CompletedProcess, str, str]:
    """A script of the machine's side, with a stand-in for the container's start and for git. Returns the run, what it would start, and the page that the run shows."""
    (tmp_path / "bin").mkdir(parents=True)
    for name, does in (("sudo", f'[[ "$1" == mkdir ]] || printf "%s\\n" "$@" >>"{tmp_path}/started"'), ("sleep", ":"), ("git", f'[[ "$*" == "ls-remote https://github.com/somebody/tgos refs/heads/dev" ]] && {tip or "exit 128"}')):
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    e = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "OWNER": "somebody", "TOKEN": "t", "RUN": "1", "GITHUB_STEP_SUMMARY": str(tmp_path / "page")} | env
    r = subprocess.run(["bash", str(GITHUB / "scripts" / script)], env=e, capture_output=True, text=True)
    return r, *((tmp_path / n).read_text() if (tmp_path / n).exists() else "" for n in ("started", "page"))


@linux
def test_the_person_who_goes_back_names_the_version_that_is_taken_back(tmp_path):
    r, started, page = on_github(tmp_path / "1", "stable.sh", VERSION="0.1.9", BACK_FROM="0.1.10", GITHUB_RUN_ATTEMPT="2")
    assert r.returncode == 0 and "BACK_FROM=0.1.10\n" in started and "ATTEMPT=2\n" in started and "the word \"withdrawn\" into the name of 0.1.10's release" in page and "below \"A withdrawn version\": the notes" in page, r.stderr
    r, started, page = on_github(tmp_path / "2", "stable.sh", VERSION="0.1.10")
    assert r.returncode == 0 and "BACK_FROM=\n" in started and "ATTEMPT=1\n" in started and "README and the guide" in page and "withdrawn" not in page
    for n, back in enumerate(("0.1.9", "0.1.10", "latest", "0.1.11; rm -rf /")):                                               # 0.1.10 is the later number
        r, started, page = on_github(tmp_path / f"bad-{n}", "stable.sh", VERSION="0.1.10", BACK_FROM=back)
        assert r.returncode != 0 and not started and not page, back
    steps = [s for s in JOBS["stable"]["steps"] if "env" in s]
    assert steps[-1]["env"]["BACK_FROM"] == "${{ inputs.back_from }}" and WORKFLOW[True]["workflow_dispatch"]["inputs"]["back_from"]["default"] == ""


@linux
def test_only_the_newest_commit_of_dev_is_published(tmp_path):
    """A repeated ("Re-run") old run of dev signed the old build and made it the newest again."""
    old, new = "a" * 40, "b" * 40
    r, started, page = on_github(tmp_path / "1", "dev.sh", f"echo '{new}\trefs/heads/dev'", SHA=new, SIGNING_KEY="k", DEV_SIGNING_KEY="d")
    assert r.returncode == 0 and "COMMIT=gbbbbbbb\n" in started and "Developer build published" in page, r.stderr
    for n, (tip, says) in enumerate(((f"echo '{new}\trefs/heads/dev'", f"the newest commit of dev is {new}"), ("exit 128", "did not say which commit"), ("true", "'Re-run failed jobs'"))):
        r, started, page = on_github(tmp_path / f"old-{n}", "dev.sh", tip, SHA=old, SIGNING_KEY="k", DEV_SIGNING_KEY="d")
        assert r.returncode != 0 and not started and not page and says in r.stderr and "Nothing was published" in r.stderr, tip


@linux
def test_the_first_stable_compares_no_dates(tmp_path):
    r, log = stable(tmp_path, NOW_STABLE="", NEW_DATE=NOV25, STABLE_DATE=DEC07)
    assert r.returncode == 0 and "::warning::" not in r.stdout and not [c for c in log if "Created" in c]


# --- the developer builds --------------------------------------------------------------------------------------------------------------------------------------------------------
def test_developer_builds_come_only_from_the_dev_branch_and_tested_versions_only_from_a_tag():
    """The developer branch gets every build, before any test (decided on 2026-12-09). For PCs up to 0.1.10 the key is the same as for the tested versions, so everything rests on
    the names: the job "dev" writes only to repositories that end in -dev, and a push to the branch can reach neither the job that signs releases nor the one that moves stable."""
    is_dev = "github.event_name == 'push' && github.ref == 'refs/heads/dev'"
    assert JOBS["dev"]["if"] == is_dev and JOBS["dev"]["needs"] == "build" and "refs/heads" not in JOBS["sign"]["if"] + JOBS["stable"]["if"]
    env = {k: v for s in JOBS["build"]["steps"] for k, v in s.get("env", {}).items()}
    assert env["MUST_MATCH"] == "${{ github.ref_type == 'tag' && '1' || '0' }}" and env["SUFFIX"] == "${{ github.ref_type != 'tag' && '-dev' || '' }}"
    assert env["DEV"] == "${{ " + is_dev + " && '1' || '0' }}"
    assert WORKFLOW["concurrency"] == {"group": "${{ " + is_dev + " && 'tgos-image-dev' || 'tgos-image' }}", "cancel-in-progress": "${{ " + is_dev + " }}"}
    script = (GITHUB / "scripts/dev-in-container.sh").read_text()
    assert 'local ref="$REGISTRY/$OWNER/$1-dev"' in script and set(re.findall(r'"docker://([^"]+)"', script)) == {"$ref:build-$RUN", "$ref@$digest", "$ref:$COMMIT", "$ref:latest"}
    host = (GITHUB / "scripts/dev.sh").read_text()
    assert "stable" not in script and '-e KEYS_NOW="$(list shipped-dev)"' in host and not re.search(r"\$\((tested|list (show|keys|before)) ", host)   # it asks no list of tested images
    build = (GITHUB / "scripts/build.sh").read_text()
    assert 'BUILD_ID=release; [[ "${DEV:-0}" == 1 ]] && BUILD_ID="dev-g${SHA:0:7}"' in build and '--build-id "${BUILD_ID:?}"' in (GITHUB / "scripts/build-in-container.sh").read_text()
    upload = (GITHUB / "scripts/upload.sh").read_text()
    assert '[[ -z "$SUFFIX" || "$SUFFIX" == -dev ]] ||' in upload and '"docker://$1/$OWNER/$2$5:build-$4"' in upload


# --- what the workflow's expressions MEAN, evaluated the way GitHub does ----------------------------------------------------------------------------------------------------------
# Run 48595610499 (tag v0.1.7): SUFFIX was "${{ github.ref_type == 'tag' && '' || '-dev' }}". An empty string counts as false, so "&& ''" fell through to '-dev', the
# release went to tgos-dev:build-RUN, and the sign job found nothing to sign. The test above had pinned that text. These tests evaluate every expression instead.
_GH_TOKEN = re.compile(r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<op>==|!=|&&|\|\||!|\(|\))|(?P<name>[A-Za-z_][A-Za-z0-9_.\-]*))")


def gh_eval(expr: str, ctx: dict):
    """The subset of GitHub's expression language that the workflow uses: names, 'strings', true, false, ==, !=, !, && and || with parentheses.
    As in GitHub (and JavaScript), && and || give one of their operands, and false, '', 0 and null count as false; == between strings ignores case."""
    s = expr.strip()
    if s.startswith("${{") and s.endswith("}}"):
        s = s[3:-2]
    toks, pos = [], 0
    while s[pos:].strip():
        m = _GH_TOKEN.match(s, pos)
        assert m and m.end() > pos, f"cannot read {s[pos:]!r} in {expr!r}"
        toks.append(m)
        pos = m.end()
    i = 0

    def peek(*ops):
        return i < len(toks) and toks[i].group("op") in ops

    def take():
        nonlocal i
        i += 1
        return toks[i - 1]

    def truthy(v):
        return v not in (False, None, "", 0)

    def primary():
        t = take()
        if t.group("str") is not None:
            return t.group("str")[1:-1].replace("''", "'")
        if t.group("op") == "(":
            v = either()
            assert take().group("op") == ")", expr
            return v
        if t.group("op") == "!":
            return not truthy(primary())
        name = t.group("name")
        if name in ("true", "false"):
            return name == "true"
        assert name in ctx, f"{name} is not known in {expr!r}"
        return ctx[name]

    def compare():
        v = primary()
        while peek("==", "!="):
            op, w = take().group("op"), primary()
            same = v.lower() == w.lower() if isinstance(v, str) and isinstance(w, str) else v == w
            v = same if op == "==" else not same
        return v

    def both():
        v = compare()
        while peek("&&"):
            take()
            w = compare()
            v = w if truthy(v) else v
        return v

    def either():
        v = both()
        while peek("||"):
            take()
            w = both()
            v = v if truthy(v) else w
        return v

    v = either()
    assert i == len(toks), f"left over in {expr!r}"
    return v


def test_the_expression_reader_knows_the_trap():
    ctx = {"github.ref_type": "tag"}
    assert gh_eval("${{ github.ref_type == 'tag' && '' || '-dev' }}", ctx) == "-dev"                   # the form that broke run 48595610499
    assert gh_eval("${{ github.ref_type != 'tag' && '-dev' || '' }}", ctx) == ""
    assert gh_eval("${{ github.ref_type == 'TAG' }}", ctx) is True and gh_eval("!(github.ref_type == 'tag')", ctx) is False


_GH_RUNS = {   # what GitHub knows in each kind of run; every other name the workflow uses gets a placeholder
    "tag":    {"github.event_name": "push", "github.ref": "refs/tags/v0.1.7", "github.ref_type": "tag", "github.ref_name": "v0.1.7", "inputs.version": ""},
    "dev":    {"github.event_name": "push", "github.ref": "refs/heads/dev", "github.ref_type": "branch", "github.ref_name": "dev", "inputs.version": ""},
    "trial":  {"github.event_name": "workflow_dispatch", "github.ref": "refs/heads/main", "github.ref_type": "branch", "github.ref_name": "main", "inputs.version": ""},
    "stable": {"github.event_name": "workflow_dispatch", "github.ref": "refs/heads/main", "github.ref_type": "branch", "github.ref_name": "main", "inputs.version": "0.1.7"},
}
_GH_OTHER = {n: "x" for n in ("matrix.name", "matrix.variant", "github.repository_owner", "github.run_id", "github.token", "github.sha", "secrets.TGOS_SIGNING_KEY", "secrets.TGOS_DEV_SIGNING_KEY", "inputs.back_from")}


def _gh(run: str, expr: str):
    return gh_eval(expr, {**_GH_OTHER, **_GH_RUNS[run]})


@pytest.mark.parametrize("run", sorted(_GH_RUNS))
def test_each_kind_of_run_does_what_it_should(run):
    """Which jobs and steps run, and with which values, for a release tag, a push to dev, a trial build and the run that moves stable."""
    jobs = {name: bool(_gh(run, job.get("if", "true"))) for name, job in JOBS.items()}
    assert jobs == {"build": run in ("tag", "dev", "trial"), "sign": run == "tag", "dev": run == "dev", "stable": run == "stable"}, jobs
    build_steps = {s.get("name", ""): s for s in JOBS["build"]["steps"]}
    upload = build_steps["Upload it, not signed yet"]
    assert bool(_gh(run, upload["if"])) is (run in ("tag", "dev"))
    env = {k: v for s in JOBS["build"]["steps"] for k, v in s.get("env", {}).items()}
    want = {"tag": ("1", "0", ""), "dev": ("0", "1", "-dev"), "trial": ("0", "0", "-dev"), "stable": ("0", "0", "-dev")}[run]
    assert (_gh(run, env["MUST_MATCH"]), _gh(run, env["DEV"]), _gh(run, env["SUFFIX"])) == want
    assert _gh(run, WORKFLOW["concurrency"]["group"]) == ("tgos-image-dev" if run == "dev" else "tgos-image")
    assert bool(_gh(run, WORKFLOW["concurrency"]["cancel-in-progress"])) is (run == "dev")


def test_every_expression_of_the_workflow_can_be_read():
    found = re.findall(r"\$\{\{.*?\}\}", (GITHUB / "workflows/image.yml").read_text())
    assert len(found) > 20
    for run in _GH_RUNS:
        for e in found:
            _gh(run, e)


@linux
def test_the_developer_step_signs_only_names_that_end_in_dev(tmp_path):
    r, log = dev(tmp_path)
    assert r.returncode == 0, r.stderr
    written = [(("--sign-by-sigstore-private-key" in c), c.split("docker://", 1)[1]) for c in log if c.startswith("copy")]
    assert written == [(t != "latest", f"ghcr.io/somebody/{n}-dev@{A} docker://ghcr.io/somebody/{n}-dev:{t}") for n in ("tgos", "tgos-nvidia") for t in ("g0123abc", "latest")]     # "latest" last
    assert all("-dev" in d for c in log for d in re.findall(r"docker://(\S+)", c)) and not [c for c in log if ":stable" in c]
    assert [re.search(r'"keyDatas":\["(\w+)', c)[1] for c in log if "--policy" in c] == ["now", "eAo"] * 2          # like a PC with this source, and with a key that did not sign


@linux
@pytest.mark.parametrize("env, signs", [({"UPLOADED": "nothing"}, False), ({"COMMIT": "main"}, False), ({"WRONG_KEY_RC": "0"}, True), ({"REFUSED": '"keyDatas":["now'}, True),
                                        ({"SIGNING_KEY": ""}, False)])
def test_the_developer_step_fails_if_anything_is_wrong(tmp_path, env, signs):
    r, log = dev(tmp_path, **env)
    assert r.returncode != 0 and bool([c for c in log if "--sign-by-sigstore-private-key" in c]) is signs


@linux
@pytest.mark.parametrize("key, only_way, goes_on", [("SIGNING_KEY", "1", False), ("SIGNING_KEY", "0", True), ("DEV_SIGNING_KEY", "0", False)])
def test_the_developer_step_names_a_secret_that_is_no_key(tmp_path, key, only_way, goes_on):
    """Once a tested version has the new keys, a first key that somebody has overwritten must not stop the builds for everybody else: nobody may remove what is there (D-363)."""
    r, log = dev(tmp_path, DEV_SIGNING_KEY="one\nkey\n", KEYS_FIRST='["first"]', ONLY_WAY=only_way, NO_KEY=f"/{key}.private", REFUSED='"keyDatas":["first')
    assert (r.returncode == 0) is goes_on and f'nothing was signed with the secret TGOS_{key} (the reason is above). What to do: docs/update-keys.md, "When something goes wrong"' in r.stderr
    assert len([c for c in log if c.startswith("copy") and c.endswith(":latest")]) == (2 if goes_on else 0) and r.stdout.count("::warning::The secret TGOS_SIGNING_KEY is not the key") == (2 if goes_on else 0)


@linux
def test_the_developer_step_names_the_guide_for_another_key(tmp_path):
    r, _ = dev(tmp_path, REFUSED='"keyDatas":["now')
    assert r.returncode == 1 and 'is the secret another key (docs/update-keys.md, "When something goes wrong")?' in r.stderr


@linux
@pytest.mark.parametrize("pasted, phrase, key", [("p\nkey\nend\n", "p", "key\nend"), ("\n p \nkey\nend\n", "p", "key\nend"), ("\r\n \r\n\tp\t \r\nkey\r\nend", "p", "key\nend"), (" \n", "", ""), (" p", "p", "")])
def test_an_empty_line_or_a_space_in_a_pasted_developer_key_does_no_harm(tmp_path, pasted, phrase, key):
    """Its passphrase has no spaces (tools/update-keys.py makes it). A space may belong to the passphrase of the first key, so that secret is taken as it is."""
    dev(tmp_path, DEV_SIGNING_KEY=pasted, SIGNING_KEY="  p \nkey\n")
    read = lambda name: (tmp_path / "keys" / name).read_text()
    assert (read("DEV_SIGNING_KEY.pass"), read("DEV_SIGNING_KEY.private").rstrip("\n")) == (phrase, key) and (read("SIGNING_KEY.pass"), read("SIGNING_KEY.private")) == ("  p ", "key\n\n")
    dev(tmp_path / "2", SIGNING_KEY="\n p \nkey\n")
    assert ((tmp_path / "2/keys/SIGNING_KEY.pass").read_text(), (tmp_path / "2/keys/SIGNING_KEY.private").read_text()) == ("", " p \nkey\n\n")


@linux
@pytest.mark.parametrize("hand", [False, True])
def test_a_signature_that_cannot_be_made_stops_the_signing_step(tmp_path, hand):
    r, log = (sign_along if hand else sign)(tmp_path, NO_KEY="/private")
    assert r.returncode != 0 and [c for c in log if "--sign-by" in c] and not [c for c in log if c.startswith("copy") and "--sign-by" not in c and c.endswith(":0.1.7")]
    if hand:                                              # whoever has just typed the stick's passphrase has to read which key it is
        assert "nothing was signed with the secret TGOS_SIGNING_KEY (the reason is above)" in r.stderr and "Nothing was published under the number 0.1.7. Do not replace that secret" in r.stderr


@linux
def test_no_program_after_the_first_lines_has_a_signing_key_in_its_environment(tmp_path):
    for n, run in enumerate((dev, sign)):
        _, log = run(tmp_path / str(n), **({"DEV_SIGNING_KEY": "p\nkey\n"} if run is dev else {}))
        assert len(log) > 5 and "A KEY IS IN THE ENVIRONMENT" not in log


def test_the_rule_about_the_first_key_stands_where_everybody_reads_it():
    """D-363: PCs with 0.1.6 to 0.1.10 get their updates through that key's signature, and GitHub cannot give it back."""
    for f in ("CONTRIBUTING.md", "docs/update-keys.md"):
        assert "Never delete, rename or replace the secret `TGOS_SIGNING_KEY`" in " ".join((REPO / f).read_text().split()), f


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
    assert rel.index('rm -f "$TESTED"') < rel.index('"$L/release-build.sh"') < rel.index("before=$(ids)") < rel.index('"$L/release-test.sh"') \
        < rel.index('[[ "$(ids)" == "$before" ]] || die') < rel.index('ids > "$TESTED"') < rel.index("3. ISOs")              # nothing rebuilt during step 2 (LAB3-TESTED-DURING-STEP2)
    assert re.search(r'^case "\$START" in 1\) ;; 2\) same_as_built ;; \*\) same_as_tested ;; esac$', rel, re.M)
    six = rel[rel.index("6. the digests for GitHub"):]
    assert six.index("same_as_tested") < six.index('tested-images.py" add')


def test_a_continued_release_starts_the_registry_and_the_frozen_verifier():
    """After a restart of the PC, --start-at found no verifier (2026-12-09 08:24). It always starts the one from the code step 1 froze (LAB3-STARTAT-VERIFIER)."""
    rel = (REPO / "lab/release-all.sh").read_text()
    block = rel[rel.index("if (( START > 1 )); then"):rel.index('case "$START" in')]
    assert '"$L/image-update-test.sh" registry' in block and 'bash "$SNAP/lab/verifier-start.sh" 8080 >/dev/null 2>&1 || true\n' in block
    assert block.count('grep -q "\\"version\\": *\\"$VER\\""') == 2 and "die" in block.splitlines()[-2]


def test_the_release_build_runs_the_helper_against_the_real_programs():
    """Fourth review, REV4-R5: three reviews read the helper, and the fourth found more by running it against the real bootc, ostree and rpm-ostree daemon. That run is
    part of every release build now (lab/image-helper-test.sh with lab/helper-harness.sh), before the images go anywhere."""
    build, test, harness = ((REPO / "lab" / f).read_text() for f in ("release-build.sh", "image-helper-test.sh", "helper-harness.sh"))
    assert build.index('"$REPO/lab/image-helper-test.sh" "localhost/tgos:$VER" --out "$EV/helper.txt"') < build.index("publishing to $REG")
    assert "the update helper did not pass with the real programs" in build
    scenarios = re.search(r"^SCENARIOS=\((.*)\)$", test, re.M)[1].split()
    assert scenarios == re.findall(r"^([\w-]+)\)  # ", harness, re.M) and len(scenarios) == 28 and "--network=none --memory=300m" in test   # every scenario runs
    # fifth review: a number of facts for each scenario, not one total (HARN-9); a scenario that hangs is ended by podman (HARN-6); a try does not replace the evidence of
    # a release, and its RESULT line says that it is not one (HARN-7); a build that stops leaves no record of a finished one (HARN-8)
    mins = re.findall(r"\[([\w-]+)\]=(\d+)", re.search(r"^declare -A MIN=\(\n(.*?)\n\)$", test, re.M | re.S)[1])
    assert [s for s, _ in mins] == scenarios and min(int(n) for _, n in mins) >= 3 and sum(int(n) for _, n in mins) >= 241
    assert "(( BAD[$s] == 0 && END[$s] == 1 && OK[$s] >= min ))" in test and "podman run --rm -i --timeout 900 " in test
    assert 'OUT="$LAB_ROOT/build/helper-try.txt"' in test and "not a release result" in test
    assert build.index('rm -f "$EV/release.txt"') < build.index('log "unit tests"')
    assert harness.count("expect_") >= 55 and 'rpm-ostree start-daemon' in harness and "insecureAcceptAnything" in harness     # the real daemon; signatures are not this test's subject
    # the recipe runs as a normal user, and the stand-in for pkexec gives the command a new environment and can refuse (HARN-3, R5M-02, R5M-03)
    assert "setpriv --reuid 1000" in harness and "env -i PATH=" in harness and "/var/tmp/w/refuse" in harness


def test_the_test_of_the_real_way_judges_what_it_sees():
    """LAB-PKEXEC: over ssh, pkexec has no agent and no terminal, so the helper runs as root; and every step is judged."""
    t = (REPO / "lab/github-update-test.sh").read_text()
    assert "| ujust" not in t and t.count("| sudo ujust tgos-updates") == 5 and len(re.findall(r"^\s*expect ", t, re.M)) >= 34
    assert t.rstrip().endswith('| tee -a "$EV/github-update.txt"') and "RESULT: FAIL" in t
    # third review: the whole answer of the helper is kept (LAB3-HOLD-TAIL), the state is judged before the order is restored (LAB3-HOLD-STATE-AFTER-ROLLBACK), a foreign key
    # must fail because of its signature (LAB3-FOREIGN-REASON), an early stop still ends in RESULT: FAIL and stops the VM (LAB3-GH-TEST-EARLY-STOP), 0.1.5 installs (LAB3-INSTALL79)
    assert t.count("tgos-updates hold 2>&1; echo rc=\\${PIPESTATUS[1]}") == 2 and "first_booted" in t
    assert "cryptographic signature verification failed|invalid signature" in t and '"$REPO/lab/vm-stop.sh" "$VM" --force' in t
    assert '} 2>&1 | tee "$EV/github-update.txt" || echo "+++ FAILED: the test stopped early' in t and "curl -fs http://127.0.0.1:8080/v1/verifier" in t
    assert 'already follows $HOLD' in t                                                                              # HOLD-NOOP in a real VM
    # fifth review: the updater's own answer is judged, and its timer is off so that the daily run cannot hold the lock (GT5-UUPD-NOT-JUDGED); the test stops when GitHub
    # does not serve the tested images or the new version does not run (GT5-GOES-ON-AFTER-FAILURE); the plain helper's status is judged (GT5-PLAIN-HELPER-STATUS)
    assert "sudo systemctl disable --now uupd.timer" in t and 'expect "$o" "System module has completed"' in t and "No changes in: [^" in t
    assert "published=no" in t and 'die "GitHub does not serve the tested images at :stable' in t and 'die "version $VER from $SRC does not run' in t
    assert "echo helper=" in t and 'expect "$o" "^helper=0$"' in t
    # a version that already follows the published address gets the next one with no switch: from the service that the daily timer starts
    assert "--by-itself) BY_ITSELF=1" in t and "sudo systemctl start uupd.service" in t and 'expect "$o" "uupd.service: exit 0"' in t
    # on GitHub's machines the PC is there already, and it must not know the lab's registry anymore: else the test would say nothing about GitHub's
    assert 'if [[ $OLD_ISO == --installed ]]; then OLD_ISO="" VM="${2:?$usage}"; shift; fi' in t
    run = (REPO / "lab/github/run.sh").read_text()
    published = run[run.index("real_registry() {"):run.index("cases() {")]
    assert "  real_registry || return 1\n" in published[published.index("published() {"):]
    assert published.index("/registry.tgos.lab/d /etc/hosts") < published.index("$said != *10.0.2.2*") < published.index("github-update-test.sh") < published.index("github-nvidia-test.sh")
    by_itself = t[t.index("if (( BY_ITSELF )); then"):t.index("\nelse\n", t.index("if (( BY_ITSELF )); then"))]
    assert "bootc switch" not in by_itself and "ujust" not in by_itself and 'staged: [^ ]*tgos\\.$VER\\$' in by_itself
    install = (REPO / "lab/image-install-test.sh").read_text()
    assert '|| echo "update rules: none in this version"' in install


def test_the_check_after_signing_runs_with_the_real_tools_in_the_lab():
    """The first real run on GitHub (2026-12-09, the developer build) signed the images and then failed in its own check: skopeo cannot write a signature into an OCI
    folder ("Pushing signatures for OCI images is not supported"), and the stand-in for skopeo in these unit tests could not know that. lab/github-scripts-test.sh runs
    the scripts with the real skopeo of the tools image against a throw-away registry."""
    reg = (GITHUB / "scripts/registry.sh").read_text()
    assert re.search(r'skopeo --policy /keys/policy\.json copy [^\n]*--remove-signatures [^\n]*"oci:/oci/check:', reg)
    test = (REPO / "lab/github-scripts-test.sh").read_text()
    assert "tools sign-in-container.sh" in test and "tools stable-in-container.sh" in test and '--entrypoint bash "${ROOT[@]:-$TOOLS}" /run.sh' in test
    assert "is refused there" in test and "failed == 0 && okn >= min" in test
    assert "tools dev-in-container.sh" in test and "nothing changed under the names of the tested versions" in test
    build = (REPO / "lab/release-build.sh").read_text()
    assert build.index('"$REPO/lab/github-scripts-test.sh" --out "$EV/github-scripts.txt"') < build.index("publishing to $REG") and "the publishing scripts did not pass" in build
