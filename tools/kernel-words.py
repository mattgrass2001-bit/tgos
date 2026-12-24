#!/usr/bin/env python3
"""Does the kernel of an unpacked base still write the lines that TGOS reads?

    python3 -I tools/kernel-words.py ROOT        ROOT: a folder that tools/unpack-base.py made

`tgos why`, the watcher and the crash report know a graphics card that stopped, a full memory, a wake-up and a reset by the kernel's own words. A new kernel can change them, and nothing would break:
TGOS would just stop naming that cause. The tests write these lines by hand, so they don't notice either. This looks for the kernel's own format texts in the files of the graphics drivers and in the
kernel itself. Nothing is started. NVIDIA's driver isn't looked at: it comes with the other base. Needs Python 3.14 or the program `zstd`.
Exit status: 0 all of them are there, 1 some are missing (each is named), 2 the files can't be read.
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tgos.policy import bootfiles  # noqa: E402

DRIVERS = "kernel/drivers/gpu/drm/"
# For each file: the texts as the source has them, %s and all. The ones by which TGOS knows a cause; it reads a few more that only add a detail.
WORDS = {
    DRIVERS + "amd/amdgpu/amdgpu.ko": (
        "evicting device resources failed", "ERROR: System is going to shutdown due to GPU SW CTF!", "ERROR: System is going to shutdown due to GPU HW CTF!",
        "ring %s timeout, but soft recovered", "ring %s timeout, signaled seq=%u, emitted seq=%u", "GPU %s begin!. Source:  %d", "device lost from bus!", "Ring %s reset succeeded", "Ring %s reset failed",
        "Successful %s IP block soft reset", "Failed %s IP block soft reset: %d", "Guilty job already signaled, skipping HW reset", "VRAM is lost due to GPU reset!", "GPU reset(%d) succeeded!",
        "GPU reset(%d) failed with error %d", "GPU reset end with ret = %d", "GPU Recovery Failed: %d", " Process %s pid %d thread %s pid %d", "Not enough memory for command submission!",
        "Failed to pin framebuffer: %pe", "page fault (src_id:%u ring:%u vmid:%u pasid:%u)", "resume of IP block <%s> failed %d", "amdgpu_device_ip_resume failed (%d).",
        "ring %s uses VM inv eng %u on hub %u", "DMCUB error - collecting diagnostic data"),
    DRIVERS + "i915/i915.ko": (
        "Failed to reset chip", "Failed to initialise HW following reset (%d)", "cancelling all in-flight rendering.", "Resetting chip for %s", "GPU HANG: ecode %d:%x:%08x", ", in %s [%d]", "context reset due to GPU hang", "Resetting %s for %s",
        "Failed to re-initialize GPU[%u], declaring it wedged!", "GT%u: Failed to initialize GPU, declaring it wedged!"),
    DRIVERS + "xe/xe.ko": (
        "Xe has declared device %s as wedged.", "Tile%u: GT%u: reset failed (%pe)", "Timedout job: seqno=%u", "Engine reset: engine_class=%s", "Engine memory CAT error", "Check job timeout: seqno=%u",
        "GT%u: reset started", "GT%u: reset done", " in %s [%d]", "Tile%u: GT%u: resume failed (%pe)", "Tile%u: GT%u: runtime resume failed (%pe)"),
    "vmlinuz": (
        "PM: suspend entry (%s)", "Freezing %s %s after %d.%03d seconds", "user space processes", "remaining freezable tasks", "PM: failed to %s%s: error %d", "PM: not prepared for power transition: code %d",
        "reboot: HARDWARE PROTECTION %s (%s)", "Temperature too high",
        "https://github.com/OpenGamingCollective/linux/issues",            # where the QR code of the crash screen leads: docs/when-something-goes-wrong.md says so (KI-565)
        "device wedged, %s", "needs recovery", "flip_done timed out", "%s: Killed process %d (%s) total-vm:%lukB, anon-rss:%lukB, file-rss:%lukB, shmem-rss:%lukB, UID:%u", "oom-kill:constraint=%s",
        "PM: suspend exit", "Previous system reset reason [0x%08x]: %s", "thermal pin BP_THERMTRIP_L was tripped", "internal CPU thermal limit was tripped",
        "an uncorrected error caused a data fabric sync flood event", "a parity error occurred", "hardware watchdog timer expired", "power button was pressed for 4 seconds",
        "Memory cgroup out of memory", ",oom_memcg=", ",task_memcg=", ",task=%s,pid=%d,uid=%d", "Kernel panic - not syncing: ", "BUG: kernel NULL pointer dereference", "BUG: unable to handle page fault", "BUG: soft lockup", "Attempted to kill init",
        "%s#%d Part%u", "Oops: ", "kernel BUG at "),
}


def kernel(vmlinuz: bytes) -> bytes:
    """The kernel inside its boot file, by the header that says where it begins (as bootfiles.embedded_kernel_config reads it)."""
    if vmlinuz[0x202:0x206] != b"HdrS":
        raise ValueError("vmlinuz is no x86 kernel")
    start = ((vmlinuz[0x1f1] or 4) + 1) * 512 + struct.unpack_from("<I", vmlinuz, 0x248)[0]
    packed = vmlinuz[start:start + struct.unpack_from("<I", vmlinuz, 0x24c)[0]]
    return unpacked(packed)


def unpacked(packed: bytes) -> bytes:
    kind = next((k for magic, k in bootfiles._PAYLOAD_MAGIC.items() if packed.startswith(magic)), None)
    if kind is None:
        raise ValueError("a file of the kernel is packed in an unknown way")
    return bootfiles._inflate(packed, kind, bootfiles.VMLINUX_LIMIT)[0]


def missing(folder: Path) -> list[tuple[str, str]]:
    """(file, text) of what the kernel in this folder of modules no longer has."""
    out = []
    for name, texts in WORDS.items():
        path = next((x for x in (folder / f"{name}{end}" for end in ("", ".zst", ".xz", ".gz")) if x.is_file()), folder / name)
        data = path.read_bytes()
        if name == "vmlinuz":
            data = kernel(data)
        elif path.suffix != ".ko":
            data = unpacked(data)
        out += [(name.rpartition("/")[2], x) for x in texts if x.encode() not in data]
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    folders = [x for x in sorted((Path(argv[0]) / "usr/lib/modules").glob("*")) if (x / "vmlinuz").is_file()]
    if len(folders) != 1:
        print(f"kernel-words: {argv[0]} has {len(folders)} kernels, not one", file=sys.stderr)
        return 2
    try:
        gone = missing(folders[0])
    except (OSError, ValueError, struct.error) as exc:
        print(f"kernel-words: {exc}", file=sys.stderr)
        return 2
    many = sum(map(len, WORDS.values()))
    print(f"kernel {folders[0].name}: {many - len(gone)} of the {many} texts on the list are there")
    for file, text in gone:
        print(f"  missing in {file}: {re.sub(r'[^ -~]', '?', text)}")
    if gone:
        print("Look in the new kernel's source for what it writes instead, and teach src/tgos/graphics.py, src/tgos/whygame.py or tgos-crash-report the new words beside the old ones.")
    return 1 if gone else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
