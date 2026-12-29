"""greenboot's update trigger is cleared when the update it names was never written into the boot menu (KI-116, D-089, E-178).

`tgos-failed-updates unfinalized` runs as ExecStartPre= of greenboot-healthcheck.service. Here a stand-in answers for grub2-editenv, bootc,
rpm-ostree and mount. bootc's JSON has the fields that bootc computes in crates/lib/src/status.rs (get_status: "rollbackQueued" is true
when the other deployment sorts ahead of the running one); greenboot's decision is that of greenboot 0.16.4 to 0.16.7 (src/main.rs,
detect_grub_fallback and BootState::GrubFallback; evidence/fixes/boot-counting/).
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from softboot import Text

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"
DROPIN = FILES / "usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf"
ARM_DROPIN = FILES / "usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf"

OLDER, RUNNING, LISTED, NEW = ("sha256:" + c * 64 for c in "abcd")
THIS_BOOT = "0b5e4a2c-7d1f-4c3e-9a8b-2f6d1e0c9b7a"


def module():
    sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
    try:
        spec = importlib.util.spec_from_loader("failed_updates_u", importlib.machinery.SourceFileLoader("failed_updates_u", str(SCRIPT)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = old


def d(digest, booted=False, staged=False, pinned=False):
    return {"digest": digest, "checksum": digest[7:], "booted": booted, "staged": staged, "pinned": pinned}


class PC:
    """GRUB's environment, the deployments in boot-menu order, and how /boot is mounted."""

    def __init__(self, deps, env, local_changes=False, boot="ro"):
        self.deps, self.env, self.local_changes, self.boot = deps, dict(env), local_changes, boot
        self.calls, self.fail = [], set()
        self.went_back = False                              # greenboot's own way back in the start before, by its journal
        self.bootc_says = {}                                # fields of bootc's status to say differently

    def bootc_status(self):
        booted = next(x for x in self.deps if x["booted"])
        rest = [x for x in self.deps if not x["booted"] and not x["staged"]]
        rollback = rest[0] if rest else None
        order = [x for x in self.deps if not x["staged"]]
        entry = lambda x: None if x is None else {
            "image": None if self.local_changes else {"image": {"image": "ghcr.io/o/tgos:stable", "transport": "registry"},
                                                      "imageDigest": x["digest"], "version": "v"},
            "ostree": {"checksum": x["checksum"]}, "pinned": x["pinned"]}
        status = {"staged": entry(next((x for x in self.deps if x["staged"]), None)), "booted": entry(booted),
                  "rollback": entry(rollback),
                  "rollbackQueued": rollback is not None and order.index(rollback) < order.index(booted)}
        return {"apiVersion": "org.containers.bootc/v1", "kind": "BootcHost", "status": status | self.bootc_says}

    def run(self, cmd, timeout=30):
        self.calls.append(cmd)
        if cmd[0] in self.fail:
            raise subprocess.CalledProcessError(1, cmd, "", f"error: {cmd[0]} failed")
        if cmd == ["grub2-editenv", "/boot/grub2/grubenv", "list"]:
            return "".join(f"{k}={v}\n" for k, v in self.env.items())
        if cmd[:3] == ["grub2-editenv", "/boot/grub2/grubenv", "unset"]:
            assert self.boot == "rw", "grubenv written while /boot is read-only"
            for k in cmd[3:]:
                self.env.pop(k, None)
            return ""
        if cmd[:3] == ["grub2-editenv", "/boot/grub2/grubenv", "set"]:      # E-224
            assert self.boot == "rw", "grubenv written while /boot is read-only"
            self.env.update(kv.split("=", 1) for kv in cmd[3:])
            return ""
        if cmd == ["sync", "-f", "/boot/grub2/grubenv"]:
            assert self.boot == "rw"                        # before /boot is read-only again
            return ""
        if cmd == ["bootc", "status", "--format=json"]:
            return json.dumps(self.bootc_status())
        if cmd == ["rpm-ostree", "status", "--json"]:
            return json.dumps({"deployments": [{"booted": x["booted"], "staged": x["staged"], "checksum": x["checksum"],
                                                "container-image-reference-digest": x["digest"], "pinned": x["pinned"]}
                                               for x in self.deps], "transaction": None})
        if cmd[:3] == ["ostree", "admin", "set-default"]:                    # E-864
            order = [x for x in self.deps if not x["staged"]]
            self.deps = [x for x in self.deps if x["staged"]] + [order.pop(int(cmd[3]))] + order
            return ""
        if cmd == ["mount", "-o", "remount,rw", "/boot"]:
            self.boot = "rw"
            return ""
        if cmd == ["mount", "-o", "remount,bind,ro", "/boot"]:
            self.boot = "ro"
            return ""
        raise AssertionError(f"unexpected command {cmd}")

    def greenboot(self):
        """What greenboot 0.16.4 to 0.16.7 then does at this start, before its checks: if another deployment than the trigger's runs,
        `bootc rollback` / `rpm-ostree rollback` (with two deployments of one stateroot: a swap of the first two; with three, rpm-ostree
        takes the one after the running one), then it clears the trigger. Returns the deployment that starts next."""
        order = [x for x in self.deps if not x["staged"]]
        booted = next(x for x in order if x["booted"])
        ident = booted["checksum"] if self.local_changes else booted["digest"]
        expected = self.env.get("greenboot_next_deployment_id")
        if expected and expected != ident:
            i = order.index(booted)
            order.insert(0, order.pop(i + 1 if self.local_changes and i + 1 < len(order) else i or 1))
            for k in ("greenboot_next_deployment_id", "fallback"):
                self.env.pop(k, None)
        return order[0]["digest"]


@pytest.fixture
def fu(tmp_path, monkeypatch):
    m = module()
    (tmp_path / "run").mkdir()
    (tmp_path / "run/ostree-booted").touch()
    monkeypatch.setattr(m, "OSTREE_BOOTED", tmp_path / "run/ostree-booted", raising=False)   # since E-178
    monkeypatch.setattr(m, "MOUNTS", tmp_path / "mounts", raising=False)
    monkeypatch.setattr(m, "STAGED", tmp_path / "run/ostree/staged-deployment", raising=False)        # since E-224
    monkeypatch.setattr(m, "LOCKED", tmp_path / "run/ostree/staged-deployment-locked", raising=False)
    monkeypatch.setattr(m, "GREENBOOT_CONF", tmp_path / "greenboot.conf", raising=False)
    monkeypatch.setattr(m, "BEFORE", tmp_path / "run/tgos", raising=False)
    (tmp_path / "boot_id").write_text(THIS_BOOT + "\n")
    monkeypatch.setattr(m, "BOOT_ID", tmp_path / "boot_id", raising=False)
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    m.tmp = tmp_path
    return m


def on(fu, pc):
    fu.run = pc.run
    fu.ask = lambda cmd, timeout=10: "greenboot: Rollback successful\n" * pc.went_back if cmd[0] == "journalctl" else "running\n"
    mounts = "/dev/vda3 /sysroot xfs ro,relatime 0 0\n"
    if pc.boot is not None:
        mounts += f"/dev/vda2 /boot ext4 {pc.boot},seclabel,relatime 0 0\n"
    (fu.tmp / "mounts").write_text(mounts)
    written = lambda: [x for x in pc.deps if not x["staged"]]                  # ostree's files in the boot menu
    fu.CMDLINE = Text(lambda: f"rw ostree=/ostree/boot.1/default/x/{next(n for n, x in enumerate(written()) if x['booted'])}\n")
    fu.MENU = SimpleNamespace(glob=lambda which: [Text(lambda n=n: f"title TGOS (ostree:{n})\noptions rw ostree=/ostree/boot.1/default/x/{n}\n") for n in range(len(written()))])
    return pc


def trigger(digest_or_checksum):
    return {"saved_entry": "x", "boot_success": "1", "greenboot_next_deployment_id": digest_or_checksum, "fallback": "1"}


# --- the case of KI-116 -------------------------------------------------------------------------------------------------------------------
def test_an_update_kept_out_of_the_boot_menu_clears_the_trigger_and_the_running_version_stays(fu):
    # `after` locked the listed version at the shutdown (D-086); greenboot's trigger named it all the same. The running version is the
    # default one, so the start after this one must run it again, not the boot menu's other entry.
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert "greenboot_next_deployment_id" not in pc.env and "fallback" not in pc.env
    assert pc.greenboot() == RUNNING
    assert fu.logged and "KI-116" in fu.logged[-1][1] and LISTED[:19] in fu.logged[-1][1]


def test_without_the_step_greenboot_starts_the_boot_menus_other_entry_next(fu):
    # The control for the test above: greenboot alone makes the other entry the next start.
    pc = PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED))
    assert pc.greenboot() == OLDER


def test_after_back_the_left_version_does_not_come_back(fu):
    # E-170's lab run, case 7: `back` left the newer version, which stays the second entry; the daily update loaded it again, and it was
    # kept out at the shutdown. greenboot alone made the left version the next start (VIRTUAL: `0.1.9 | *0.1.8`).
    pc = PC([d(OLDER, booted=True), d(LISTED)], trigger(LISTED))
    assert pc.greenboot() == LISTED
    pc = on(fu, PC([d(OLDER, booted=True), d(LISTED)], trigger(LISTED)))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.greenboot() == OLDER


def test_the_same_on_the_rpm_ostree_path_where_greenboot_names_deployments_by_checksum(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED[7:]), local_changes=True))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert "greenboot_next_deployment_id" not in pc.env
    assert pc.greenboot() == RUNNING
    assert ["rpm-ostree", "status", "--json"] in pc.calls


def test_a_pinned_third_deployment_does_not_change_it(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER), d(NEW, pinned=True)], trigger(LISTED)))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert "greenboot_next_deployment_id" not in pc.env


def test_only_the_two_variables_of_the_trigger_are_cleared(fu):
    env = trigger(LISTED) | {"boot_success": "0", "next_entry": "tgos-enroll-key"}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == {"saved_entry": "x", "boot_success": "0", "next_entry": "tgos-enroll-key"}
    assert [c for c in pc.calls if c[1:3] == ["/boot/grub2/grubenv", "unset"]] == [
        ["grub2-editenv", "/boot/grub2/grubenv", "unset", "greenboot_next_deployment_id", "fallback"]]


def test_the_message_is_not_one_that_record_reads_as_greenboots_way_back(fu):
    # ExecStartPre= writes into the journal of greenboot-healthcheck.service, which `record` reads for greenboot's own lines.
    on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    fu.main(["tgos-failed-updates", "unfinalized"])
    text = " ".join(msg for _, msg in fu.logged)
    assert text and fu.CAME_BACK not in text and fu.GRUB_CHOSE not in text


# --- what stays greenboot's ---------------------------------------------------------------------------------------------------------------
def test_a_real_grub_fallback_is_left_to_greenboot(fu):
    # The update was written into the boot menu and is the default one; GRUB could not start it and started entry 1 (or the person chose
    # it). greenboot then makes the running version the default one, as before. TGOS only notes which one was left: no later count of the running version may end in it.
    pc = on(fu, PC([d(LISTED), d(RUNNING, booted=True)], trigger(LISTED)))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == trigger(LISTED) | {"tgos_left": LISTED}
    assert not [c for c in pc.calls if "unset" in c]
    assert pc.greenboot() == RUNNING


def test_a_real_grub_fallback_on_the_rpm_ostree_path_is_left_to_greenboot(fu):
    pc = on(fu, PC([d(LISTED), d(RUNNING, booted=True)], trigger(LISTED[7:]), local_changes=True))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED[7:]) | {"tgos_left": LISTED[7:]}


NONE = {k: v for k, v in trigger("").items() if k not in ("greenboot_next_deployment_id", "fallback")}


def second_of_three(ident=LISTED[7:], local_changes=True):
    """GRUB or a person started the second line, and the third one is pinned."""
    return PC([d(LISTED), d(RUNNING, booted=True), d(OLDER, pinned=True)], trigger(ident), local_changes=local_changes)


def test_with_a_third_line_rpm_ostree_would_make_the_oldest_version_the_next_start(fu):
    """KI-490, D-430: so TGOS goes back in greenboot's place where the running version has a package that was added on this PC."""
    assert second_of_three().greenboot() == OLDER
    pc = on(fu, second_of_three())
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert [x["digest"] for x in pc.deps] == [RUNNING, LISTED, OLDER] and pc.env == NONE | {"tgos_left": LISTED[7:]}
    assert pc.greenboot() == RUNNING


def test_the_line_about_it_names_both_versions_as_greenboots_own_does(fu):
    on(fu, second_of_three())
    fu.main(["tgos-failed-updates", "unfinalized"])
    line = next(msg for _, msg in fu.logged if fu.OWN_WAY in msg)
    assert fu.EXPECTED.search(line)[1] == LISTED[7:] and f"booted {RUNNING[7:]}." in line and fu.CAME_BACK not in line and fu.GRUB_CHOSE not in line


def test_bootc_takes_the_running_version_and_stays_greenboots(fu):
    pc = on(fu, second_of_three(LISTED, local_changes=False))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED) | {"tgos_left": LISTED} and not [c for c in pc.calls if c[0] == "ostree"]
    assert pc.greenboot() == RUNNING


def test_a_trigger_that_names_the_running_version_in_the_second_line_only_goes(fu):
    """Loaded again, never written into the menu, and the older copy was picked: a check that fails would go back from it to the third line."""
    pc = on(fu, second_of_three(RUNNING[7:]))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert [x["digest"] for x in pc.deps] == [LISTED, RUNNING, OLDER] and pc.env == NONE and not any(fu.OWN_WAY in msg for _, msg in fu.logged)


def test_when_ostree_cannot_turn_the_menu_around_the_oldest_version_does_not_start_either(fu):
    pc = on(fu, second_of_three())
    pc.fail.add("ostree")
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.greenboot() == LISTED and any("could not be made the boot menu's first entry" in msg for _, msg in fu.logged)
    assert pc.env == NONE | {"boot_counter": "0", "boot_success": "0", "tgos_counted": "", "tgos_left": LISTED[7:]}                 # GRUB starts the second line again


def test_an_rpm_ostree_that_is_too_slow_once_does_not_change_it(fu, monkeypatch):
    """KI-281: at a start that follows a way back another program can hold ostree's lock for longer than rpm-ostree's one question may take."""
    pc, asked = on(fu, second_of_three()), []

    def run(cmd, timeout=30):
        if cmd[0] == "rpm-ostree":
            asked.append(cmd)
            if len(asked) == 1:
                raise subprocess.TimeoutExpired(cmd, timeout)
        return pc.run(cmd, timeout)

    monkeypatch.setattr(fu, "run", run)
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert [x["digest"] for x in pc.deps] == [RUNNING, LISTED, OLDER] and pc.env == NONE | {"tgos_left": LISTED[7:]}


@pytest.mark.parametrize("tool", ["bootc", "rpm-ostree"])
def test_without_an_answer_about_the_three_lines_greenboot_does_what_it_did(fu, tool):
    pc = on(fu, second_of_three())
    pc.fail.add(tool)
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED[7:]) and not [c for c in pc.calls if c[0] == "ostree"] and any("left alone" in msg for _, msg in fu.logged)


@pytest.mark.parametrize("counter", ["2", "0", "-1"])
def test_while_greenboot_counts_failed_starts_the_trigger_is_left_to_it(fu, counter):
    # greenboot 0.16.x goes back at the end of the count only while its trigger is set (review of E-178, F1). Its own fallback step goes
    # back at once instead, as it did before.
    env = trigger(LISTED) | {"boot_counter": counter, "boot_success": "0"}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and pc.calls == [["grub2-editenv", "/boot/grub2/grubenv", "list"]]
    assert fu.logged and "left to greenboot" in fu.logged[-1][1]


def test_an_update_that_started_is_left_alone(fu):
    pc = on(fu, PC([d(LISTED, booted=True), d(RUNNING)], trigger(LISTED)))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED) and fu.logged == []
    assert not [c for c in pc.calls if c[0] == "mount" or "unset" in c]


def test_an_update_that_started_on_the_rpm_ostree_path_is_left_alone(fu):
    # greenboot names deployments there by rpm-ostree's checksum, not by the image's digest.
    pc = on(fu, PC([d(LISTED, booted=True), d(RUNNING)], trigger(LISTED[7:]), local_changes=True))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED[7:]) and fu.logged == []


def test_a_loaded_update_that_rpm_ostree_lists_first_is_not_the_default_one(fu):
    # rpm-ostree lists a loaded (staged) deployment first, but it does not start; the running one is the default all the same.
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True), d(OLDER)], trigger(LISTED[7:]), local_changes=True))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert "greenboot_next_deployment_id" not in pc.env


@pytest.mark.parametrize("env", [{"saved_entry": "x"}, {"greenboot_next_deployment_id": "", "fallback": "1"}])
def test_without_a_trigger_nothing_else_is_asked(fu, env):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.calls == [["grub2-editenv", "/boot/grub2/grubenv", "list"]] and pc.env == env


def test_on_a_system_that_is_not_ostree_nothing_is_run(fu):
    (fu.tmp / "run/ostree-booted").unlink()
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.calls == []


# --- anything unclear leaves greenboot's trigger as it is ---------------------------------------------------------------------------------
@pytest.mark.parametrize("says", [{"rollbackQueued": None}, {"rollbackQueued": "false"}, "no-field"])
def test_when_bootc_cannot_tell_the_order_it_is_left_alone(fu, says):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    if says == "no-field":
        real = pc.bootc_status
        pc.bootc_status = lambda: (lambda s: s | {"status": {k: v for k, v in s["status"].items() if k != "rollbackQueued"}})(real())
    else:
        pc.bootc_says = says
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED)
    assert fu.logged and fu.logged[-1][0] == 4 and "left alone" in fu.logged[-1][1]


def test_when_bootc_names_no_running_digest_it_is_left_alone(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    real = pc.bootc_status
    pc.bootc_status = lambda: (lambda s: (s["status"]["booted"]["image"].pop("imageDigest"), s)[1])(real())
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED) and "left alone" in fu.logged[-1][1]


@pytest.mark.parametrize("tool", ["bootc", "grub2-editenv"])
def test_a_failing_command_changes_nothing_and_says_so(fu, tool):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    pc.fail.add(tool)
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 1     # the drop-in's "-" ignores it; greenboot runs as before
    assert pc.env == trigger(LISTED) and fu.logged[-1][0] == 3


def test_a_failing_rpm_ostree_changes_nothing(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED[7:]), local_changes=True))
    pc.fail.add("rpm-ostree")
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 1
    assert pc.env == trigger(LISTED[7:])


# --- /boot ----------------------------------------------------------------------------------------------------------------------------------
def test_a_read_only_boot_is_made_writable_for_the_write_and_read_only_again(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot="ro"))
    fu.main(["tgos-failed-updates", "unfinalized"])
    mounts = [c for c in pc.calls if c[0] in ("mount", "grub2-editenv") and c[2] != "list"]
    assert mounts == [["mount", "-o", "remount,rw", "/boot"],
                      ["grub2-editenv", "/boot/grub2/grubenv", "unset", "greenboot_next_deployment_id", "fallback"],
                      ["mount", "-o", "remount,bind,ro", "/boot"]]
    assert pc.boot == "ro"


@pytest.mark.parametrize("boot", ["rw", None])
def test_a_writable_or_shared_boot_is_not_remounted(fu, boot):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot=boot or "rw"))
    if boot is None:
        (fu.tmp / "mounts").write_text("/dev/vda3 /sysroot xfs ro,relatime 0 0\n")
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert not [c for c in pc.calls if c[0] == "mount"] and "fallback" not in pc.env


def test_boot_is_made_read_only_again_when_the_write_fails(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot="ro"))
    real = pc.run

    def run(cmd, timeout=30):
        if cmd[:3] == ["grub2-editenv", "/boot/grub2/grubenv", "unset"]:
            pc.calls.append(cmd)
            raise subprocess.CalledProcessError(1, cmd, "", "error: cannot open")
        return real(cmd, timeout)
    fu.run = run
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 1
    assert pc.calls[-1] == ["mount", "-o", "remount,bind,ro", "/boot"] and pc.boot == "ro"


def test_the_last_boot_line_counts(fu):
    # A later mount covers an earlier one, as greenboot 0.16.7 reads /proc/mounts (review of E-178, F2).
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot="ro"))
    (fu.tmp / "mounts").write_text("systemd-1 /boot autofs rw,relatime,fd=48 0 0\n/dev/vda2 /boot ext4 ro,seclabel,relatime 0 0\n")
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert ["mount", "-o", "remount,rw", "/boot"] in pc.calls and pc.boot == "ro" and "fallback" not in pc.env


def test_a_failed_write_is_not_reported_as_a_clear(fu):
    # Case 7 of the lab test reads the message as proof that the trigger was cleared (review of E-178, F4).
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot="rw"))
    real = pc.run

    def run(cmd, timeout=30):
        if cmd[:3] == ["grub2-editenv", "/boot/grub2/grubenv", "unset"]:
            raise subprocess.CalledProcessError(1, cmd, "", "error: cannot open")
        return real(cmd, timeout)
    fu.run = run
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert not [m for _, m in fu.logged if "is cleared" in m or "was not written into the boot menu" in m]


def test_the_places_are_greenboots_own():
    # The tests replace OSTREE_BOOTED and MOUNTS; here the real values are compared with greenboot's source (review of E-178, F3).
    m = module()
    src = REPO / "evidence/fixes/boot-counting/sources"
    for tag in ("v0.16.4", "v0.16.6", "v0.16.7"):
        assert f'static GRUB_PATH: &str = "{m.GRUBENV}";' in (src / f"{tag}-grub.rs").read_text()
        assert f'Path::new("{m.OSTREE_BOOTED}").exists()' in (src / f"{tag}-handler.rs").read_text()
        assert f'static MOUNT_INFO_PATH: &str = "{m.MOUNTS}";' in (src / f"{tag}-mount.rs").read_text()
        grub = (src / f"{tag}-grub.rs").read_text()
        assert f'set_grub_str_var("{m.TRIGGER[0]}", id, grub_path)' in grub
        assert f'set_grub_var("{m.TRIGGER[1]}", 1, grub_path)' in grub


def test_an_option_that_only_contains_ro_is_not_read_as_read_only(fu):
    # greenboot's own test is `contains("rw") && !contains("ro")` on the whole option string; an option such as "errors=remount-ro"
    # would make it read-only there. Each option is compared whole here.
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED), boot="rw"))
    (fu.tmp / "mounts").write_text("/dev/vda2 /boot ext4 rw,errors=remount-ro 0 0\n")
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert not [c for c in pc.calls if c[0] == "mount"] and "fallback" not in pc.env


# --- how it is started --------------------------------------------------------------------------------------------------------------------
def test_the_drop_in_runs_it_before_greenboots_check_and_never_stops_the_check():
    lines = [ln.strip() for ln in DROPIN.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines == ["[Unit]", "After=tgos-bootentries.service",
                     "[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized",
                     "ExecStopPost=-/usr/libexec/tgos/tgos-failed-updates rest"]


def test_greenboots_check_waits_for_tuned_and_does_not_need_it():
    """KI-281: at the first start after a failed update greenboot's `bootc rollback` holds ostree's lock, for which TuneD's own bootc call waited until systemd gave up. Only the order is
    set: with a Requires= or BindsTo= a TuneD that fails would take the health check with it, and the update would then count as failed; a Wants= would start a TuneD that somebody switched off."""
    drop_in = DROPIN.with_name("30-tgos-after-tuned.conf")
    lines = [ln.strip() for ln in drop_in.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines == ["[Unit]", "After=tuned.service"]
    assert sorted(f.name for f in DROPIN.parent.iterdir()) == [DROPIN.name, drop_in.name]
    assert "[[ -f /usr/lib/systemd/system/tuned.service ]] || {" in (REPO / "image/build/build.sh").read_text()      # a base with another name for it stops the build


def test_the_command_takes_no_argument(fu):
    assert fu.main(["tgos-failed-updates", "unfinalized", "x"]) == 2


@pytest.mark.parametrize("counted", [True, False], ids=["the running version is counted", "it is not"])
@pytest.mark.parametrize("lock_first", [True, False], ids=["locked, then arm", "arm, then locked"])
def test_the_lab_case_looks_for_words_that_the_program_says(fu, monkeypatch, lock_first, counted):
    """Case 7 of lab/updates-back-test.sh: a loaded update is locked at the shutdown, and the case looks in the journals of that shutdown and of the next start for one of two sentences.
    Nothing orders the lock and `arm`, and which sentence comes depends on it and on the running version's own count (D-135). The older version runs on in all four."""
    lab = (REPO / "lab/updates-back-test.sh").read_text()
    words = re.search(r'^has "\$o" "(was not written [^"]*)" "TGOS took greenboot.s trigger back', lab, re.M)[1]
    pc = on(fu, PC([d(RUNNING, booted=True), d(LISTED)], {"saved_entry": "x", "boot_success": "1"}))
    monkeypatch.setattr(fu, "stopping", lambda: False)
    staged(fu)
    (fu.tmp / "run/ostree/staged-deployment").unlink()                  # only the note that greenboot's check passed
    if counted:
        assert fu.main(["tgos-failed-updates", "arm-next"]) == 0
    pc.deps = [d(LISTED, staged=True), d(RUNNING, booted=True), d(LISTED)]
    staged(fu, locked=lock_first)
    monkeypatch.setattr(fu, "stopping", lambda: True)
    shutdown(fu, pc, LISTED)
    for mark in ("staged-deployment", "staged-deployment-locked"):
        (fu.tmp / "run/ostree" / mark).unlink(missing_ok=True)
    pc.deps = [d(RUNNING, booted=True), d(LISTED)]
    assert grub(pc.env) == 0
    monkeypatch.setattr(fu, "stopping", lambda: False)
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert [m for _, m in fu.logged if re.search(words, m)], fu.logged
    assert pc.greenboot() == RUNNING


# --- counting the first starts of an update (KI-10, D-112, E-224) ---------------------------------------------------------------------------
# `tgos-failed-updates arm` runs at every shutdown, as the second ExecStop= of greenboot-set-rollback-trigger.service, right after greenboot
# wrote its trigger for the loaded update. GRUB's part of greenboot (08_greenboot.cfg of 0.16.4 to 0.16.7) counts down while boot_counter
# is set and boot_success=0, and starts entry 1, the previous deployment, when the count is at 0.
def staged(fu, locked=False, checked=True):
    """A loaded update (ostree's mark), and `record`'s note of this start: greenboot's check passed in it (E-222's note)."""
    (fu.tmp / "run/ostree").mkdir(parents=True, exist_ok=True)
    (fu.tmp / "run/ostree/staged-deployment").touch()
    if locked:
        (fu.tmp / "run/ostree/staged-deployment-locked").touch()
    if checked:
        (fu.tmp / "run/tgos").mkdir(parents=True, exist_ok=True)
        (fu.tmp / "run/tgos/update-notice.json").write_text(json.dumps({"format": "tgos-update-notice/1", "boot_id": THIS_BOOT,
                                                                         "kind": "none", "left": "", "now": "0.1.8"}))


def shutdown(fu, pc, ident):
    """greenboot's own ExecStop= (set-rollback-trigger: the loaded deployment's id and fallback=1), then TGOS's."""
    pc.env |= {"greenboot_next_deployment_id": ident, "fallback": "1"}
    return fu.main(["tgos-failed-updates", "arm"])


def grub(env, saves_success=True):
    """08_greenboot.cfg at a start: the entry GRUB starts (0: the default one, 1: the previous deployment), with what it saves in env.
    saves_success=False: the fragment of 0.16.4 and 0.16.5 whose last line bootupd glues to the next one, so that it saves nothing
    (evidence/fixes/boot-counting/README.md, fact 2)."""
    entry = 0
    if env.get("boot_counter", "") != "" and env.get("boot_success") == "0":
        if env["boot_counter"] in ("0", "-1"):
            entry, env["boot_counter"] = 1, "-1"
        else:
            env["boot_counter"] = str(int(env["boot_counter"]) - 1)
    if saves_success:
        env["boot_success"] = "0"
    return entry


def passes(env):
    """greenboot after a passing check (set_boot_status(true), then the trigger is cleared)."""
    env["boot_success"] = "1"
    for k in ("boot_counter", "greenboot_next_deployment_id"):
        env.pop(k, None)


def test_the_shutdown_starts_greenboots_count_for_the_update(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"saved_entry": "x", "boot_success": "1"}))
    assert shutdown(fu, pc, NEW) == 0
    assert pc.env == {"saved_entry": "x", "boot_success": "0", "boot_counter": "4", "tgos_counted": NEW,
                      "greenboot_next_deployment_id": NEW, "fallback": "1"}
    assert [c for c in pc.calls if c[0] in ("mount", "grub2-editenv") and c[2] != "list"] == [
        ["mount", "-o", "remount,rw", "/boot"],
        ["grub2-editenv", "/boot/grub2/grubenv", "set", "boot_counter=4", "boot_success=0", f"tgos_counted={NEW}"],
        ["mount", "-o", "remount,bind,ro", "/boot"]]
    assert pc.boot == "ro" and "boot_counter=4" in fu.logged[-1][1] and "KI-10" in fu.logged[-1][1]


@pytest.mark.parametrize("saves_success", [True, False])
def test_a_version_that_never_finishes_its_first_start_comes_back_after_the_count(fu, saves_success):
    """The gap of KI-10: without the count GRUB starts the new version at every restart. With it, the new version starts four times (the
    count of 4 goes down to 0), and the fifth start runs the previous version, also where GRUB saves no boot_success (fact 2)."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    shutdown(fu, pc, NEW)
    env = dict(pc.env)
    assert [grub(env, saves_success) for _ in range(5)] == [0, 0, 0, 0, 1] and env["boot_counter"] == "-1"
    # The control: greenboot alone, without the count (its trigger only).
    plain = {"boot_success": "1", "greenboot_next_deployment_id": NEW, "fallback": "1"}
    assert [grub(plain, saves_success) for _ in range(10)] == [0] * 10


def test_a_first_start_that_passes_the_check_ends_the_count(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert shutdown(fu, pc, NEW) == 0
    env = dict(pc.env)
    assert grub(env) == 0 and env["boot_counter"] == "3"
    passes(env)
    assert [grub(env) for _ in range(5)] == [0] * 5 and "boot_counter" not in env


def test_at_the_end_of_the_count_greenboot_makes_the_previous_version_the_next_start(fu):
    """The start in which GRUB started entry 1: unfinalized leaves the trigger (the running version is not the default one), and greenboot's
    own fallback step makes it the default (forced way back), as for a kernel that GRUB could not start. The count starts again, so that
    a power loss in this start does not leave GRUB's -1, which starts the second entry for good (KI-207, D-176)."""
    env = {"boot_success": "0", "boot_counter": "-1", "tgos_counted": NEW, "greenboot_next_deployment_id": NEW, "fallback": "1"}
    pc = on(fu, PC([d(NEW), d(RUNNING, booted=True)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env | {"boot_counter": "4", "tgos_left": "ended:" + NEW} and not [c for c in pc.calls if "unset" in c]
    assert "KI-207" in fu.logged[-1][1] and len([c for c in pc.calls if c[2:3] == ["set"]]) == 1      # one write
    assert pc.greenboot() == RUNNING


@pytest.mark.parametrize("local_changes", [False, True])
def test_a_counted_update_that_was_not_written_into_the_boot_menu_loses_its_count_with_the_trigger(fu, local_changes):
    """Writing the update failed after the count started: the running version is still the default one. unfinalized clears greenboot's
    trigger as for KI-116, and the count with it, which `arm` started for that update (tgos_counted names it). Without that the count
    would end in the previous version at the third start of a version that runs fine."""
    ident = NEW[7:] if local_changes else NEW
    env = {"saved_entry": "x", "boot_success": "0", "boot_counter": "2", "tgos_counted": ident, "greenboot_next_deployment_id": ident,
           "fallback": "1"}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env, local_changes=local_changes))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == {"saved_entry": "x", "boot_success": "0"}
    assert [c for c in pc.calls if c[2] == "unset"] == [
        ["grub2-editenv", "/boot/grub2/grubenv", "unset", "greenboot_next_deployment_id", "fallback", "boot_counter", "tgos_counted"]]
    assert "E-224" in fu.logged[-1][1] and "KI-116" in fu.logged[-1][1]
    assert pc.greenboot() == RUNNING


def test_a_counted_update_that_started_keeps_its_count(fu):
    env = {"boot_success": "0", "boot_counter": "2", "tgos_counted": NEW, "greenboot_next_deployment_id": NEW, "fallback": "1"}
    pc = on(fu, PC([d(NEW, booted=True), d(RUNNING)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == env and fu.logged == []


@pytest.mark.parametrize("counted", ["", OLDER, "x"])
def test_greenboots_own_count_stays_greenboots(fu, counted):
    """A count without TGOS's name for this very trigger is greenboot's own (after a failed check): left to greenboot, as before."""
    env = trigger(LISTED) | {"boot_counter": "2", "boot_success": "0"} | ({"tgos_counted": counted} if counted else {})
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and "left to greenboot" in fu.logged[-1][1]


@pytest.mark.parametrize("env, left", [
    ({"boot_success": "1", "tgos_counted": NEW}, {"boot_success": "1"}),                   # the count ended in a passing start
    ({"boot_success": "1", "tgos_counted": NEW, "boot_counter": ""}, {"boot_success": "1", "boot_counter": ""}),
])
def test_a_name_without_a_count_is_removed_at_the_next_start(fu, env, left):
    pc = on(fu, PC([d(NEW, booted=True), d(RUNNING)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == left and pc.boot == "ro"
    assert [c for c in pc.calls if c[2] == "unset"] == [["grub2-editenv", "/boot/grub2/grubenv", "unset", "tgos_counted"]]


def test_a_stale_name_does_not_make_greenboots_later_trigger_ours(fu):
    # A name without a count is an earlier count's, which ended with a passing check. The trigger that names the same version is then left
    # over too (second review of D-176, 3). Both go.
    env = trigger(LISTED) | {"tgos_counted": LISTED}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == {"saved_entry": "x", "boot_success": "1"}
    assert [c[3:] for c in pc.calls if c[2] == "unset"] == [["greenboot_next_deployment_id", "fallback"], ["tgos_counted"]]


def test_a_name_that_cannot_be_removed_does_not_stop_the_rest(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED) | {"tgos_counted": OLDER}))
    real, failed = pc.run, []

    def run(cmd, timeout=30):
        if cmd[2:] == ["unset", "tgos_counted"]:
            pc.calls.append(cmd)
            failed.append(cmd)
            raise subprocess.CalledProcessError(1, cmd, "", "error: cannot open")
        return real(cmd, timeout)
    fu.run = run
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert "greenboot_next_deployment_id" not in pc.env and pc.boot == "ro"
    assert failed and any("GRUB's environment could not be written" in m for _, m in fu.logged)


# --- what `arm` leaves alone ----------------------------------------------------------------------------------------------------------------
def test_a_locked_update_is_not_counted(fu):
    """ostree does not write an update whose finalization is locked (D-086, `bootc upgrade --download-only`): its starts never come."""
    staged(fu, locked=True)
    pc = on(fu, PC([d(LISTED, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert shutdown(fu, pc, LISTED) == 0
    assert "boot_counter" not in pc.env and "tgos_counted" not in pc.env
    assert not [c for c in pc.calls if c[0] == "mount" or c[2] == "set"] and "D-086" in fu.logged[-1][1]


def test_while_greenboot_counts_failed_starts_of_the_running_version_nothing_is_counted(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "0", "boot_counter": "2"}))
    shutdown(fu, pc, NEW)
    assert pc.env["boot_counter"] == "2" and "tgos_counted" not in pc.env and "left to greenboot" in fu.logged[-1][1]


@pytest.mark.parametrize("counter", ["0", "-1", "-2", "-9"])
def test_an_update_loaded_after_the_check_failed_for_good_is_counted(fu, counter):
    """The running version fails greenboot's check, and a person uses it all the same. With the ended count GRUB would pass over the update that
    may repair the PC, and one that never starts would hold it (KI-227)."""
    staged(fu)
    fu.checked_now = lambda: False
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "0", "boot_counter": counter}))
    shutdown(fu, pc, NEW)
    assert pc.env["boot_counter"] == "4" and pc.env["boot_success"] == "0" and pc.env["tgos_counted"] == NEW == pc.env["greenboot_next_deployment_id"]


@pytest.mark.parametrize("left, menu, counter", [
    (None, None, "0"),                                                                    # an older version that may work
    ("running:" + OLDER, None, "0"),                                                      # it passed the check here once
    (RUNNING, None, "0"),                                                                 # the running one is the one that was left: a choice in the menu
    (OLDER, None, "-5"), (None, [d(RUNNING, booted=True)], "-5"),                         # still nothing better
    (None, [d(OLDER), d(RUNNING, booted=True)], "-5"),                                    # chosen in the menu: the first entry's turn is next
])
def test_a_pc_leaves_its_rest_when_there_is_a_better_version(fu, left, menu, counter):
    pc = on(fu, PC(menu or [d(RUNNING, booted=True), d(OLDER)], {"boot_success": "0", "boot_counter": "-5"} | ({"tgos_left": left} if left else {})))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env["boot_counter"] == counter


def test_at_rest_a_trigger_for_an_update_that_was_never_written_is_cleared(fu):
    """The power went out after greenboot had named the update and before `arm`: greenboot would take the next start for GRUB's fallback and make the
    other entry, an update that never starts, the first one, uncounted."""
    env = {"boot_success": "0", "boot_counter": "-3", "tgos_left": OLDER}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env | {"greenboot_next_deployment_id": OLDER, "fallback": "1"}))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and "D-089" in fu.logged[-1][1]


def test_without_a_loaded_update_nothing_is_asked(fu):
    staged(fu)
    (fu.tmp / "run/ostree/staged-deployment").unlink()                  # a start whose check passed, and nothing loaded
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    assert shutdown(fu, pc, NEW) == 0
    assert pc.calls == [] and "boot_counter" not in pc.env


def test_on_a_system_that_is_not_ostree_arm_runs_nothing(fu):
    staged(fu)
    (fu.tmp / "run/ostree-booted").unlink()
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert fu.main(["tgos-failed-updates", "arm"]) == 0 and pc.calls == []


# KI-186, E-325: on a PC with layered packages greenboot asks rpm-ostree which update is loaded. Its service ends itself after a minute and
# cannot be started while the PC shuts down, so greenboot said "No staged deployment found; nothing to do." (PHYSICAL, 2026-12-18) and set
# neither its trigger nor fallback. `arm` counted nothing without the trigger. Now it names the update itself, from bootc's status.
NO_TRIGGER = [{"boot_success": "1"}, {"boot_success": "1", "greenboot_next_deployment_id": ""}]


@pytest.mark.parametrize("env", NO_TRIGGER)
@pytest.mark.parametrize("local_changes", [False, True])
def test_where_greenboot_set_no_trigger_arm_sets_it_with_the_count(fu, env, local_changes):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], env, local_changes=local_changes))
    pc.fail.add("rpm-ostree")                                                              # as during a shutdown
    assert fu.main(["tgos-failed-updates", "arm"]) == 0
    ident = NEW[7:] if local_changes else NEW
    assert pc.env == {"boot_success": "0", "boot_counter": "4", "tgos_counted": ident, "greenboot_next_deployment_id": ident, "fallback": "1"}
    assert [c for c in pc.calls if c[2:3] == ["set"]] == [["grub2-editenv", "/boot/grub2/grubenv", "set", f"greenboot_next_deployment_id={ident}", "fallback=1",
                                                          "boot_counter=4", "boot_success=0", f"tgos_counted={ident}"]]          # one write: all or nothing
    assert pc.boot == "ro" and not [c for c in pc.calls if c[0] == "rpm-ostree"] and any("KI-186" in m for _, m in fu.logged)


def test_an_update_without_the_package_of_the_running_version_is_named_as_it_will_name_itself(fu, monkeypatch):
    """The last added package was removed. greenboot names what is loaded in the running version's way, by rpm-ostree's checksum, and the loaded version has an image's digest once it runs. With two names for one
    version nothing knew at the end of the count that it was the one that was left: GRUB tried it four times again after each start of the older one."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert shutdown(fu, pc, NEW[7:]) == 0
    assert pc.env == {"boot_success": "0", "boot_counter": "4", "tgos_counted": NEW, "greenboot_next_deployment_id": NEW, "fallback": "1"}


def test_where_bootc_names_it_by_the_checksum_too_or_not_at_all_the_trigger_stays(fu):
    for silent in (False, True):
        staged(fu)
        pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}, local_changes=True))
        if silent:
            pc.fail.add("bootc")
        assert shutdown(fu, pc, NEW[7:]) == 0
        assert pc.env["greenboot_next_deployment_id"] == pc.env["tgos_counted"] == NEW[7:] and pc.env["boot_counter"] == "4"


@pytest.mark.parametrize("local_changes", [False, True])
def test_with_the_trigger_that_arm_set_a_version_that_never_finishes_its_start_is_left(fu, local_changes):
    """The whole way: the update starts and greenboot knows it by the name that arm wrote; if no start passes, the fifth start runs the
    previous version and greenboot makes that one the default."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}, local_changes=local_changes))
    fu.main(["tgos-failed-updates", "arm"])
    started = PC([d(NEW, booted=True), d(RUNNING)], pc.env, local_changes=local_changes)
    on(fu, started)
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert started.env == pc.env and started.greenboot() == NEW                              # its own start: nothing is taken for a fallback
    env = dict(pc.env)
    assert [grub(env) for _ in range(5)] == [0, 0, 0, 0, 1]
    back = on(fu, PC([d(NEW), d(RUNNING, booted=True)], env, local_changes=local_changes))
    fu.main(["tgos-failed-updates", "unfinalized"])
    ident = NEW[7:] if local_changes else NEW                                              # D-176: the count starts again until this start passes
    assert back.env == env | {"boot_counter": "4", "tgos_left": "ended:" + ident} and back.env["greenboot_next_deployment_id"] == ident
    assert back.greenboot() == RUNNING


@pytest.mark.parametrize("local_changes", [False, True])
@pytest.mark.parametrize("bootc_names_it", [True, False])
def test_the_count_of_the_running_version_is_not_taken_for_greenboots_word_about_the_update(fu, local_changes, bootc_names_it):
    """Since D-176 the running version's next starts are counted as soon as the check has passed, with greenboot's trigger naming that
    version. When greenboot then cannot name the loaded update at the shutdown (KI-186), that trigger still stands."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}, local_changes=local_changes))
    (fu.tmp / "run/ostree/staged-deployment").unlink()
    fu.main(["tgos-failed-updates", "arm-next"])
    mine, ident = (x[7:] if local_changes else x for x in (RUNNING, NEW))
    assert pc.env["greenboot_next_deployment_id"] == mine and pc.env["tgos_counted"] == "running:" + mine
    staged(fu)
    if not bootc_names_it:
        pc.bootc_says = {"staged": None}
    fu.main(["tgos-failed-updates", "arm"])
    fu.main(["tgos-failed-updates", "arm-next"])
    assert pc.env == ({"boot_success": "0", "boot_counter": "4", "tgos_counted": ident, "greenboot_next_deployment_id": ident, "fallback": "1"}
                      if bootc_names_it else {"boot_success": "0", "boot_counter": "4", "tgos_counted": "unnamed"})


@pytest.mark.parametrize("running_is_layered", [True, False])
def test_the_update_is_named_as_its_own_start_will_name_it(fu, running_is_layered):
    """The start of an update decides by the update itself whether bootc or rpm-ostree names it: layered packages may come or go with it."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}, local_changes=running_is_layered))
    other = PC(pc.deps, {}, local_changes=not running_is_layered).bootc_status()["status"]["staged"]
    pc.bootc_says = {"staged": other}
    fu.main(["tgos-failed-updates", "arm"])
    assert pc.env["greenboot_next_deployment_id"] == pc.env["tgos_counted"] == (NEW if running_is_layered else NEW[7:])


@pytest.mark.parametrize("says", ["fails", {"staged": None}, {"staged": {}}, {"staged": {"image": {}, "ostree": {"checksum": NEW[7:]}}},
                                  {"staged": {"image": None, "ostree": None}}, {"staged": "x"}])
def test_an_update_that_bootc_cannot_name_is_counted_without_its_name_and_the_journal_says_so(fu, says):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    if says == "fails":
        pc.fail.add("bootc")
    else:
        pc.bootc_says = says
    assert fu.main(["tgos-failed-updates", "arm"]) == 0
    assert pc.env == {"boot_success": "0", "boot_counter": "4", "tgos_counted": "unnamed"}
    assert fu.logged[-1][0] == 4 and "counted without its name (boot_counter=4)" in fu.logged[-1][1]


def test_bootc_gets_half_a_minute_and_words_that_are_not_json_name_nothing(fu):
    staged(fu)
    pc, waits = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"})), []

    def run(cmd, timeout=30):
        if cmd[0] == "bootc":
            waits.append(timeout)
            return "Loading usr-local.mount\n"
        return pc.run(cmd, timeout)
    fu.run = run
    assert fu.main(["tgos-failed-updates", "arm"]) == 0 and waits == [30]
    assert pc.env["tgos_counted"] == "unnamed" and "bootc cannot name it either" in fu.logged[-1][1]


@pytest.mark.parametrize("env, locked, word", [({"boot_success": "1"}, True, "D-086"), ({"boot_success": "0", "boot_counter": "2"}, False, "left to greenboot")])
def test_without_a_trigger_a_locked_update_or_greenboots_own_count_is_left_alone_too(fu, env, locked, word):
    staged(fu, locked=locked)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], env))
    assert fu.main(["tgos-failed-updates", "arm"]) == 0
    assert pc.env == env and word in fu.logged[-1][1] and not [c for c in pc.calls if c[0] == "bootc"]


def test_with_greenboots_own_trigger_bootc_is_not_asked(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    shutdown(fu, pc, NEW)
    assert not [c for c in pc.calls if c[0] == "bootc"]


@pytest.mark.parametrize("conf, n", [
    ("GREENBOOT_MAX_BOOT_ATTEMPTS=5\n", "6"), ('GREENBOOT_MAX_BOOT_ATTEMPTS="4"\n', "5"), ("GREENBOOT_MAX_BOOT_ATTEMPTS = 2 # two\n", "3"),
    ("GREENBOOT_MAX_BOOT_ATTEMPTS='12'\n", "13"), ("GREENBOOT_MAX_BOOT_ATTEMPTS=99\n", "100"),
    ("GREENBOOT_MAX_BOOT_ATTEMPTS=2\nGREENBOOT_MAX_BOOT_ATTEMPTS=7\n", "8"),                                       # the last one, as a shell
    ("# GREENBOOT_MAX_BOOT_ATTEMPTS=7\n", "4"), ("GREENBOOT_MAX_BOOT_ATTEMPTS=0\n", "4"), ("GREENBOOT_MAX_BOOT_ATTEMPTS=-1\n", "4"),
    ("GREENBOOT_MAX_BOOT_ATTEMPTS=abc\n", "4"), ("GREENBOOT_MAX_BOOT_ATTEMPTS=100\n", "4"), ("GREENBOOT_WATCHDOG_CHECK_ENABLED=true\n", "4"),
    (None, "4"),
])
def test_the_count_is_greenboots_setting_plus_the_first_start(fu, conf, n):
    if conf is not None:
        fu.GREENBOOT_CONF.write_text(conf)
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    shutdown(fu, pc, NEW)
    assert pc.env["boot_counter"] == n


@pytest.mark.parametrize("boot", ["rw", None])
def test_arm_remounts_only_a_read_only_boot(fu, boot):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}, boot="rw"))
    if boot is None:
        (fu.tmp / "mounts").write_text("/dev/vda3 /sysroot xfs ro,relatime 0 0\n")
    shutdown(fu, pc, NEW)
    assert not [c for c in pc.calls if c[0] == "mount"] and pc.env["boot_counter"] == "4"


def test_a_failed_write_at_the_shutdown_leaves_boot_read_only_and_is_only_logged(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    real = pc.run

    def run(cmd, timeout=30):
        if cmd[2:3] == ["set"]:
            pc.calls.append(cmd)
            raise subprocess.CalledProcessError(1, cmd, "", "error: cannot open")
        return real(cmd, timeout)
    fu.run = run
    assert shutdown(fu, pc, NEW) == 1                                                    # the drop-in's "-" ignores it
    assert pc.boot == "ro" and pc.calls[-1] == ["mount", "-o", "remount,bind,ro", "/boot"] and fu.logged[-1][0] == 3
    assert not [m for _, m in fu.logged if "counts its starts" in m]


@pytest.mark.parametrize("note", [None, {"boot_id": "another-start"}, {"format": "tgos-update-notice/0"}, "not json", [THIS_BOOT]])
def test_without_a_passing_check_in_this_start_nothing_is_counted(fu, note):
    """Review of E-224, F3: where greenboot's check never finishes (its unit masked, a check that waits forever), a count would end in
    the previous version and stay there (boot_counter=-1, which only a passing check clears), with nothing said. `record`, which greenboot
    runs only after a passing check, leaves its note of this start; without it nothing is counted, as before."""
    staged(fu, checked=note is not None)
    if isinstance(note, dict):
        doc = json.loads((fu.tmp / "run/tgos/update-notice.json").read_text()) | note
        (fu.tmp / "run/tgos/update-notice.json").write_text(json.dumps(doc))
    elif note is not None:
        (fu.tmp / "run/tgos/update-notice.json").write_text(note if isinstance(note, str) else json.dumps(note))
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert shutdown(fu, pc, NEW) == 0
    assert "boot_counter" not in pc.env and [c[2] for c in pc.calls] == ["list"] and "has not passed in this start" in fu.logged[-1][1]


def test_without_this_starts_id_nothing_is_counted(fu):
    staged(fu)
    (fu.tmp / "boot_id").write_text("")
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    shutdown(fu, pc, NEW)
    assert "boot_counter" not in pc.env


@pytest.mark.parametrize("env", [{}, {"boot_success": "0"}])
def test_boot_success_is_written_whatever_it_was(fu, env):
    # GRUB counts only with boot_success=0; on PCs where GRUB's own write of it is glued to the next line (fact 2) only greenboot writes it.
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], env))
    shutdown(fu, pc, NEW)
    assert (pc.env["boot_success"], pc.env["boot_counter"]) == ("0", "4")


def greenboot_fails(env):
    """greenboot 0.16.7 after a failed check (main.rs, health_check's Err branch): True when it goes back (and restarts), False when it
    restarts to try again."""
    env["boot_success"] = "0"
    counter = env.get("boot_counter", "")
    if counter == "":
        env["boot_counter"] = "3"                                                         # "First health check failure"
        return False
    if int(counter) > 0:
        return False                                                                      # "Boot counter is N, rebooting to try again"
    for k in ("boot_counter", "greenboot_next_deployment_id"):                            # "Boot counter exhausted ...": its way back
        env.pop(k, None)
    return True


@pytest.mark.parametrize("counted", [True, False])
def test_a_version_whose_check_fails_gets_four_starts_as_before(fu, counted):
    """Review of E-224, F2: with the count started at the shutdown, greenboot never logs "First health check failure", but it goes back
    after as many starts as without it: four."""
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    if counted:
        assert shutdown(fu, pc, NEW) == 0 and pc.env["boot_counter"] == "4"
    else:
        pc.env |= {"greenboot_next_deployment_id": NEW, "fallback": "1"}
    env, starts = dict(pc.env), 0
    while True:
        assert grub(env) == 0
        starts += 1
        if greenboot_fails(env):
            break
    assert starts == 4


def test_an_update_of_kernel_parameters_only_is_counted_but_greenboot_sees_no_other_version(fu):
    """Review of E-224, F4: such an update has the running version's id for greenboot. After the count GRUB starts the previous entry once;
    greenboot finds the id it expected (no GRUB line, so `record` notes nothing), its check passes and ends the count, and the new entry
    starts again: as before the count (KI-10)."""
    staged(fu)
    pc = on(fu, PC([d(RUNNING, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    shutdown(fu, pc, RUNNING)
    env = dict(pc.env)
    assert [grub(env) for _ in range(5)] == [0, 0, 0, 0, 1]
    passes(env)                                                                           # booted id == expected: greenboot's NormalBoot
    assert [grub(env) for _ in range(3)] == [0, 0, 0]


def test_arm_takes_no_argument(fu):
    assert fu.main(["tgos-failed-updates", "arm", "x"]) == 2 and fu.main(["tgos-failed-updates", "arm"]) == 0


def test_the_drop_in_runs_arm_at_the_shutdown_and_never_fails_it():
    lines = [ln.strip() for ln in ARM_DROPIN.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines == ["[Service]", "ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm", "TimeoutStopSec=90"]     # Bazzite's default is 15 s


def test_the_build_checks_what_the_drop_in_relies_on():
    build = (REPO / "image/build/build.sh").read_text()
    unit = "greenboot-set-rollback-trigger.service"
    for line in ("PrivateMounts=yes", "ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger",
                 "After=ostree-finalize-staged.service rpm-ostreed.service"):
        assert f"grep -qx '{line}' \"$u\"" in build
        for tag in ("v0.16.4", "v0.16.6", "v0.16.7"):                                    # true of every greenboot the build accepts
            assert line in (REPO / f"evidence/fixes/boot-counting/sources/{tag}-{unit}").read_text().splitlines()
    assert f"u=/usr/lib/systemd/system/{unit}" in build
    # no other drop-in may reset ExecStop= (review of E-224, F9): the build refuses one, in the image's files and in /etc
    assert '[[ "$(ls -A "$u.d")" == "20-tgos-count-starts.conf" && ! -e "/etc/systemd/system/${u##*/}.d" ]] || ' in build
    assert sorted(f.name for f in ARM_DROPIN.parent.iterdir()) == [ARM_DROPIN.name]


def test_the_count_is_read_and_written_as_greenboot_and_grub_do():
    """The places and names that the tests replace, compared with greenboot's and ostree's sources."""
    m = module()
    src = REPO / "evidence/fixes/boot-counting/sources"
    for tag in ("v0.16.4", "v0.16.6", "v0.16.7"):
        main = (src / f"{tag}-main.rs").read_text()
        assert f'static GREENBOOT_CONFIG_FILE: &str = "{m.GREENBOOT_CONF}";' in main
        assert 'get_int("GREENBOOT_MAX_BOOT_ATTEMPTS")' in main and "max_reboot: 3," in main
        grub_rs = (src / f"{tag}-grub.rs").read_text()
        assert f'set_grub_var("{m.COUNT[1]}", 0, grub_path)' in grub_rs and f'unset_grub_var("{m.COUNT[0]}", grub_path)' in grub_rs
        cfg = (src / f"{tag}-08_greenboot.cfg").read_text()
        assert f'if [ -n "${{{m.COUNT[0]}}}" -a "${{{m.COUNT[1]}}}" = "0" ]; then' in cfg and f"set {m.COUNT[0]}=-1" in cfg
    ostree = (REPO / "evidence/fixes/count-starts/sources/ostree-sysroot-private.h").read_text()
    assert f'#define _OSTREE_SYSROOT_RUNSTATE_STAGED "{m.STAGED}"' in ostree
    assert f'#define _OSTREE_SYSROOT_RUNSTATE_STAGED_LOCKED "{m.LOCKED}"' in ostree


# --- counting the next starts of the running version (KI-151, D-135, E-273) ---------------------------------------------------------------
# `tgos-failed-updates arm-next` runs at every shutdown (tgos-count-next-starts.service, ExecStop=). Since D-115 a Protected Gaming Mode
# start that cannot check or measure the system's files stops in the initrd, and without a count GRUB starts the same entry at every
# restart. With nothing loaded for the next start, arm-next starts greenboot's count for the running version itself, with greenboot's trigger
# naming it, so that greenboot's own fallback step makes the previous version the default when GRUB starts it at the end of the count.
NEXT_UNIT = FILES / "usr/lib/systemd/system/tgos-count-next-starts.service"


def checked(fu):
    """`record`'s note of this start: greenboot's check passed in it (E-222). Nothing is loaded (no ostree mark)."""
    (fu.tmp / "run/tgos").mkdir(parents=True, exist_ok=True)
    (fu.tmp / "run/tgos/update-notice.json").write_text(json.dumps({"format": "tgos-update-notice/1", "boot_id": THIS_BOOT,
                                                                     "kind": "none", "left": "", "now": "0.1.9"}))


def next_shutdown(fu):
    fu.stopping = lambda: True
    return fu.main(["tgos-failed-updates", "arm-next"])


def counted_for(ident):
    return {"greenboot_next_deployment_id": ident, "boot_counter": "4", "boot_success": "0", "tgos_counted": "running:" + ident}


@pytest.mark.parametrize("local_changes", [False, True])
def test_a_shutdown_with_nothing_loaded_counts_the_running_versions_next_starts(fu, local_changes):
    """greenboot's id of the running version: bootc's image digest, or on the rpm-ostree path (local rpm-ostree changes: bootc names no image)
    the deployment's checksum, both from bootc's status. rpm-ostree's service is not asked: it cannot be started during a shutdown."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"saved_entry": "x", "boot_success": "1"}, local_changes=local_changes))
    ident = RUNNING[7:] if local_changes else RUNNING
    assert next_shutdown(fu) == 0
    assert pc.env == {"saved_entry": "x"} | counted_for(ident)
    assert [c for c in pc.calls if c[0] in ("mount", "grub2-editenv") and c[2] != "list"] == [
        ["mount", "-o", "remount,rw", "/boot"],
        ["grub2-editenv", "/boot/grub2/grubenv", "set", f"greenboot_next_deployment_id={ident}", "boot_counter=4", "boot_success=0",
         f"tgos_counted=running:{ident}"],
        ["mount", "-o", "remount,bind,ro", "/boot"]]
    assert not [c for c in pc.calls if c[0] == "rpm-ostree"]
    assert pc.boot == "ro" and "boot_counter=4" in fu.logged[-1][1] and "KI-151" in fu.logged[-1][1] and "D-135" in fu.logged[-1][1]


@pytest.mark.parametrize("saves_success", [True, False])
@pytest.mark.parametrize("local_changes", [False, True])
def test_starts_that_stop_end_in_the_previous_version_which_greenboot_makes_the_default(fu, saves_success, local_changes):
    """The gap of KI-151: a protected start that stops (systemd's freeze, then the power button, or the measuring unit's forced restart)
    never reaches greenboot's check. Counted, the running version starts four times; the fifth start runs the previous version, also where
    GRUB saves no boot_success (fact 2), and greenboot's fallback step makes it the next start for good."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}, local_changes=local_changes))
    next_shutdown(fu)
    env = dict(pc.env)
    assert [grub(env, saves_success) for _ in range(5)] == [0, 0, 0, 0, 1] and env["boot_counter"] == "-1"
    # The fifth start: the previous version runs. unfinalized leaves the trigger and starts the count again (D-176); greenboot sees another
    # deployment than its trigger's and makes the running one the default.
    later = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env, local_changes=local_changes))
    fu.logged.clear()
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert later.env == env | {"boot_counter": "4", "tgos_left": "ended:" + env["tgos_counted"]}
    assert not [c for c in later.calls if "unset" in c]
    assert later.greenboot() == OLDER
    # The control: without the count (the program before E-273), GRUB starts the version whose starts stop at every restart.
    plain = {"boot_success": "1"}
    assert [grub(plain, saves_success) for _ in range(10)] == [0] * 10


def test_a_start_that_passes_the_check_ends_the_count_and_the_next_shutdown_starts_it_again(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    next_shutdown(fu)
    env = dict(pc.env)
    assert grub(env) == 0 and env["boot_counter"] == "3"
    passes(env)                                                         # the counted version started; greenboot's check passed
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])                    # at the start after: arm-next's name stays without a count
    assert pc.env == {"boot_success": "1", "tgos_counted": "running:" + RUNNING}
    assert next_shutdown(fu) == 0 and pc.env == {"boot_success": "0"} | counted_for(RUNNING)    # and the next shutdown writes over it


def test_the_counted_version_starting_is_left_alone(fu):
    env = counted_for(RUNNING) | {"boot_counter": "2"}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and fu.logged == [] and not [c for c in pc.calls if c[0] == "mount"]
    assert pc.greenboot() == RUNNING


@pytest.mark.parametrize("local_changes", [False, True])
@pytest.mark.parametrize("counter", ["3", "1", "0"])
def test_the_previous_version_chosen_in_the_boot_menu_stays_a_choice_for_one_start(fu, local_changes, counter):
    """While the count runs GRUB starts another entry by itself only at its end (-1). Any other start of the previous version is a choice in
    the boot menu: greenboot would take it for GRUB's fallback and make it the default. The count stays until this start passes the check
    (D-176; before, it went with the trigger, and a power loss in this start left the next ones uncounted). When this start was the last one
    of the count, the version that was not chosen keeps one: otherwise the choice would have ended its count."""
    ident = RUNNING[7:] if local_changes else RUNNING
    env = {"saved_entry": "x"} | counted_for(ident) | {"boot_counter": counter}
    pc = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env, local_changes=local_changes))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == {"saved_entry": "x", "boot_success": "0", "boot_counter": max(counter, "1"), "tgos_counted": "running:" + ident}
    assert [c for c in pc.calls if c[2:3] == ["unset"]] == [
        ["grub2-editenv", "/boot/grub2/grubenv", "unset", "greenboot_next_deployment_id", "fallback"]]
    assert pc.boot == "ro" and "chosen in the boot menu" in fu.logged[-1][1] and "D-135" in fu.logged[-1][1]
    assert pc.greenboot() == RUNNING                                    # the default stays; the control is the test below


def test_without_the_clear_greenboot_would_make_a_menu_choice_the_default(fu):
    env = counted_for(RUNNING) | {"boot_counter": "3"}
    pc = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env))
    assert pc.greenboot() == OLDER


def test_when_bootc_cannot_name_the_running_version_at_the_start_the_count_is_left_alone(fu):
    env = counted_for(RUNNING) | {"boot_counter": "3"}
    pc = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env))
    pc.fail.add("bootc")
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and "left alone" in fu.logged[-1][1]


@pytest.mark.parametrize("counted", ["running:" + OLDER, "running:", "running:" + RUNNING + "x", RUNNING])
def test_only_arm_nexts_name_for_this_trigger_makes_the_count_arm_nexts(fu, counted):
    """Another name is not this count's: a plain id is `arm`'s (D-112), and with arm-next's name of another version greenboot wrote its
    trigger for an update after it (D-176). Both are left to greenboot, which makes the running version the default; the count starts again.
    With another version's name the count was that version's, so the update is not noted as left: it never got a start of its own."""
    env = counted_for(RUNNING) | {"boot_counter": "3", "tgos_counted": counted}
    pc = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env))
    fu.main(["tgos-failed-updates", "unfinalized"])
    left = {"tgos_left": RUNNING} if counted == RUNNING else {}
    assert pc.env == env | {"boot_counter": "4", "tgos_counted": RUNNING} | left
    assert pc.greenboot() == OLDER


def test_a_shutdown_with_an_update_loaded_is_left_to_arm(fu):
    staged(fu)
    pc = on(fu, PC([d(NEW, staged=True), d(RUNNING, booted=True)], {"boot_success": "1"}))
    assert next_shutdown(fu) == 0
    assert pc.env == {"boot_success": "1"} and pc.calls == []


def test_without_a_passing_check_in_this_start_the_next_starts_are_not_counted(fu):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    assert next_shutdown(fu) == 0
    assert pc.env == {"boot_success": "1"} and [c[2:] for c in pc.calls] == [["list"]] and "has not passed in this start" in fu.logged[-1][1]


@pytest.mark.parametrize("env", [{"boot_counter": "2", "boot_success": "0"}, {"boot_counter": "-1"}, {"boot_counter": "0"},
                                 {"greenboot_next_deployment_id": OLDER}, {"greenboot_next_deployment_id": RUNNING, "fallback": "1"}])
def test_a_running_count_or_greenboots_trigger_is_left_as_it_is(fu, env):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    assert next_shutdown(fu) == 0
    assert pc.env == env and not [c for c in pc.calls if c[2:3] in (["set"], ["unset"])] and "left as it is" in fu.logged[-1][1]


@pytest.mark.parametrize("says", [{"rollbackQueued": None}, {"rollbackQueued": "false"}, "no-field",
                                  {"rollbackQueued": True, "rollback": None},
                                  {"otherDeployments": [{"image": None, "ostree": {"checksum": "f" * 64, "stateroot": "fedora"}}]},
                                  {"otherDeployments": [{"image": None, "ostree": {"checksum": "f" * 64}}]},
                                  {"otherDeployments": "x"}])
def test_when_bootc_cannot_tell_the_boot_menus_first_entry_nothing_is_counted(fu, says):
    """The trigger must name the deployment that starts next: greenboot takes any other one at that start for GRUB's fallback and makes
    it the default. bootc cannot tell it without rollbackQueued, or when a deployment of another stateroot (or of an unknown one) may sort
    ahead of both (release review, point 1)."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    pc.bootc_says = {} if says == "no-field" else says
    if says == "no-field":
        real = pc.bootc_status
        pc.bootc_status = lambda: (lambda doc: doc | {"status": {k: v for k, v in doc["status"].items() if k != "rollbackQueued"}})(real())
    assert next_shutdown(fu) == 0
    assert pc.env == {"boot_success": "1"} and "cannot tell which deployment is the boot menu's first entry" in fu.logged[-1][1]


@pytest.mark.parametrize("local_changes", [False, True])
def test_when_the_running_version_is_not_the_first_entry_the_first_entrys_next_starts_are_counted(fu, local_changes):
    """The previous version runs, chosen in the boot menu (or `ujust tgos-updates back` made the other one the next start): bootc says
    rollbackQueued, and its "rollback" is the boot menu's first entry, which starts next. Its starts are counted, so that a choice in the
    menu does not end the protection against KI-151's loop (the release review's point 1)."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], {"saved_entry": "x", "boot_success": "1"}, local_changes=local_changes))
    first = RUNNING[7:] if local_changes else RUNNING
    assert next_shutdown(fu) == 0
    assert pc.env == {"saved_entry": "x"} | counted_for(first)
    assert "chosen in the boot menu" in fu.logged[-1][1] and f"the next starts of {first[:19]}" in fu.logged[-1][1]


def test_a_pinned_deployment_of_the_same_stateroot_does_not_stop_the_count(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    real = pc.bootc_status
    def status():
        doc = real()
        booted = doc["status"]["booted"]
        booted["ostree"]["stateroot"] = "default"
        doc["status"]["otherDeployments"] = [{"image": None, "ostree": {"checksum": "f" * 64, "stateroot": "default"}}]
        return doc
    pc.bootc_status = status
    assert next_shutdown(fu) == 0 and pc.env == {"boot_success": "0"} | counted_for(RUNNING)


@pytest.mark.parametrize("saves_success", [True, False])
def test_a_choice_of_the_previous_version_in_the_menu_does_not_end_the_protection_against_the_loop(fu, saves_success):
    """KI-151's way out by the menu: the counted version stops, the person chooses the previous version once (`unfinalized` keeps it a
    choice for one start), and once that start has passed the check the first entry's starts are counted again. Four more stops, and GRUB starts the
    previous version, which greenboot makes the default."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    next_shutdown(fu)
    env = dict(pc.env)
    assert grub(env, saves_success) == 0                               # a protected start of RUNNING that stops
    chosen = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env))      # the person chooses the previous entry in the menu
    grub(chosen.env, saves_success)
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0 and "greenboot_next_deployment_id" not in chosen.env
    passes(chosen.env)
    assert next_shutdown(fu) == 0 and chosen.env.get("tgos_counted") == "running:" + RUNNING
    env = dict(chosen.env)
    assert [grub(env, saves_success) for _ in range(5)] == [0, 0, 0, 0, 1]
    later = on(fu, PC([d(RUNNING), d(OLDER, booted=True)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert later.env == env | {"boot_counter": "4", "tgos_left": "ended:running:" + RUNNING}
    assert later.greenboot() == OLDER


@pytest.mark.parametrize("status", [{"booted": None}, {"booted": {"image": {"image": {}}, "ostree": {"checksum": "c"}}},
                                    {"booted": {"image": None, "ostree": None}}, {"booted": {"image": None, "ostree": {"checksum": ""}}}])
def test_a_running_version_that_bootc_does_not_name_is_not_counted(fu, status):
    """With an image, greenboot names the version by the image's digest only; a checksum then names nothing that greenboot compares."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    pc.bootc_says = status
    assert next_shutdown(fu) == 0
    assert pc.env == {"boot_success": "1"} and "cannot be named" in fu.logged[-1][1]


def test_a_failing_bootc_at_the_shutdown_changes_nothing(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    pc.fail.add("bootc")
    assert next_shutdown(fu) == 1                                       # the unit's "-" ignores it
    assert pc.env == {"boot_success": "1"} and fu.logged[-1][0] == 3


def test_on_a_system_that_is_not_ostree_arm_next_runs_nothing(fu):
    checked(fu)
    (fu.tmp / "run/ostree-booted").unlink()
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    assert next_shutdown(fu) == 0 and pc.calls == []


@pytest.mark.parametrize("conf, n", [("GREENBOOT_MAX_BOOT_ATTEMPTS=5\n", "6"), (None, "4")])
def test_the_count_of_next_starts_is_greenboots_setting_plus_one(fu, conf, n):
    if conf is not None:
        fu.GREENBOOT_CONF.write_text(conf)
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    next_shutdown(fu)
    assert pc.env["boot_counter"] == n


def greenboot_check_fails(env):
    """greenboot 0.16.7 after a failed check (main.rs, health_check's Err branch), with its trigger rule: "again" (restart to try again),
    "back" (its way back, then a restart) or "stays" ("Boot counter exhausted but no rollback trigger set": no way back, no restart)."""
    env["boot_success"] = "0"
    counter = env.get("boot_counter", "")
    if counter == "":
        env["boot_counter"] = "3"
        return "again"
    if int(counter) > 0:
        return "again"
    if not env.get("greenboot_next_deployment_id"):
        return "stays"
    for k in ("boot_counter", "greenboot_next_deployment_id"):
        env.pop(k, None)
    return "back"


@pytest.mark.parametrize("counted", [True, False])
def test_a_version_whose_check_fails_goes_back_after_four_starts_where_it_stayed_before(fu, counted):
    """A consequence (D-135): with the trigger naming the running version, greenboot's way back after four failed checks works for a
    version that is not a new update too. Before, greenboot stopped at "manual intervention required" on the failing version."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    if counted:
        next_shutdown(fu)
    env, said = dict(pc.env), []
    for _ in range(6):
        assert grub(env) == 0
        said.append(greenboot_check_fails(env))
        if said[-1] != "again":
            break
    assert said == (["again"] * 3 + ["back"] if counted else ["again"] * 3 + ["stays"])
    if counted:
        # The start after greenboot's way back (bootc's rollback made the previous version the first entry): arm-next's name stays for
        # `record`, which tells this version and does not list it (review R-1; tests/test_failed_updates.py). It is noted as left (D-176).
        assert env == {"boot_success": "0", "tgos_counted": "running:" + RUNNING}
        later = on(fu, PC([d(OLDER, booted=True), d(RUNNING)], env))
        later.went_back = True
        assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
        assert later.env == env | {"tgos_left": "running:" + RUNNING} and not [c for c in later.calls if "unset" in c]


def test_arm_next_takes_no_argument(fu):
    on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    assert fu.main(["tgos-failed-updates", "arm-next", "x"]) == 2 and fu.main(["tgos-failed-updates", "arm-next"]) == 0


def test_the_unit_runs_arm_next_at_every_shutdown_before_the_finalization_and_never_fails_it():
    lines = [ln.strip() for ln in NEXT_UNIT.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert "ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm-next" in lines and "ExecStart=/usr/bin/true" in lines
    assert {"Type=oneshot", "RemainAfterExit=yes", "PrivateMounts=yes", "DefaultDependencies=no", "Conflicts=final.target",
            "ConditionPathExists=/run/ostree-booted", "RequiresMountsFor=/sysroot /boot"} <= set(lines)
    # It stops before ostree's and bootc's finalization (reverse order), while ostree's mark of a loaded deployment is still there. It is
    # ordered against nothing with default dependencies: with Before=basic.target that would be a cycle.
    order = sorted(ln for ln in lines if ln.split("=", 1)[0] in ("After", "Before", "Wants", "Requires", "BindsTo", "PartOf"))
    assert order == ["After=local-fs.target systemd-journal-flush.service", "After=ostree-finalize-staged.service bootc-finalize-staged.service",
                     "Before=basic.target final.target"]
    build = (REPO / "image/build/build.sh").read_text()
    assert " tgos-count-next-starts.service " in next(ln for ln in build.splitlines() if ln.startswith("for u in tgos-"))
    finalize = (REPO / "evidence/fixes/count-next-starts/sources/ostree-finalize-staged.service").read_text().splitlines()
    assert "DefaultDependencies=no" in finalize and "Before=basic.target final.target" in finalize
    # The build stops when a drop-in changes the unit (an empty ExecStop= would drop the count without a word) or when a finalizing unit
    # gets default dependencies (review R-4).
    assert ('  [[ ! -e "/usr/lib/systemd/system/$n.d" && ! -e "/etc/systemd/system/$n.d" ]] || { echo "a drop-in changes $n: read it for D-135 '
            'and D-176" >&2; exit 1; }') in build.splitlines()
    assert "for n in tgos-count-after-check.service tgos-count-next-starts.service; do" in build.splitlines()
    assert "grep -qx 'DefaultDependencies=no' /usr/lib/systemd/system/ostree-finalize-staged.service || {" in build


# --- D-176: what the review's faults showed untested --------------------------------------------------------------------------------------
def after_the_check(fu):
    """`arm-next` as tgos-count-after-check.service runs it: the PC is not shutting down."""
    fu.stopping = lambda: False
    return fu.main(["tgos-failed-updates", "arm-next"])


def test_every_change_of_grubs_environment_goes_to_the_place_where_grub_reads_it(fu):
    """GRUB reads ext4 without its journal: the change must not wait there. The sync comes while /boot can still be written."""
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    assert after_the_check(fu) == 0
    did = [c for c in pc.calls if c[0] in ("mount", "sync") or c[0] == "grub2-editenv" and c[2] != "list"]
    assert [c[0] for c in did] == ["mount", "grub2-editenv", "sync", "mount"] and did[2] == ["sync", "-f", "/boot/grub2/grubenv"]


def test_a_sync_that_fails_stops_nothing(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    pc.fail = {"sync"}
    assert after_the_check(fu) == 0 and pc.env["boot_counter"] == "4" and pc.boot == "ro"
    assert any("not yet in the place where GRUB reads it" in m for _, m in fu.logged)


def test_a_count_that_is_there_already_is_not_written_again(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    after_the_check(fu)
    env, pc.calls = dict(pc.env), []
    assert next_shutdown(fu) == 0 and pc.env == env and not [c for c in pc.calls if c[0] in ("mount", "sync")]


def test_the_environment_is_read_from_the_disk_and_not_from_the_kernels_memory(fu, monkeypatch, tmp_path):
    """After a hibernation the kernel still holds what the file was before (evidence/edge-cases-1.0/tools/hibernation_cache.sh)."""
    checked(fu)
    env, did = tmp_path / "grubenv", []
    env.write_text("x")
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], {"boot_success": "1"}))
    monkeypatch.setattr(fu, "GRUBENV", env)
    monkeypatch.setattr(fu.os, "posix_fadvise", lambda fd, at, n, advice: did.append((advice, at, n)))
    monkeypatch.setattr(fu, "grub_vars", lambda: did.append("read") or dict(pc.env))
    monkeypatch.setattr(fu, "count_next", lambda env, turning_to=None, anew=False: 0)
    assert after_the_check(fu) == 0 and did == [(fu.os.POSIX_FADV_DONTNEED, 0, 0), "read"]


def test_where_bootc_cannot_tell_the_default_a_count_is_left_alone(fu):
    env = counted_for(NEW) | {"boot_counter": "3"}
    pc = on(fu, PC([d(NEW), d(RUNNING, booted=True)], env))
    pc.bootc_says = {"rollbackQueued": None}
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == env and "cannot tell whether it is the default one" in fu.logged[-1][1]


def test_only_the_version_that_greenboot_went_back_from_is_noted_as_left(fu):
    """The journal says that greenboot went back, and the name in tgos_counted is of a version that is not the other one in the menu."""
    env = {"boot_success": "0", "tgos_counted": "running:" + NEW}
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], env))
    pc.went_back = True
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0 and pc.env == env


def test_a_left_version_that_is_the_first_entry_gets_no_second_round(fu):
    """`left_again` is for the version that GRUB starts as the second entry. The first one gets its start by itself."""
    env = {"boot_success": "0", "boot_counter": "-1", "tgos_left": NEW}
    pc = on(fu, PC([d(NEW, booted=True), d(RUNNING)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0 and pc.env == env


def test_the_first_entry_that_runs_after_an_ended_count_gets_no_new_count(fu):
    """`first_again` is for the PC that GRUB starts with the second entry. The first one runs here, by a choice in the menu, and greenboot's
    check of this start says whether it works."""
    env = {"boot_success": "0", "boot_counter": "-1"}
    pc = on(fu, PC([d(NEW, booted=True), d(RUNNING)], env))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0 and pc.env == env


def test_a_count_whose_end_would_be_a_left_version_is_taken_away(fu):
    checked(fu)
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], counted_for(RUNNING) | {"tgos_counted": "running:" + RUNNING, "tgos_left": OLDER}))
    assert next_shutdown(fu) == 0
    assert "boot_counter" not in pc.env and "greenboot_next_deployment_id" not in pc.env and pc.env["tgos_left"] == OLDER


def test_a_damaged_environment_that_cannot_be_written_stops_nothing(fu, monkeypatch, tmp_path):
    env = tmp_path / "grubenv"
    env.write_bytes(b"")
    monkeypatch.setattr(fu, "GRUBENV", env)
    monkeypatch.setattr(fu, "boot_writable", lambda: True)

    def refuse(cmd, timeout=30):
        if cmd[2] == "list":
            return ""
        raise subprocess.CalledProcessError(1, cmd)
    monkeypatch.setattr(fu, "run", refuse)
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert [p for p, m in fu.logged if "could not be written anew" in m] == [3]


FAILED_FOR_GOOD = {"boot_success": "0", "boot_counter": "0", "tgos_left": OLDER}


@pytest.mark.parametrize("counter", ["3", "0", "-1"])
def test_after_a_failed_check_grub_stays_with_the_running_version(fu, counter):
    pc = on(fu, PC([d(RUNNING, booted=True), d(OLDER)], FAILED_FOR_GOOD | {"boot_counter": counter}))
    assert fu.main(["tgos-failed-updates", "rest"]) == 0
    assert pc.env == FAILED_FOR_GOOD | {"boot_counter": "-2"} and "GRUB stays with the running one" in fu.logged[-1][1]


@pytest.mark.parametrize("counter", ["3", "1", "0", "-1"])
def test_a_check_that_fails_on_the_only_version_never_ends_in_the_firmwares_settings(fu, counter):
    """After an installation the boot menu's second entry is "UEFI Firmware Settings": greenboot's own count would end there (KI-227)."""
    pc = on(fu, PC([d(RUNNING, booted=True)], {"boot_success": "0", "boot_counter": counter}))
    assert fu.main(["tgos-failed-updates", "rest"]) == 0
    assert pc.env == {"boot_success": "0", "boot_counter": "-2"} and "the only version" in fu.logged[-1][1]


@pytest.mark.parametrize("env, menu", [
    ({"boot_success": "0", "boot_counter": "2"}, None),                                  # greenboot restarts the PC, and no version was left
    ({"boot_success": "1", "tgos_left": OLDER}, None),                                   # the check passed (ExecStopPost= runs then too)
    (FAILED_FOR_GOOD | {"greenboot_next_deployment_id": RUNNING}, None),                 # greenboot goes back by itself
    ({"boot_success": "0", "boot_counter": "0"}, None),                                  # no version was left
    (FAILED_FOR_GOOD | {"tgos_left": "running:" + OLDER}, None),                         # that one passed the check here once
    (FAILED_FOR_GOOD | {"tgos_left": NEW}, None),                                        # another version than the one in the menu
    (FAILED_FOR_GOOD, [d(OLDER), d(RUNNING, booted=True)]),                              # the running one is GRUB's second entry
    (FAILED_FOR_GOOD | {"boot_counter": "-2"}, None),                                    # at rest already: GRUB counts on downward
    ({"boot_success": "0", "boot_counter": "-7"}, [d(RUNNING, booted=True)]),
    ({"boot_success": "1"}, [d(RUNNING, booted=True)]),                                  # the only version, and its check passed
    ({"boot_success": "0", "boot_counter": "2", "greenboot_next_deployment_id": NEW}, [d(RUNNING, booted=True)]),   # an update to be written
])
def test_rest_changes_nothing_else(fu, env, menu):
    pc = on(fu, PC(menu or [d(RUNNING, booted=True), d(OLDER)], env))
    assert fu.main(["tgos-failed-updates", "rest"]) == 0 and pc.env == env


def test_rest_does_nothing_on_a_pc_without_ostree(fu, monkeypatch, tmp_path):
    monkeypatch.setattr(fu, "OSTREE_BOOTED", tmp_path / "no")
    monkeypatch.setattr(fu, "run", lambda *a, **k: 1 / 0)
    assert fu.main(["tgos-failed-updates", "rest"]) == 0
    assert fu.main(["tgos-failed-updates", "rest", "x"]) == 2
