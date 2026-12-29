"""What trying TGOS 0.1.4 by hand found (DEVELOPMENT.md E-051): the ISO was installed and operated like a person would do it, with mouse and
keyboard. None of this was visible in the automatic tests, so each finding has a test here."""
from __future__ import annotations

import os
import stat
import subprocess
import tomllib
from pathlib import Path

import pytest

from tgos import bootentries as be
from tgos import mode as md
from tgos.policy.checks import REMEDIATION

from test_bootentries import regen, system  # noqa: F401
from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise
from test_installer import facts  # noqa: F401

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
MENU_SECONDS = getattr(be, "MENU_SECONDS", 5)               # 0.1.4 has none (this file also runs against old code, to prove that it finds the bugs)


# --- the boot menu was on screen for one second ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("style, seconds, expected", [
    ("menu", "1", str(MENU_SECONDS)),   # the image's own default
    ("menu", "60", "60"),                  # systemctl reboot --boot-loader-menu=60
    ("menu", "-1", "-1"), ("menu", "0", "0"), ("menu", "3", "3"), ("hidden", "1", "1"), ("", "", ""),
])
def test_the_menu_stays_long_enough_and_every_other_choice_stays(system, style, seconds, expected):  # noqa: F811
    """GRUB's `if [ ... -a ... ]` means the same in bash; only GRUB's `set name=value` is written differently there."""
    boot, _, _ = system
    regen(system)
    lines = (boot / "grub2" / "custom.cfg").read_text().splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith("if ") and "timeout" in line)
    part = lines[start:lines.index("fi", start) + 1]
    assert len(part) == 3 and part[1] == f"  set timeout={MENU_SECONDS}", part
    script = "\n".join([f"timeout_style={style}", f"timeout={seconds}", *part, 'echo "$timeout"']).replace("  set timeout=", "  timeout=")
    assert subprocess.run(["bash", "-c", script], capture_output=True, text=True).stdout.strip() == expected
    assert 4 <= MENU_SECONDS <= 10


# --- advice that sent people looking for a boot menu entry which does not exist ------------------------------------------------------------

def test_no_advice_names_a_boot_menu_entry_that_does_not_exist():
    _, checks, verdict = appraise(STOCK_ARGV + ["tgos.mode=general"])
    assert {"K-3", "K-4", "IO-1"} <= set(verdict["failing"])
    texts = list(REMEDIATION.values()) + [c.remediation for c in checks.values()]
    for t in texts:
        assert "'Protected Gaming Mode'" not in t, t          # TGOS titles: "TGOS (Bazzite-based) (ostree:0)" and "... - General (developer) mode"
    for i in ("K-3", "K-4", "IO-1"):
        assert "default start of TGOS" in checks[i].remediation, (i, checks[i].remediation)
    assert "Restart the computer" in checks["PM-1"].remediation
    assert appraise(STOCK_ARGV + PROTECTED)[1]["PM-1"].remediation == ""


def test_the_secure_boot_advice_does_not_lock_anybody_out():
    """Without the Universal Blue key the advice "enable Secure Boot" alone ends at GRUB's "bad shim signature"."""
    _, checks, _ = appraise(STOCK_ARGV + PROTECTED)
    assert checks["SB-1"].remediation == ""
    assert "ujust enroll-secure-boot-key first" in REMEDIATION["secureboot"]


def test_every_text_about_secure_boot_being_off_names_the_drivers_that_do_not_load(facts):  # noqa: F811
    """KI-554: without Secure Boot the kernel does not trust Universal Blue's key, and a protected start refuses every driver signed with it (E-923). General mode has no module.sig_enforce=1."""
    from test_switch_from_bazzite import sw
    from tgos.dashboard import simple
    page = lambda name: " ".join((REPO / "docs" / name).read_text(encoding="utf-8").split())  # noqa: E731
    for text, sentence in (
            (REMEDIATION["secureboot"], "Until Secure Boot is on, Protected Gaming Mode does not load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does."),
            (simple.SENTENCES[REMEDIATION["secureboot"]], "Until it's on, Protected Gaming Mode doesn't load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does."),
            (facts.OFF_INTRO, "until Secure Boot is on, it does not meet the anti-cheat requirements of games such as Fortnite, and some drivers, such as NVIDIA's, load only in General mode "
                              "(boot menu). Turn Secure Boot on in this order, or TGOS does not start:"),
            (sw.secure_boot_notes("SecureBoot disabled\n", None)[0], "Until then it also does not load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does."),
            (page("when-something-goes-wrong.md"), "Until Secure Boot is on, Protected Gaming Mode does not load some drivers, such as NVIDIA's and those of the Xbox wireless adapter "
                                                   "and some steering wheels. General mode does."),
            (page("install-and-recovery.md"), "Until Secure Boot is on, Protected Gaming Mode does not load the drivers that Universal Blue adds to the kernel, such as NVIDIA's, ")):
        assert sentence in text, sentence
    assert "module.sig_enforce=1" in PROTECTED and "module.sig_enforce=1" not in be.general_options(" ".join(PROTECTED), be.load_canonical())[0]


# --- `ujust tgos-status` ended with "error: recipe `tgos-status` failed with exit code 1" ---------------------------------------------------

@pytest.mark.parametrize("verdict, recipe", [(0, 0), (1, 0), (3, 0), (2, 2), (4, 4), (126, 126)])
def test_the_status_recipe_fails_only_if_the_command_failed(tmp_path, verdict, recipe):
    text = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8")
    body = text.split("\ntgos-status:\n", 1)[1].split("\n\n", 1)[0]
    script = tmp_path / "recipe"
    script.write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    fake = tmp_path / "bin" / "pkexec"
    fake.parent.mkdir()
    fake.write_text(f'#!/bin/sh\necho "$@"\nexit {verdict}\n')
    for f in (script, fake):
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    r = subprocess.run(["bash", str(script)], capture_output=True, text=True, env={**os.environ, "PATH": f"{fake.parent}:{os.environ['PATH']}"})
    assert r.returncode == recipe and r.stdout.strip() == "/usr/bin/tgos status", (r.returncode, r.stdout, r.stderr)


# --- `tgos mode status` said the same thing twice to a normal user --------------------------------------------------------------------------

def test_mode_status_tells_a_normal_user_once_what_to_do(tmp_path, monkeypatch, capsys):
    boot = tmp_path / "boot"
    (boot / "grub2").mkdir(parents=True)
    (boot / "loader" / "entries").mkdir(parents=True)
    monkeypatch.setattr(be, "readable_dir", lambda d: False)
    monkeypatch.setattr(md, "_read_cmdline", lambda p: "root=x tgos.mode=protected")
    assert md.main(["status", "--boot", str(boot), "--sysroot", str(tmp_path / "sysroot")]) == 0
    out = capsys.readouterr()
    assert out.out.count("sudo tgos mode status") == 1 and len(out.out.splitlines()) == 2 and "?" not in out.out, out.out
    assert out.err == ""


# --- on a German system the IOMMU lock was active but reported as broken, and the verdict was NOT MET ---------------------------------------

HARDENING = FILES / "usr/libexec/tgos/tgos-protected-hardening"


def _has_german() -> bool:
    r = subprocess.run(["bash", "-c", "exec 2>&1; echo x >/proc/sys/kernel/ostype"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "de_DE.UTF-8"})
    return "Keine Berechtigung" in r.stdout


@pytest.mark.skipif(not _has_german(), reason="no German messages on this machine (glibc-langpack-de)")
def test_the_self_test_understands_the_kernel_in_every_language():
    """Runs the script's own first lines and its own judgment around a write that the kernel refuses with EACCES, also for root."""
    src = HARDENING.read_text(encoding="utf-8")
    head = src[:src.index('mkdir -p -m 0755 "$STATE_DIR"')]
    start = src.index('case "$st_write" in')
    judge = src[start:src.index("esac", start) + 4]
    script = head + """
problems=()
err="$( { echo DMA >/proc/sys/kernel/ostype; } 2>&1 )" && exit 9
st_write="refused group=1 error=${err##*: }"
""" + judge + """
echo "$st_write / ${#problems[@]} problems"
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("LC_")} | {"LANG": "de_DE.UTF-8"}        # what /etc/locale.conf gives a service
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env)
    assert r.stdout.strip() == "refused group=1 error=Permission denied / 0 problems", (r.stdout, r.stderr)


def test_every_shell_script_of_the_image_sets_its_own_language():
    """Because each reads what other programs say. tgos-waydroid and tgos-ask-first-* read nothing and hand over to programs that say it themselves."""
    scripts = [p for p in sorted((FILES / "usr/libexec/tgos").iterdir())  # files only: a test run can leave a __pycache__ folder here
               if p.is_file() and p.name not in ("tgos-waydroid", "tgos-ask-first-bootc", "tgos-ask-first-rpm-ostree") and p.read_bytes().startswith((b"#!/usr/bin/bash", b"#!/bin/bash", b"#!/bin/sh"))]
    assert HARDENING in scripts
    for p in scripts:
        code = [line for line in p.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
        assert "export LC_ALL=C" in code[:3], p.name


# --- the installer had no screens for language, keyboard layout and time zone ----------------------------------------------------------------

def test_the_installer_asks_for_language_keyboard_and_time_zone(tmp_path):
    """Runs the script's own functions, so the generated file is exactly what bootc-image-builder gets."""
    src = (REPO / "lab/image-iso.sh").read_text(encoding="utf-8")
    part = src[src.index("write_cfg() {"):src.index("lab_password_hash() {")] + src[src.index("make_interactive_cfg() {"):src.index("make_unattended_cfg() {")]
    unattended = src[src.index("make_unattended_cfg() {"):src.index("make_qcow2_cfg() {")]
    assert 'enable_locale_screens "$UNATTENDED_CFG"' in unattended
    assert "\nlang de_DE.UTF-8\n" in (REPO / "image/installer/unattended-lab.ks.in").read_text(encoding="utf-8")      # the automatic installation is not English
    script = ('die() { echo "$1" >&2; exit 1; }\nset -eu\nKS="$1"; INTERACTIVE_CFG="$2/cfg.toml"; EVID="$2/ev"; mkdir -p "$EVID"\n' + part + "\nmake_interactive_cfg\n")
    ks = REPO / "image/installer"
    r = subprocess.run(["bash", "-c", script, "bash", str(ks), str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    cfg = tomllib.loads((tmp_path / "cfg.toml").read_text(encoding="utf-8"))["customizations"]["installer"]
    assert {m.rsplit(".", 1)[1] for m in cfg["modules"]["enable"]} == {"Localization", "Timezone"}
    for f in ("clock.ks", "shared-efi.ks", "protected-kargs.ks", "interactive.ks"):
        assert (ks / f).read_text(encoding="utf-8").strip() in cfg["kickstart"]["contents"], f
    assert (tmp_path / "ev" / "bib-config-interactive.toml").read_bytes() == (tmp_path / "cfg.toml").read_bytes()


def test_a_dead_linux_on_the_boot_partition_does_not_stop_the_installation_and_a_living_one_does(tmp_path):
    """E-062: the first installation on a real PC stopped because the EFI partition still held grub.cfg of a Linux that was gone. The kickstart section itself runs here, with
    stand-ins for blkid and ostree."""
    ks = (REPO / "image/installer/shared-efi.ks").read_text(encoding="utf-8")
    script = ks[ks.index("\nset -eu\n"):ks.index("\n%end")].replace("/mnt/sysimage", str(tmp_path / "sys"))
    assert ks.count("%pre-install --erroronfail") == 1
    fedora, b = tmp_path / "sys/boot/efi/EFI/fedora", tmp_path / "bin"
    fedora.mkdir(parents=True); b.mkdir()
    (b / "ostree").write_text('#!/bin/sh\necho "$@" >>"$LOG"\ncase "$*" in *" get "*) echo none;; esac\n')
    (b / "blkid").write_text('#!/bin/sh\n[ "$2" = "$LIVING" ] && echo /dev/sdx2\n')
    for f in b.iterdir():
        f.chmod(0o755)
    uuid = "d308be2a-9e6e-48f9-a852-ce281c53a2d1"

    def run(living=""):
        log = tmp_path / "log"; log.write_text("")
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={"PATH": f"{b}:/usr/bin:/bin", "LOG": str(log), "LIVING": living})
        return r, log.read_text()
    r, log = run()                                                                  # only Windows' files: nothing to say about another Linux
    assert r.returncode == 0 and "config --repo=" in log and "set sysroot.bootloader none" in log and "no longer on this PC" not in r.stdout
    (fedora / "bootuuid.cfg").write_text(f'set BOOT_UUID="{uuid}"\n')
    r, log = run()
    assert r.returncode == 0 and f"no longer on this PC ({uuid})" in r.stdout and "set sysroot.bootloader none" in log
    r, log = run(living=uuid)
    assert r.returncode == 1 and "another Linux on this PC (/dev/sdx2)" in r.stdout and log == ""      # stopped before anything was changed


@pytest.mark.parametrize("free_kb, there, there_kb, goes_on", [
    (3 * 1024, "", 0, False), (30 * 1024 - 1, "", 0, False), (30 * 1024, "", 0, True), (62 * 1024, "", 0, True),
    (17 * 1024, "grubx64.efi", 14 * 1024, True), (17 * 1024, "fwupdx64.efi", 14 * 1024, False)])
def test_a_boot_partition_without_room_stops_the_installation_before_it_is_touched(free_kb, there, there_kb, goes_on, tmp_path):
    """Edge case 3.2 of the list for 1.0: bootupd copies TGOS's boot files at the very end and does not look whether they fit. Files of an earlier TGOS are written over, so their room counts; others stay."""
    ks = (REPO / "image/installer/shared-efi.ks").read_text(encoding="utf-8")
    script = ks[ks.index("\nset -eu\n"):ks.index("\n%end")].replace("/mnt/sysimage", str(tmp_path / "sys"))
    efi, b = tmp_path / "sys/boot/efi/EFI", tmp_path / "bin"
    (efi / "Microsoft/Boot").mkdir(parents=True); b.mkdir()
    if there:
        (efi / "fedora").mkdir()
        (efi / "fedora" / there).write_bytes(b"\1" * (there_kb * 1024))
    for name, text in {"ostree": 'echo "$@" >>"$LOG"', "mountpoint": "exit 0", "df": f"echo Avail; echo {free_kb}"}.items():
        (b / name).write_text(f"#!/bin/sh\n{text}\n")
        (b / name).chmod(0o755)
    log = tmp_path / "log"; log.write_text("")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={"PATH": f"{b}:/usr/bin:/bin", "LOG": str(log)})
    assert (r.returncode == 0) is goes_on and bool(log.read_text()) is goes_on, r.stdout + r.stderr
    assert (f"has only {free_kb // 1024} MB free" in r.stdout) is not goes_on
    # A PC that was just let in has room for the first update too, which asks for the boot files and 1 MB more.
    assert "(( boot_mb > 0 && 2 * boot_mb + 2 <= needs_mb ))" in (REPO / "lab/image-iso.sh").read_text(encoding="utf-8")


def _rest(screen: int) -> bytes:
    try:
        return os.read(screen, 4096)
    except OSError:                                         # a terminal that nobody writes to anymore ends with an error
        return b""


@pytest.mark.parametrize("news, mounted, free_kb, left_kb, goes_on", [
    ("Updates available: EFI", 0, 2 * 1024, 0, False), ("Updates available: BIOS EFI", 0, 3 * 1024 + 512, 0, False), ("Updates available: EFI", 0, 4 * 1024 + 64, 0, True),
    ("Updates available: EFI", 0, 0, 5 * 1024, True),                              # bootupd removes the half copy of an update that did not fit before it writes the next one
    ("Updates available: EFI", 0, 0, 2 * 1024, False),
    ("", 0, 0, 0, True), ("Updates available: BIOS", 0, 0, 0, True), ("Updates available: EFI", 1, 0, 0, True)],
    ids=["no-room", "a-little-short", "just-room", "half-a-copy", "half-a-copy-and-no-room", "nothing-new", "only-for-bios", "not-mounted"])
def test_a_new_boot_loader_is_written_only_when_it_fits(news, mounted, free_kb, left_kb, goes_on, tmp_path):
    """KI-230: bootupd writes a whole copy beside the old one and leaves it there when the partition is full. The new files here take 3 MB, one of them under two names."""
    helper, b = REPO / "image/files/usr/libexec/tgos/tgos-boot-loader-room", tmp_path / "bin"
    esp, new = tmp_path / "esp/EFI", tmp_path / "new/shim/EFI/fedora"
    for d in (b, esp / "fedora", new):
        d.mkdir(parents=True)
    (new / "shim.efi").write_bytes(b"\1" * 1024 * 1024)
    os.link(new / "shim.efi", new / "shimx64.efi")
    (new / "grubx64.efi").write_bytes(b"\1" * 1024 * 1024)
    if left_kb:
        (esp / ".btmp.fedora").mkdir()
        (esp / ".btmp.fedora/grubx64.efi").write_bytes(b"\1" * (left_kb * 1024))
    for name, text in {"bootupctl": f"echo '{news}' | grep . || true", "mountpoint": f"exit {mounted}", "df": f"echo Avail; echo {free_kb}"}.items():
        (b / name).write_text(f"#!/bin/sh\n{text}\n")
        (b / name).chmod(0o755)
    r = subprocess.run([helper, esp.parent, tmp_path / "new"], capture_output=True, text=True, env={"PATH": f"{b}:/usr/bin:/bin"})
    assert r.stderr == "" and r.returncode == (0 if goes_on else 1)
    assert r.stdout == "" if goes_on else r.stdout.startswith("<4>The boot loader on the EFI partition was not updated: ") and f": {(free_kb + left_kb) // 1024} MB are free" in r.stdout
    assert sorted(f.name for f in esp.iterdir()) == ([".btmp.fedora"] if left_kb and goes_on else []) + ["fedora"]           # nothing is left behind when nothing will be written
    if not goes_on:                                         # by hand, as the first part of the command for an old boot menu (D-499)
        (screen, there), out = os.openpty(), b""
        r = subprocess.run([helper, esp.parent, tmp_path / "new"], stdout=there, env={"PATH": f"{b}:/usr/bin:/bin"})
        os.close(there)
        while (text := _rest(screen)):
            out += text
        assert r.returncode == 1 and out.startswith(b"The new boot loader doesn't fit on the EFI partition: ") and b"Nothing was changed. With more room, run the same command again." in out
    unit = (REPO / "image/files/usr/lib/systemd/system/bootloader-update.service.d/20-tgos-room.conf").read_text()
    assert "\n[Service]\nExecCondition=/usr/libexec/tgos/tgos-boot-loader-room\n" in unit
