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
    for name, f in (("RULES", "rules.json"), ("POLICY", "etc/policy.json"), ("FROM_IMAGE", "default.json"), ("ROOTS_OWN", "roots-own.json")):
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
    out = capsys.readouterr().out
    put_back, narrower = rules.get(SRC["namespace"]) != RULE, any(k != SRC["namespace"] for k in rules)
    assert rc == 0 and written and ("put back the rule" in out) is put_back and ("would have won over TGOS's rule:" in out) is narrower   # the journal says which (F4)
    assert docker.pop(SRC["namespace"]) == RULE and docker == BAZZITE["transports"]["docker"] | OWN                    # and the owner's own rule is still there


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


@pytest.mark.parametrize("unit", ["uupd.service", "uupd-manual.service"])
def test_the_updater_follows_the_systems_rule_and_not_one_in_roots_home(unit):
    """Third review, F3: containers/image reads ~/.config/containers/policy.json before /etc. For root that file is in /var, survives every update, and tgos-update-rule cannot
    see it."""
    conf = (FILES / f"usr/lib/systemd/system/{unit}.d/10-tgos-policy.conf").read_text()
    assert re.search(r"^\[Service\]\nEnvironment=CONTAINERS_POLICY_JSON=/etc/containers/policy\.json$", conf, re.M)


@linux
@pytest.mark.parametrize("bootc, rc, says", [("works", 0, "stays as the previous version"), ("complains", 0, "stays as the previous version"),
                                             ("refuses", 1, "The order did not change. If the other version has changes from rpm-ostree, run: sudo rpm-ostree rollback")])
def test_the_helper_judges_bootc_rollback_by_the_order(tmp_path, bootc, rc, says):
    """bootc 1.17.1 changes the order and then reports "Updating storage root mtime: ... No such file or directory" when /sysroot/ostree/bootc is missing (found with the
    real bootc in a container, lead/rollback-dir.out); it refuses when the other version has local rpm-ostree changes. The order decides what the helper says."""
    test_the_helper_for_updates(tmp_path, "hold", "desktop", HELD_FROM_MENU, "y\n", rc, ROLLBACK if rc == 0 else None, [says], [SWITCH], bootc=bootc)


# --- Bazzite's rollback and rebase helper (third review, F1 and F2) ---------------------------------------------------------------------------------------------------------------
BRH = FILES / "usr/bin/bazzite-rollback-helper"


@linux
@pytest.mark.parametrize("args, rc", [(["rollback", "-y"], 1), (["rebase", "stable", "-y"], 1), (["rebase", "bazzite-gnome:stable"], 1), (["list"], 1), ([], 0), (["help"], 0)])
def test_bazzites_rollback_and_rebase_helper_explains_the_tgos_way(tmp_path, args, rc):
    """Bazzite's helper rolls back with rpm-ostree, which the daily updater undoes the next day, and rebases to stock Bazzite. The Portal runs it with "-y && reboot"."""
    r = subprocess.run(["bash", str(BRH), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert r.returncode == rc and "ujust tgos-updates hold" in r.stdout and "rpm-ostree" not in r.stderr, r.stdout + r.stderr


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


def test_the_build_stops_if_the_portal_goes_around_the_helper():
    build = (REPO / "image/build/build.sh").read_text()
    check = build.index("grep -nE 'rpm-ostree +(rollback|rebase|deploy)|bootc +(rollback|switch)|ostree +admin' /usr/share/yafti/yafti.yml")
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < check and "brh is not TGOS's replacement" in build[check:]
    assert BRH.read_text().startswith("#!/usr/bin/bash\n") and "TGOS does not use Bazzite's rollback and rebase helper" in BRH.read_text()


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


def dep(version, ref, booted=False, staged=False, pinned=False, checksum=None, **local):
    """A deployment as `rpm-ostree status --json` shows it (rpm-ostree 2026.3)."""
    return {"version": version, "container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/" + ref, "booted": booted, "staged": staged,
            "pinned": pinned, "checksum": checksum or version} | {k.replace("_", "-"): v for k, v in local.items()}


def named(version, ref):
    return f"{version} (ghcr.io/mattgrass2001-bit/{ref})"


QUEUED = [dep(V7, "tgos:stable"), dep(V6, "tgos:stable", booted=True)]                     # the good version started once from the boot menu, or after `bootc rollback`
HELD_FROM_MENU = [dep(V7, "tgos:stable"), dep(V6, "tgos:0.1.6", booted=True)]              # the version held before, started again from the boot menu (HOLD-NOOP)
NORMAL = [dep(V6, "tgos:stable", booted=True), dep(V5, "tgos:stable")]
SWITCH, ROLLBACK = "AS ROOT: env CONTAINERS_POLICY_JSON=/etc/containers/policy.json bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/", "AS ROOT: bootc rollback"
ASKED = "Without hold, the next start would run "


@linux
@pytest.mark.parametrize("argument, variant, deployments, answer, rc, want, says, never", [
    # follow, change the image, hold: nothing to ask
    ("", "desktop", NORMAL, "", 0, SWITCH + "tgos:stable", [], [ASKED, "local changes"]),
    ("", "nvidia-open", NORMAL, "", 0, SWITCH + "tgos-nvidia:stable", [], [ASKED]),
    ("nvidia", "desktop", NORMAL, "", 0, SWITCH + "tgos-nvidia:stable", [], [ASKED, ROLLBACK]),
    ("desktop", "nvidia-open", NORMAL, "", 0, SWITCH + "tgos:stable", [], [ASKED]),
    ("hold", "desktop", NORMAL, "", 0, SWITCH + "tgos:0.1.6", ["stays on version 0.1.6"], [ASKED]),
    ("hold", "nvidia-open", NORMAL, "", 0, SWITCH + "tgos-nvidia:0.1.6", ["stays on version 0.1.6"], [ASKED]),
    # hold while another version would start next: the guide's way (boot menu), or the trap of the second review (hold in the bad version after a rollback)
    ("hold", "desktop", QUEUED, "", 1, None, [f"You run version {named(V6, 'tgos:stable')}. {ASKED}version {named(V7, 'tgos:stable')}.",
                                             f"The next restart removes: {named(V7, 'tgos:stable')}.", "Nothing changed."], []),
    ("hold", "desktop", QUEUED, "n\n", 1, None, ["Nothing changed."], []),
    ("hold", "desktop", QUEUED, "y\n", 0, SWITCH + "tgos:0.1.6", [ASKED, "stays on version 0.1.6"], ["Nothing changed", ROLLBACK]),
    # an update is loaded for the next start (HOLD-STAGED): the question names it, and a pinned version is not removed (HOLD-MESSAGE)
    ("hold", "desktop", [dep(V7, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True), dep(V5, "tgos:stable", pinned=True)], "y\n", 0, SWITCH + "tgos:0.1.6",
     [f"{ASKED}the loaded update {named(V7, 'tgos:stable')}.", f"The next restart removes: {named(V7, 'tgos:stable')}."], [named(V5, "tgos:stable")]),
    # the same image loaded again with a new origin (hold twice before the restart): nothing to ask
    ("hold", "desktop", [dep(V6, "tgos:0.1.6", staged=True), dep(V6, "tgos:stable", booted=True)], "", 0, SWITCH + "tgos:0.1.6", [], [ASKED]),
    # the running version already follows the address (HOLD-NOOP): bootc switch would change nothing, so the running one becomes the next start
    ("hold", "desktop", HELD_FROM_MENU, "y\n", 0, ROLLBACK, [f"already follows ghcr.io/mattgrass2001-bit/tgos:0.1.6. The next start would run version {named(V7, 'tgos:stable')}.",
                                                             "stays as the previous version", "stays on version 0.1.6"], [SWITCH]),
    ("hold", "desktop", HELD_FROM_MENU, "n\n", 1, None, ["Nothing changed."], [SWITCH]),
    ("desktop", "desktop", [dep(V6, "tgos-nvidia:stable"), dep(V6, "tgos:stable", booted=True)], "", 0, ROLLBACK,
     [f"{named(V6, 'tgos-nvidia:stable')} stays as the previous version"], [SWITCH, "Nothing changed"]),
    # "desktop" on a desktop PC whose other entry is another version of the same image: nothing to roll back, that is the updater's business (own reading, 2026-12-09)
    ("desktop", "desktop", QUEUED, "", 0, SWITCH + "tgos:stable", [], [ROLLBACK, ASKED, "already follows"]),
    ("nvidia", "nvidia-open", [dep(V7, "tgos-nvidia:stable"), dep(V6, "tgos-nvidia:stable", booted=True)], "", 0, SWITCH + "tgos-nvidia:stable", [], [ROLLBACK]),
    # a change of the same version is loaded for the next start (a kernel parameter): the switch would drop it without a trace, so it has to start first
    ("hold", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "y\n", 1, None, ["Restart the computer first", "rpm-ostree cleanup -p"], [ASKED]),
    ("nvidia", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "", 1, None, ["Restart the computer first"], []),
    ("", "desktop", [dep(V6, "tgos:0.1.6", staged=True), dep(V6, "tgos:0.1.6", booted=True)], "", 1, None, ["Restart the computer first"], []),            # held PC, "follow again"
    ("", "desktop", [dep(V6, "tgos:stable", staged=True), dep(V6, "tgos:stable", booted=True)], "", 0, SWITCH + "tgos:stable", [], ["Restart the computer first"]),  # bootc changes nothing here
    # the plain helper never rolls back: following new versions is what the default entry does
    ("", "desktop", QUEUED, "", 0, SWITCH + "tgos:stable", [], [ASKED, ROLLBACK]),
    # local rpm-ostree changes, in the running version or loaded for the next start (PC-4, UY-8, PENDING-CHANGES)
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_packages=["cowsay"]), dep(V5, "tgos:stable", requested_packages=["earlier"])], "y\n", 0,
     SWITCH + "tgos:stable", ["local changes made with rpm-ostree: cowsay"], ["earlier"]),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_packages=["cowsay"])], "n\n", 0, None, ["cowsay", "Nothing changed."], []),
    # (a deployment with a package added has a commit of its own, so its checksum differs from the running one)
    ("nvidia", "desktop", [dep(V6, "tgos:stable", staged=True, checksum="with-vlc", requested_packages=["vlc"]), dep(V6, "tgos:stable", booted=True)], "n\n", 0, None,
     ["local changes", "vlc", "Nothing changed."], ["Restart the computer first"]),
    ("hold", "desktop", [dep(V6, "tgos:stable", booted=True, requested_base_removals=["firefox"])], "n\n", 0, None, ["removed: firefox"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_base_remote_replacements=["mesa-26.1"])], "n\n", 0, None, ["replaced: mesa-26.1"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, requested_modules=["nodejs:24"])], "n\n", 0, None, ["nodejs:24"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, regenerate_initramfs=True)], "n\n", 0, None, ["initramfs settings"], []),
    ("", "desktop", [dep(V6, "tgos:stable", booted=True, regenerate_initramfs=False, requested_packages=[])], "", 0, SWITCH + "tgos:stable", [], ["local changes"]),
    ("other", "desktop", NORMAL, "", 2, None, ["usage"], []),
])
def test_the_helper_for_updates(tmp_path, argument, variant, deployments, answer, rc, want, says, never, bootc="works"):
    """`ujust tgos-updates`: "hold" is the way to stay on an older version. After a plain `bootc rollback` the updater installs the bad version again the next day (review PC-2, UY-1).
    "hold" keeps the running version. When the next start would run another one, a loaded update included, the helper names both and asks, because the next restart removes the
    others that are not pinned (second and third review). When the running version already follows the address, `bootc switch` changes nothing; then `bootc rollback` makes it the
    next start (third review, HOLD-NOOP). `bootc switch` drops every local rpm-ostree change, so the helper names them and asks (PC-4, UY-8)."""
    body = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text().split('\ntgos-updates WHAT="":\n', 1)[1].split("\n\n", 1)[0]
    (tmp_path / "info.json").write_text(json.dumps({"variant": variant, "tgos_version": "0.1.6"}))
    (tmp_path / "status.json").write_text(json.dumps({"deployments": deployments, "transaction": None}))
    after = [d for d in deployments if d["booted"]] + [d for d in deployments if not d["booted"]]                   # what `bootc rollback` leaves: the running one first
    (tmp_path / "after.json").write_text(json.dumps({"deployments": after, "transaction": None}))
    for a, b in (("{{ WHAT }}", argument), ("/usr/share/tgos/image-info.json", f"'{tmp_path}/info.json'"), ("/usr/lib/tgos/data/update-source.json", f"'{REPO}/data/update-source.json'")):
        assert body.count(a) == 1
        body = body.replace(a, b)
    (tmp_path / "recipe").write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    (tmp_path / "bin").mkdir()
    rollback = {"works": f"touch '{tmp_path}/rolled'; exit 0", "complains": f"touch '{tmp_path}/rolled'; exit 1", "refuses": "exit 1"}[bootc]
    for name, text in (("pkexec", f'echo "AS ROOT: $*"\nif [ "$2" = rollback ]; then {rollback}; fi'),
                       ("rpm-ostree", f"if [ -e '{tmp_path}/rolled' ]; then cat '{tmp_path}/after.json'; else cat '{tmp_path}/status.json'; fi")):
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run(["bash", str(tmp_path / "recipe")], input=answer, capture_output=True, text=True, env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}"))
    out = r.stdout
    assert r.returncode == rc, out + r.stderr
    assert all(t in out for t in says) and not any(t in out for t in never), out
    if want is None:
        assert (ROLLBACK not in out and "bootc switch" not in out) or bootc == "refuses", out
    else:
        assert want + ("\n" if want.startswith(SWITCH) else "") in out and out.count("AS ROOT") == 1, out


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


def test_the_test_of_the_real_way_judges_what_it_sees():
    """LAB-PKEXEC: over ssh, pkexec has no agent and no terminal, so the helper runs as root; and every step is judged."""
    t = (REPO / "lab/github-update-test.sh").read_text()
    assert "| ujust" not in t and t.count("| sudo ujust tgos-updates") == 5 and t.count("\nexpect ") >= 24
    assert t.rstrip().endswith('| tee -a "$EV/github-update.txt"') and "RESULT: FAIL" in t
    # third review: the whole answer of the helper is kept (LAB3-HOLD-TAIL), the state is judged before the order is restored (LAB3-HOLD-STATE-AFTER-ROLLBACK), a foreign key
    # must fail because of its signature (LAB3-FOREIGN-REASON), an early stop still ends in RESULT: FAIL and stops the VM (LAB3-GH-TEST-EARLY-STOP), 0.1.5 installs (LAB3-INSTALL79)
    assert t.count("tgos-updates hold 2>&1; echo rc=\\${PIPESTATUS[1]}") == 2 and "first_booted" in t
    assert "cryptographic signature verification failed|invalid signature" in t and '"$REPO/lab/vm-stop.sh" "$VM" --force' in t
    assert '} 2>&1 | tee "$EV/github-update.txt" || echo "+++ FAILED: the test stopped early' in t and "curl -fs http://127.0.0.1:8080/v1/verifier" in t
    assert 'already follows $HOLD' in t                                                                              # HOLD-NOOP in a real VM
    install = (REPO / "lab/image-install-test.sh").read_text()
    assert '|| echo "update rules: none in this version"' in install
