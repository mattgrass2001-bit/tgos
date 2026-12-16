"""verity.py measure ROOT [LISTFILE] | files PATH... | list ROOT | enable ROOT
measure: FS_IOC_MEASURE_VERITY on every regular loose object under ROOT (ostree's objects/), counted by kind (.file, .dirtree, ...);
  with LISTFILE only the regular objects not in it (the objects added since). files: the same on the named files. list: the regular
  objects' paths. enable (the fallback, not used unless ostree's post-copy fails): FS_IOC_ENABLE_VERITY on every regular object (open
  read-only, symlinks skipped; version 1, SHA-256, block 4096, no salt, no signature: libostree's own values). One JSON line."""
import errno, fcntl, json, os, stat, struct, sys, time
FS_IOC_ENABLE_VERITY, FS_IOC_MEASURE_VERITY = 0x40806685, 0xC0046686
ARG = struct.pack("<IIIIQIIQ", 1, 1, 4096, 0, 0, 0, 0, 0) + bytes(88)      # struct fsverity_enable_arg, 128 bytes
assert len(ARG) == 128
mode = sys.argv[1]
def walk(root):
    regular, links = [], 0
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n); m = os.lstat(p).st_mode
            if stat.S_ISLNK(m): links += 1
            elif stat.S_ISREG(m): regular.append(p)
    return regular, links
def one(p, enable):
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        return "open:" + errno.errorcode.get(e.errno, str(e.errno))
    try:
        if enable:
            fcntl.ioctl(fd, FS_IOC_ENABLE_VERITY, ARG); return "enabled"
        buf = bytearray(struct.pack("<HH", 0, 64) + bytes(64)); fcntl.ioctl(fd, FS_IOC_MEASURE_VERITY, buf, True)
        alg, size = struct.unpack("<HH", buf[:4]); return f"fs-verity, alg {alg}"
    except OSError as e:
        return errno.errorcode.get(e.errno, str(e.errno))
    finally:
        os.close(fd)
if mode == "files":
    print(json.dumps({p: one(p, False) for p in sys.argv[2:]})); sys.exit(0)
root = sys.argv[2]
regular, links = walk(root)
if mode == "list":
    print("\n".join(regular)); sys.exit(0)
if len(sys.argv) > 3:
    old = set(open(sys.argv[3]).read().split()); regular = [p for p in regular if p not in old]
res, t0 = {"mode": mode, "regular": len(regular), "symlinks": links, "new_only": len(sys.argv) > 3}, time.monotonic()
by = {}
for p in regular:
    kind = os.path.splitext(p)[1] or "(none)"; r = one(p, mode == "enable")
    by.setdefault(kind, {}); by[kind][r] = by[kind].get(r, 0) + 1
res["seconds"] = round(time.monotonic() - t0, 1); res["by_kind"] = by
print(json.dumps(res))
