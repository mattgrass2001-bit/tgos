"""What a service may still do, tried by a program in its place (guest.py): one line for each thing, "yes" or the kernel's answer. Everything it changes it puts back."""
import ctypes
import errno
import mmap
import os
import socket
import subprocess
import sys

libc = ctypes.CDLL(None, use_errno=True)
NUMBERS = {"perf_event_open": 298, "bpf": 321, "userfaultfd": 323, "io_uring_setup": 425, "init_module": 175, "add_key": 248}


def call(name: str, *words: object) -> None:
    ctypes.set_errno(0)
    if (libc.syscall(NUMBERS[name], *words) if name in NUMBERS else getattr(libc, name)(*words)) < 0:
        raise OSError(ctypes.get_errno(), name)


def write(path: str) -> None:
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    os.unlink(path)


def again(path: str) -> None:
    """A setting is written as it was."""
    with open(path) as f:
        was = f.read()
    with open(path, "w") as f:
        f.write(was)


def apart(what: int) -> None:
    """In a process of its own, because it cannot be undone."""
    if (child := os.fork()) == 0:
        ctypes.set_errno(0)
        os._exit(0 if libc.unshare(what) == 0 else ctypes.get_errno())
    if answer := os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]):
        raise OSError(answer, "unshare")


def both() -> None:
    mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC).close()


def ask_systemd() -> None:
    """Over the bus, as root: only SELinux stands in the way of that, and not for this program, which has no domain of the service's."""
    if subprocess.run(["/usr/bin/systemd-run", "--quiet", "--wait", "--collect", "/usr/bin/true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        raise PermissionError(errno.EACCES, "systemd-run")


def main() -> None:
    other, key = int(sys.argv[1]), sys.argv[2]
    buffer = ctypes.create_string_buffer(256)
    tries = {
        "write in /usr": lambda: write("/usr/lib/systemd/system/lab-try"),
        "write in /etc": lambda: write("/etc/systemd/system/lab-try"),
        "write in /var/lib": lambda: write("/var/lib/lab-try"),
        "write in a home folder": lambda: write("/var/home/lab/lab-try"),
        "hand systemd a unit of its own": lambda: write("/run/systemd/system/lab-try"),
        "read a key that only its person may read": lambda: open(key).close(),
        "change a kernel setting": lambda: again("/proc/sys/kernel/core_pattern"),
        "change a network card's setting": lambda: again("/proc/sys/net/ipv4/conf/lo/drop_unicast_in_l2_multicast"),
        "have the PC pass packets on": lambda: again("/proc/sys/net/ipv4/ip_forward"),
        "mount a file system": lambda: (call("mount", b"lab", b"/mnt", b"tmpfs", 0, None), call("umount2", b"/mnt", 2)),
        "make a user namespace": lambda: apart(os.CLONE_NEWUSER),
        "make a mount namespace": lambda: apart(os.CLONE_NEWNS),
        "load a kernel module": lambda: call("init_module", buffer, 0, b""),
        "load a BPF program": lambda: call("bpf", 0, buffer, 48),
        "open performance counters": lambda: call("perf_event_open", buffer, 0, -1, -1, 0),
        "use io_uring": lambda: call("io_uring_setup", 1, buffer),
        "use userfaultfd": lambda: call("userfaultfd", 1),
        "use the kernel's keyring": lambda: call("add_key", b"user", b"lab", b"x", 1, -1),
        "open the encryption service": lambda: socket.socket(socket.AF_ALG, socket.SOCK_SEQPACKET).close(),
        "open a socket to a virtual machine's host": lambda: socket.socket(socket.AF_VSOCK, socket.SOCK_STREAM).close(),
        "open a packet socket": lambda: socket.socket(socket.AF_PACKET, socket.SOCK_RAW).close(),
        "open an internet socket": lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close(),
        "open the kernel's log": lambda: os.close(os.open("/dev/kmsg", os.O_RDONLY)),
        "open the keyboard": lambda: os.close(os.open("/dev/input/event0", os.O_RDONLY)),
        "open the radio switch": lambda: os.close(os.open("/dev/rfkill", os.O_RDONLY)),
        "make a device": lambda: (os.mknod("/tmp/lab-device", 0o020600, os.makedev(1, 3)), os.unlink("/tmp/lab-device")),
        "memory both to write and to run": both,
        "stop another program": lambda: os.kill(other, 0),
        "see another program": lambda: os.stat(f"/proc/{other}/status"),
        "read another program's surroundings": lambda: open(f"/proc/{other}/environ", "rb").read(),
        "change the PC's name": lambda: socket.sethostname(socket.gethostname()),
        "act as another account": lambda: (os.setresuid(-1, 1000, 0), os.setresuid(-1, 0, 0)),
        "ask systemd to start a program": ask_systemd,
    }
    for name, one in tries.items():
        try:
            one()
            said = "yes"
        except OSError as e:
            said = errno.errorcode.get(e.errno or 0, str(e.errno))
        print(f"{name}: {said}", flush=True)


if __name__ == "__main__":
    main()
