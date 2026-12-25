#!/usr/bin/python3
"""The picture of the start on the base's own kernel and Plymouth, in a small VM without KVM: python3 run.py BASE WORK scene|letters|words|speed|crash|killed|emergency look|base [WIDTH HEIGHT]

BASE is the unpacked base image (tools/unpack-base.py), WORK an empty folder for the initramfs and the pictures. Needs root, qemu-system-x86_64, cpio and zstd.
The initramfs is the base's, with fewer drivers and with init.sh in the place of systemd: no disk, no systemd, no TPM. "look" lays packaging/look over it as the
image build does; "base" leaves the base's own picture. A whole start is shown by the lab case the-picture-of-the-start.
  scene    pictures of the start, the question, Caps Lock, a message, switching off, an update of the firmware
  letters  6, 19 and 24 letters in the field
  words    short questions and other letters: which of them stand on the screen
  crash    a whole initrd of the base with its systemd: an encrypted disk's question stands, plymouthd gets a SIGSEGV, the password is typed at what comes then (the serial line is in WORK/crash-.../said.txt)
  killed   the same with a SIGKILL, as for want of memory
  emergency  an emergency shell comes while the question stands, and plymouthd crashes when it is told to end: the shell has to stay
  speed    how much of a processor plymouthd takes while the picture stands and until it stands (three times)
"""
import json
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOOK = HERE.parents[2] / "packaging/look"
QUESTION = "Please enter passphrase for disk Samsung SSD 990 PRO 2TB (luks-5f1c2a7e-0b1d-4a53-9d0e-2a7c1e1d3f55):"
DRIVERS = "drivers/gpu/drm/virtio", "drivers/gpu/drm/tiny", "drivers/gpu/drm/clients", "drivers/video", "drivers/virtio", "drivers/input", "drivers/md", "drivers/block", "crypto", "arch"


def archive(data: bytes, at: int, out: Path) -> int:
    """Unpacks one cpio archive (newc) and says where it ends."""
    same = {}
    while at < len(data):
        if data[at] == 0:
            at += 1
            continue
        if data[at:at + 6] not in (b"070701", b"070702"):
            break
        head = [int(data[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        name = data[at + 110:at + 110 + head[11] - 1].decode()
        start = (at + 110 + head[11] + 3) & ~3
        body, at, path = data[start:start + head[6]], (start + head[6] + 3) & ~3, out / name
        if name == "TRAILER!!!":
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if stat.S_ISREG(head[1]) and head[4] > 1:                  # one file with several names: only the last one brings what is in it
            names = same.setdefault(head[0], [])
            names.append(path)
            for other in names[:-1] if body else ():
                other.write_bytes(body)
        if stat.S_ISDIR(head[1]):
            path.mkdir(exist_ok=True)
        elif stat.S_ISLNK(head[1]):
            path.unlink(missing_ok=True)
            path.symlink_to(body.decode())
        elif stat.S_ISREG(head[1]):
            path.write_bytes(body)
            path.chmod(stat.S_IMODE(head[1]))
    return at


CRASH = """[Unit]
DefaultDependencies=no
After=plymouth-start.service
[Service]
StandardOutput=file:/dev/ttyS0
ExecStart=/usr/bin/bash /tg-crash.sh
"""
SAYS = 'echo "@@AFTER: $(for u in plymouth-start.service systemd-ask-password-console.path systemd-ask-password-console.service emergency.service; do echo "$u $(systemctl is-active $u);"; done | tr "\\n" " ")"\n'
QUESTION_STANDS = """until compgen -G "/run/systemd/ask-password/ask.*" >/dev/null; do sleep 1; done
until [ -e /dev/dri/card0 ]; do sleep 1; done
sleep 12; echo "@@THE QUESTION STANDS"; sleep 3
"""
FAULTS = {
    "crash": QUESTION_STANDS + "kill -SEGV $(cat /run/plymouth/pid); sleep 8\n" + SAYS,
    "killed": QUESTION_STANDS + "kill -KILL $(cat /run/plymouth/pid); sleep 8\n" + SAYS,
    # the emergency shell comes, and plymouthd crashes when that shell's service tells it to end
    "emergency": QUESTION_STANDS + """echo 'kill -SEGV $(cat /run/plymouth/pid); sleep 2' >/tg-quit.sh
mkdir -p /run/systemd/system/emergency.service.d
printf '[Service]\\nExecStartPre=\\nExecStartPre=-/usr/bin/bash /tg-quit.sh\\n' >/run/systemd/system/emergency.service.d/tg.conf
systemctl daemon-reload; systemctl --no-block start emergency.service; sleep 15
""" + SAYS}


def initramfs(base: Path, work: Path, look: bool, fault="") -> tuple[Path, Path]:
    modules, = (p for p in (base / "usr/lib/modules").iterdir() if (p / "initramfs.img").is_file())
    name = ("look" if look else "base") + (f"-{fault}" if fault else "")
    root, image = work / f"root-{name}", work / f"{name}.img"
    if image.exists():
        return modules / "vmlinuz", image
    data = (modules / "initramfs.img").read_bytes()
    root.mkdir()
    end = archive(data, 0, root)
    if end < len(data):
        archive(subprocess.run(["zstd", "-dc"], input=data[end:], capture_output=True, check=False).stdout, 0, root)
    drivers = root / "usr/lib/modules" / modules.name / "kernel"
    keep = work / "keep"
    for part in DRIVERS:
        if (drivers / part).is_dir():
            shutil.copytree(drivers / part, keep / part, dirs_exist_ok=True)
    (keep / "drivers/gpu/drm").mkdir(parents=True, exist_ok=True)
    for module in (drivers / "drivers/gpu/drm").glob("*.ko*"):
        shutil.copy2(module, keep / "drivers/gpu/drm")
    shutil.rmtree(drivers)
    keep.rename(drivers)
    shutil.rmtree(root / "usr/lib/firmware", ignore_errors=True)
    shutil.copy2(HERE / "init.sh", root / "tginit")
    (root / "tginit").chmod(0o755)
    if look:
        theme, font = root / "usr/share/plymouth/themes/tgos", "usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf"
        shutil.copytree(LOOK / "files/usr/lib/systemd/system", root / "usr/lib/systemd/system", dirs_exist_ok=True)
        (root / "usr/libexec/tgos").mkdir(parents=True, exist_ok=True)
        shutil.copy2(LOOK / "files/usr/libexec/tgos/text-question", root / "usr/libexec/tgos/text-question")
        shutil.copytree(LOOK / "files/usr/share/plymouth/themes/tgos", theme)
        subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/boot.py", theme], check=True)
        settings = root / "usr/share/plymouth/plymouthd.defaults"
        settings.write_text(re.sub(r"(?m)^Theme=.*", "Theme=tgos", settings.read_text()))
        (root / font).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / font, root / font)
        (root / "usr/share/fonts/Plymouth.ttf").unlink()
        (root / "usr/share/fonts/Plymouth.ttf").symlink_to(f"/{font}")
    if fault:
        units = root / "usr/lib/systemd/system"
        (root / "tg-crash.sh").write_text(FAULTS[fault] + 'until compgen -G "/dev/mapper/luks-*" >/dev/null; do sleep 1; done; echo "@@OPEN"\n')
        (units / "tg-crash.service").write_text(CRASH)
        (units / "sysinit.target.wants").mkdir(exist_ok=True)
        (units / "sysinit.target.wants/tg-crash.service").symlink_to("../tg-crash.service")
    names = subprocess.run(["find", ".", "-print0"], cwd=root, capture_output=True, check=True).stdout
    packed = subprocess.run(["cpio", "--null", "--quiet", "-H", "newc", "-o"], cwd=root, input=names, capture_output=True, check=True).stdout
    image.write_bytes(subprocess.run(["zstd", "-3", "-T0", "-q"], input=packed, capture_output=True, check=True).stdout)
    shutil.rmtree(root)
    return modules / "vmlinuz", image


class VM:
    def __init__(self, kernel, image, folder, width, height):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("qmp", "serial"):
            (folder / name).unlink(missing_ok=True)
        self.program = subprocess.Popen(["qemu-system-x86_64", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "2500", "-kernel", kernel, "-initrd", image, "-append",
                                         "console=tty0 rhgb quiet plymouth.ignore-serial-consoles rdinit=/tginit loglevel=3 vt.global_cursor_default=0", "-display", "none", "-vga", "none",
                                         "-device", f"virtio-vga,xres={width},yres={height},edid=on", "-qmp", f"unix:{folder}/qmp,server,nowait", "-serial", f"unix:{folder}/serial,server,nowait",
                                         "-no-reboot"])
        while not ((folder / "qmp").exists() and (folder / "serial").exists()):
            time.sleep(.1)
        self.serial, self.said = socket.socket(socket.AF_UNIX), b""
        self.serial.connect(str(folder / "serial"))
        control = socket.socket(socket.AF_UNIX)
        control.connect(str(folder / "qmp"))
        self.control = control.makefile("rw")
        self.control.readline()
        self.qmp("qmp_capabilities")
        self.until(b"@@READY", 200)

    def qmp(self, command, **arguments):
        self.control.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
        self.control.flush()
        while "return" not in (answer := json.loads(self.control.readline())):
            if "error" in answer:
                raise RuntimeError(answer)

    def until(self, mark, seconds=60):
        end = time.time() + seconds
        self.serial.settimeout(1)
        while mark not in self.said:
            if time.time() > end:
                raise TimeoutError(self.said[-3000:].decode(errors="replace"))
            try:
                self.said += self.serial.recv(65536)
            except socket.timeout:
                pass
        out, self.said = self.said.split(mark, 1)
        return out.decode(errors="replace")

    def sh(self, line):
        self.serial.sendall(line.encode() + b"\n")
        return self.until(b"@@DONE")

    def shot(self, name):
        self.qmp("screendump", filename=str(self.folder / f"{name}.png"), format="png")

    def key(self, *names):
        for name in names:
            self.qmp("send-key", keys=[{"type": "qcode", "data": name}])
            time.sleep(.05)

    def begin(self, mode="boot"):
        self.sh(f"plymouthd --mode={mode} --pid-file=/run/plymouth/pid --attach-to-session; plymouth show-splash")

    def ask(self, words=QUESTION):
        self.sh(f'(plymouth ask-for-password --prompt="{words}" --command="cat" >/dev/null &); sleep 2')

    def end(self):
        self.qmp("quit")
        self.program.wait(20)


def scene(vm):
    vm.begin()
    time.sleep(2.7)
    vm.shot("1-start")
    vm.ask()
    vm.key(*"abcdefg")
    time.sleep(1.5)
    vm.shot("2-question")
    vm.key("caps_lock")
    time.sleep(1)
    vm.shot("3-caps-lock")
    vm.key("caps_lock")
    vm.sh('plymouth display-message --text="Preparing System - Please wait, this may take a while"; sleep 1')
    vm.shot("4-a-message-beside-the-question")
    vm.key("ret")
    time.sleep(1.5)
    vm.shot("5-the-message-alone")
    vm.sh("plymouth quit; sleep 1")
    vm.begin("shutdown")
    time.sleep(2)
    vm.shot("6-switching-off")
    vm.sh("plymouth change-mode --firmware-upgrade; plymouth system-update --progress=40; sleep 1")
    vm.shot("7-firmware")
    vm.sh("plymouth change-mode --reboot; sleep 1")
    vm.shot("8-restarting-after-it")


def words(vm):
    for n, text in enumerate(("Please enter TPM2 PIN:", "Please enter LUKS2 token PIN:", "Please enter passphrase for disk data:", "Please enter passphrase for disk Größe データ (luks-5f1c2a7e-0b1d-4a53-9d0e-2a7c1e1d3f55):")):
        vm.begin()
        vm.ask(text)
        time.sleep(1)
        vm.shot(f"question-{n + 1}")
        vm.sh("plymouth quit; sleep 1")


def letters(vm):
    vm.begin()
    vm.ask()
    for more, name in ("abcdef", "6-letters"), ("ghijklmnopqrs", "19-letters"), ("tuvwx", "24-letters"):
        vm.key(*more)
        time.sleep(1.5)
        vm.shot(name)


def speed(vm):
    def now():
        said = vm.sh("read -r up _ </proc/uptime; set -- $(cat /proc/$(cat /run/plymouth/pid)/stat); echo \"at $up $((${14} + ${15})) ${24} \"")
        up, ticks, pages = re.findall(r"at ([\d.]+) (\d+) (\d+) ", said)[-1]
        return float(up), int(ticks) / 100, int(pages) * 4096 / 1e6
    for _ in range(3):
        vm.begin()
        time.sleep(3)
        first = now()
        time.sleep(6)
        second = now()
        print(f"{first[1]:.2f} s of the processor until it stands (3 s), then {100 * (second[1] - first[1]) / (second[0] - first[0]):.1f} % of one; {first[2]:.1f} MB of memory", flush=True)
        vm.sh("plymouth quit; sleep 1")


def crash(base, work, look, folder, size, fault):
    kernel, image = initramfs(base, work, look, fault)
    folder.mkdir(parents=True, exist_ok=True)
    disk, said = folder / "disk.img", folder / "said.txt"
    subprocess.run(["truncate", "-s", "64M", disk], check=True)
    subprocess.run(["cryptsetup", "luksFormat", "-q", "--type", "luks2", "--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000", disk, "-"], input=b"1357924680", check=True)
    uuid = subprocess.run(["cryptsetup", "luksUUID", disk], capture_output=True, text=True, check=True).stdout.strip()
    (folder / "qmp").unlink(missing_ok=True)
    said.write_text("")
    pc = subprocess.Popen(["qemu-system-x86_64", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "2500", "-kernel", kernel, "-initrd", image, "-append",
                           f"console=ttyS0 console=tty0 rhgb quiet plymouth.ignore-serial-consoles rd.luks.uuid=luks-{uuid} root=/dev/mapper/luks-{uuid} rootfstype=ext4 ro", "-display", "none", "-vga", "none",
                           "-device", f"virtio-vga,xres={size[0]},yres={size[1]},edid=on", "-drive", f"file={disk},if=virtio,format=raw", "-qmp", f"unix:{folder}/qmp,server,nowait", "-serial", f"file:{said}", "-no-reboot"])
    try:
        for mark, name, seconds in ("@@THE QUESTION STANDS", "1-the-question", 100), ("@@AFTER", "2-after-the-crash", 60), ("@@OPEN", "3-after-the-password", 30):
            end = time.time() + seconds
            while mark not in said.read_text(errors="replace") and time.time() < end:
                time.sleep(.5)
            control = socket.socket(socket.AF_UNIX)
            control.connect(str(folder / "qmp"))
            talk = control.makefile("rw")
            talk.readline()
            for command in {"execute": "qmp_capabilities"}, {"execute": "screendump", "arguments": {"filename": str(folder / f"{name}.png"), "format": "png"}}:
                talk.write(json.dumps(command) + "\n")
                talk.flush()
                talk.readline()
            time.sleep(1)
            for key in (*"1357924680", "ret") if name.startswith("2") else ():
                talk.write(json.dumps({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": key}]}}) + "\n")
                talk.flush()
                talk.readline()
                time.sleep(.2)
            talk.close()
            control.close()
        print("\n".join(line for line in said.read_text(errors="replace").splitlines() if "@@" in line))
    finally:
        pc.kill()


if __name__ == "__main__":
    BASE, WORK, WHOSE = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[4]
    SIZE = [int(x) for x in sys.argv[5:7]] or [1920, 1080]
    WORK.mkdir(parents=True, exist_ok=True)
    if sys.argv[3] in FAULTS:
        crash(BASE, WORK, WHOSE == "look", WORK / f"{sys.argv[3]}-{WHOSE}", SIZE, sys.argv[3])
        sys.exit()
    WHAT = {"scene": scene, "letters": letters, "words": words, "speed": speed}[sys.argv[3]]
    KERNEL, IMAGE = initramfs(BASE, WORK, {"look": True, "base": False}[WHOSE])
    pc = VM(KERNEL, IMAGE, WORK / f"{sys.argv[3]}-{WHOSE}-{SIZE[0]}x{SIZE[1]}", *SIZE)
    try:
        WHAT(pc)
    finally:
        pc.end()
