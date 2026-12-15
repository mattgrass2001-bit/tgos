"""Literal Python transcriptions of the C code fetched on 2026-12-15 (kmod v34 libkmod/libkmod-config.c
kmod_config_parse_kcmdline() + kcmdline_parse_result() + shared/util.c underscores(); dracut-ng 111 src/util/util.c
next_arg()/getarg(); systemd v262 src/basic/extract-word.c extract_first_word() with EXTRACT_UNQUOTE|EXTRACT_RELAX|
EXTRACT_RETAIN_ESCAPE). Used only to compare with the ports in src/tgos/policy/cmdline.py."""

KERNEL_SPACE = set(b" \t\n\v\f\r\xa0")


def kmod34(line: bytes):
    """Returns [(modname after underscores(), option text)] in order (blacklist entries left out)."""
    buf = bytearray(line + b"\n" + b"\0")          # /proc/cmdline ends with a newline; read_str_safe NUL-terminates
    out = []
    IGNORE, MOD, PARAM, VALUE, COMPLETE = range(5)
    state, p_quote_start, modname, param, value = MOD, None, 0, None, None
    is_quoted, it, p = False, True, 0
    while it:
        c = buf[p]
        if c == ord('"'):
            is_quoted = not is_quoted
            if is_quoted and state == MOD and p == modname:
                p_quote_start, modname = p, p + 1
            elif state != VALUE:
                state = IGNORE
        elif c in (0, ord(' '), ord('\n'), ord('\t'), ord('\v'), ord('\f'), ord('\r')):
            if c == 0:
                it = False
            if is_quoted and state == VALUE:
                pass
            elif is_quoted:
                state = IGNORE
            elif state in (VALUE, PARAM):
                buf[p] = 0
                state = COMPLETE
            else:
                modname, state, p_quote_start = p + 1, MOD, None
        elif c == ord('.'):
            if state == MOD:
                buf[p] = 0
                param, state = p + 1, PARAM
            elif state == PARAM:
                state = IGNORE
        elif c == ord('='):
            if state == PARAM:
                value, state = p + 1, VALUE
            elif state == MOD:
                state = IGNORE
        if state == COMPLETE:
            if p_quote_start is not None and p_quote_start < modname:
                n = value - modname
                buf[p_quote_start:p_quote_start + n] = buf[modname:modname + n]
                value -= 1; modname -= 1; param -= 1
                buf[value] = ord('"')
            m = bytes(buf[modname:buf.index(0, modname)])
            prm = bytes(buf[param:buf.index(0, param)])
            if not (m == b"modprobe" and prm.startswith(b"blacklist=")):
                u = underscores(m)
                if u is not None:
                    out.append((u.decode("latin-1"), prm.decode("latin-1")))
            modname, state, p_quote_start = p + 1, MOD, None
        p += 1
    return out


def underscores(s: bytes):
    s = bytearray(s)
    i = 0
    while i < len(s):
        c = s[i]
        if c == ord('-'):
            s[i] = ord('_')
        elif c == ord(']'):
            return None
        elif c == ord('['):
            j = s.find(b"]", i)
            if j < 0:
                return None
            i = j
        i += 1
    return bytes(s)


def dracut111_next_arg(s: bytes, pos: int):
    """dracut-ng 111 next_arg() on s[pos:] (kernel_isspace: the kernel's ctype table, 0xA0 included)."""
    n = len(s)
    args = pos
    in_quote = quoted = False
    if args < n and s[args] == ord('"'):
        args += 1; in_quote = quoted = True
    i, equals = 0, 0
    while args + i < n:
        c = s[args + i]
        if c in KERNEL_SPACE and not in_quote:
            break
        if equals == 0 and c == ord('='):
            equals = i
        if c == ord('"'):
            in_quote = not in_quote
        i += 1
    cut = set()
    val = None
    if equals:
        cut.add(args + equals)
        val = args + equals + 1
        if val < n and s[val] == ord('"') and val < args + i + 1:   # **val == '"' (val may point at the token's end)
            val += 1
            if i > 0 and s[args + i - 1] == ord('"'):
                cut.add(args + i - 1)
    if quoted and i > 0 and s[args + i - 1] == ord('"'):
        cut.add(args + i - 1)
    end = args + i
    def cstr(start):
        stops = [x for x in cut if x >= start] + [end]
        return s[start:min(stops)]
    key = cstr(args)
    value = None if val is None else cstr(val)
    nxt = end + 1 if end < n else end
    while nxt < n and s[nxt] in KERNEL_SPACE:
        nxt += 1
    return key, value, nxt


def dracut111_words(proc: bytes):
    """Every (key, value) dracut-getarg compares, for CMDLINE = '   ' + /proc/cmdline as getcmdline() joins it (the
    lines of /proc/cmdline, each with leading and trailing space/tab stripped by 'read -r', joined by single spaces)."""
    lines = (proc + b"\n").split(b"\n")
    cmdline = b"  " + b" ".join(l.strip(b" \t") for l in lines if l.strip(b" \t") or True)
    out, pos = [], 0
    while True:
        k, v, pos = dracut111_next_arg(cmdline, pos)
        out.append((k.decode("latin-1"), None if v is None else v.decode("latin-1")))
        if pos >= len(cmdline):
            return out


WHITESPACE = " \t\n\r"


def systemd262(line: str):
    """strv_split_full(.., EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE) on /proc/cmdline (with its newline)."""
    line = line + "\n"
    out, p, n = [], 0, len(line)
    while True:
        while p < n and line[p] in WHITESPACE:
            p += 1
        if p >= n:
            return out
        s, quote = [], ""
        while p < n:
            c = line[p]
            if quote:
                if c == quote:
                    quote = ""
                else:
                    s.append(c)
                p += 1
                continue
            if c in "'\"":
                quote = c
                p += 1
                continue
            if c in WHITESPACE:
                break
            s.append(c)
            p += 1
        out.append("".join(s))
