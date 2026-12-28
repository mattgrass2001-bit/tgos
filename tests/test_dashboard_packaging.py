"""packaging/dashboard/install.sh: installs into a DESTDIR with no placeholders left, valid polkit/desktop files,
and launchers that run the real code (the GUI launcher is exercised in --dump-model mode, which needs no GTK)."""
from __future__ import annotations

import configparser
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "packaging" / "dashboard"
FIX = Path(__file__).parent / "fixtures"

EXPECTED = {
    "usr/bin/tgos-dashboard": 0o755,
    "usr/libexec/tgos/tgos-dashboard-helper": 0o755,
    "usr/libexec/tgos/tgos-dashboard-trigger": 0o755,
    "usr/lib/systemd/system/tgos-status.service": 0o644,
    "usr/lib/systemd/system/tgos-status-after-sleep.service": 0o644,
    "usr/lib/systemd/system/tgos-attest.service": 0o644,
    "usr/lib/systemd/system-preset/80-tgos-dashboard.preset": 0o644,
    "usr/lib/tmpfiles.d/tgos-dashboard.conf": 0o644,
    "usr/share/polkit-1/actions/org.tgos.dashboard.policy": 0o644,
    "usr/share/applications/org.tgos.Dashboard.desktop": 0o644,
    "usr/share/applications/org.tgos.Warnings.desktop": 0o644,
    "usr/share/knotifications6/org.tgos.Warnings.notifyrc": 0o644,
    "usr/share/icons/hicolor/scalable/apps/org.tgos.Dashboard.svg": 0o644,
    "usr/share/doc/tgos-dashboard/README.md": 0o644,
    "usr/share/doc/tgos-dashboard/attestation.conf.example": 0o644,
}


@pytest.fixture(scope="module")
def dest(tmp_path_factory):
    if shutil.which("bash") is None:
        pytest.skip("bash not available")
    d = tmp_path_factory.mktemp("destdir")
    # The launchers run under the interpreter that runs these tests, not under whatever /usr/bin/python3 the host has: on a
    # host whose system Python is older than the source needs (3.12 for nested f-string quotes) the default would fail.
    env = dict(os.environ, TGOS_PYTHONPATH=str(REPO / "src"), TGOS_BIN="/usr/bin/tgos", PYTHON=sys.executable)
    out = subprocess.run(["bash", str(PKG / "install.sh"), str(d)], capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    return d


SLEEPS = ("suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")


def test_files_and_modes(dest):
    for rel, mode in EXPECTED.items():
        p = dest / rel
        assert p.is_file(), rel
        assert p.stat().st_mode & 0o777 == mode, rel
    links = {str(p.relative_to(dest / "usr/lib/systemd/system")): os.readlink(p) for p in (dest / "usr/lib/systemd/system").glob("*.wants/*")}
    assert links == {"multi-user.target.wants/tgos-status.service": "../tgos-status.service",
                     **{f"{t}.target.wants/tgos-status-after-sleep.service": "../tgos-status-after-sleep.service" for t in SLEEPS}}


def test_the_check_after_a_sleep_cannot_be_used_up(dest):
    """KI-206, KI-414. A start of tgos-status.service itself is refused after ten in a minute, on a clock that stands still during the sleep, and is lost in a check that runs when the PC
    falls asleep. So a unit of its own lets the count begin anew and restarts the check. With the real systemd: evidence/fixes/status-over-time/README.md."""
    status, after = (unit_entries(dest / "usr/lib/systemd/system" / name) for name in ("tgos-status.service", "tgos-status-after-sleep.service"))
    sleeps = " ".join(f"{t}.target" for t in SLEEPS)
    assert after["Unit"]["After"] == [sleeps] == after["Install"]["WantedBy"], "without After= the check runs before the sleep"
    assert after["Service"] == {"Type": ["oneshot"], "ExecStart": ["-/usr/bin/systemctl reset-failed tgos-status.service", "/usr/bin/systemctl --no-block restart tgos-status.service"]}
    assert status["Install"]["WantedBy"] == ["multi-user.target"] and not any(t in " ".join(status["Unit"]["After"]).split() for t in sleeps.split())
    assert (status["Unit"]["StartLimitIntervalSec"], status["Unit"]["StartLimitBurst"]) == (["60"], ["10"])          # any program of the person at the PC can ask for a check


def test_an_attestation_that_was_asked_for_does_not_wait_for_a_network(dest):
    """KI-415: a unit that waits for network-online.target is sent later, when the program that asked has long ended and nobody at the PC knows of it."""
    unit = unit_entries(dest / "usr/lib/systemd/system/tgos-attest.service")
    assert not any("network" in v for values in unit["Unit"].values() for v in values)
    assert unit["Service"]["RestrictAddressFamilies"] == ["AF_UNIX AF_INET AF_INET6"] and "PrivateNetwork" not in unit["Service"]       # it does use the network


def test_the_lab_can_lay_a_checkout_over_an_image_that_has_the_units(dest, tmp_path):
    """lab/github/this-checkout.sh runs section 5 of build.sh, which stops at a unit that `systemctl is-enabled` calls disabled, before section 7 installs these. With [Install], and links below /usr only,
    a unit is that. So the ones of the image below go first, with their links."""
    image = shutil.copytree(dest, tmp_path / "image", symlinks=True)
    system = image / "usr/lib/systemd/system"
    (system / "suspend.target.wants/tgos-status.service").symlink_to("../tgos-status.service")                  # as up to 0.1.10

    def left():
        return {f.name for f in system.glob("*.service") if "Install" in unit_entries(f)} | {p.name for p in system.glob("*.wants/*")}
    assert left() == {"tgos-status.service", "tgos-status-after-sleep.service"}
    parts = subprocess.run(["bash", str(REPO / "lab/github/this-checkout.sh"), "parts", str(REPO)], capture_output=True, text=True, check=True, timeout=60).stdout.split("# --- 5.")[0].splitlines()
    subprocess.run(["bash", "-c", "\n".join(ln for ln in parts if ln.startswith("rm ")).replace("/usr/", f"{image}/usr/")], check=True, timeout=60)
    assert left() == set() and (system / "tgos-attest.service").is_file()


def test_no_placeholders_left(dest):
    for p in dest.rglob("*"):
        if p.is_file() and not p.is_symlink():
            text = p.read_text(errors="replace")
            for ph in ("@LIBEXECDIR@", "@TGOS_BIN@", "@PYTHON@", "@TGOS_PYTHONPATH@", "@MODULE@"):
                assert ph not in text, (p, ph)


def test_units(dest):
    for unit, cmd in (("tgos-status.service", "status --output /run/tgos/status.json"),
                      ("tgos-attest.service", "attest --config /etc/tgos/attestation.conf")):
        cp = configparser.ConfigParser(strict=False, interpolation=None)
        cp.optionxform = str
        cp.read(dest / "usr/lib/systemd/system" / unit)
        svc = cp["Service"]
        assert svc["Type"] == "oneshot"
        assert svc["ExecStart"] == f"/usr/libexec/tgos/tgos-dashboard-helper {cmd}"
        assert svc["RuntimeDirectory"] == "tgos" and svc["RuntimeDirectoryMode"] == "0755"
        assert svc["NoNewPrivileges"] == "yes" and svc["ProtectSystem"] == "strict"
        assert svc["DeviceAllow"] == "/dev/tpmrm0 rw"
    status = (dest / "usr/lib/systemd/system/tgos-status.service").read_text()
    assert "PrivateNetwork=yes" in status and "WantedBy=multi-user.target" in status
    attest_lines = (dest / "usr/lib/systemd/system/tgos-attest.service").read_text().splitlines()
    assert "[Install]" not in attest_lines                                          # on demand only


def unit_entries(path: Path) -> dict[str, dict[str, list[str]]]:
    """A systemd unit file as {section: {key: [every value, in order]}}; comments and blank lines skipped."""
    out: dict[str, dict[str, list[str]]] = {}
    section: dict[str, list[str]] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = out.setdefault(line[1:-1], {})
            continue
        key, _, value = line.partition("=")
        section.setdefault(key.strip(), []).append(value.strip())
    return out


def test_the_boot_snapshot_waits_for_the_splash_without_depending_on_plymouth(dest):
    """Review DV-R07: plymouthd starts in the initrd, before Protected Gaming Mode drops CAP_SYS_RAWIO, and holds it until
    the splash ends, so PM-2 rightly fails while it runs: the boot snapshot is ordered after the units that end the splash
    (plymouth-quit.service) and that wait until plymouthd closes its connections (plymouth-quit-wait.service). The process
    itself ends a little later, and the helper waits for that (test_dashboard_helper.py; E-064). Ordering ONLY: a
    requirement on a plymouth unit would fail or pull in plymouth where it is absent. And no Before=: a unit that the end
    of the splash waits for must never wait for the snapshot (only multi-user.target does, by default, and it waits for
    both plymouth units anyway). Unit ordering in the TGOS image, and live boots with, without and with a disabled
    plymouth: evidence/fixes/round4b/protocol/dvr07_image_checks.txt, dvr07_live.txt."""
    unit = unit_entries(dest / "usr/lib/systemd/system/tgos-status.service")
    after = " ".join(unit["Unit"].get("After", [])).split()
    assert {"plymouth-quit.service", "plymouth-quit-wait.service", "local-fs.target", "tpm2.target"} <= set(after)
    for key in ("Wants", "Requires", "Requisite", "BindsTo", "PartOf", "Upholds", "Before", "Conflicts", "OnFailure",
                "OnSuccess", "PropagatesStopTo", "StopPropagatedFrom", "JoinsNamespaceOf"):
        assert key not in unit["Unit"], key
    assert unit["Unit"].get("DefaultDependencies", ["yes"]) == ["yes"]
    assert unit["Service"]["Type"] == ["oneshot"] and unit["Install"]["WantedBy"][0].split()[0] == "multi-user.target"
    attest = unit_entries(dest / "usr/lib/systemd/system/tgos-attest.service")
    assert not any("plymouth" in v for vals in attest["Unit"].values() for v in vals)   # on demand, after login


def test_the_helpers_own_wait_fits_into_the_time_limit_of_the_unit(dest):
    """A unit that is stopped at its time limit leaves no snapshot at all. The measurement itself needs time too."""
    from tgos.dashboard import helper
    limit, = unit_entries(dest / "usr/lib/systemd/system/tgos-status.service")["Service"]["TimeoutStartSec"]
    assert 0 < helper.WAIT_LIMIT <= int(limit) / 4


def test_polkit_actions(dest):
    """pkexec of tgos asks for an administrator and shows the command line (KI-99); the trigger that starts the two units is
    yes for the active local session only (D-073). No polkit rule: one for systemd's manage-units cannot see the job mode
    (KI-95; tests/test_audit2_dashboard.py evaluates the rules)."""
    root = ET.parse(dest / "usr/share/polkit-1/actions/org.tgos.dashboard.policy").getroot()
    acts = {a.get("id"): a for a in root.findall("action")}
    assert sorted(acts) == ["org.tgos.dashboard.run-tgos", "org.tgos.dashboard.trigger"]
    expect = {"org.tgos.dashboard.run-tgos": ({"allow_any": "auth_admin", "allow_inactive": "auth_admin",
                                               "allow_active": "auth_admin"}, "/usr/bin/tgos"),
              "org.tgos.dashboard.trigger": ({"allow_any": "no", "allow_inactive": "no", "allow_active": "yes"},
                                             "/usr/libexec/tgos/tgos-dashboard-trigger")}
    for aid, (defaults, path) in expect.items():
        assert {e.tag: e.text for e in acts[aid].find("defaults")} == defaults, aid
        assert {a.get("key"): a.text for a in acts[aid].findall("annotate")} == {"org.freedesktop.policykit.exec.path": path}
        assert "$(command_line)" in acts[aid].findtext("message"), aid
    assert not (dest / "usr/share/polkit-1/rules.d").exists()


def test_desktop_file(dest):
    path = dest / "usr/share/applications/org.tgos.Dashboard.desktop"
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(path)
    e = cp["Desktop Entry"]
    assert e["Type"] == "Application" and e["Exec"] == "tgos-dashboard" and e["Icon"] == "org.tgos.Dashboard"
    if shutil.which("desktop-file-validate"):
        out = subprocess.run(["desktop-file-validate", str(path)], capture_output=True, text=True)
        assert out.returncode == 0 and not out.stdout.strip(), out.stdout + out.stderr
    ET.parse(dest / "usr/share/icons/hicolor/scalable/apps/org.tgos.Dashboard.svg")


def test_the_warnings_have_a_name_of_their_own_in_the_desktops_settings(dest):
    """Plasma (6.8.4) keeps the switch for the pop-ups by the name of the .desktop file that a notice names, lists a .notifyrc file in its settings whatever its .desktop file says, and needs the .desktop file
    to know the notice's sender. The start menu shows none with NoDisplay."""
    from tgos.dashboard import notice
    path, listed = dest / f"usr/share/applications/{notice.WARNINGS}.desktop", dest / f"usr/share/knotifications6/{notice.WARNINGS}.notifyrc"
    files = []
    for p in (path, listed):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read(p)
        files.append(cp)
    entry, rc = files[0]["Desktop Entry"], files[1]["Global"]
    assert files[1].sections() == ["Global"]                              # an event would be a switch without effect: only programs with KNotification read those
    assert entry["NoDisplay"] == "true" and entry["Type"] == "Application" and entry["Exec"] == "tgos-dashboard"      # KService takes no file without Exec
    assert rc["DesktopEntry"] == notice.WARNINGS != "org.tgos.Dashboard" and rc["Name"] == entry["Name"] == "TGOS Warnings" and rc["IconName"] == entry["Icon"] == "org.tgos.Dashboard"
    if shutil.which("desktop-file-validate"):
        out = subprocess.run(["desktop-file-validate", str(path)], capture_output=True, text=True)
        assert out.returncode == 0 and not out.stdout.strip(), out.stdout + out.stderr


def test_launchers_run_the_real_code(dest):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    out = subprocess.run([str(dest / "usr/bin/tgos-dashboard"), "--dump-model", "--status-file",
                          str(FIX / "status-dash-fc45-protected-attested.json"), "--games", str(FIX / "games-fixture.yaml")],
                         capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["verdict"]["state"] == "met"
    out = subprocess.run([str(dest / "usr/libexec/tgos/tgos-dashboard-helper"), "--help"], capture_output=True,
                         text=True, env=env, timeout=60)
    assert out.returncode == 0 and "status" in out.stdout and "attest" in out.stdout
    # isolated mode: PYTHONPATH from the environment cannot redirect the helper to other code
    assert (dest / "usr/libexec/tgos/tgos-dashboard-helper").read_text().splitlines()[0] == f"#!{sys.executable} -I"


def test_gtk_front_end_compiles_and_imports_only_the_model_layer():
    """app.py needs GTK to import; at least make sure it is valid Python and renders nothing but the view-model."""
    src = (REPO / "src/tgos/dashboard/app.py").read_text()
    compile(src, "app.py", "exec")
    for forbidden in ("collectors", "policy.checks", "/sys/", "/proc/cmdline", "efivars"):
        assert forbidden not in src, forbidden          # the GUI never measures anything itself


def test_install_rejects_relative_paths(tmp_path):
    out = subprocess.run(["bash", str(PKG / "install.sh"), str(tmp_path)], capture_output=True, text=True,
                         env=dict(os.environ, LIBEXECDIR="usr/libexec"), timeout=60)
    assert out.returncode == 2 and "absolute" in out.stderr
