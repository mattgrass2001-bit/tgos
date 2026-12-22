#!/usr/bin/env python3
"""Type the disk's password on other keyboards, with special characters in it (the owner's edge case 5.3).

  sudo python3 keyboard_prompt.py KERNEL INITRAMFS [CASE ...]

VIRTUAL: QEMU without KVM starts TGOS's own kernel and initramfs with a small LUKS disk made here, a screen and a PS/2 keyboard. The
installer writes the keyboard as vconsole.keymap= into the kernel's parameters (seen in evidence/M5/: `de-nodeadkeys`), and the same is done here.
The disk gets 30 minutes to appear instead of 90 s, because a busy machine without KVM needs them. Keys are pressed by their place on the
keyboard, as a person does. The last case is the control: the keys of a German keyboard with the American layout, where the password must be
refused, and then the right keys. There is no TGOS on the disk: what is shown is that the prompt takes the password and that the file system
behind it is mounted. Needs qemu-system-x86_64, qemu-utils, cryptsetup and e2fsprogs. Writes only into new folders in /tmp.
"""
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = "11111111-2222-4333-8444-555555555555"
S, G = "shift", "alt_r"                                     # AltGr
GERMAN = ("Zy#ä?@€x", [(S, "y"), ("z",), ("backslash",), ("apostrophe",), (S, "minus"), (G, "q"), (G, "e"), ("x",)])
FRENCH = ("aZ!é@m", [("q",), (S, "w"), ("slash",), ("2",), (G, "0"), ("semicolon",)])
AMERICAN = ("Zy#?@x", [(S, "z"), ("y",), (S, "3"), (S, "slash"), (S, "2"), ("x",)])
CASES = {                                                   # name: (vconsole.keymap, password and keys, Plymouth's screen?, keys that are wrong before)
    "us": ("us", AMERICAN, True, []), "us-text": ("us", AMERICAN, False, []),
    "de": ("de-nodeadkeys", GERMAN, True, []), "de-text": ("de-nodeadkeys", GERMAN, False, []),
    "fr": ("fr", FRENCH, True, []), "fr-text": ("fr", FRENCH, False, []),
    "control": ("us", AMERICAN, True, [(S, "y"), ("z",), ("backslash",), (S, "minus"), (G, "q"), ("x",)]),
}


def sh(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


def prompt(name, kernel, initramfs):
    keymap, (password, keys), plymouth, wrong = CASES[name]
    d = Path(tempfile.mkdtemp(prefix=f"keyboard-{name}-"))
    for x in ("proc", "sys", "dev", "run", "etc", "usr", "var", "tmp"):
        (d / "in" / x).mkdir(parents=True)
    (d / "pass").write_text(password)
    sh("mke2fs", "-q", "-t", "ext4", "-U", ROOT, "-d", d / "in", d / "inner.img", "64M")
    sh("qemu-img", "convert", "-f", "raw", "-O", "luks", "--object", f"secret,id=s,file={d}/pass,format=raw", "-o", "key-secret=s,iter-time=10",
       d / "inner.img", d / "luks.img")
    luks = sh("cryptsetup", "luksUUID", d / "luks.img").strip()
    pc = subprocess.Popen([
        "qemu-system-x86_64", "-M", "q35", "-cpu", "max", "-m", "3G", "-accel", "tcg", "-vga", "std", "-display", "none", "-no-reboot", "-net", "none",
        "-kernel", kernel, "-initrd", initramfs, "-append",
        f"rd.luks.uuid=luks-{luks} root=UUID={ROOT} rw vconsole.keymap={keymap} systemd.default_device_timeout_sec=1800 systemd.log_target=kmsg printk.devkmsg=on systemd.show_status=1 "
        + ("console=tty0 console=ttyS0 plymouth.ignore-serial-consoles rhgb" if plymouth else "console=ttyS0 console=tty0 plymouth.enable=0"),
        "-drive", f"if=virtio,format=raw,file={d}/luks.img", "-chardev", f"socket,id=s,path={d}/serial,server=on,wait=off,logfile={d}/serial.log",
        "-serial", "chardev:s", "-qmp", f"unix:{d}/qmp,server=on,wait=off"])
    try:
        time.sleep(2)
        port = socket.socket(socket.AF_UNIX)
        port.connect(str(d / "qmp"))
        serial = socket.socket(socket.AF_UNIX)
        serial.connect(str(d / "serial"))
        serial.setblocking(False)
        lines = port.makefile("rw")
        lines.readline()

        def qmp(what, **how):
            lines.write(json.dumps({"execute": what, "arguments": how}) + "\n")
            lines.flush()
            while True:
                said = json.loads(lines.readline())
                if "return" in said or "error" in said:
                    assert "error" not in said, said
                    return

        def wait(what, limit):
            until = time.time() + limit
            while pc.poll() is None and time.time() < until:
                try:
                    serial.recv(65536)
                except BlockingIOError:
                    pass
                if re.search(what, (d / "serial.log").read_text(errors="replace")):
                    return True
                time.sleep(1)
            return False

        qmp("qmp_capabilities")
        asks = r"Started systemd-ask-password-plymouth\.service" if plymouth else r"Started systemd-ask-password-console\.service"
        assert wait(r"Starting systemd-cryptsetup@", 1800), f"the disk is not opened, see {d}/serial.log"
        # Plymouth takes the console at that moment, and now and then the message about its prompt is lost. Two minutes are enough for the prompt.
        assert wait(asks, 120) or plymouth, f"no prompt, see {d}/serial.log"

        def type_it(which, picture):
            time.sleep(20)
            for key in which:
                qmp("send-key", keys=[{"type": "qcode", "data": k} for k in key], **{"hold-time": 150})
                time.sleep(1)
            time.sleep(2)
            qmp("screendump", filename=str(d / picture))
            qmp("send-key", keys=[{"type": "qcode", "data": "ret"}])

        def mounted(limit):
            """Without Plymouth systemd's messages say so. Plymouth stops the kernel's messages on the console once a password was typed; there
            is no TGOS behind the password, so dracut's emergency shell opens on the serial port, and that is asked."""
            if not plymouth:
                return wait(r"Mounted sysroot\.mount", limit)
            if not wait(r"Press Enter for system maintenance", limit):
                return False
            serial.sendall(b"\r")
            time.sleep(10)
            serial.sendall(b"echo root=$(findmnt -no SOURCE,FSTYPE /sysroot)=\r")
            return wait(r"root=/dev/mapper/luks-\S+ ext4=", 60)

        refused = True
        if wrong:
            type_it(wrong, "wrong.ppm")
            refused = not mounted(300)
        type_it(keys, "typed.ppm")
        opened = mounted(300)
        print(f"{name:8} vconsole.keymap={keymap:14} {'Plymouth' if plymouth else 'text':8} {password!r}: "
              + ("" if not wrong else "refused with the keys of another keyboard, then " if refused else "TAKEN WITH THE WRONG KEYS, then ")
              + ("taken, and the file system behind it is mounted" if opened else "NOT TAKEN") + f" ({d})", flush=True)
        return opened and refused
    finally:
        pc.kill()
        pc.wait()


good = [prompt(name, sys.argv[1], sys.argv[2]) for name in sys.argv[3:] or CASES]
print(f"{sum(good)} of {len(good)} as expected")
sys.exit(not all(good))
