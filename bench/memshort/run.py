#!/usr/bin/env python3
"""What happens to a running game when another program takes all of the PC's memory, and which setting keeps the game going (KI-325, D-280).

  bench/memshort/run.py --kernel DIR --out DIR [--accel kvm|tcg] [--mem MIB] [--rounds N] [SCENARIO.SETTING ...]
  bench/memshort/run.py --list

DIR of --kernel is the image's own usr/lib/modules/VERSION (its vmlinuz and three of its modules). Each run starts a small VM with that kernel and no other
part of TGOS (VIRTUAL): bench/memshort/init makes the control groups of a TGOS PC and starts stand-ins (frames.c) for a game, the desktop, idle programs and a
test VM that cannot be swapped, and then a program that takes memory without end (hog.c). Needs gcc, a static busybox, cpio and qemu-system-x86_64.

A frame is late when it took longer than 50 ms. "lost" is the sum of what all frames took beyond their 1/60 s.
"""
import argparse
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Memory of the parts, as shares of the VM's memory. On the PC of E-560 (31.5 GiB) the game had 3.1 GiB and up to 6 GiB with its files, the test VM 6, the desktop
# and the idle programs about 3. game and desk: hot, warm, cold and the mapped file.
SCENARIOS = {
    #            game hot, warm, cold, file        desk hot, warm, cold, file     vm    idle   hog: MiB per second, limit, reads its memory again
    "hog":      ((0.030, 0.030, 0.040, 0.050), (0.008, 0.004, 0.010, 0.010), 0.19, 0.08, (250, 9, 0)),
    "hog-gc":   ((0.030, 0.030, 0.040, 0.050), (0.008, 0.004, 0.010, 0.010), 0.19, 0.08, (250, 9, 1)),
    "big-game": ((0.150, 0.250, 0.100, 0.050), (0.008, 0.004, 0.010, 0.010), 0.00, 0.12, (250, 9, 0)),
    # the same with a desktop of the PC's size (KWin, Xwayland, plasmashell and what they load: about 1.2 GiB of 31.5) instead of one that fits into its 250 MiB
    "pc":       ((0.030, 0.030, 0.040, 0.050), (0.008, 0.006, 0.010, 0.016), 0.19, 0.06, (250, 9, 1)),
    "hog-slow": ((0.030, 0.030, 0.040, 0.050), (0.008, 0.004, 0.010, 0.010), 0.19, 0.08, (60, 9, 0)),
    # the hog again; a minute later, when a limit has long been reached, the game loads a level and needs a fifth of the memory more
    "level":    ((0.100, 0.080, 0.070, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.06, (250, 9, 1), dict(game_more=(0.20, 60))),
    # a game that reads much of its files again and again, as program code and as data
    "files":    ((0.060, 0.080, 0.060, 0.200), (0.008, 0.006, 0.010, 0.016), 0.00, 0.06, (250, 9, 1)),
    # the same at the second start of the game: its files are in the memory already, and count for its group of the first start, which is gone
    "second":   ((0.060, 0.080, 0.060, 0.200), (0.008, 0.006, 0.010, 0.016), 0.00, 0.06, (250, 9, 1), dict(second=1)),
    # nothing runs away: a game, a browser with a video that was there first and opens more pages after 20 seconds, and nearly no memory left. Late frames of the browser count too.
    "evening":  ((0.150, 0.200, 0.080, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.05, (250, 0.005, 0), dict(web=(0.040, 0.080, 0.160), web_more=(0.100, 20))),
    # games near the bound up to which tgos-game-memory keeps them out of the swap (here about 60 % of the memory): one below it, one above, and one that crosses it while the memory is short
    "huge-game": ((0.150, 0.300, 0.120, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.12, (250, 9, 1)),
    "too-large": ((0.200, 0.350, 0.170, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.12, (250, 0.30, 0)),
    "crossing": ((0.150, 0.200, 0.100, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.06, (250, 9, 1), dict(game_more=(0.20, 60))),
    # shared graphics memory: the driver holds a third of the memory (huge pages here), which no group shows. Held, this game would leave the rest too little.
    "shared":   ((0.120, 0.200, 0.080, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.12, (250, 9, 1), dict(driver=0.33)),
    # a game that was left open and does nothing, and a browser that grows. With `tgos` it counts as left open after 20 seconds here, not after five minutes.
    "paused":   ((0.000, 0.000, 0.500, 0.020), (0.008, 0.006, 0.010, 0.016), 0.00, 0.05, (250, 0.005, 0), dict(busy=0, web=(0.060, 0.120, 0.150), web_more=(0.150, 40))),
    # a game just below the bound of a larger PC (64 %, so --mem 12288 or more), and a browser, idle programs and a desktop that need nearly half as much again. Nothing runs away: does the browser suffer for the game?
    "full":     ((0.150, 0.300, 0.190, 0.030), (0.030, 0.020, 0.030, 0.016), 0.00, 0.10, (250, 0.005, 0), dict(web=(0.040, 0.080, 0.080), web_more=(0.060, 20))),
    # only the first seconds in which the kernel takes memory back, with a large game: does it end a program although nearly all of the swap is free? Many short rounds, --seconds 14; not with less memory than 8 GB, where it never happened
    "first":    ((0.150, 0.250, 0.100, 0.050), (0.008, 0.004, 0.010, 0.010), 0.00, 0.12, (250, 0.34, 0)),
    # the same after files of a fifth of the memory were read, which nobody needs any more. A PC always has such files, and the kernel takes them first.
    "first-files": ((0.150, 0.250, 0.100, 0.050), (0.008, 0.004, 0.010, 0.010), 0.00, 0.12, (250, 0.34, 0), dict(old=0.20)),
    # nothing runs away, but the swap is full of what idle programs left there, and the rest of the memory of what the game has read once. A program starts and takes a sixteenth of the memory, then
    # the browser opens pages. All of it fits: nobody may be ended.
    "pages":    ((0.100, 0.100, 0.100, 0.050), (0.008, 0.006, 0.010, 0.016), 0.19, 0.50, (250, 0.06, 0), dict(web=(0.030, 0.030, 0.040), pushed=0.92, read=0.15, pages=(120, 0.03, 0))),
    # the same while the game reads new files all the time, and the browser opens as much again half a minute later
    "reads":    ((0.100, 0.100, 0.100, 0.050), (0.008, 0.006, 0.010, 0.016), 0.19, 0.50, (250, 0.06, 0), dict(web=(0.030, 0.030, 0.040), pushed=0.92, read=0.15, stream=150, pages=(120, 0.03, 0), again=30)),
    # a small leak that comes to the end of a full swap: 1 MiB per second. Without it everything fits.
    "crawl":    ((0.030, 0.030, 0.040, 0.050), (0.008, 0.006, 0.010, 0.016), 0.60, 0.50, (1, 9, 0), dict(pushed=0.92)),
    # the same leak where all others together already need 3 % more than the memory and the full swap have
    "over":     ((0.030, 0.030, 0.040, 0.050), (0.008, 0.006, 0.010, 0.016), 0.65, 0.50, (1, 9, 0), dict(pushed=0.92)),
    # a program that has filled the memory slowly, and a browser that opens pages faster than that when nearly nothing is left. Only the first may be ended.
    "leak":     ((0.030, 0.030, 0.040, 0.050), (0.008, 0.006, 0.010, 0.016), 0.19, 0.06, (80, 9, 0), dict(web=(0.030, 0.030, 0.040), pages=(200, 0.10, 10))),
    # the program that takes all the memory, on a PC without a swap
    "no-swap":  ((0.100, 0.080, 0.070, 0.050), (0.008, 0.006, 0.010, 0.016), 0.00, 0.06, (250, 9, 1), dict(zram=0)),
    # nothing runs away here: everything together needs a fifth more than the memory, and it fits with the swap. Nobody may be killed.
    "tight":    ((0.150, 0.250, 0.100, 0.050), (0.008, 0.004, 0.010, 0.010), 0.00, 0.35, (250, 0.30, 0)),
}
BASE = dict(swappiness=10, cluster=3, ttl=0, low_user=0, low_session=0, low_app=0, low_game=0, low_other=0,
            min_user=250, min_session=250, min_app=0, min_game=0, game_swap="max", hog_high=0, hog_max=0, hog_swap=0, oomd=0, program="no", focus=0, aged=0)                         # what E-560 read on the PC; low_*, min_*: shares of the memory, MiB from 1 on
LOW = dict(low_user=0.55, low_session=0.05, low_app=0.50, low_game=0.50)
SETTINGS = {
    "as-it-is": {},
    "swap60": dict(swappiness=60),
    "swap180": dict(swappiness=180, cluster=0),
    "ttl": dict(ttl=1000),
    "low": LOW,
    "low-ttl": {**LOW, "ttl": 1000},
    "low-swap100": {**LOW, "swappiness": 100, "cluster": 0},
    "low-swap100-ttl": {**LOW, "swappiness": 100, "cluster": 0, "ttl": 1000},
    "low10": dict(low_user=0.14, low_session=0.04, low_app=0.10, low_game=0.10),
    "min": dict(min_user=0.44, min_session=0.04, min_app=0.40, min_game=0.40),
    "min10": dict(min_user=0.14, min_session=0.04, min_app=0.10, min_game=0.10),
    "min-desk": dict(min_user=0.04, min_session=0.04),
    "noswap": dict(game_swap=0),                                                          # nothing of the game may be put into the swap
    "noswap-focus": dict(game_swap=0, focus=2),                                           # the same, and "max" for a quarter of a second every three seconds, as with "tgos-focus" (which needs a PC of 8 GB)
    # for "first": a little memory is taken from the other programs shortly before it runs out, so that the kernel has sorted their pages by age when it needs some
    "noswap-aged": dict(game_swap=0, aged=1),
    "low-aged": {**LOW, "aged": 1},
    "noswap-min-desk": dict(game_swap=0, min_user=0.04, min_session=0.04),
    # a limit for every program that is not the game, each for itself, while a game runs; the game's own group stays as it is
    "high40": dict(hog_high=0.40, oomd=1),
    "high50": dict(hog_high=0.50, oomd=1),
    "high50-swap12": dict(hog_high=0.50, hog_swap=0.125, oomd=1),
    "high40-swap10": dict(hog_high=0.40, hog_swap=0.10, oomd=1),
    "max50": dict(hog_max=0.50, hog_swap=0.05),
    "tgos": dict(program="tgos"),                                                         # the settings of this checkout: image/files/usr/libexec/tgos/tgos-game-memory runs as it is
    "tgos-focus": dict(program="tgos", focus=1),                                          # the same while the window in front changes every three seconds: systemd then writes "max" again
    # what could shorten the last seconds, when the swap is full and only files are left to take, tried and left out: nothing for them ("plain", the program before), the kernel's own rule for a working set that no longer fits, or systemd-oomd's rule for a full swap
    "plain": dict(program="plain"),
    # the first limit for the app that grows, which was too small and could go to the wrong one
    "limit-128": dict(program="limit-128"),
    # the second one: what is left, but counted once, and with the kernel's "active" files as the ones that the game is using
    "limit-once": dict(program="limit-once"),
    # the third one: counted again four times a second, with the files that are mapped in the game's own group at that moment
    "limit-renewed": dict(program="limit-renewed"),
    "plain-ttl": dict(program="plain", ttl=1000),
    "plain-oomd": dict(program="plain", oomd=2),
    # limits for every other app, tried and left out (D-280): the second and the third version, and the third without its look at the files that the game uses
    "limits-2": dict(program="limits-2"),
    "limits-3": dict(program="limits-3"),
    "limits-3-nofiles": dict(program="limits-3-nofiles"),
    "low-each": dict(low_user=0.55, low_session=0.05, low_app=0.50, low_game=0.25, low_other=0.25),
}


def python3(image: Path, root: Path) -> None:
    """The image's own Python with what the programs need of it."""
    binary = (image / "usr/bin/python3").resolve()
    lib = next(p for p in (image / "usr/lib64").glob("python3.*") if p.name == binary.name)
    shutil.copy(binary, root / "bin/python3")
    for folder in ("encodings", "re", "pathlib", "collections", "importlib", "urllib"):
        if (lib / folder).is_dir():
            shutil.copytree(lib / folder, root / "usr/lib64" / lib.name / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for file in lib.glob("*.py"):
        shutil.copy(file, root / "usr/lib64" / lib.name)
    (root / "lib64").symlink_to("usr/lib64")
    shutil.copytree(lib / "lib-dynload", root / "usr/lib64" / lib.name / "lib-dynload", ignore=shutil.ignore_patterns("*test*"))
    for name in (f"lib{binary.name}.so.1.0", "libc.so.6", "libm.so.6", "libgcc_s.so.1", "ld-linux-x86-64.so.2"):
        shutil.copy(image / "usr/lib64" / name, root / "usr/lib64")


def initramfs(kernel: Path, work: Path) -> Path:
    root = work / "root"
    for d in ("bin", "proc", "sys", "dev", "run"):
        (root / d).mkdir(parents=True)
    shutil.copy(shutil.which("busybox") or "/usr/bin/busybox", root / "bin/busybox")
    for name in ("frames", "hog"):
        subprocess.run(["gcc", "-O2", "-static", "-Wall", "-Wextra", "-o", root / "bin" / name, HERE / f"{name}.c"], check=True)
    for module in ("kernel/crypto/zstd.ko", "kernel/lib/lz4/lz4hc_compress.ko", "kernel/drivers/block/zram/zram.ko"):
        shutil.copy(kernel / module, root)
    python3(kernel.parents[3], root)
    shutil.copy(HERE.parents[1] / "image/files/usr/libexec/tgos/tgos-game-memory", root / "tgos")
    for name in ("limits-2", "limits-3", "plain", "limit-128", "limit-once", "limit-renewed"):
        shutil.copy(HERE.parents[1] / f"evidence/fixes/memory-shortage/tried/{name}.py", root / name)
    shutil.copy(HERE / "init", root / "init")
    (root / "init").chmod(0o755)
    names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*")))
    packed = subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, input=names.encode(), stdout=subprocess.PIPE, check=True).stdout
    (work / "initramfs").write_bytes(gzip.compress(packed, 1))
    return work / "initramfs"


def words(scenario: str, setting: str, mem: int, seconds: int) -> str:
    game, desk, vm, idle, (rate, limit, again), *extra = SCENARIOS[scenario]
    mib = lambda share: int(share * mem)                                                  # noqa: E731
    s = {**BASE, **SETTINGS[setting]}
    values = {k: mib(v) if k.startswith(("low_", "min_", "hog_")) and v < 1 else v for k, v in s.items()}
    values |= {"vm": mib(vm), "idle": mib(idle), "seconds": seconds}
    several = {"game": " ".join(str(mib(x)) for x in game[:3]), "desk": " ".join(str(mib(x)) for x in desk[:3]), "hog": f"{rate} {mib(limit)} {again}"}
    x = {"game_more": (0, 0), "web": (0, 0, 0), "web_more": (0, 0), "driver": 0, "busy": 5, "old": 0, "read": 0, "stream": 0, "again": 0, "second": 0, "pushed": 0, "zram": 0.5, "pages": (0, 0, 0)} | (extra[0] if extra else {})
    values |= {"driver": mib(x["driver"]), "busy": x["busy"], "idle_after": 300 if x["busy"] else 20, "old": mib(x["old"]), "read": mib(x["read"]), "zram": mib(x["zram"]), "pushed": int(x["pushed"] * mib(x["zram"])), "stream": x["stream"], "second": x["second"], "again": x["again"]}
    several |= {"game_more": f"{mib(x['game_more'][0])} {x['game_more'][1]}", "web": " ".join(str(mib(v)) for v in x["web"]), "web_more": f"{mib(x['web_more'][0])} {x['web_more'][1]}",
                "pages": f"{x['pages'][0]} {mib(x['pages'][1])} {x['pages'][2]}"}
    return "memshort=" + "/".join([f"t_{k}={v}" for k, v in values.items()] + [f't_{k}={v.replace(" ", ",")}' for k, v in several.items()])      # one word: the kernel takes 32 at most


def one(scenario: str, setting: str, a, folder: Path, image: Path) -> str:
    with tempfile.TemporaryDirectory(dir=folder) as d:
        return in_a_vm(scenario, setting, a, Path(d), image)


def in_a_vm(scenario: str, setting: str, a, work: Path, image: Path) -> str:
    for name, share in (("game", SCENARIOS[scenario][0][3]), ("desk", SCENARIOS[scenario][1][3])):
        with (work / f"{name}.img").open("wb") as f:                                      # noise, so that nothing on the way can shrink it
            with open("/dev/urandom", "rb") as noise:
                f.write(noise.read(int(share * a.mem) << 20))
    with (work / "old.img").open("wb") as f:
        f.truncate(a.mem << 22)                                                           # four times the memory, without a place on the disk
    cmd = ["qemu-system-x86_64", "-machine", f"q35,accel={a.accel}", "-cpu", "max", "-smp", str(a.cpus), "-m", str(a.mem), "-kernel", a.kernel / "vmlinuz", "-initrd", image,
           "-append", "console=ttyS0 quiet panic=-1 lsm= " + words(scenario, setting, a.mem, a.seconds), "-display", "none", "-serial", "stdio", "-monitor", "none", "-no-reboot"]
    for name in ("game", "desk", "old"):
        cmd += ["-drive", f"file={work}/{name}.img,if=virtio,format=raw,readonly=on,cache=none,aio=native"]
    try:
        p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=a.seconds + 400)
        return p.stdout.decode(errors="replace").replace("\r", "")
    except subprocess.TimeoutExpired as e:
        return (e.stdout or b"").decode(errors="replace").replace("\r", "") + "\nTIMEOUT: the VM did not end\n"


def judge(text: str, setting: str = "as-it-is", scenario: str = "pc") -> dict:
    r: dict = {}
    s = {**BASE, **SETTINGS[setting]}
    for line in text.splitlines():
        if line.startswith("{"):
            d = json.loads(line)
            r |= {f"{d['name']}_longest_ms": d["longest_ms"], f"{d['name']}_lost_s": d["lost_s"], f"{d['name']}_late": d["over_50ms"]}
    # The kernel's lines name the group, for all stand-ins have the same program name.
    kills = [(float(m[1]), m[2]) for m in re.finditer(r"^\[ *([\d.]+)\] oom-kill:.*task_memcg=[^,]*/(?:app-)?(\w+)[^,/]*,", text, re.M)]
    kills = [(at, "game" if name == "steam" else name) for at, name in kills]
    at_a_limit = re.findall(r"^\[ *[\d.]+\] oom-kill:constraint=CONSTRAINT_MEMCG,.*task_memcg=[^,]*/(?:app-)?(\w+)[^,/]*,", text, re.M)
    moments = {m[1]: float(m[2]) for m in re.finditer(r"^hog (starts|gone|stays) ([\d.]+)$", text, re.M)}
    r["killed"] = [name for _, name in kills]
    r["at_its_limit"] = sorted(set(at_a_limit))                                           # of these the ones that were ended in their own group, not because the PC had nothing left
    r["hog"] = "stays" if "stays" in moments else "?" if "gone" not in moments else "killed" if "hog" in r["killed"] or "oomd's rule ends the hog" in text else "ended by itself"
    end = moments.get("gone", moments.get("stays", 0))
    empty = [float(m[1]) for m in re.finditer(r"^([\d.]+) MemAvailable:(\d+)", text, re.M) if int(m[2]) < 100 and float(m[1]) < end]
    r["short_s"] = round(end - empty[0], 1) if empty else 0.0
    r["game_swapped_mib"] = max((int(m[1]) for m in re.finditer(r" game:\d+\+(\d+) ", text)), default=0)
    free = [(float(m[1]), int(m[2])) for m in re.finditer(r"^([\d.]+) MemAvailable:\d+ \S+ SwapFree:(\d+)", text, re.M)]
    r["swap_free_mib"] = [max([(t, f) for t, f in free if t <= at] or free[:1])[1] for at, _ in kills] if free else []     # at each kill: an end with much of the swap free came too early
    r["least_swap_free_mib"] = min((f for _, f in free), default=None)
    said = re.findall(r"^program: (.*)", text, re.M)
    r["let_go"] = [word for word, line in (("too large", "the games need"), ("left open", "is only left open")) if any(line in x for x in said)]
    fault = any(w in x for x in said for w in ("Traceback", "Error", "is not kept out", "gets no limit"))
    r["capped"] = [m[1] for x in said if (m := re.search(r"^(?:app-)?(\w+)\S* has grown by ", x))]
    # What the run was meant to show has to be there: the program at work, its scores, the changes of the window, and the end of a program that takes memory without a limit.
    ours = s["program"] in ("tgos", "plain", "limit-128", "limit-once", "limit-renewed")
    r["program_ok"] = (s["program"] == "no" or any("a game runs" in x for x in said) and not fault) and (not ours or "\nscores: game 100, desktop 100\n" in text)
    windows = int((re.findall(r"^window changes: (\d+)$", text, re.M) or [0])[0])
    ran_out = SCENARIOS[scenario][4][1] < 1 or bool(r["killed"])                             # with a slow leak the kernel can end another program first
    r["complete"] = "\nEND" in text and r["program_ok"] and ran_out and r["hog"] != "ended by itself" and ("game_lost_s" in r or "game" in r["killed"]) and (windows > 0) == (s["focus"] > 0)
    if any("pages" in x for x in SCENARIOS[scenario][5:]):
        r["complete"] = r["complete"] and ("\npages start " in text or bool(r["killed"]))          # an end before the pages says enough
    if any("second" in x for x in SCENARIOS[scenario][5:]):                                    # the files have to be in the memory, and count for a group that is gone
        before, own = re.search(r"^files of the start before: (\d+) MiB$", text, re.M), re.search(r" files:\d+,\d+,(\d+),", text)
        r["complete"] = r["complete"] and bool(before and own) and int(before[1]) > 100 and int(own[1]) * 10 < int(before[1])
    return r


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true"); p.add_argument("--kernel", type=Path); p.add_argument("--out", type=Path); p.add_argument("--accel", default="kvm")
    p.add_argument("--mem", type=int, default=8192); p.add_argument("--cpus", type=int, default=4); p.add_argument("--rounds", type=int, default=3); p.add_argument("--seconds", type=int, default=100)
    p.add_argument("--parallel", type=int, default=1, help="so many VMs at once: for a question of yes or no, not for the length of a frame")
    p.add_argument("runs", nargs="*")
    a = p.parse_args()
    if a.list:
        print("scenarios:", *SCENARIOS, "\nsettings:", *SETTINGS)
        return 0
    runs = [tuple(x.split(".")) for x in a.runs] or [(s, t) for s in SCENARIOS for t in SETTINGS]
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/var/tmp") as d, ThreadPoolExecutor(a.parallel) as pool:
        work = Path(d); image = initramfs(a.kernel, work)

        def run(n: int, scenario: str, setting: str) -> bool:
            text = one(scenario, setting, a, work, image)
            r = {"scenario": scenario, "setting": setting, "round": n, **judge(text, setting, scenario)}
            if a.rounds <= 20 or r["killed"] or not r["complete"]:                        # of hundreds of rounds only those that show something
                (a.out / f"{scenario}_{setting}_{n}.txt").write_text(text)
            print(json.dumps(r), flush=True)
            return r["complete"]

        jobs = [pool.submit(run, n, *x) for n in range(1, a.rounds + 1) for x in runs]    # all settings one after the other, then again: a slow hour of the machine hits all of them
        bad = sum(not j.result() for j in jobs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
