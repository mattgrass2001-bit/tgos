"""diff-system S4: bootentries.py pure-function behaviour (round-4 L3 changes): splice/remove byte-exactness,
multi-block and CRLF handling, and classify_deployments suppression when the default deployment is not TGOS.
Run inside tgos-lab: PYTHONPATH=<tree>/src python3 s4_bootentries.py"""
from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__import__("os").environ.get("TGOS_SRC", "/srv/tgos-lab/repo/src"))
sys.path[:0] = [str(SRC)]
from tgos import bootentries as be

B, E = be.BEGIN_MARK, be.END_MARK
ok = True


def check(name, cond, extra=""):
    global ok
    ok = ok and cond
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}{(' - ' + extra) if extra else ''}")


print("## splice_block: replace / append / remove, byte-exact outside the block")
pre, post = "set x=1\n", "\nmenuentry other {}\n"
blk = f"{B}\nfoo\n{E}\n"
existing = pre + blk + post
# replace with a new block
blk2 = f"{B}\nbar\n{E}\n"
out = be.splice_block(existing, blk2)
check("replace keeps pre/post byte-exact", out == pre + blk2 + post, repr(out))
# remove (empty block) keeps pre/post exactly
out = be.splice_block(existing, "")
check("remove keeps pre+post byte-exact", out == pre + post, repr(out))

print("\n## duplicate blocks: splice collapses to one, remove deletes all")
dup = pre + blk + "middle\n" + blk + post
out = be.splice_block(dup, blk2)
check("duplicate -> one block (first position), both originals gone",
      out == pre + blk2 + "middle\n" + post, repr(out))
out = be.splice_block(dup, "")
check("remove all duplicates", out == pre + "middle\n" + post, repr(out))

print("\n## CRLF content is carried through unchanged")
crlf = "set x=1\r\n" + f"{B}\r\nfoo\r\n{E}\r\n" + "tail\r\n"
out = be.splice_block(crlf, "")
check("CRLF non-block bytes preserved on remove", out == "set x=1\r\ntail\r\n", repr(out))

print("\n## unterminated / nested markers refuse (file left alone)")
try:
    be.block_spans(pre + B + "\nno end\n")
    check("unterminated raises", False)
except be.BootEntriesError:
    check("unterminated raises BootEntriesError", True)
try:
    be.block_spans(pre + B + "\n" + B + "\n" + E + "\n")
    check("nested raises", False)
except be.BootEntriesError:
    check("nested raises BootEntriesError", True)

print("\n## render_block: no general entries -> empty block (removes next_entry handling too)")
check("render_block([]) == ''", be.render_block([]) == "")
g = be.GeneralEntry(id="tgos-general-0", title="T", source="x.conf", linux="/boot/ostree/d/vmlinuz-1",
                    initrd=["/boot/ostree/d/initramfs-1.img"], options="root=UUID=x tgos.mode=general", removed=["lockdown=integrity"],
                    ostree_index=0)
blkG = be.render_block([g])
check("render_block wraps menuentry in '[ -f ($root)<kernel> ]'",
      "if [ -f ($root)/boot/ostree/d/vmlinuz-1 ]; then" in blkG and "\nfi" in blkG,
      blkG.split(chr(10))[8] if len(blkG.split(chr(10))) > 8 else "")
check("next_entry handling present when there is a block", 'if [ -n "${next_entry}" ]; then' in blkG)


print("\n## classify_deployments: default deployment not TGOS -> no General entries at all")


def bls(name, title, options):
    return be.BlsEntry(path=f"/boot/loader/entries/{name}", title=title, version="1",
                       linux="/boot/ostree/x/vmlinuz-1", initrd=["/boot/ostree/x/initramfs-1.img"], options=options)


# build two deployments; classify with a sysroot where NONE resolves, to exercise is_tgos via a stub
import types  # noqa: E402
entries = [bls("0.conf", "TGOS (ostree:0)", "ostree=/ostree/boot.1/default/abc/0 root=UUID=x tgos.mode=protected"),
           bls("1.conf", "TGOS (ostree:1)", "ostree=/ostree/boot.1/default/abc/1 root=UUID=x tgos.mode=protected")]


def fake_classify(default_tgos, second_tgos):
    tgos_by_name = {"0.conf": default_tgos, "1.conf": second_tgos}
    orig_root, orig_is = be.deployment_root, be.is_tgos_root
    be.deployment_root = lambda e, sr: Path(f"/fake/{e.name}")
    be.is_tgos_root = lambda root: tgos_by_name[Path(root).name]
    try:
        return be.classify_deployments(entries, Path("/fake"))
    finally:
        be.deployment_root, be.is_tgos_root = orig_root, orig_is


deps = fake_classify(True, True)
check("both TGOS -> both get entries", all(not d.reason for d in deps), str([d.reason for d in deps]))
deps = fake_classify(False, True)
check("default not TGOS -> entry[0] suppressed", bool(deps[0].reason))
check("default not TGOS -> entry[1] ALSO suppressed (nothing maintains block)", bool(deps[1].reason), deps[1].reason)
deps = fake_classify(True, False)
check("default TGOS, second not -> entry[0] kept", not deps[0].reason)
check("default TGOS, second not -> entry[1] suppressed (not TGOS)", bool(deps[1].reason))

print("\nRESULT:", "ALL PASS" if ok else "SOME FAIL")
sys.exit(0 if ok else 1)
