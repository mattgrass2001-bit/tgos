#!/usr/bin/env python3
"""The kernel tables that TGOS's tests and the parameter sweep use, read from a kernel's own files (VIRTUAL lab, nothing is booted).

  tables.py fetch   DIR IMAGE                vmlinuz, config and System.map of a base image (HOST/REPO@sha256:...), streamed from its registry
  tables.py unpack  DIR                      vmlinux out of DIR/vmlinuz (check-tools/kernel_tools.py of the base comparison)
  tables.py params  DIR OUT                  its __setup and kernel_param tables          (round4b/verdict/kernel_params.py)
  tables.py early   DIR OUT RELEASE IMAGE    fixture early-words-*.tsv                     (round4c/engineer/early_words_in_kernel.py)
  tables.py initcalls DIR OUT RELEASE IMAGE  fixture initcalls-*.tsv                       (the same rows as round4b/bootpath/initcall_classification.py --fixture)
  tables.py values  DIR OUT                  the text constants in the code of every parameter's handler: values it may compare with
  tables.py words   OUT DIR [DIR ...]        the sweep's word list from the tables of ALL given kernels, so that every kernel boots the same words
  tables.py compare OLD NEW                  the tables of two kernels: names, levels, handlers, values, and handlers whose code changed

DIR holds vmlinuz, vmlinux, config and System.map of one kernel. The three older tools are used as they are; only the lines that name the kernel
are written here, because the tools had the one of 0.1.1 in their text. Check of the method: for 7.3.5-ogc3.1 the results equal the fixtures
that are in the tree since round 4b/4c, byte for byte (tables.log).
"""
import bisect
import hashlib
import importlib.util
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[4]
R4B, R4C = REPO / "evidence/fixes/round4b", REPO / "evidence/fixes/round4c"
SWEEP = REPO / "evidence/fixes/sweep-real-line/param_sweep.py"


def module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


kp = module(R4B / "verdict/kernel_params.py")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fetch(d: Path, image: str) -> None:
    """The kernel's files out of the image's kernel layer, whose digest is checked; nothing else of the image is stored (tools/bootfiles.py's reader)."""
    import tarfile
    bootfiles = module(REPO / "tools/bootfiles.py")
    host, repo, token, manifest, config = bootfiles._open_image(image)
    history = [h for h in config["history"] if not h.get("empty_layer")]
    layers = [layer for h, layer in zip(history, manifest["layers"], strict=True) if "rpm/kernel-core" in h.get("created_by", "") + " " + h.get("comment", "")]
    assert len(layers) == 1, f"{len(layers)} layers are labelled rpm/kernel-core"
    d.mkdir(parents=True, exist_ok=True)
    h, zstd, got = hashlib.sha256(), layers[0]["mediaType"].endswith("+zstd"), {}
    with bootfiles._get(f"https://{host}/v2/{repo}/blobs/{layers[0]['digest']}", token) as r, bootfiles._layer_stream(r, h, zstd) as reader:
        with tarfile.open(fileobj=reader, mode="r|" if zstd else "r|*") as tar:
            for m in tar:
                p = m.name.removeprefix("./").split("/")
                if len(p) == 5 and p[:3] == ["usr", "lib", "modules"] and p[4] in ("vmlinuz", "config", "System.map") and m.isfile():
                    assert p[4] not in got, f"two kernels in {image}"
                    got[p[4]] = p[3], tar.extractfile(m).read()
        reader.drain()
    assert "sha256:" + h.hexdigest() == layers[0]["digest"], "the layer does not have its digest"
    assert len(got) == 3 and len({kver for kver, _ in got.values()}) == 1, f"not one whole kernel: {sorted(got)}"
    for name, (kver, data) in sorted(got.items()):
        (d / name).write_bytes(data)
        print(f"{kver} {name}: {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}")


def params(d: Path) -> str:
    return subprocess.run([sys.executable, "-B", "-I", str(R4B / "verdict/kernel_params.py"), str(d)], capture_output=True, text=True, check=True).stdout


def early(d: Path, release: str, image: str) -> str:
    with tempfile.NamedTemporaryFile() as t:
        subprocess.run([sys.executable, "-B", "-I", str(R4C / "engineer/early_words_in_kernel.py"), str(d), t.name], check=True, stdout=subprocess.DEVNULL)
        text = Path(t.name).read_text()
    assert text.count("(7.3.5-ogc3.1.fc45.x86_64, localhost/tgos:dev2)") == 1
    return text.replace("(7.3.5-ogc3.1.fc45.x86_64, localhost/tgos:dev2)", f"({release}, {image})")


ENTRY = re.compile(r"__initcall__kmod_(?P<obj>.+?)__(?P<n>\d+)_(?P<line>\d+)_(?P<rest>.+)$")
LEVELS = ("early", "rootfs", "con", *"01234567", *(f"{n}s" for n in range(1, 8)))


def initcalls(d: Path) -> list[tuple[str, str, int, str]]:
    """(level, object, source line, function): the symbols __initcall__kmod_<object>__<n>_<line>_<function><level> of System.map."""
    out = set()
    for line in (d / "System.map").read_text().splitlines():
        m = ENTRY.match(line.split()[2])
        if m:
            lv = max((x for x in LEVELS if m["rest"].endswith(x)), key=len)
            out.add((lv, m["obj"], int(m["line"]), m["rest"][:-len(lv)]))
    return sorted(out)


def initcall_fixture(d: Path, release: str, image: str) -> str:
    return (f"# Initcalls of the TGOS kernel {release}: level, object, source line, function (System.map symbols\n"
            f"# __initcall__kmod_<object>__<n>_<line>_<function><level>; System.map SHA-256 {sha(d / 'System.map')},\n"
            f"# {image}). Generated by\n# evidence/fixes/real-pc/kernel/tables.py initcalls\n"
            + "".join(f"{lv}\t{obj}\t{line}\t{fn}\n" for lv, obj, line, fn in initcalls(d)))


# === the handlers' own words ===========================================================================================
CALL = re.compile(r"\b(?:call|jmp)\s+0x([0-9a-f]{16})")
ADDR = re.compile(r"(?:\$|# )0x([0-9a-f]{16})")
ARRAY = re.compile(r"-0x([0-9a-f]{8})\(")                             # an array in the kernel image, indexed by a register


class Kernel:
    def __init__(self, d: Path):
        self.dir = d
        self.elf, self.segs, self.syms, self.by_name = kp.load(d)
        self.addrs = [a for a, _ in self.syms]
        self.code: dict[int, list[str]] = {}

    def rows(self):
        """(kind, level, name, handler address, handler) of every parameter; for a kernel_param its ops' set function."""
        b = self.by_name
        for va in range(b["__setup_start"], b["__setup_end"], 24):
            s, fn, is_early = struct.unpack_from("<QQi", self.elf, kp.off(self.segs, va))
            yield "setup", "early" if is_early else "setup", kp.cstr(self.elf, self.segs, s), fn, kp.sym_at(self.syms, fn) if fn else "(obsolete)"
        for va in range(b["__start___param"], b["__stop___param"], 40):
            name, _mod, ops, _perm, level, _flags = struct.unpack_from("<QQQHbB", self.elf, kp.off(self.segs, va))
            o = kp.off(self.segs, ops)
            setter = struct.unpack_from("<Q", self.elf, o + 8)[0] if o is not None else 0      # struct kernel_param_ops {flags; set; get; free}
            yield "param", str(level), kp.cstr(self.elf, self.segs, name), setter, f"{kp.sym_at(self.syms, ops)}/{kp.sym_at(self.syms, setter) if setter else '-'}"

    def load_code(self, starts: set[int]) -> None:
        """Disassemble all these functions with one objdump (437 separate ones would take minutes)."""
        want = sorted(a for a in starts if a and a not in self.code)
        for a in want:
            i = bisect.bisect_right(self.addrs, a)
            end = next(x for x in self.addrs[i:] if x > a)
            out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", f"--start-address={a:#x}", f"--stop-address={end:#x}", str(self.dir / "vmlinux")],
                                 capture_output=True, text=True, check=True).stdout
            self.code[a] = [ln.split("\t", 1)[1].strip() for ln in out.splitlines() if "\t" in ln]

    def text(self, va: int) -> str | None:
        b, o = self.by_name, kp.off(self.segs, va)
        if o is None or not (b["__start_rodata"] <= va < b["__end_rodata"] or b["_einittext"] <= va < b["__init_end"]):     # elsewhere it is no constant
            return None
        s = self.elf[o:self.elf.index(b"\0", o)]
        return s.decode() if 0 < len(s) < 60 and all(32 <= c < 127 for c in s) else None

    def table(self, va: int) -> list[str]:
        """Text constants of a table of keywords at va: char *[] (match_string) or {int, char *}[] (match_token), two entries or more."""
        best: list[str] = []
        for first, step in ((0, 8), (8, 16)):
            found = []
            for at in range(va + first, va + first + 64 * step, step):
                o = kp.off(self.segs, at)
                s = self.text(struct.unpack_from("<Q", self.elf, o)[0]) if o is not None and o + 8 <= len(self.elf) else None
                if not s:
                    break
                found.append(s)
            if len(found) >= 2 and len(found) > len(best):
                best = found
        return best

    def strings(self, fn: int) -> list[str]:
        """Text constants of a handler, in code order; printk formats (a level byte in front, so not printable) fall out by themselves."""
        out = []
        for ln in self.code[fn]:
            for m in (*ADDR.finditer(ln), *ARRAY.finditer(ln)):
                va = int(m[1], 16) if m.re is ADDR else (1 << 64) - int(m[1], 16)
                s = self.text(va)
                out += [x for x in ([s] if s else self.table(va)) if x not in out]
        return out

    def shape(self, fn: int) -> list[str]:
        """The code with names for addresses, so that two kernels can be compared: calls by name, text constants by text, other addresses blank."""
        out = []
        for ln in self.code[fn]:
            m = CALL.search(ln)
            if m:
                name = re.sub(r"\.(isra|constprop|part|cold)\.\d+", r".\1", kp.sym_at(self.syms, int(m[1], 16)))
                here = kp.sym_at(self.syms, fn)
                ln = ln[:m.start()] + "call " + ("(here)" if name.split("+")[0] == here else name)
            ln = ADDR.sub(lambda m: f"<{self.text(int(m[1], 16)) or 'ADDR'}>", ln)
            ln = re.sub(r"-?0x[0-9a-f]+(?=\(%rip\))", "ADDR", ln)
            ln = re.sub(r"-0x7[0-9a-f]{7}(?=\()", "ADDR", ln)                                    # an array in the kernel image, indexed by a register
            ln = re.sub(r"\b(j\w+)\s+0x[0-9a-f]{16}", r"\1 (here)", ln)
            out.append(re.sub(r"\s+", " ", re.sub(r"<[\w.+]+>$", "", ln)).strip())
        return out


STANDARD = re.compile(r"^(__param_ops_|param_ops_|param_array_ops|param_ops)?(int|uint|bool|long|ulong|short|ushort|byte|charp|string|invbool|hexint|ullong|bint|bool_enable_only)?(/.*)?$")
VALUE = re.compile(r"[\w!*@.,:/+-]{1,32}=?")


def values(d: Path) -> list[tuple[str, str, str, list[str]]]:
    """(kind, name, handler, text constants) of every parameter that has a handler of its own."""
    k = Kernel(d)
    rows = [r for r in k.rows() if r[3] and not (r[0] == "param" and r[4].split("/")[1].startswith(("param_set_", "param_array_set")))]
    k.load_code({r[3] for r in rows})
    return [(kind, name, handler, k.strings(fn)) for kind, _, name, fn, handler in rows]


def values_text(d: Path) -> str:
    head = ["# Text constants in the machine code of each parameter's handler (vmlinux SHA-256 " + sha(d / "vmlinux") + "): what it may compare its value with.",
            "# kind<TAB>parameter<TAB>handler<TAB>constants, separated by | (tables.py values)"]
    return "\n".join(head + ["\t".join((a, n, h, "|".join(v))) for a, n, h, v in values(d) if v]) + "\n"


def words(dirs: list[Path]) -> str:
    """One list for every kernel. Origins: 'e044' the list of E-044 and E-058 (from the tables of all given kernels), 'real-line' E-058's extra words,
    'code' name=constant for every text constant in the parameter's own handler that could be a value (new here: it finds values that nobody typed in)."""
    sw = module(SWEEP)
    out: dict[str, str] = {}
    for d in dirs:
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "params.txt").write_text(params(d))
            (Path(t) / "early.tsv").write_text(early(d, "-", "-"))
            sw.PARAMS, sw.EARLY = Path(t) / "params.txt", Path(t) / "early.tsv"
            for w in sw.words():
                out.setdefault(w, "e044")
    sw.KDIR = dirs[-1]
    protected, _ = sw.gen_kargs()
    for w in sw.extra_words(protected):
        out.setdefault(w, "real-line")
    for d in dirs:
        for kind, name, handler, consts in values(d):
            base = name.rstrip("=")
            for c in consts:
                if VALUE.fullmatch(c) and re.search(r"[A-Za-z0-9!*]", c) and not c.endswith(".c") and c not in (base, handler.split("/")[-1]):
                    out.setdefault(f"{base}={c}" + ("1" if c[-1] in "=:" else ""), "code")
    n = {o: sum(x == o for x in out.values()) for o in ("e044", "real-line", "code")}
    return ("# The sweep's words (tables.py words), one boot each: " + ", ".join(f"{v} {k}" for k, v in n.items()) + f"; from {len(dirs)} kernel(s)\n"
            + "".join(f"{w}\t{o}\n" for w, o in out.items()))


def compare(old: Path, new: Path) -> str:
    ko, kn, out = Kernel(old), Kernel(new), []
    ro, rn = list(ko.rows()), list(kn.rows())
    for title, pick in (("parameters (kind, name)", lambda r: (r[0], r[2])), ("with their level", lambda r: (r[0], r[1], r[2])), ("with their handler", lambda r: (r[0], r[2], r[4]))):
        a, b = {pick(r) for r in ro}, {pick(r) for r in rn}
        out.append(f"{title}: {len(ro)} entries before, {len(rn)} now; gone: {sorted(a - b) or 'none'}; new: {sorted(b - a) or 'none'}")
    io, i_n = {(x[0], x[1], x[3]) for x in initcalls(old)}, {(x[0], x[1], x[3]) for x in initcalls(new)}
    out.append(f"initcalls (level, object, function): {len(io)} before, {len(i_n)} now; gone: {sorted(io - i_n) or 'none'}; new: {sorted(i_n - io) or 'none'}")
    fo, fn = {(r[0], r[2], r[4]): r[3] for r in ro if r[3]}, {(r[0], r[2], r[4]): r[3] for r in rn if r[3]}
    ko.load_code(set(fo.values()))
    kn.load_code(set(fn.values()))
    changed = [(k, ko.shape(fo[k]), kn.shape(fn[k])) for k in fo if k in fn and ko.shape(fo[k]) != kn.shape(fn[k])]
    out.append(f"handlers: {len(set(fo.values()))} different functions before, {len(set(fn.values()))} now; parameters whose handler's code changed "
               f"(calls by name, text by text, other addresses left out): {len(changed)}")
    import difflib
    for k, a, b in changed:
        diff = [x for x in difflib.unified_diff(a, b, n=0, lineterm="") if not x.startswith(("---", "+++"))]
        out += [f"  {' '.join(k)}: {len(a)} -> {len(b)} instructions"] + ["      " + x for x in diff[:40]] + ([f"      ... {len(diff) - 40} more"] if len(diff) > 40 else [])
    vo, vn = {(a, n): set(v) for a, n, _, v in values(old)}, {(a, n): set(v) for a, n, _, v in values(new)}
    diff = [(k, sorted(vo.get(k, set()) - vn.get(k, set())), sorted(vn.get(k, set()) - vo.get(k, set()))) for k in {**vo, **vn} if vo.get(k) != vn.get(k)]
    out.append(f"text constants of the handlers that differ: {len(diff)}")
    out += [f"  {' '.join(k)}: gone {g or '-'}, new {w or '-'}" for k, g, w in diff]
    return "\n".join(out) + "\n"


def main(a: list[str]) -> int:
    if len(a) < 2:
        sys.exit(__doc__)
    cmd, rest = a[0], [Path(x) for x in a[1:]]
    if cmd == "fetch":
        fetch(rest[0], a[2])
        return 0
    if cmd == "unpack":
        tool = REPO / "evidence/M4/0.1.8/base/check-tools/kernel_tools.py"
        return subprocess.run([sys.executable, "-B", "-I", str(tool), "extract", str(rest[0] / "vmlinuz"), str(rest[0] / "vmlinux")]).returncode
    if cmd == "compare":
        print(compare(rest[0], rest[1]), end="")
        return 0
    if cmd == "words":
        rest[0].write_text(words(rest[1:]))
        print(rest[0].read_text().splitlines()[0])
        return 0
    text = {"params": lambda: params(rest[0]), "values": lambda: values_text(rest[0]), "early": lambda: early(rest[0], a[3], a[4]),
            "initcalls": lambda: initcall_fixture(rest[0], a[3], a[4])}[cmd]()
    rest[1].write_text(text, encoding="utf-8", newline="\n")
    print(f"{rest[1].name}: {sum(not ln.startswith('#') for ln in text.splitlines())} rows, SHA-256 {sha(rest[1])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
