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
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"
DROPIN = FILES / "usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf"

OLDER, RUNNING, LISTED, NEW = ("sha256:" + c * 64 for c in "abcd")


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
        if cmd == ["bootc", "status", "--format=json"]:
            return json.dumps(self.bootc_status())
        if cmd == ["rpm-ostree", "status", "--json"]:
            return json.dumps({"deployments": [{"booted": x["booted"], "staged": x["staged"], "checksum": x["checksum"],
                                                "container-image-reference-digest": x["digest"], "pinned": x["pinned"]}
                                               for x in self.deps], "transaction": None})
        if cmd == ["mount", "-o", "remount,rw", "/boot"]:
            self.boot = "rw"
            return ""
        if cmd == ["mount", "-o", "remount,bind,ro", "/boot"]:
            self.boot = "ro"
            return ""
        raise AssertionError(f"unexpected command {cmd}")

    def greenboot(self):
        """What greenboot 0.16.4 to 0.16.7 then does at this start, before its checks: if another deployment than the trigger's runs,
        `bootc rollback` / `rpm-ostree rollback` (with two deployments of one stateroot: a swap of the first two), then it clears the
        trigger. Returns the deployment that starts next."""
        order = [x for x in self.deps if not x["staged"]]
        booted = next(x for x in order if x["booted"])
        ident = booted["checksum"] if self.local_changes else booted["digest"]
        expected = self.env.get("greenboot_next_deployment_id")
        if expected and expected != ident:
            order[0], order[1] = order[1], order[0]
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
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    m.tmp = tmp_path
    return m


def on(fu, pc):
    fu.run = pc.run
    mounts = "/dev/vda3 /sysroot xfs ro,relatime 0 0\n"
    if pc.boot is not None:
        mounts += f"/dev/vda2 /boot ext4 {pc.boot},seclabel,relatime 0 0\n"
    (fu.tmp / "mounts").write_text(mounts)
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
    # it). greenboot then makes the running version the default one, as before.
    pc = on(fu, PC([d(LISTED), d(RUNNING, booted=True)], trigger(LISTED)))
    assert fu.main(["tgos-failed-updates", "unfinalized"]) == 0
    assert pc.env == trigger(LISTED)
    assert not [c for c in pc.calls if c[0] == "mount" or "unset" in c]
    assert pc.greenboot() == RUNNING


def test_a_real_grub_fallback_on_the_rpm_ostree_path_is_left_to_greenboot(fu):
    pc = on(fu, PC([d(LISTED), d(RUNNING, booted=True)], trigger(LISTED[7:]), local_changes=True))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert pc.env == trigger(LISTED[7:])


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
                     "[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized"]


def test_the_command_takes_no_argument(fu):
    assert fu.main(["tgos-failed-updates", "unfinalized", "x"]) == 2


def test_the_lab_case_looks_for_words_that_the_program_says(fu):
    # Case 7 of lab/updates-back-test.sh reads greenboot's journal for this message (its `says` lines are not run by test_failed_updates).
    lab = (REPO / "lab/updates-back-test.sh").read_text()
    wanted = 'says "$o" "was not written into the boot menu at the last shutdown"'
    assert wanted in lab
    on(fu, PC([d(RUNNING, booted=True), d(OLDER)], trigger(LISTED)))
    fu.main(["tgos-failed-updates", "unfinalized"])
    assert "was not written into the boot menu at the last shutdown" in fu.logged[-1][1]
