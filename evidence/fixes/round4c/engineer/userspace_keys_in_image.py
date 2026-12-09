#!/usr/bin/env python3
"""D4BP-6, step 1 (runs INSIDE a read-only container of the TGOS image, see userspace_keys.sh): every kernel-command-line key that the image's user
space reads, taken from the programs themselves and not from the man pages. Prints key<TAB>where it was found.

  systemd     ELF files that use systemd's command-line parser (proc_cmdline_*): the constant argument of every proc_cmdline_key_streq(),
              _get_bool() and _get_key() call, every string constant of those files that looks like a key (parsers also use plain streq()), and the
              keys without a dot that kernel-command-line(7) names for a program, if they are string constants of that program
  initramfs   the image's own initramfs: dracut's getarg/getargs/getargbool/getargnum calls in every script, and the units' conditions
  units       ConditionKernelCommandLine= / AssertKernelCommandLine= of every unit, IMPORT{cmdline} of every udev rule
  others      the programs of this image that read /proc/cmdline early in the boot and are not systemd: ostree-prepare-root, bootc's
              initramfs-setup, coreos-sulogin-force-generator, selinux-autorelabel-generator, nfsroot-generator, zram-generator (string constants)"""
import collections
import os
import re
import struct
import subprocess
import sys

KEYLIKE = re.compile(r"^(?:rd\.)?(?:systemd|luks|mount|udev|net|locale|vconsole|fsck|quotacheck)\.[A-Za-z0-9_][A-Za-z0-9_.\-]*=?$|^rd\.[a-z][A-Za-z0-9_.\-]*=?$")
NOT_A_KEY = re.compile(r"\.(service|target|socket|path|mount|slice|scope|timer|conf|c|h|so|swap|device|automount|network|netdev|link|io|html|de|org|json|rules|xml|[0-9])$")
CREDENTIALS = ("systemd.unit-dropin.", "systemd.extra-unit.", "udev.conf.", "udev.rules.")      # names of system credentials, not of command-line keys
found: dict[str, set[str]] = collections.defaultdict(set)


def add(key: str, where: str) -> None:
    key = key.strip().strip("'\"").rstrip("=")
    if key and not key.startswith(CREDENTIALS) and re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$", key):
        found[key].add(where)


def files(*dirs):
    seen = set()
    for d in dirs:
        for root, _, fn in os.walk(d):
            for f in sorted(fn):
                p = os.path.realpath(os.path.join(root, f))
                if os.path.isfile(p) and p not in seen:
                    seen.add(p)
                    yield p


def cstr(blob, secs, va):
    for a, off, size in secs:
        if a <= va < a + size:
            s = blob[off + va - a:blob.find(b"\0", off + va - a)]
            return s.decode() if 0 < len(s) < 60 and all(32 < c < 127 for c in s) else None
    return None


# --- systemd --------------------------------------------------------------------------------------------------------------------------
CALL = re.compile(r"\b(?:call|jmp)\b.*<(proc_cmdline_(?:key_streq|get_bool|get_key))(?:@[^>]*)?>")
LEA = re.compile(r"lea\s+[-0-9a-fx]+\(%rip\),%(\w+)\s+#\s+([0-9a-f]+)")
elves = 0
for p in files("/usr/lib/systemd", "/usr/bin", "/usr/lib64/systemd", "/usr/lib/udev"):
    blob = open(p, "rb").read()
    if blob[:4] != b"\x7fELF" or b"proc_cmdline_" not in blob:
        continue
    elves += 1
    name = os.path.basename(p)
    shoff = struct.unpack_from("<Q", blob, 0x28)[0]
    es, n, _ = struct.unpack_from("<HHH", blob, 0x3A)
    secs = [(s[3], s[4], s[5]) for s in (struct.unpack_from("<IIQQQQIIQQ", blob, shoff + i * es) for i in range(n)) if s[1] != 8 and s[3]]
    window: list[str] = []
    for ln in subprocess.run(["objdump", "-d", "--no-show-raw-insn", p], capture_output=True, text=True).stdout.splitlines():
        window = window[-13:] + [ln] if ln.startswith(" ") else []
        m = CALL.search(ln)
        if not m:
            continue
        regs = ("rsi", "rdi") if m.group(1).endswith("key_streq") else ("rdi",)
        for w in reversed(window[:-1]):
            x = LEA.search(w)
            if x and x.group(1) in regs and (s := cstr(blob, secs, int(x.group(2), 16))):
                add(s, "systemd: " + name)
                break
    for s in re.findall(rb"[\x21-\x7e]{3,}", blob):
        t = s.decode()
        if KEYLIKE.match(t) and not NOT_A_KEY.search(t.rstrip("=")):
            add(t, "systemd: " + name)
DOTLESS = {"systemd-fstab-generator": "root rootfstype rootflags roothash usrhash", "systemd-gpt-auto-generator": "root rootfstype rootflags",
           "systemd-cryptsetup-generator": "luks", "systemd-veritysetup-generator": "veritytab roothash usrhash",
           "systemd-hibernate-resume-generator": "resume resumeflags noresume", "systemd-resolved": "nameserver domain",
           "systemd": "quiet debug emergency rescue single"}
for p in files("/usr/lib/systemd"):
    blob = open(p, "rb").read()
    for k in DOTLESS.get(os.path.basename(p), "").split():
        if blob[:4] == b"\x7fELF" and k.encode() + b"\0" in blob:
            add(k, "systemd: " + os.path.basename(p))
found.pop("y", None)                                         # an argument name in an assertion of libsystemd-shared, not a key
print(f"# {elves} systemd ELF files", file=sys.stderr)

# --- initramfs ------------------------------------------------------------------------------------------------------------------------
INITRD = sys.argv[1]                                        # unpacked by userspace_keys.sh
GETARG = re.compile(r"\b(?:dracut-)?(getargbool|getargs|getargnum|getarg)\b((?:[ \t]+(?:-[a-z]+(?=[ \t])|-?\d+(?=[ \t])|[\"']?[A-Za-z_][\w.=*\-]*[\"']?|\\\n))+)")
for p in files(INITRD):
    if p.startswith(INITRD + "/usr/lib/systemd/system/"):
        continue
    blob = open(p, "rb").read()
    if blob[:4] == b"\x7fELF" or b"getarg" not in blob:
        continue
    for line in (x for x in blob.decode("utf-8", "replace").replace("\\\n", " ").splitlines() if not x.lstrip().startswith("#")):
        for m in GETARG.finditer(line):
            for arg in m.group(2).split():
                arg = arg.strip("'\"")
                if not re.match(r"^-|^\d+$", arg):
                    add(arg.split("=", 1)[0], "initramfs: " + os.path.relpath(p, INITRD).rsplit("/", 1)[-1])

# --- unit conditions and udev rules -----------------------------------------------------------------------------------------------------
COND = re.compile(r"^(?:Condition|Assert)KernelCommandLine=[|!]*(.+)$", re.M)
for where, dirs in (("units", ("/usr/lib/systemd/system", "/etc/systemd/system", "/run/systemd/system")), ("initramfs units", (INITRD + "/usr/lib/systemd/system",))):
    for p in files(*dirs):
        for m in COND.finditer(open(p, "rb").read().decode("utf-8", "replace")):
            add(m.group(1).strip().split("=", 1)[0], f"{where}: {os.path.basename(p)}")
for p in files("/usr/lib/udev/rules.d", "/etc/udev/rules.d", INITRD + "/usr/lib/udev/rules.d"):
    for m in re.finditer(r'IMPORT\{cmdline\}="([^"]+)"', open(p, "rb").read().decode("utf-8", "replace")):
        add(m.group(1), "udev: " + os.path.basename(p))

# --- other early readers ------------------------------------------------------------------------------------------------------------------
OTHERS = {"/usr/lib/ostree/ostree-prepare-root": ("ostree.prepare-root.composefs", "androidboot.slot_suffix"),
          "/usr/lib/bootc/initramfs-setup": ("composefs.digest", "composefs="),
          "/usr/lib/systemd/system-generators/coreos-sulogin-force-generator": ("systemd.unit", "rescue", "single", "emergency"),
          "/usr/lib/systemd/system-generators/selinux-autorelabel-generator.sh": ("autorelabel",),
          "/usr/lib/systemd/system-generators/nfsroot-generator": ("nfsroot=",),
          "/usr/lib/systemd/system-generators/zram-generator": ("systemd.zram",)}
for p, keys in OTHERS.items():
    blob = open(p, "rb").read()
    assert b"/proc/cmdline" in blob, p
    for k in keys:
        if k.encode() in blob:
            add(k, "other: " + os.path.basename(p))
        else:
            print(f"# {p}: no string {k}", file=sys.stderr)
add("ostree", "other: ostree-prepare-root")                  # 'ostree' in its string table is also a directory name: the unit's condition names the key
for k in sorted(found):
    print(k + "\t" + ", ".join(sorted(found[k])))
