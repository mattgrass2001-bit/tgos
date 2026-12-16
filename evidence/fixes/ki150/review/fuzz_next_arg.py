import random, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[4] / "src"))
from tgos.policy import cmdline as C
SP = set(" \t\n\v\f\r\xa0")
def ref_parse(s):
    # direct transliteration of lib/cmdline.c next_arg() + kernel/params.c parse_args() on a mutable buffer
    buf = list(s) + ["\0"]
    out = []
    pos = 0
    while buf[pos] in SP and buf[pos] != "\0": pos += 1
    while buf[pos] != "\0":
        a = pos; in_quote = quoted = False; equals = 0
        if buf[a] == '"': a += 1; in_quote = quoted = True
        i = 0
        while buf[a+i] != "\0":
            c = buf[a+i]
            if c in SP and not in_quote: break
            if equals == 0 and c == "=": equals = i
            if c == '"': in_quote = not in_quote
            i += 1
        pstart = a
        if not equals: val = None; vstart=None
        else:
            buf[a+equals] = "\0"; vstart = a+equals+1
            if buf[vstart] == '"':
                vstart += 1
                if buf[a+i-1] == '"': buf[a+i-1] = "\0"
        if quoted and i > 0 and buf[a+i-1] == '"': buf[a+i-1] = "\0"
        def cs(p):
            r = []
            while buf[p] != "\0": r.append(buf[p]); p += 1
            return "".join(r)
        if buf[a+i] != "\0":
            buf[a+i] = "\0"; nxt = a+i+1
        else: nxt = a+i
        param = cs(pstart); val = None if vstart is None else cs(vstart)
        while buf[nxt] in SP and buf[nxt] != "\0": nxt += 1
        pos = nxt
        if val is None and param == "--": return out, True
        out.append((param, val))
    return out, False
random.seed(1)
alpha = ['"', '=', ' ', 'r','o','t','-','_','U','x','\t','\xa0','i','n','d']
bad = 0
for n in range(200000):
    s = "".join(random.choice(alpha) for _ in range(random.randint(0, 14)))
    r, dashes = ref_parse(s)
    p, rest = C.parse_args(s)
    if r != p or dashes != (rest is not None):
        bad += 1
        if bad < 6: print("DIFF", repr(s), r, p)
print("diffs", bad)
