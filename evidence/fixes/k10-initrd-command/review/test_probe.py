import sys
sys.path[:0] = ["/tmp/wt-k10/tests", "/tmp/wt-k10/src"]
import pytest
import test_k10_initrd_command as T
from test_boot_files import V018, local
from tgos.eventlog import tcg
from tgos.policy import measured, bootfiles
from tgos.policy.checks import PASS, FAIL
import test_ima_seal as S

LOG, P = T.LOG018, T.P018

def run(log):
    c, v = local(log, vec=V018); return c["K-10"].status, v["state"], c["K-10"].detail[:160]

CASES = {
 "initrd16 (not registered on x86_64 EFI)": f"initrd16 {P}",
 "tab inside arg": P + "\tx",
 "bare device (hd0,gpt3)": "(hd0,gpt3)",
 "memdisk": "(memdisk)/x",
 "dotdot": "(hd0,gpt3)/../x",
 "blocklist": "(hd0,gpt3)+1",
 "newline in arg": P + "\n-x",
 "NUL-ish unicode": P + "  ",
}
@pytest.mark.parametrize("name", list(CASES))
def test_case(name):
    a = CASES[name]
    log = T.with_initrd(LOG, a) if not a.startswith("initrd16") else S.rewrite(LOG, replace={T.initrd_index(LOG): T.ipl8(a)})
    print("\nPROBE", name, "->", run(log))

def test_only_variants():
    # the bare (hd0,gpt3) and others as the SOLE argument of the command (count 1): what passes?
    for a in ["(hd0,gpt3)", "(memdisk)/x", "(hd0,gpt3)/../x", "(hd0,gpt3)+1", "/"]:
        print("SOLE", a, run(T.with_initrd(LOG, a)))

def test_fake_pair_via_linux16():
    # linux16 + a fake 'command' equal to its argument string, instead of the real linux: no kernel is loaded by GRUB on EFI
    lin = next(e for e in tcg.parse(LOG).by_pcr(8) if e.data.startswith(b"grub_cmd: linux "))
    body = lin.data.rstrip(b"\x00").decode()[len("grub_cmd: "):]
    new = body.replace("linux ", "linux16 ", 1)
    print("linux16:", run(S.rewrite(LOG, replace={lin.index: T.ipl8(new)})))
    print("linuxefi ->", run(S.rewrite(LOG, replace={lin.index: T.ipl8(body.replace("linux ", "linuxefi ", 1))})))

def test_separator_hidden_event_after_initrd():
    i = T.initrd_index(LOG); nxt = next(e.index for e in tcg.parse(LOG).events if e.index > i)
    # an extra PCR 8 event with the separator digest (4 zero bytes) typed EV_IPL: dropped from the grammar
    rec = S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: cat x\x00", b"\x00\x00\x00\x00")
    print("separator-digest PCR8 extra:", run(S.rewrite(LOG, insert_before={nxt: rec})))
