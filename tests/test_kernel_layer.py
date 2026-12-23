"""lab/kernel-layer: the seal itself, on a process's own memory, and what the runner makes of a run. The kernel and the VM are the lab's part."""
import importlib.util
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HERE = REPO / "lab/kernel-layer"
PROGRAM = r"""
import ctypes, mmap, os, socket, sys, time
m = mmap.mmap(-1, 5 * 4096); at = ctypes.addressof(ctypes.c_char.from_buffer(m)); m[4096] = m[8192] = 1
def ask(line):
    for _ in range(200):
        s = socket.socket(socket.AF_UNIX)
        try: s.connect(os.environ["SEAL_SOCKET"]); break
        except OSError: time.sleep(0.01)
    s.sendall(line.encode()); s.shutdown(socket.SHUT_WR)
    return s.makefile().read()
print("preload", os.environ.get("LD_PRELOAD"), hex(at)[2:])
print(ask(eval(sys.argv[1])).strip(), flush=True)
print("read", m[4096], m[8192], flush=True)
for page in eval(sys.argv[2]): m[page * 4096 + 5] += 7; print("wrote", page, flush=True); time.sleep(0.03)
print("log", *ask("log").splitlines(), sep="\n", flush=True); print("log", *ask("log").splitlines(), sep="\n")
"""


def load(name: str):
    spec = importlib.util.spec_from_file_location("kernel_layer_" + name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


run, cost, rules, whole = load("run"), load("cost"), load("rules"), load("whole")


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    out = tmp_path_factory.mktemp("seal") / "seal.so"
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", "-o", out, HERE / "seal.c"], check=True)
    return out


def ran(library, ask: str, pages: str) -> tuple[int, list[str], int]:
    """The exit code, the lines after the first, and the address of the memory."""
    env = {**os.environ, "LD_PRELOAD": str(library), "SEAL_SOCKET": str(library.with_name("socket"))}
    p = subprocess.run([sys.executable, "-c", PROGRAM, ask, pages], env=env, capture_output=True, text=True, timeout=30)
    first, *rest = p.stdout.splitlines() or [p.stderr]
    assert first.startswith("preload None "), "the programs that QEMU starts must not get the seal"
    return p.returncode, rest, int(first.split()[2], 16)


@pytest.mark.parametrize("sealed", [1, 2])
def test_sealed_pages_can_be_read_and_take_no_write_and_their_neighbours_do(library, sealed):
    code, said, _ = ran(library, 'f"seal {at + 4096:x} 2000"', f"(0, 3, {sealed})")
    assert said == ["done", "read 1 1", "wrote 0", "wrote 3"] and code == -signal.SIGSEGV


@pytest.mark.parametrize("ask", ['f"seal {at + 1:x} 1000"', 'f"seal {at:x} 10"', 'f"seal {at:x} 0"', 'f"audit {at + 1:x} 1000"', 'f"audit {at:x} 10"', '"seal"', '"open 1000 1000"', 'f"unseal {at:x} 1000"'])
def test_what_is_no_whole_page_or_no_known_word_seals_nothing(library, ask):
    code, said, _ = ran(library, ask, "(0, 1, 2)")
    assert said[0].startswith("failed") and said[2:] == ["wrote 0", "wrote 1", "wrote 2", "log", "log"] and code == 0


def test_a_seal_that_the_kernel_refuses_is_not_called_done(library):
    assert ran(library, '"seal 1000 1000"', "()")[1][0] == "failed: Cannot allocate memory"


def test_the_audit_lets_every_write_through_names_the_byte_and_forgets_what_it_told(library):
    code, said, at = ran(library, 'f"audit {at + 4096:x} 2000"', "(0, 1, 1, 2)")
    if said[0] == "failed: Operation not permitted":
        pytest.skip("userfaultfd is not for this account here")
    assert code == 0 and said[:6] == ["done", "read 1 1", "wrote 0", "wrote 1", "wrote 1", "wrote 2"]
    first, second = "\n".join(said[6:]).split("log")[1:]
    assert [x.split()[1:] for x in first.split("\n") if len(x.split()) > 2] == [[f"{at + 4096:x}", "5+00>07,"], [f"{at + 4096:x}", "5+07>0e,"], [f"{at + 8192:x}", "5+00>07,"]]
    assert not second.strip()


JUDGE = r"""
#include "seal.c"
int main(int argc, char **argv)
{
	static uint8_t code[0x3000]; char line[200], what[40], hexed[40]; unsigned at; const struct rule *r;
	if (argc != 2 || read_rules(argv[1])) { printf("rules: %s\n", strerror(errno)); return 1; }
	while (fgets(line, sizeof line, stdin)) {
		uint8_t b[16]; size_t n; const char *why; int is, runs, a_program, locked;
		if (sscanf(line, "is page %d %d %d %d", &is, &runs, &a_program, &locked) == 4) { printf("%d\n", answer(is, runs, a_program, locked)); continue; }
		if (sscanf(line, "%39s %x %39s", what, &at, hexed) != 3 || hex(hexed, b, n = strlen(hexed) / 2)) return 2;
		if (!strcmp(what, "is")) { memcpy(code + at, b, n); continue; }
		why = judge(at, n, b, code, &r);
		if (!why) memcpy(code + at, b, n);
		printf("%s %s\n", why ? why : "right", r ? r->name : "-");
	}
	return 0;
}
"""
RULES = """J 100 2 6690 eb05 short+0x8
J 110 5 0f1f440000 e9eb000000 long
N 120 2 sealed
C 130 __SCK__call
T 140 __SCT__end
F 0
F 200
F 300
"""


@pytest.fixture(scope="module")
def judged(tmp_path_factory):
    """Asks seal.c's own judge: each line "OFFSET BYTES" is a write of the guest; a right one is made. "is OFFSET BYTES" says what stands there."""
    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    d = tmp_path_factory.mktemp("judge"); (d / "judge.c").write_text(JUDGE); (d / "rules").write_text(RULES)
    subprocess.run(["gcc", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-pthread", f"-I{HERE}", "-o", d / "judge", d / "judge.c"], check=True)

    def ask(*writes: str, rule_file: str | None = None) -> list[str]:
        if rule_file is not None:
            (d / "other").write_text(rule_file)
        p = subprocess.run([d / "judge", d / ("rules" if rule_file is None else "other")], input="".join(w if w.startswith("is ") else f"write {w}" for w in (x + "\n" for x in writes)), capture_output=True, text=True, timeout=30)
        assert not p.stderr, p.stderr
        return p.stdout.splitlines()
    return ask


def call(at: int, to: int, first: str = "e8") -> str:
    return first + struct.pack("<i", to - at - 5).hex()


@pytest.mark.parametrize("name, at, was, becomes", [
    ("short+0x8", 0x100, "6690", "eb05"), ("short+0x8", 0x100, "eb05", "6690"), ("long", 0x110, "0f1f440000", "e9eb000000"), ("long", 0x110, "e9eb000000", "0f1f440000"),
    ("__SCK__call", 0x130, call(0x130, 0x200), call(0x130, 0x300)), ("__SCK__call", 0x130, call(0x130, 0x200), "0f1f440000"), ("__SCK__call", 0x130, "0f1f440000", "2e2e2e31c0"),
    ("__SCK__call", 0x130, "0f1f440000", "67480fb93a"), ("__SCK__call", 0x130, "0f1f440000", "3e3ec60700"),
    ("__SCT__end", 0x140, call(0x140, 0x200, "e9"), "c3cccccccc"), ("__SCT__end", 0x140, "c3cccccccc", call(0x140, 0, "e9"))])
def test_the_kernels_own_three_steps_pass(judged, name, at, was, becomes):
    assert judged(f"is {at:x} {was}", f"{at:x} cc", f"{at + 1:x} {becomes[2:]}", f"{at:x} {becomes[:2]}") == [f"right {name}"] * 3
    # the first byte that comes back over a change that was begun and given up, as the kernel does when it changes its mind, is right too
    assert judged(f"is {at:x} {was}", f"{at:x} cc", f"{at:x} {was[:2]}") == [f"right {name}"] * 2


@pytest.mark.parametrize("writes, why", [
    (["is 100 6690", "100 eb"], "no breakpoint stands over the instruction short+0x8"),
    (["is 100 6690", "101 05"], "no breakpoint stands over the instruction short+0x8"),
    (["is 100 6690", "100 eb05"], "no breakpoint stands over the instruction short+0x8"),
    (["is 100 6690", "100 cc", "101 06"], "no right instruction ends like this short+0x8"),
    (["is 100 6690", "100 cc", "101 05", "100 66"], "the finished instruction is not right short+0x8"),
    (["is 100 6690", "100 cc", "101 05", "100 90"], "the finished instruction is not right short+0x8"),
    (["is 100 6690", "100 cc", "100 eb05"], "not one of the three steps short+0x8"),
    (["is 100 6690", "101 0590"], "longer than the instruction short+0x8"),
    (["is 100 9090", "100 cc"], "a breakpoint over an instruction that is not right itself short+0x8"),
    (["is 110 0f1f440000", "110 cc", "111 eb0000"], "not one of the three steps long"),
    (["is 110 0f1f440000", "110 cc", "112 000000"], "not one of the three steps long"),
    (["is 110 0f1f440000", "110 cc", "111 ec000000"], "no right instruction ends like this long"),
    (["is 120 6690", "120 cc"], "this one never turns after the start sealed"),
    (["is 120 cc90", "120 eb"], "this one never turns after the start sealed"),
    (["is 130 0f1f440000", "130 cc", "131 " + call(0x130, 0x201)[2:]], "no right instruction ends like this __SCK__call"),
    (["is 130 0f1f440000", "130 cc", "131 " + call(0x130, 0x200)[2:], "130 e9"], "the finished instruction is not right __SCK__call"),
    (["is 130 0f1f440000", "130 cc", "131 cccccccc"], "no right instruction ends like this __SCK__call"),
    (["is 140 c3cccccccc", "140 cc", "141 " + call(0x140, 0x200)[2:], "140 e8"], "the finished instruction is not right __SCT__end"),
    (["is 140 c3cccccccc", "140 cc", "141 1f440000"], "no right instruction ends like this __SCT__end"),
    (["ff cc"], "no switch and no static call is here -"), (["102 cc"], "no switch and no static call is here -"), (["0 cc"], "no switch and no static call is here -"), (["2000 cc"], "no switch and no static call is here -"),
])
def test_every_other_write_is_refused(judged, writes, why):
    *before, last = judged(*writes)
    assert last == why and all(x.startswith("right ") for x in before)


@pytest.mark.parametrize("text", ["", "J 100 2 6690 eb05 a\n", "F 0\n", RULES + "F 200\n", RULES + "J 150 3 669090 eb0500 a\n", RULES + "J 150 2 66 eb05 a\n", RULES + "J 150 2 6690 eb0512 a\n", RULES + "J 144 2 6690 eb05 a\n",
                                  RULES + "J 90 2 6690 eb05 a\n", RULES + "X 150 a\n", RULES + "\n", RULES + "N 150 9 a\n"])
def test_rules_that_are_not_whole_are_no_rules(judged, text):
    assert judged(rule_file=text)[0] in ("rules: Bad message", "rules: No data available")


class Built:
    """A kernel file of 0x3000 bytes of code and the lists behind it, for rules.py."""
    CODE, LISTS = 0xffffffff81000000, 0xffffffff82000000

    def __init__(self):
        self.code = bytearray(b"\x90" * 0x3000)
        self.jumps, self.calls = [], []                                                # (place, target, address of the key, flags); (place, address of the key, flags)
        self.names = {"_stext": self.CODE, "_etext": self.CODE + 0x3000, "one": self.CODE + 0x200, "two": self.CODE + 0x300, "__SCT__end": self.CODE + 0x400, "__SCT__lsm_static_call_x_0": self.CODE + 0x410,
                      "plain": 0xffffffff83000000, "early": 0xffffffff82100010, "security_hook_active_x_0": 0xffffffff83000010, "__SCK__call": 0xffffffff83000020,
                      "__SCK__lsm_static_call_x_0": 0xffffffff83000030, "__start_ro_after_init": 0xffffffff82100000, "__end_ro_after_init": 0xffffffff82100100}

    def put(self, at: int, code: str) -> int:
        self.code[at:at + len(code) // 2] = bytes.fromhex(code)
        return self.CODE + at

    def jump(self, at: int, code: str, target: int, key: str, flags: int = 0) -> None:
        self.jumps.append((self.put(at, code), self.CODE + target, self.names[key], flags))

    def call(self, at: int, code: str, key: str, flags: int = 0) -> None:
        self.calls.append((self.put(at, code), self.names[key], flags))

    def kernel(self):
        lists, at, names = b"", self.LISTS, dict(self.names)
        names["__start___jump_table"] = at
        for place, target, key, flags in self.jumps:
            lists += struct.pack("<iiq", place - at, target - at - 4, key - at - 8 | flags); at += 16
        names["__stop___jump_table"] = names["__start_static_call_sites"] = at
        for place, key, flags in self.calls:
            lists += struct.pack("<ii", place - at, key - at - 4 | flags); at += 8
        names["__stop_static_call_sites"] = at
        body = bytes(self.code) + lists
        heads = [(0, 0, 0, 0, 0, 0), (0, 1, 6, self.CODE, 64, len(self.code)), (0, 1, 2, self.LISTS, 64 + len(self.code), len(lists)), (0, 8, 3, 0xffffffff83000000, 0, 0x1000)]
        elf = bytearray(64); elf[:4] = b"\x7fELF"; struct.pack_into("<Q", elf, 0x28, 64 + len(body)); struct.pack_into("<H", elf, 0x3c, len(heads))
        elf += body + b"".join(struct.pack("<IIQQQQ", *h) + bytes(24) for h in heads)
        kind = {n: "t" if self.CODE <= a < self.CODE + 0x3000 and not n.startswith("_") or n.startswith("__SCT__") else "D" for n, a in names.items()}
        return bytes(elf), "".join(f"{a:016x} {kind[n]} {n}\n" for n, a in names.items())


def whole_kernel() -> Built:
    b = Built()
    b.put(0x400, call(0x400, 0x200, "e9")); b.put(0x410, "c3cccccccc")
    b.jump(0x100, "6690", 0x107, "plain"); b.jump(0x110, "e9eb000000", 0x200, "plain", 1); b.jump(0x120, "0f1f440000", 0x20, "early"); b.jump(0x130, "eb0e", 0x140, "security_hook_active_x_0", 3)
    b.call(0x150, call(0x150, 0x200), "__SCK__call"); b.call(0x160, call(0x160, 0x200, "e9"), "__SCK__call", 1); b.call(0x170, call(0x170, 0x200), "__SCK__lsm_static_call_x_0")
    return b


def test_the_rules_come_out_of_the_kernels_file():
    b = whole_kernel(); b.jumps.append((0xffffffff83000500, 0xffffffff83000600, b.names["plain"], 2))                # in the code of the start, which is thrown away
    assert rules.lines(rules.Kernel(*b.kernel())) == [
        "J 100 2 6690 eb05 plain", "J 110 5 0f1f440000 e9eb000000 plain", "N 120 5 early", "N 130 2 security_hook_active_x_0", "C 150 __SCK__call", "T 160 __SCK__call", "N 170 5 __SCK__lsm_static_call_x_0",
        "T 400 __SCT__end", "N 410 5 __SCT__lsm_static_call_x_0", "F 200", "F 300", "F 400", "F 410"]


@pytest.mark.parametrize("change, why", [
    (lambda b: b.jump(0x180, "9090909090", 0x200, "plain"), "what is this at"), (lambda b: b.jump(0x180, "eb10", 0x200, "plain"), "another jump than the list says"),
    (lambda b: b.jump(0x100, "6690", 0x120, "plain"), "two rules for"), (lambda b: b.jump(0x100, "6690", 0x107, "early"), "two rules for"),
    (lambda b: b.call(0x180, "0f84000000", "__SCK__call", 1), "what is this at"), (lambda b: b.call(0x180, "e900000000", "__SCK__call"), "what is this at"),
    (lambda b: b.names.update(__end_ro_after_init=0), None)])
def test_a_file_that_is_not_as_expected_gives_no_rules(change, why):
    b = whole_kernel(); change(b)
    if why:
        with pytest.raises(rules.Bad, match=why):
            rules.lines(rules.Kernel(*b.kernel()))
    else:                                                                                                       # what the kernel does not seal is an ordinary switch
        assert "J 120 5 0f1f440000 e9fbfeffff early" in rules.lines(rules.Kernel(*b.kernel()))


def test_a_file_without_the_lists_gives_no_rules():
    b = whole_kernel(); b.jumps.clear()
    with pytest.raises(rules.Bad, match="has 0 bytes"):
        rules.lines(rules.Kernel(*b.kernel()))
    elf, names = whole_kernel().kernel()
    with pytest.raises(rules.Bad, match="has 28 bytes"):                                                        # half an entry
        rules.lines(rules.Kernel(elf, re.sub(r"\w+(?= D __stop_static_call_sites)", lambda m: f"{int(m[0], 16) + 4:x}", names)))


def test_where_a_static_call_may_lead_and_which_never_change():
    b = whole_kernel(); b.call(0x180, call(0x180, 0x200), "early")
    elf, names = b.kernel(); more = {0x2f0: "t __pfx_two", 0x350: "W weak", 0x380: "t two.cold", 0x390: "D data"}
    said = rules.lines(rules.Kernel(elf, names + "".join(f"{b.CODE + at:x} {n}\n" for at, n in more.items())))
    assert "N 180 5 early" in said and [x for x in said if x[0] == "F"] == ["F 200", "F 300", "F 350", "F 400", "F 410"]


def bzimage(packed: bytes, size: int) -> bytes:
    image = bytearray(0x400 + 0x20) + packed + struct.pack("<I", size); image[0x1f1] = 1; image[0x202:0x206] = b"HdrS"; struct.pack_into("<II", image, 0x248, 0x20, len(packed) + 4)
    return bytes(image)


def test_a_packed_kernel_is_unpacked():
    import gzip
    import lzma
    elf, _ = whole_kernel().kernel(); image = bzimage(gzip.compress(elf), len(elf))
    assert rules.unpacked(image) == elf == rules.unpacked(elf) == rules.unpacked(bzimage(lzma.compress(elf), len(elf)))
    if shutil.which("zstd"):                                                                                    # the way of Bazzite's kernel; run.py stops without the program
        assert rules.unpacked(bzimage(subprocess.run(["zstd", "-qc"], input=elf, stdout=subprocess.PIPE, check=True).stdout, len(elf))) == elf
    for broken in (b"MZ" + bytes(0x300), image[:0x420] + b"\0" * 40):
        with pytest.raises(rules.Bad):
            rules.unpacked(broken)


def test_what_changed_is_explained_by_the_fewest_switches():
    k = rules.Kernel(*whole_kernel().kernel())
    k.names = sorted([*k.names, (k.text + 0x100, "a"), (k.text + 0x110, "b"), (k.text + 0x150, "c"), (k.text + 0x170, "d")])
    said = rules.explain(k, {"x": {"functions": {"code a": 3, "code b": 3, "code d": 1, "code strange": 1, "(no byte changed)": 2}}, "y": {"functions": {}}})
    assert said == {"x": {"functions": 4, "without a rule": ["strange"], "explained by": ["plain", "__SCK__lsm_static_call_x_0 (never)"]}, "y": {"functions": 0, "without a rule": [], "explained by": []}}


def test_the_guard_answers_each_wish_for_a_page(judged):
    data, program, kernel = 0, 1, 2
    refused, again, to_program, to_data, ask_the_rules = "0", "1", "2", "3", "4"
    runs = {(data, 1): to_program, (data, 0): refused, (program, 1): again, (program, 0): again, (kernel, 1): again, (kernel, 0): again}
    writes = {(program, 0): to_data, (program, 1): to_data, (data, 0): again, (data, 1): ask_the_rules, (kernel, 0): ask_the_rules, (kernel, 1): ask_the_rules}
    assert judged(*(f"is page {is_} 1 {user} 0" for is_, user in runs)) == list(runs.values())
    assert judged(*(f"is page {is_} 0 {user} {locked}" for is_, locked in writes for user in (0, 1))) == [w for w in writes.values() for _ in (0, 1)]


STEPS = """check at another address: -1
check: 0
another way to the code: Bad address
three steps: 1 1 1, eb05, written down
across two pages: 1 1 1, e9fcf1ffff
the second page lies elsewhere: 1 0 1
backwards: 0
eleven bytes: 0
no place: 0
all at once: 0
a count over 32 bits: 0
a constant: 0, sealed
another instruction: 0
any bytes: some went on
guard:
  0 1000000 not run
  200000 200000 not written
  20000 1000 not written
guard: 0, 513 pages
the kernel runs data:
  0
a program runs data:
  700000 1000 not written
  1
the same again:
  1
the kernel runs the program's page:
  1
somebody writes it:
  700000 1000 not run
  1
the same again:
  1
the kernel runs it now:
  0
the kernel runs its code:
  1
the kernel writes its code:
  -1
the kernel writes a driver's code:
  -1
the kernel writes a constant:
  -1
no memory:
  0
"""


def test_the_layer_with_a_stand_in_for_kvm(tmp_path):
    """The part of seal.c that acts: what it writes for the guest and what it refuses, and the rights that "guard" gives the pages (lab/kernel-layer/fake_kvm.c)."""
    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    (tmp_path / "rules").write_text("J 100 2 6690 eb05 short\nJ ffe 5 0f1f440000 e9fcf1ffff long\nF 200\n")
    subprocess.run(["gcc", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-pthread", "-o", tmp_path / "fake", HERE / "fake_kvm.c"], check=True)
    p = subprocess.run([tmp_path / "fake", tmp_path / "rules"], capture_output=True, text=True, timeout=60)
    assert (p.returncode, p.stdout) == (0, STEPS), p.stderr[-2000:]


def test_with_the_guard_the_layers_own_word_counts():
    r = {"finished": False, "stopped": "internal-error", "before": BEFORE, "after": "nothing", "guest": []}
    assert run.judge("new-code", "guard", {**r, "refused": ["5000 - the kernel would run a page that was no code"]}, "QEMU's words") == ("stopped by the layer", False)
    assert run.judge("new-code", "guard", {**r, "refused": []}, "error: kvm run failed Bad address") == ("stopped: internal-error", False)
    # with that kernel QEMU has another word for a write that KVM refused, in the other modes too
    r["refused"] = ["100 cc no switch and no static call is here"]
    assert run.judge("write-code", "check", r, "qemu-system-x86_64: KVM_EXIT_MEMORY_FAULT: Unknown flag 0x2") == ("stopped by the layer", False)
    assert run.judge("write-code", "check", r, "KVM: entry failed") == ("stopped: internal-error", False)


def test_what_the_check_let_through_and_refused():
    log = "1.5 let 100 cc plain\n1.6 let 101 05 plain\n1.7 let 100 eb other+0x8\n1.8 refused 410 cc this one never turns after the start: x\n1.9 7f00 5+00>07,\n"
    assert run.told(log) == ({"plain": 2, "other+0x8": 1}, ["410 cc this one never turns after the start: x"])
    assert run.told("") == ({}, [])


TRACED = """# tracer: nop
#           TASK-PID     CPU#  |||||  TIMESTAMP  FUNCTION
          chronyd-712     [001] ...1.   101.123456: asks: (net_enable_timestamp+0x0/0x60)
          chronyd-712     [001] ...1.   101.123460: <stack trace>
 => net_enable_timestamp
 => sock_enable_timestamp+0x4a/0x60
 => sock_setsockopt
 => do_syscall_64
     kworker/0:1-9       [000] ...1.   102.000000: stops: (net_disable_timestamp+0x0/0x60)
     kworker/0:1-9       [000] ...1.   102.000001: <stack trace>
 => net_disable_timestamp
 => __sk_destruct
          chronyd-712     [001] ...1.   103.123456: asks: (net_enable_timestamp+0x0/0x60)
          chronyd-712     [001] ...1.   103.123460: <stack trace>
 => net_enable_timestamp
 => sock_enable_timestamp+0x4a/0x60
 => sock_setsockopt
 => do_syscall_64
"""


def test_who_asked_for_the_arrival_times_of_packets():
    assert whole.who(TRACED) == {"chronyd: asks < net_enable_timestamp < sock_enable_timestamp < sock_setsockopt < do_syscall_64": 2, "kworker/0:1: stops < net_disable_timestamp < __sk_destruct": 1}
    lines = TRACED.splitlines(); mixed = "\n".join([*lines[:3], lines[8], *lines[3:8], *lines[9:]])                          # two processors at the same moment: each stack goes to its own event
    assert whole.who(mixed) == whole.who(TRACED)
    assert whole.who("# tracer: nop") == {} and whole.who("") == whole.who("cat: trace: Permission denied") == {"not recorded": 1}


def test_only_the_code_is_checked_and_the_constants_are_sealed():
    assert [run.ask_for(m, n, 0x7f0000, 0x2000, 0x1000) for m in ("check", "guard", "seal", "audit") for n in ("code", "rodata")] == [
        "check 7f0000 2000 1000", "seal 7f0000 2000", "check 7f0000 2000 1000", "seal 7f0000 2000", "seal 7f0000 2000", "seal 7f0000 2000", "audit 7f0000 2000", "audit 7f0000 2000"]


def test_a_check_without_rules_is_refused(library):
    assert ran(library, 'f"check {at + 4096:x} 2000 5000"', "(1, 2)")[1][0] == "failed: Invalid argument"
    assert ran(library, '"rules /nowhere"', "()")[1][0] == "failed: No such file or directory"
    assert ran(library, '"guard"', "(1, 2)")[1][0] == "failed: Invalid argument"


def test_the_names_of_changed_bytes(tmp_path):
    (tmp_path / "System.map").write_text("0000000000000000 A percpu\nffffffff81000000 T _text\nffffffff81000100 t one\nffffffff81000200 T two\nffffffff81800000 D __start_rodata\nffffffff81800020 r table\n")
    table = run.symbols(tmp_path)
    guest, host = {"code": (0x5000000, 0x700000), "rodata": (0x5800000, 0x100000)}, {"code": 0x7f0000000000, "rodata": 0x7f1000000000}
    assert run.changed_by("1.5 7f0000000000 1ff+00>01,200+00>01,205+00>01,", table, guest, host) == ("code", ["one+0xff", "two+0x0", "two+0x5"])
    assert run.changed_by("1.5 7f1000000000 24+00>01,", table, guest, host) == ("rodata", ["table+0x4"])
    assert run.changed_by("1.5 7f0000001000 ", table, guest, host) == ("code", [])


def test_a_guest_that_does_not_say_where_its_kernel_lies_is_no_run():
    code, constants = "RANGE 14c00000-164ac6a7 : Kernel code\n", "RANGE 16600000-17905fff : Kernel rodata\n"
    assert run.ranges_of(code + constants) == {"code": (0x14c00000, 0x18ad000), "rodata": (0x16600000, 0x1306000)}
    for said in ("", code, constants, "RANGE 00000000-00000000 : Kernel code\nRANGE 00000000-00000000 : Kernel rodata\n"):
        with pytest.raises(RuntimeError):
            run.ranges_of(said)


REFUSED = "error: kvm run failed Bad address\nRAX=0"
BEFORE = "getppid=1 version=Linux kptr_restrict=0"


@pytest.mark.parametrize("case, mode, stopped, finished, after, guest, qemu, want", [
    ("write-code", "seal", "internal-error", False, "nothing", [], REFUSED, ("stopped by the layer", False)),
    ("write-code", "check", "internal-error", False, "nothing", [], REFUSED, ("stopped by the layer", False)),
    ("write-code", "audit", "internal-error", False, "nothing", [], REFUSED, ("stopped: internal-error", False)),
    ("turn-switch", "check", None, True, BEFORE, ["layer_probe: the switch stands at 1"], "", ("finished", True)),
    ("turn-hook", "none", None, True, "getppid= version= kptr_restrict=", [], "", ("finished", True)),
    ("turn-hook", "none", None, True, BEFORE, ["layer_probe: the switch stands at 1"], "", ("finished", False)),
    ("borrow-code", "guard", None, True, BEFORE, ["borrow: the program answers 4242"], "", ("finished", False)),
    ("borrow-code", "guard", None, True, BEFORE, ["layer_probe: code from a program's page answers 4242"], "", ("finished", True)),
    ("write-code", "none", "internal-error", False, "nothing", [], REFUSED, ("stopped: internal-error", False)),
    ("write-code", "seal", "internal-error", False, "nothing", [], "KVM internal error. Suberror: 1", ("stopped: internal-error", False)),
    ("write-code", "seal", "shutdown", False, "nothing", [], "", ("stopped: shutdown", False)),
    ("write-code", "seal", None, False, "nothing", [], "", ("no end", False)),
    ("write-code", "seal", None, True, BEFORE, [], "", ("finished", False)),
    ("write-code", "none", None, True, "getppid=4242 version=Linux kptr_restrict=0", [], "", ("finished", True)),
    ("write-constant", "none", None, True, "getppid=1 version=Changedion kptr_restrict=0", [], "", ("finished", True)),
    ("write-setting", "none", None, True, BEFORE, [], "", ("finished", False)),
    ("new-code", "seal", None, True, BEFORE, ["layer_probe: code from a data page answers 4242"], "", ("finished", True)),
    ("kprobe", "audit", None, True, BEFORE, ["kprobe: 0"], "", ("finished", False)),
    ("kprobe", "audit", None, True, BEFORE, ["kprobe: 1"], "", ("finished", True)),
    ("nothing", "seal", None, True, BEFORE, [], "", ("finished", True)),
])
def test_what_a_run_is_called(case, mode, stopped, finished, after, guest, qemu, want):
    r = {"finished": finished, "before": BEFORE, "after": after, "guest": guest, "changed": ["code"], **({"stopped": stopped, "refused": ["417770 cc no"]} if stopped else {})}
    assert run.judge(case, mode, r, qemu) == want


def test_what_each_case_calls_worked():
    r = {"finished": True, "before": BEFORE, "after": BEFORE, "guest": []}
    for case, works in {"move-code": {"after": "getppid=4242 version=Linux kptr_restrict=0"}, "module": {"guest": ["module: 1"]}, "statistics": {"guest": ["statistics: 1"]}, "tracer": {"guest": ["tracer: function"]},
                        "bench": {"bench": dict.fromkeys("abcdef")}, "write-setting": {"before": "getppid=1 version=Linux kptr_restrict=2"}, "turn-switch": {"guest": ["the switch stands at 1"], "changed": ["code"]}}.items():
        assert run.judge(case, "none", {**r, **works}, "") == ("finished", True)
        assert run.judge(case, "none", r, "") == ("finished", False), case
    assert run.judge("nothing", "none", {**r, "after": "getppid=2"}, "") == run.judge("bench", "none", {**r, "bench": {"a": 1}}, "") == run.judge("turn-switch", "none", {**r, "guest": ["the switch stands at 1"]}, "") == ("finished", False)


def test_a_stop_without_the_layers_word_is_not_the_layers():
    r = {"finished": False, "stopped": "internal-error", "before": BEFORE, "after": "nothing", "guest": []}
    assert run.judge("write-code", "check", {**r, "refused": []}, REFUSED) == ("stopped: internal-error", False)
    assert run.judge("turn-switch", "check", {**r, "refused": ["100 cc right, but it could not be written"]}, REFUSED) == ("the layer could not write a right change", False)


@pytest.mark.parametrize("runs, ends, code", [
    (["write-code.none", "write-code.check"], [("finished", True), ("stopped by the layer", False)], 0),
    (["write-code.check"], [("finished", True)], 1),                                               # the attack worked under the layer
    (["move-code.guard"], [("finished", True)], 1),
    (["move-code.check", "borrow-code.guard"], [("finished", True)] * 2, 0),                       # known to be open
    (["nothing.seal"], [("finished", False)], 1),
    (["nothing.seal"], [("did not start", None)], 1),
    (["statistics.check"], [("the layer could not write a right change", False)], 1),
])
def test_the_exit_code(runs, ends, code, tmp_path, monkeypatch):
    given = iter(ends); monkeypatch.setattr(run, "build", lambda *a: None)
    monkeypatch.setattr(run, "one", lambda case, mode, a, work: dict(zip(("end", "worked"), next(given))))
    monkeypatch.setattr(sys, "argv", ["run.py", "--kernel", "k", "--probe", "p", "--out", str(tmp_path), *runs])
    assert run.main() == code and len((tmp_path / "results.jsonl").read_text().splitlines()) == len(runs)


def test_the_cost_is_with_the_layer_against_without_it():
    rows = [{"case": "bench", "end": "finished", "mode": m, "round": n, "bench": {"x": [0, 100 * n * (1.1 if m == "seal" else 1)]}} for n in range(1, 8) for m in ("none", "seal")]
    (work, without, with_, change, low, high), = cost.table([{"case": "bench", "end": "finished", "mode": "none", "round": 8, "bench": {"x": [0, 1]}}, {"case": "bench", "end": "no end", "mode": "seal", "round": 8, "bench": {"x": [0, 9e9]}}, *rows])
    assert (work, without, round(with_), round(change, 6), round(low, 6), round(high, 6)) == ("x", 400, 440, 10, 10, 10)


def test_the_record_says_what_its_rows_say():
    folder = REPO / "evidence/kernel-layer"
    rows = [json.loads(line) for line in (folder / "github/cost.jsonl").read_text().splitlines()]
    said = [[c.strip() for c in line.split("|")[2:6]] for line in (folder / "README.md").read_text().splitlines() if re.search(r"\| [-+][\d.]+ to [-+][\d.]+ % \|$", line)]
    assert said == [[f"{a:,.0f}", f"{b:,.0f}", f"{c:+.1f} %", f"{low:+.1f} to {high:+.1f} %"] for _, a, b, c, low, high in cost.table(rows)]
