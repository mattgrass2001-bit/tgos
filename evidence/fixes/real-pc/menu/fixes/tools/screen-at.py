"""Replay a drive.py transcript in an 80x25 VT100 screen and print all 25 rows, numbered, at the given time.
usage: screen-at.py <transcript> <seconds>"""
import ast, sys, pyte
scr = pyte.Screen(80, 25); st = pyte.ByteStream(scr); at = float(sys.argv[2])
for line in open(sys.argv[1]).read().splitlines():
    t, kind, rest = line.lstrip().split(" ", 2)
    if float(t) > at:
        break
    if kind == "out":
        st.feed(ast.literal_eval(rest).encode("latin-1"))
print(f"===== {sys.argv[1]} at {at:.2f}s, 80 x 25, every row")
for n, row in enumerate(scr.display, 1):
    print(f"{n:2d}|{row.rstrip()}")
