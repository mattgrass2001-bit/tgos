"""Out of scope of the CMD-1/CMD-2 fix (pre-existing, D-009 design): on a line without tgos.mode=protected the unit-control
words are not judged, so systemd.wants=debug-shell.service (systemd v262 debug-generator.c: streq(key, "systemd.wants") adds
the unit) gives the same root shell on tty9 as systemd.debug_shell, which K-6 counts on every line - and the verdict is met.
Run from the review tree with PYTHONPATH=src."""
import sys
sys.path.insert(0, "tests")
from test_cmdline_semantics import appraise, STOCK_ARGV, without
U = STOCK_ARGV + without("tgos.mode")
for w in (["systemd.wants=debug-shell.service"], ["systemd.debug_shell"]):
    mb, c, v = appraise(U + w)
    print(w, "K-6:", c["K-6"].status, "verdict:", v["state"])
