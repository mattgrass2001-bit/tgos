"""Minimal stdlib-only PDF text extractor (FlateDecode content streams, Tj/TJ/'/" operators, ToUnicode CMaps).
Used only to read the public TCG PFP 1.06 r52 spec for citations (no PDF tooling in the lab). Usage: pdftext.py FILE OUT."""
import re
import sys
import zlib

data = open(sys.argv[1], "rb").read()
objs = {}
for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b", data):
    objs.setdefault(int(m.group(1)), m.end())


def stream_of(start):
    end = data.find(b"endobj", start)
    s = data.find(b"stream", start, end)
    if s < 0:
        return data[start:end], None      # (dictionary text, no stream)
    hdr = data[start:s]
    s += 6
    if data[s:s + 2] == b"\r\n":
        s += 2
    elif data[s:s + 1] in (b"\n", b"\r"):
        s += 1
    e = data.find(b"endstream", s)
    raw = data[s:e]
    if b"FlateDecode" in hdr:
        try:
            raw = zlib.decompressobj().decompress(raw)
        except zlib.error:
            return hdr, None
    return hdr, raw


# object streams (compressed objects): map obj number -> bytes
inner = {}
for num, start in list(objs.items()):
    hdr, raw = stream_of(start)
    if hdr and raw and b"/ObjStm" in hdr:
        n = int(re.search(rb"/N\s+(\d+)", hdr).group(1))
        first = int(re.search(rb"/First\s+(\d+)", hdr).group(1))
        nums = list(map(int, raw[:first].split()))
        pairs = [(nums[i], nums[i + 1]) for i in range(0, 2 * n, 2)]
        for i, (onum, off) in enumerate(pairs):
            end = pairs[i + 1][1] if i + 1 < len(pairs) else len(raw) - first
            inner[onum] = raw[first + off:first + end]


def obj_text(num):
    if num in inner:
        return inner[num], None
    if num in objs:
        return stream_of(objs[num])
    return None, None


def parse_cmap(raw):
    out = {}
    txt = raw.decode("latin-1")
    for block in re.findall(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            out[int(a, 16)] = bytes.fromhex(b).decode("utf-16-be", "replace")
    for block in re.findall(r"beginbfrange(.*?)endbfrange", txt, re.S):
        for a, b, c in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]+>|\[[^\]]*\])", block):
            lo, hi = int(a, 16), int(b, 16)
            if c.startswith("<"):
                base = int(c[1:-1], 16)
                for i in range(lo, hi + 1):
                    out[i] = chr(base + i - lo)
            else:
                for i, h in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", c)):
                    out[lo + i] = bytes.fromhex(h).decode("utf-16-be", "replace")
    return out


fonts = {}   # font object number -> (cmap, two_byte)
def font_info(num):
    if num in fonts:
        return fonts[num]
    d, _ = obj_text(num)
    d = d or b""
    cmap, two = {}, b"Identity-H" in d or b"Type0" in d
    m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", d)
    if m:
        h, raw = obj_text(int(m.group(1)))
        if raw:
            cmap = parse_cmap(raw)
    fonts[num] = (cmap, two)
    return fonts[num]


def lit(s, i):
    """Parse a PDF literal string starting after '(' at i; return (bytes, new index)."""
    out, depth = bytearray(), 1
    while i < len(s):
        c = s[i]
        if c == 0x5C:
            i += 1
            c = s[i]
            esc = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if c in esc:
                out.append(esc[c])
            elif 0x30 <= c <= 0x37:
                j = i
                while j < i + 3 and j < len(s) and 0x30 <= s[j] <= 0x37:
                    j += 1
                out.append(int(s[i:j], 8) & 0xFF)
                i = j - 1
            elif c in (10, 13):
                pass
            else:
                out.append(c)
        elif c == 0x28:
            depth += 1
            out.append(c)
        elif c == 0x29:
            depth -= 1
            if depth == 0:
                return bytes(out), i + 1
            out.append(c)
        else:
            out.append(c)
        i += 1
    return bytes(out), i


def decode(b, font):
    cmap, two = font
    if two:
        codes = [int.from_bytes(b[i:i + 2], "big") for i in range(0, len(b) - 1, 2)]
    else:
        codes = list(b)
    return "".join(cmap.get(c, chr(c) if (not two and 32 <= c < 127) else "") for c in codes)


pages_out = []
ALL = sorted(set(objs) | set(inner))


def kids_order():
    cat = next((n for n in ALL if re.search(rb"/Type\s*/Catalog", (obj_text(n)[0] or b"")[:3000])), None)
    if cat is None:
        return []
    root = int(re.search(rb"/Pages\s+(\d+)\s+0\s+R", obj_text(cat)[0]).group(1))
    order = []

    def walk(n, depth=0):
        d = obj_text(n)[0] or b""
        if re.search(rb"/Type\s*/Pages(?!\w)", d[:4000]) and depth < 50:
            k = re.search(rb"/Kids\s*\[([^\]]*)\]", d)
            for c in re.findall(rb"(\d+)\s+0\s+R", k.group(1) if k else b""):
                walk(int(c), depth + 1)
        else:
            order.append(n)
    walk(root)
    return order


for num in kids_order():
    d, _ = obj_text(num)
    if not d:
        continue
    fmap = {}
    res = d
    m = re.search(rb"/Resources\s+(\d+)\s+0\s+R", d)
    if m:
        res, _ = obj_text(int(m.group(1)))
        res = res or b""
    fm = re.search(rb"/Font\s*<<(.*?)>>", res, re.S)
    if not fm:
        fm2 = re.search(rb"/Font\s+(\d+)\s+0\s+R", res)
        if fm2:
            fd, _ = obj_text(int(fm2.group(1)))
            fm = re.search(rb"<<(.*?)>>", fd or b"", re.S)
    if fm:
        for name, fnum in re.findall(rb"/([A-Za-z0-9_+.-]+)\s+(\d+)\s+0\s+R", fm.group(1)):
            fmap[name.decode()] = font_info(int(fnum))
    cs = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+\s+0\s+R)", d)
    if not cs:
        continue
    content = b""
    for cn in re.findall(rb"(\d+)\s+0\s+R", cs.group(1)):
        _, raw = obj_text(int(cn))
        content += (raw or b"") + b"\n"
    text, font, i, s = [], ({}, False), 0, content
    toks = []
    while i < len(s):
        c = s[i]
        if c == 0x28:
            b, i = lit(s, i + 1)
            toks.append(("str", b))
            continue
        if c == 0x3C and s[i + 1:i + 2] != b"<":
            j = s.find(b">", i)
            hx = re.sub(rb"\s", b"", s[i + 1:j]) if j > i else b"x"
            if not re.fullmatch(rb"[0-9A-Fa-f]*", hx):
                i += 1
                continue
            toks.append(("str", bytes.fromhex((hx + (b"0" if len(hx) % 2 else b"")).decode())))
            i = j + 1
            continue
        m = re.match(rb"/[^\s/<>\[\]()]+|-?\d*\.?\d+|[A-Za-z'\"*]+|\[|\]", s[i:])
        if m:
            t = m.group(0)
            toks.append(("tok", t))
            i += len(t)
        else:
            i += 1
    stack = []
    for kind, v in toks:
        if kind == "str":
            stack.append(v)
            continue
        if v == b"Tf" and len(stack) >= 2:
            name = stack[-2]
            font = fmap.get(name.decode("latin-1").lstrip("/"), ({}, False)) if isinstance(name, bytes) else font
            stack = []
        elif v in (b"Tj", b"'", b'"'):
            if stack and isinstance(stack[-1], bytes) and not stack[-1].startswith(b"/"):
                text.append(decode(stack[-1], font))
            if v != b"Tj":
                text.append("\n")
            stack = []
        elif v == b"TJ":
            parts = []
            for x in stack:
                if isinstance(x, bytes) and x not in (b"[", b"]"):
                    parts.append(decode(x, font))
                elif isinstance(x, float) and x < -180:
                    parts.append(" ")
            text.append("".join(parts))
            stack = []
        elif v in (b"Td", b"TD", b"T*", b"Tm", b"ET"):
            text.append("\n")
            stack = []
        elif v == b"[" or v == b"]":
            stack.append(v)
        elif re.fullmatch(rb"-?\d*\.?\d+", v):
            stack.append(float(v))
        elif v.startswith(b"/"):
            stack.append(v)
        else:
            stack = [x for x in stack if x in (b"[",)] if v == b"[" else []
    pages_out.append("".join(text))
out = "\n\f\n".join(pages_out)
out = re.sub(r"\n\s*\n+", "\n", out)
open(sys.argv[2], "w", encoding="utf-8").write(out)
print(len(pages_out), "pages,", len(out), "chars")
