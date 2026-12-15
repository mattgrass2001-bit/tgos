"""Build the fake system of tests/test_bootentries.py in a temp dir, run regenerate, print custom.cfg to stdout.
usage: mkblock.py <tree> [KEY_WAIT_SECONDS]"""
import sys, tempfile, pathlib
tree = pathlib.Path(sys.argv[1])
sys.path[:0] = [str(tree / "src"), str(tree / "tests")]
import test_bootentries as T
from tgos import bootentries as be
if len(sys.argv) > 2:
    be.KEY_WAIT_SECONDS = int(sys.argv[2])
d = pathlib.Path(tempfile.mkdtemp(prefix="blk-", dir="work"))
system = T.system.__wrapped__(d)
be.regenerate(*system, remount=lambda p: None)
sys.stdout.write((system[0] / "grub2" / "custom.cfg").read_text())
