"""tools/switch-from-bazzite.py (E-136, D-063): the way to TGOS from an installed stock Bazzite, with the signature of every image
checked from the first download on. bootc, rpm-ostree, skopeo, mokutil and passwd are stand-ins here; no PC or VM ran it."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_update_source import BAZZITE, RULE, SRC, us

REPO = Path(__file__).resolve().parents[1]


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sw = module("switch_from_bazzite", REPO / "tools" / "switch-from-bazzite.py")
rule = module("tgos_update_rule", REPO / "image" / "files" / "usr" / "libexec" / "tgos" / "tgos-update-rule")


# --- the file carries what the image carries -------------------------------------------------------------------------------

def test_the_keys_the_address_and_the_rule_are_those_of_the_image():
    assert sw.NAMESPACE == SRC["namespace"] and sw.TAG == SRC["tag"]
    assert list(sw.KEYS) == SRC["keys"]
    for path, text in sw.KEYS.items():
        assert (REPO / "image" / "files" / path.lstrip("/")).read_text() == text, path
    assert sw.RULE == us.rules_for(SRC)[sw.NAMESPACE] == RULE
    assert sw.REGISTRIES_TEXT == us.registries(SRC)
    bases = (REPO / "lab" / "bases.sh").read_text()
    assert sorted(sw.TARGETS) == ["ghcr.io/ublue-os/bazzite", "ghcr.io/ublue-os/bazzite-nvidia-open"]
    for base, tgos in sw.TARGETS.items():
        assert f"{base}@sha256:" in bases                                           # the images TGOS is built on
    assert sw.TARGETS["ghcr.io/ublue-os/bazzite"] == SRC["desktop"]
    assert sw.TARGETS["ghcr.io/ublue-os/bazzite-nvidia-open"] == SRC["nvidia-open"]


def test_the_policy_it_writes_is_one_that_tgos_keeps_as_it_is():
    out = sw.with_rule(BAZZITE)
    assert out["transports"]["docker"].pop(sw.NAMESPACE) == RULE and out == BAZZITE    # Bazzite's own rules stay
    again = sw.with_rule(sw.with_rule(BAZZITE))
    assert again == sw.with_rule(BAZZITE)
    wrong, removed = rule.repair(json.loads(json.dumps(again)), us.rules_for(SRC))      # tgos-update-rule at TGOS's first start
    assert removed == [] and set(wrong) == set(us.rules_for(SRC)) - {sw.NAMESPACE}       # it adds TGOS's rules for the developer builds, if there are any
    stale = json.loads(json.dumps(BAZZITE))
    stale["transports"]["docker"][f"{sw.NAMESPACE}/tgos"] = [{"type": "insecureAcceptAnything"}]   # would win over the namespace's rule
    stale["transports"]["docker"][sw.NAMESPACE] = [{"type": "insecureAcceptAnything"}]
    out = sw.with_rule(stale)
    assert f"{sw.NAMESPACE}/tgos" not in out["transports"]["docker"] and out["transports"]["docker"][sw.NAMESPACE] == RULE


def test_without_the_rule_bazzite_would_take_any_image_of_the_address():
    """Why the rule comes first: Bazzite's policy accepts anything from a registry it has no rule for (the "" scope), so a plain
    `bootc switch --enforce-container-sigpolicy` would check no signature at all (as in KI-11)."""
    assert BAZZITE["transports"]["docker"][""] == [{"type": "insecureAcceptAnything"}]
    assert not any(s and (sw.NAMESPACE == s or sw.NAMESPACE.startswith(s + "/")) for s in BAZZITE["transports"]["docker"])


# --- looking -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ref, name", [
    ("ghcr.io/ublue-os/bazzite:stable", "ghcr.io/ublue-os/bazzite"),
    ("docker://ghcr.io/ublue-os/bazzite:testing", "ghcr.io/ublue-os/bazzite"),
    ("ostree-image-signed:docker://ghcr.io/ublue-os/bazzite-nvidia-open:stable", "ghcr.io/ublue-os/bazzite-nvidia-open"),
    ("ostree-unverified-registry:ghcr.io/ublue-os/bazzite@sha256:" + "a" * 64, "ghcr.io/ublue-os/bazzite"),
    ("localhost:5000/bazzite:stable", "localhost:5000/bazzite"),
])
def test_the_image_name_without_tag_digest_or_transport(ref, name):
    assert sw.image_name(ref) == name


def bootc(ref="ghcr.io/ublue-os/bazzite:stable", version="45.20261210", incompatible=False):
    """`bootc status --json`; with local rpm-ostree changes bootc names no image (bootc's status.rs, "incompatible")."""
    if incompatible:
        return {"spec": {"image": None}, "status": {"booted": {"image": None, "incompatible": True}}}
    return {"spec": {"image": {"image": ref, "transport": "registry"}},
            "status": {"booted": {"image": {"image": {"image": ref, "transport": "registry"}, "version": version},
                                  "incompatible": False}}}


def rpm(booted=None, staged=None, ref="ghcr.io/ublue-os/bazzite:stable", version="45.20261210"):
    """`rpm-ostree status --json`; a deployment loaded for the next start is listed first, as rpm-ostree does."""
    deps = [dict({"booted": True, "container-image-reference": f"ostree-image-signed:docker://{ref}", "version": version,
                  "requested-packages": [], "requested-local-packages": [], "requested-base-removals": [],
                  "requested-base-local-replacements": []}, **(booted or {}))]
    if staged is not None:
        deps.insert(0, dict({"booted": False, "staged": True, "container-image-reference": f"ostree-image-signed:docker://{ref}",
                             "version": version}, **staged))
    return {"deployments": deps}


TGOS_017 = "45.20261125-tgos.0.1.7"


def test_stock_bazzite_and_its_open_nvidia_image_can_switch():
    target, problems, notes = sw.plan(bootc(), rpm(), TGOS_017)
    assert (target, problems) == (f"{SRC['desktop']}:stable", []) and notes == [f"TGOS {TGOS_017} will replace Bazzite 45.20261210."]
    target, problems, _ = sw.plan(bootc("ghcr.io/ublue-os/bazzite-nvidia-open:stable"), rpm(), TGOS_017)
    assert (target, problems) == (f"{SRC['nvidia-open']}:stable", [])
    assert sw.plan(bootc(), rpm(staged={}), TGOS_017)[2][0].startswith("A change of Bazzite is loaded")


@pytest.mark.parametrize("ref, why", [
    ("ghcr.io/ublue-os/bazzite-deck:stable", "handheld"),
    ("ghcr.io/ublue-os/bazzite-gnome:stable", "GNOME"),
    ("ghcr.io/ublue-os/bazzite-gnome-nvidia-open:stable", "GNOME"),
    ("ghcr.io/ublue-os/bazzite-nvidia:stable", "closed driver"),
    ("ghcr.io/ublue-os/aurora:stable", "not Bazzite's KDE desktop"),
    ("ghcr.io/mattgrass2001-bit/tgos:stable", "already follows TGOS"),
    ("ghcr.io/mattgrass2001-bit/tgos-dev:latest", "already follows TGOS"),
])
def test_other_systems_are_stopped_with_the_reason(ref, why):
    for b, r in ((bootc(ref), rpm(ref=ref)), (bootc(incompatible=True), rpm(ref=ref))):
        target, problems, _ = sw.plan(b, r, TGOS_017)
        assert len(problems) == 1 and why in problems[0], problems
    assert sw.plan({}, {}, TGOS_017)[1][0].startswith("Neither bootc nor rpm-ostree names")


def test_a_bazzite_with_local_changes_is_named_by_rpm_ostree_and_told_what_stays_behind():
    """bootc names no image then; `bootc switch` writes a new origin with only the image (bootc's source), so they stay behind."""
    target, problems, notes = sw.plan(bootc(incompatible=True), rpm({"requested-packages": ["htop", "steam-devices"],
                                                                      "regenerate-initramfs": True}, staged={"version": "45.20261214"}), TGOS_017)
    assert (target, problems) == (f"{SRC['desktop']}:stable", [])
    assert notes[0].startswith("These local rpm-ostree changes are not taken along to TGOS: packages installed with rpm-ostree "
                               "install: htop steam-devices; an initramfs") and "ujust setup-luks-tpm-unlock" in notes[0]
    assert notes[1].startswith("A change of Bazzite is loaded")
    assert notes[2] == f"TGOS {TGOS_017} will replace Bazzite 45.20261210."             # the running version, from rpm-ostree


KINDS = ["initramfs-etc", "requested-base-local-replacements", "requested-base-remote-replacements", "requested-base-removals",
         "requested-local-fileoverride-packages", "requested-local-packages", "requested-modules", "requested-packages",
         "regenerate-initramfs"]


def test_it_names_every_kind_of_local_change_that_the_images_own_switch_names():
    just = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text()
    named = set(re.findall(r'\."((?:requested|initramfs|regenerate)[a-z-]+)"', just))
    assert len(named) == 8 and named <= set(KINDS)
    assert sorted(sw.LOCAL_CHANGES) == KINDS[:-1]


@pytest.mark.parametrize("where", ["booted", "staged"])
@pytest.mark.parametrize("key", KINDS)
def test_every_kind_of_local_change_is_named_also_one_loaded_for_the_next_start(key, where):
    value = True if key == "regenerate-initramfs" else (["ghcr-repo", ["mesa"]] if "remote" in key else ["pkg-x"])
    change = {key: value}
    r = rpm(booted=change) if where == "booted" else rpm(staged=change)
    notes = sw.plan(bootc(incompatible=True), r, TGOS_017)[2]
    assert notes[0].startswith("These local rpm-ostree changes are not taken along"), notes
    assert (sw.LOCAL_CHANGES.get(key) or "an initramfs that rpm-ostree builds") in notes[0]
    assert sw.plan(bootc(), rpm(), TGOS_017)[2][0].startswith("TGOS ")                  # none: nothing said


def test_a_tgos_on_an_older_fedora_or_unreadable_versions_stop_it():
    _, problems, _ = sw.plan(bootc(version="46.20270420"), rpm(), TGOS_017)
    assert problems == ["This Bazzite (46.20270420) is on Fedora 46, the published TGOS (45.20261125-tgos.0.1.7) on Fedora 45: going "
                        "back to an older Fedora is not supported. Wait for a TGOS on Fedora 46."]
    assert sw.plan(bootc(version="44.20260101"), rpm(), TGOS_017)[1] == []        # a newer Fedora is an update
    assert "could not be read" in sw.plan(bootc(), rpm(), None)[1][0]
    for b, r, pub in ((bootc(version="stable-46.1"), rpm(version=""), TGOS_017), (bootc(incompatible=True), rpm(version=""), TGOS_017),
                      (bootc(), rpm(), "latest")):
        assert "could not be compared" in sw.plan(b, r, pub)[1][0]


@pytest.mark.parametrize("text, why", [
    (None, "missing"), ("{", "not valid JSON"), ("[]", "shape"), ('{"default": [], "transports": null}', "shape"),
    ('{"default": [], "transports": {"docker": []}}', "shape"),
    ('{"default": [{"type": "insecureAcceptAnything"}], "transports": {}}', "accepts every image by default"),
])
def test_a_policy_that_cannot_take_the_rule_is_named(text, why):
    assert why in sw.policy_problem(text)
    assert sw.policy_problem(json.dumps(BAZZITE)) is None and sw.policy_problem('{"default": [{"type": "reject"}]}') is None


def test_secure_boot_the_kernel_key_and_an_account_without_password_are_named():
    assert "Secure Boot is off" in sw.secure_boot_notes("SecureBoot disabled\n", None)[0]
    assert "not enrolled" in sw.secure_boot_notes("SecureBoot enabled\n", False)[0]
    assert sw.secure_boot_notes("SecureBoot enabled\n", True) == []
    assert "has no password" in sw.password_note("gamer NP 2026-12-01 0 99999 7 -1 (Empty password.)")[0]
    assert sw.password_note("gamer PS 2026-12-01 0 99999 7 -1 (Password set, yescrypt.)") == [] and sw.password_note("") == []


# --- the program ---------------------------------------------------------------------------------------------------------

class PC:
    """Stand-ins for the commands, and the files below a root of its own."""

    def __init__(self, tmp: Path, ref="ghcr.io/ublue-os/bazzite:stable", booted=None, published=TGOS_017, switch_rc=0,
                 sb="SecureBoot enabled", enrolled=True, policy=None, switch_raises=None):
        self.root, self.calls, self.at_switch, self.switch_raises = tmp, [], None, switch_raises
        (tmp / "run").mkdir()
        (tmp / "run/ostree-booted").write_text("")
        (tmp / "etc/containers").mkdir(parents=True)
        (tmp / "etc/containers/policy.json").write_text(json.dumps(BAZZITE, indent=4) if policy is None else policy)
        (tmp / "etc/containers/policy.json").chmod(0o644)
        self.answers = {("bootc", "status"): (0, json.dumps(bootc(ref, incompatible=bool(booted)))),
                        ("rpm-ostree", "status"): (0, json.dumps(rpm(booted, ref=ref))),
                        ("skopeo", "inspect"): (0 if published else 1, json.dumps({"Labels": {"org.opencontainers.image.version": published}})),
                        ("mokutil", "--sb-state"): (0, sb + "\n"),
                        ("mokutil", "--test-key"): (1, "/etc/pki/akmods/certs/akmods-ublue.der is already enrolled\n") if enrolled else (0, "is not enrolled\n"),
                        ("passwd", "-S"): (0, "gamer PS 2026-12-01 0 99999 7 -1 (Password set, yescrypt.)\n"),
                        ("bootc", "switch"): (switch_rc, None)}

    def __call__(self, cmd, check=True, live=False, env=None):
        self.calls.append(cmd)
        if cmd[:2] == ["bootc", "switch"]:
            policy = json.loads((self.root / "etc/containers/policy.json").read_text())
            self.at_switch = {"live": live, "policy": (env or {}).get("CONTAINERS_POLICY_JSON"),
                              "rule": policy["transports"]["docker"].get(sw.NAMESPACE),
                              "keys": {p: (self.root / p.lstrip("/")).read_text() for p in sw.KEYS if (self.root / p.lstrip("/")).exists()},
                              "registries": (self.root / "etc/containers/registries.d/tgos.yaml").exists()}
            if self.switch_raises:
                raise self.switch_raises
        rc, out = self.answers[tuple(cmd[:2])]
        if check and rc:
            raise subprocess.CalledProcessError(rc, cmd, out, "")
        return subprocess.CompletedProcess(cmd, rc, out, None if live else "")

    def switched(self):
        return [c for c in self.calls if c[:2] == ["bootc", "switch"]]

    def files(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())


@pytest.fixture
def root(monkeypatch):
    monkeypatch.setattr(sw.os, "geteuid", lambda: 0)
    monkeypatch.setenv("SUDO_USER", "gamer")


SWITCH = ["bootc", "switch", "--enforce-container-sigpolicy", "ghcr.io/mattgrass2001-bit/tgos:stable"]


def test_a_yes_writes_the_rule_and_then_switches_with_the_signature_checked(tmp_path, root, capsys, monkeypatch):
    replaced = []
    monkeypatch.setattr(sw.os, "replace", lambda a, b: (replaced.append(str(Path(b).relative_to(tmp_path))), os.rename(a, b)))
    pc = PC(tmp_path)
    assert sw.main([], pc, lambda q: "y", tmp_path) == 0
    assert pc.switched() == [SWITCH] and pc.calls[-1] == SWITCH
    # at the moment of the switch the rule, both keys and the signature store are in place, and bootc reads /etc's policy
    assert pc.at_switch == {"live": True, "policy": "/etc/containers/policy.json", "rule": RULE, "keys": sw.KEYS, "registries": True}
    assert ["skopeo", "inspect", "--retry-times", "3", "docker://ghcr.io/mattgrass2001-bit/tgos:stable"] in pc.calls
    assert ["passwd", "-S", "gamer"] in pc.calls
    policy = json.loads((tmp_path / "etc/containers/policy.json").read_text())
    assert policy["transports"]["docker"][sw.NAMESPACE] == RULE and (tmp_path / "etc/containers/policy.json").stat().st_mode & 0o777 == 0o644
    for path, text in sw.KEYS.items():
        assert (tmp_path / path.lstrip("/")).read_text() == text
    assert (tmp_path / "etc/containers/registries.d/tgos.yaml").read_text() == us.registries(SRC)
    assert sorted(replaced) == sorted(p.lstrip("/") for p in [*sw.KEYS, sw.POLICY, sw.REGISTRIES])   # each file written atomically
    assert not [p for p in tmp_path.rglob(".*") if p.is_file()]                                     # no temporary file left
    out = capsys.readouterr().out
    assert "Restart the PC" in out and "sudo bootc rollback" in out and "rpm-ostree cleanup -p" in out
    assert [l for l in out.splitlines() if l.startswith("Note:")] == [f"Note: TGOS {TGOS_017} will replace Bazzite 45.20261210."]
    assert sw.install_rule(tmp_path) == []                                            # a second run writes nothing


def test_local_changes_are_said_before_the_question_and_do_not_stop_it(tmp_path, root, capsys):
    pc = PC(tmp_path, booted={"requested-packages": ["htop"]})
    asked = []
    assert sw.main([], pc, lambda q: asked.append(capsys.readouterr().out) or "y", tmp_path) == 0
    assert "Note: These local rpm-ostree changes are not taken along to TGOS: packages installed with rpm-ostree install: htop" in asked[0]
    assert pc.switched() == [SWITCH]


def test_nothing_is_changed_without_a_yes_in_a_dry_run_or_when_tgos_cannot_follow(tmp_path, root, capsys):
    def interrupted(q):
        raise KeyboardInterrupt
    def closed(q):
        raise EOFError
    for n, (argv, answer, kwargs, code) in enumerate([([], lambda q: "", {}, 3), ([], lambda q: "n", {}, 3), ([], interrupted, {}, 3),
                                                       ([], closed, {}, 3), (["--dry-run"], lambda q: "y", {}, 0),
                                                       ([], lambda q: "y", {"ref": "ghcr.io/ublue-os/bazzite-deck:stable"}, 1),
                                                       ([], lambda q: "y", {"published": None}, 1),
                                                       ([], lambda q: "y", {"published": "latest"}, 1),
                                                       ([], lambda q: "y", {"policy": "{"}, 1),
                                                       ([], lambda q: "y", {"policy": '{"transports": {"docker": []}}'}, 1),
                                                       ([], lambda q: "y", {"policy": json.dumps(dict(BAZZITE, default=[{"type": "insecureAcceptAnything"}]))}, 1)]):
        d = tmp_path / str(n)
        d.mkdir()
        pc = PC(d, **kwargs)
        before = {f: (d / f).read_bytes() for f in pc.files()}
        assert sw.main(argv, pc, answer, d) == code, (argv, kwargs)
        assert pc.switched() == [] and {f: (d / f).read_bytes() for f in pc.files()} == before, (argv, kwargs)
    assert "Nothing was changed" in capsys.readouterr().out


def test_the_menu_of_an_old_installation_is_told_before_the_question(tmp_path, root, capsys):
    """MX-04: bootupd stops at the link, so an old GRUB stays, and no start of TGOS would meet the requirements."""
    pc, asked = PC(tmp_path), []
    (tmp_path / "boot/grub2").mkdir(parents=True)
    (tmp_path / "boot/grub2/grub.cfg").write_text("# bootupd's own")
    assert sw.main([], pc, lambda q: "n", tmp_path) == 3 and "boot menu" not in capsys.readouterr().out
    (tmp_path / "boot/grub2/grub.cfg").unlink()
    (tmp_path / "boot/grub2/grub.cfg").symlink_to("../loader/grub.cfg")
    assert sw.main([], pc, lambda q: asked.append(capsys.readouterr().out) or "n", tmp_path) == 3
    assert "sudo bootupctl migrate-static-grub-config && sudo bootupctl update. Restart, and run this again." in asked[0]


def test_no_switch_when_the_rule_could_not_be_written(tmp_path, root, capsys):
    pc = PC(tmp_path)
    (tmp_path / "etc/pki").write_text("a file where the keys' folder belongs")
    assert sw.main(["--yes"], pc, input, tmp_path) == 2
    assert pc.switched() == [] and "The switch did not start" in capsys.readouterr().out


def test_a_failed_or_stopped_switch_says_so_and_leaves_only_the_harmless_rule(tmp_path, root, capsys):
    for n, kwargs in enumerate([{"switch_rc": 1}, {"switch_raises": KeyboardInterrupt()}, {"switch_raises": OSError("no bootc")}]):
        d = tmp_path / str(n)
        d.mkdir()
        pc = PC(d, **kwargs)
        try:
            rc = sw.main(["--yes"], pc, lambda q: pytest.fail("--yes asks nothing"), d)
        except (KeyboardInterrupt, OSError) as exc:                         # would end the test run, not fail the test
            pytest.fail(f"escaped from main: {exc!r}")
        assert rc == 2
        out = capsys.readouterr().out
        assert ("stays on Bazzite" in out) and "does no harm" in out, out
        assert ("rpm-ostree cleanup -p" in out) == ("switch_raises" in kwargs)
        policy = json.loads((d / "etc/containers/policy.json").read_text())
        assert policy["transports"]["docker"].pop(sw.NAMESPACE) == RULE and policy == BAZZITE      # only the rule was added


def test_only_root_and_only_on_an_ostree_system(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sw.os, "geteuid", lambda: 1000)
    assert sw.main([], lambda *a, **k: pytest.fail("ran a command"), input, tmp_path) == 4
    monkeypatch.setattr(sw.os, "geteuid", lambda: 0)
    assert sw.main([], lambda *a, **k: pytest.fail("ran a command"), input, tmp_path) == 2
    assert "sudo python3 -I" in capsys.readouterr().out


def test_notes_are_said_but_do_not_stop_it(tmp_path, root, capsys):
    pc = PC(tmp_path, sb="SecureBoot disabled", enrolled=False)
    assert sw.main(["--dry-run"], pc, input, tmp_path) == 0
    assert "Note: Secure Boot is off" in capsys.readouterr().out
    (tmp_path / "b").mkdir()
    pc = PC(tmp_path / "b", enrolled=False)
    assert sw.main(["--dry-run"], pc, input, tmp_path / "b") == 0
    assert "Note: The Universal Blue kernel key is not enrolled" in capsys.readouterr().out


# --- a Bazzite that followed Epic's guide keeps its own parameters ---------------------------------------------------------

EPIC = ["lockdown=integrity", "iommu.passthrough=0", "intel_iommu=on", "sysctl.kernel.kexec_load_disabled=1"]


@pytest.mark.parametrize("mode", ["remote", "local"])
@pytest.mark.parametrize("first", ["bazzite", "tgos"])
def test_epic_guides_parameters_given_twice_with_tgos_still_meet(mode, first):
    """bootc keeps a Bazzite's own kernel parameters and adds TGOS's kargs.d. A player who set Epic's four (Bazzite's
    `ujust check-anticheat --set-kargs`) has them twice afterward, before or after TGOS's; that is still `met`."""
    from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise
    assert set(EPIC) <= set(PROTECTED)
    argv = STOCK_ARGV + (EPIC + PROTECTED if first == "bazzite" else PROTECTED + EPIC)
    mb, c, v = appraise(argv, mode)
    assert v["state"] == "met", (v, {i: (c[i].status, c[i].detail) for i in v["failing"] + v["unverified"]})


def test_the_guide_has_the_command_of_the_checks_for_an_old_boot_menu():
    """KI-607, D-499: one command in one go, so that an old GRUB never has to read the new menu."""
    from tgos.policy import measured
    guide = (REPO / "docs/install-and-recovery.md").read_text()
    assert measured.OLD_MENU_COMMAND in guide and measured.OLD_MENU_COMMAND == ("sudo /usr/libexec/tgos/tgos-boot-loader-room && sudo bootupctl migrate-static-grub-config && "
                                                                             "sudo systemctl restart bootloader-update.service")


@pytest.mark.parametrize("fits", [True, False])
def test_the_menu_stays_when_the_new_grub_does_not_fit(fits, tmp_path):
    """systemd takes the no of `ExecCondition=` for a skipped unit and not for an error: the menu was renewed, the old GRUB stayed with it, and the command ended well."""
    from tgos.policy import measured
    (tmp_path / "sudo").write_text(f'#!/bin/bash\ncase "$1" in */tgos-boot-loader-room) exit {int(not fits)} ;; esac\necho "$*" >>{tmp_path}/ran\n')
    (tmp_path / "sudo").chmod(0o755)
    (tmp_path / "ran").touch()
    r = subprocess.run(["bash", "-c", measured.OLD_MENU_COMMAND], env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert (r.returncode == 0) is fits
    assert (tmp_path / "ran").read_text().splitlines() == (["bootupctl migrate-static-grub-config", "systemctl restart bootloader-update.service"] if fits else [])


# --- a security chip that the firmware names and Linux cannot use (KI-535, D-460) --------------------------------------------------------
@pytest.mark.parametrize("table, devices", [(True, None), (True, []), (True, ["tpmrm0"]), (False, None), (False, ["tpmrm0"])])
def test_a_chip_that_gives_no_answer_stops_the_switch(tmp_path, root, capsys, table, devices):
    """TGOS's first start is Protected Gaming Mode and cannot be measured then, and TGOS writes its General mode entry only in a start that works: the PC would restart without end."""
    from tgos import mode
    pc = PC(tmp_path)
    if table:
        (tmp_path / "sys/firmware/acpi/tables").mkdir(parents=True)
        (tmp_path / "sys/firmware/acpi/tables/TPM2").write_bytes(b"TPM2")
    for d in devices or []:
        (tmp_path / "sys/class/tpmrm" / d).mkdir(parents=True)
    if devices == []:
        (tmp_path / "sys/class/tpmrm").mkdir(parents=True)
    silent = mode.chip_silent(*(tmp_path / str(p).lstrip("/") for p in (mode.TPM2_TABLE, mode.TPM_DEVICES)))
    assert silent is (table and not devices) and (sw.chip_problem(tmp_path) is not None) is silent
    assert sw.main(["--yes"], pc, input, tmp_path) == (1 if silent else 0)
    said = capsys.readouterr().out
    assert ("Stop: The BIOS says this PC has a security chip (TPM), but it isn't answering." in said) is silent and ("Nothing was changed." in said) is silent
    assert not silent or 0 < said.index("get its BitLocker recovery key before you do that") - said.index("turn the TPM off")          # Windows may ask for it after that
    assert (pc.at_switch is None) is silent
