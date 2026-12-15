"""Replay a drive.py transcript through a VT100 emulator and print the screen at each key press, at given times, and at
the end. usage: screens.py <transcript> [t1 t2 ...]"""
import ast, sys, pyte
lines = open(sys.argv[1]).read().splitlines()
times = sorted(float(t) for t in sys.argv[2:])
scr = pyte.Screen(80, 25); st = pyte.ByteStream(scr)
def dump(label):
    print(f"===== {label}")
    for row in scr.display:
        if row.strip():
            print("|" + row.rstrip())
for l in lines:
    t, kind, rest = l.split(" ", 2) if not l.startswith(" ") else l.lstrip().split(" ", 2)
    t = float(t)
    while times and times[0] <= t:
        dump(f"screen at {times.pop(0):.2f}s")
    if kind == "out":
        st.feed(ast.literal_eval(rest).encode("latin-1"))
    elif kind == "key":
        dump(f"screen at {t:.2f}s, just before key {ast.literal_eval(rest)!r}")
    else:
        dump(f"{t:.2f}s {kind} {rest}")
