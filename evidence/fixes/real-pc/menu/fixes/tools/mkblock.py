"""Build the fake system of tests/test_bootentries.py in a temp dir, run regenerate, print custom.cfg (from the prover's
mkblock.py). usage: mkblock.py <tree> <workdir>"""
import sys, tempfile, pathlib
tree, work = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path[:0] = [str(tree / "src"), str(tree / "tests")]
import test_bootentries as T
from tgos import bootentries as be
d = pathlib.Path(tempfile.mkdtemp(prefix="blk-", dir=work))
system = T.system.__wrapped__(d)
be.regenerate(*system, remount=lambda p: None)
sys.stdout.write((system[0] / "grub2" / "custom.cfg").read_text())
