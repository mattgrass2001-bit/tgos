"""Kernel command-line parsing with the kernel's own semantics (review policy-1, -3, -4, -6, -10).

GRUB measures into PCR 8 what grub_create_loader_cmdline() built: the `linux` arguments joined by single spaces,
an argument containing a space wrapped in double quotes, and backslash, single and double quote characters
backslash-escaped. The kernel receives "BOOT_IMAGE=" + that string and never un-escapes anything, so a POSIX
tokenizer (shlex) reads a different command line than the kernel does. Everything here is a port of the kernel,
applied to the exact measured bytes (one character per byte, i.e. latin-1):

  lib/cmdline.c next_arg()       every '"' toggles quoting and there is no escape character ("you can't escape");
                                 a token ends at an unquoted isspace() byte, its value starts after its first '=',
                                 and one opening quote of the token or of the value and the token's last quote go.
  lib/ctype.c isspace()          tab, newline, vertical tab, form feed, carriage return, space and 0xA0.
  kernel/params.c parse_args()   leading spaces are skipped; a bare "--" (no value; the quoted form too) stops it:
                                 the rest goes to init and no early, normal, sysctl or bootconfig handler sees it.
  kernel/params.c parameq()      '-' and '_' are equal in the names of early params, module params and __setup
                                 prefixes ...
  fs/proc/proc_sysctl.c          ... but process_sysctl_arg() takes "sysctl" + '.' or '/', replaces '.' by '/' and
                                 opens /proc/sys/<that> by its EXACT name, so sysctl.* names are kept verbatim here.
  arch/x86/lib/cmdline.c         x86 early options (nokaslr in the decompressor, mem_encrypt=, clearcpuid=, ...) are
                                 whole words split at any byte <= 0x20, with no quoting and no "--" stop.

A TGOS protected boot needs none of this: integrity_problems() requires its measured command line to be printable
ASCII words separated by single spaces, without quote or backslash characters, so that every parser agrees.

The kernel is not the only reader (audit 2026-12-15, CMD-1 and CMD-2). /proc/cmdline shows the same line, and user space
reads it there with its own rules and to its end, '--' included: systemd (both ' and " quote), dracut, and kmod, whose
modprobe applies 'module.param=value' options when it loads a module. K-6 judges what these readers apply in their
reading too (userspace_findings(), module_option_findings()). Those ports were written from memory and then checked against
the readers' sources (independent review, second round); no boot has shown them, so they are THEORETICAL; see "the line as
user space reads /proc/cmdline" below.
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from functools import cached_property

KSPACE = frozenset(" \t\n\v\f\r\xa0")        # lib/ctype.c: the _S class (0x09-0x0d, 0x20, 0xa0)
BOOT_IMAGE = "BOOT_IMAGE="                    # GRUB's prefix (grub-core/loader/i386/linux.c LINUX_IMAGE)
X86_COMMAND_LINE_SIZE = 2048                  # arch/x86/include/asm/setup.h; the boot protocol allows 2047 + NUL
# Round 4c (reviews D4BP-3, S4B-1): the measured line, and the /proc/cmdline an attester reports, are attester data of any
# length. The kernel keeps 2047 bytes, and GRUB builds and measures no more (2.12 loader/i386/efi/linux.c passes the kernel's
# own cmdline_size), so a longer line is no GRUB boot: it is malformed and fails MB-2, K-2, K-3, K-4, IO-1 and K-6 whatever it
# says. parse() therefore reads only this much of it, which bounds the memory, the time and the text of every rule. It is more
# than the 8 KiB measured.ima_seal_params() judges, so that its own 'not judged' finding stays.
LINE_LIMIT = 8 * X86_COMMAND_LINE_SIZE
LOCKDOWN_RANK = {"integrity": 1, "confidentiality": 2}


@dataclass
class KernelCmdline:
    """One command line as parse() read it; nothing changes it afterward (the views below are computed once per line)."""
    raw: str                                           # the measured string as text (undecodable bytes as U+FFFD; a line
                                                       # longer than LINE_LIMIT is cut there and says so)
    image: str = ""                                    # BOOT_IMAGE= value: GRUB's kernel path "(hd0,gpt3)/boot/vmlinuz-..."
    params: list[tuple[str, str | None]] = field(default_factory=list)   # kernel parameters in order (_normalise_key)
    init_args: list[str] = field(default_factory=list)                   # after a bare "--": init's, not the kernel's
    data: bytes = b""                                  # the exact bytes that were tokenized (trailing NULs removed, at
                                                       # most LINE_LIMIT of them)
    malformed: list[str] = field(default_factory=list)  # reasons the kernel's view of `data` is not certain
    dashes: bool = False                               # a bare "--" ended kernel parameter parsing
    # Round 4b (DV-R04): `params` as the kernel tokenized them, names NOT normalized ('-' kept), in the same order. What
    # init receives is spelled exactly like this (init/main.c unknown_bootoption() hands over the word itself), and so is
    # what `rpm-ostree kargs --delete=` has to name.
    words: list[tuple[str, str | None]] = field(default_factory=list)
    marked: bool = False                               # tgos.mode=protected stands anywhere on the WHOLE line (see protected)
    # Audit CMD-1/CMD-2: the bytes /proc/cmdline shows (without its newline): "BOOT_IMAGE=" + `data` for GRUB's string.
    # User space reads the line from there (userspace_tokens, kmod_tokens). Empty in a hand-built object: no such readers.
    proc: bytes = b""

    def last(self, key: str) -> str | None:
        """Value of the last occurrence (None if absent; '' for a bare flag)."""
        val = None
        for k, v in self.params:
            if k == key:
                val = "" if v is None else v
        return val

    def all(self, key: str) -> list[str]:
        return ["" if v is None else v for k, v in self.params if k == key]

    def has(self, key: str) -> bool:
        return any(k == key for k, _ in self.params)

    @cached_property
    def _spelled(self) -> tuple[tuple[str, str | None, str], ...]:
        raw = self.words if len(self.words) == len(self.params) else self.params   # a hand-built object has no words
        return tuple((k, v, r) for (k, v), (r, _) in zip(self.params, raw))

    def spelled(self) -> tuple[tuple[str, str | None, str], ...]:
        """(normalized name, value, name as the line spells it) of every kernel parameter, in order."""
        return self._spelled

    @cached_property
    def tokens(self) -> tuple[tuple[str, str | None, str], ...]:
        """(normalized name, value, the whole parameter as the line spells it) of every kernel parameter, in order. The rules
        below all read this one list (review D4BP-3: each used to build its own copy)."""
        return tuple((k, v, _tok(r, v)) for k, v, r in self._spelled)

    @cached_property
    def spelling(self) -> dict[str, str]:
        """{"name=value" with the normalized name: the parameter as the line spells it, the first one} - as_written()'s map."""
        out: dict[str, str] = {}
        for k, v, word in self.tokens:
            out.setdefault(_tok(k, v), word)
        return out

    def list_values(self, key: str) -> list[str]:
        """Cumulative comma-separated values across all occurrences (e.g. intel_iommu=on,sm_on)."""
        out: list[str] = []
        for v in self.all(key):
            out.extend(x for x in v.split(",") if x)
        return out

    @cached_property
    def protected(self) -> bool:
        """The line claims TGOS Protected Gaming Mode: tgos.mode=protected anywhere - as any parameter, or merely inside
        another word (userspace splits the line its own way). Every rule keyed on this is the STRICTER one, so the
        broad reading fails closed."""
        return (self.marked or b"tgos.mode=protected" in self.data
                or any(k == "tgos.mode" and v == "protected" for k, v in self.params))

    def lockdown_level(self) -> str:
        """Effective lockdown requested on the command line (policy-10). security/lockdown/lockdown.c: lockdown_param()
        accepts exactly "integrity" or "confidentiality" (strcmp; 'none' and anything else are -EINVAL, i.e. ignored)
        and lock_kernel_down() refuses any level that is not higher than the current one, so the effective level is
        the HIGHEST valid occurrence, wherever it is on the line - not the last one."""
        best = "none"
        for k, v in self.params:
            if k == "lockdown" and v in LOCKDOWN_RANK and LOCKDOWN_RANK[v] > LOCKDOWN_RANK.get(best, 0):
                best = v
        return best

    def sig_enforce(self) -> bool:
        """module.sig_enforce is module_param(sig_enforce, bool_enable_only) (kernel/module/signing.c): a bare flag
        sets it (KERNEL_PARAM_OPS_FL_NOARG), a value goes through kstrtobool(), and once set it cannot be cleared
        (param_set_bool_enable_only() returns -EROFS). So ANY enabling occurrence enables it (policy-10). Only values
        that every kernel version reads as true count: 't'/'T' (true) arrived in v5.19 and 'e'/'E' (enabled) in v6.16,
        see kstrtobool()."""
        return any(k == "module.sig_enforce" and (v is None or kstrtobool(v, portable=True) is True)
                   for k, v in self.params)

    def sysctl(self, path: str) -> list[str | None]:
        """Values of every parameter process_sysctl_arg() writes to /proc/sys/<path> (e.g. "kernel/kexec_load_disabled"),
        in order. Names are compared exactly after the kernel's own rewrite ('.' -> '/'); '-' is NOT '_' (policy-4)."""
        return [v for k, v in self.params if sysctl_path(k) == path]

    def sysctl_lookalikes(self, path: str) -> list[str]:
        """Parameters that resemble the sysctl /proc/sys/<path> but that the kernel does not apply to it (for example
        sysctl.kernel.kexec-load-disabled=1, or kernel.kexec_load_disabled=1 without the sysctl prefix)."""
        loose = path.replace("/", ".").replace("-", "_").lower()
        out = []
        for k, v in self.params:
            name = k.replace("/", ".").replace("-", "_").lower()
            if sysctl_path(k) != path and name in (loose, "sysctl." + loose):
                out.append(k if v is None else f"{k}={v}")
        return out

    def bootconfig(self) -> bool:
        """lib/bootconfig.c bootconfig_cmdline_requested(): parse_args() + strcmp(param, "bootconfig"), with or without a
        value, before any "--". Spellings the kernel would not honor (case, '-'/'_') count as well: fail closed."""
        return any(k.lower().replace("_", "").replace("-", "") == "bootconfig" for k, _ in self.params)

    @cached_property
    def _x86_words(self) -> tuple[str, ...]:
        return tuple(w for w in re.split(r"[\x00-\x20]+", self.data.decode("latin-1")) if w)

    def x86_words(self) -> tuple[str, ...]:
        """The words arch/x86/lib/cmdline.c (and the decompressor's copy) look options up in: split at every byte
        <= 0x20, with no quoting and no "--" stop."""
        return self._x86_words

    @cached_property
    def userspace_tokens(self) -> tuple[tuple[str, str | None, str, str], ...]:
        """(normalized name, value, the word, reader) of every word that a user-space reader takes from /proc/cmdline, in
        every reading of USERSPACE_READERS (audit CMD-1); each (name, value) pair once, named with the first reading that
        has it. Names are compared as the kernel's are ('-' equals '_': systemd's proc_cmdline_key_streq() does the same,
        dracut's strcmp() less), and a word splits into name and value at its first '=' (dracut-getarg: as next_arg() does).
        systemd reads /proc/cmdline with its trailing newline (read_full_file()); an unclosed quote takes it into the last word."""
        line = self.proc.decode("latin-1")
        with_newline = line + "\n"                     # systemd reads the file whole, newline included (review RC-4)

        def split(words: list[str]) -> list[tuple[str, str | None, str]]:
            return [(name, value if eq else None, w) for w in words for name, eq, value in [w.partition("=")]]
        readings = (("systemd", split(systemd_split(with_newline))),
                    ("systemd-escape", split(systemd_split(with_newline, retain_escape=False))),
                    ("dracut", [(k, v, _tok(k, v)) for k, v in dracut_getarg_split(line)]), ("shell", split(shell_split(line))))
        out: dict[tuple[str, str | None], tuple[str, str | None, str, str]] = {}
        for reader, words in readings:
            for name, value, w in words:
                key = (_normalise_key(name), value)
                out.setdefault(key, (*key, w, reader))
        return tuple(out.values())

    @cached_property
    def kmod_tokens(self) -> tuple[tuple[str, str | None, str], ...]:
        """("module.param" normalized, value, the option as "module.param=value") of every module option that modprobe takes
        from /proc/cmdline (audit CMD-2): kmod_kcmdline() gives the options per module, and the kernel's module loader reads
        each option text with parse_args() (kernel/module/main.c load_module()), i.e. with next_arg() once more."""
        out = []
        for spelled, module, text in _kmod_kcmdline(self.proc.decode("latin-1")):
            for param, value in parse_args(text)[0]:
                out.append((f"{module}.{param.replace('-', '_')}", value, f"{spelled}.{_tok(param, value)}"))
        return tuple(dict.fromkeys(out))


def kstrtobool(v: str | None, portable: bool = False) -> bool | None:
    """lib/kstrtox.c kstrtobool() as in mainline: the first character e E y Y t T 1 -> True, d D n N f F 0 -> False,
    'o'/'O' followed by n/N -> True or f/F -> False; anything else (and no value) is invalid -> None, and the caller's
    value is left unchanged (an early_param handler then only logs "Malformed early option").

    The accepted set grew over time (git history of lib/kstrtox.c, checked 2026-12-03): 'o[nNfF]' since v4.6
    (a81a5a17d44b), 't'/'T'/'f'/'F' ("true"/"false") since v5.19 (0d6ea3ac94ca), 'e'/'E'/'d'/'D' ("enabled"/
    "disabled") since v6.16 (ae5b3500856f). A verifier cannot bind the kernel version (it is not measured as such), and
    a well-known key signs older distribution kernels too, so portable=True keeps only the readings every kernel since
    v4.6 shares (y Y 1 n N 0 and o[nNfF]): no decision then depends on the kernel version."""
    if not v:
        return None
    c0, c1 = v[0], v[1:2]
    if c0 in "yY1" or (c0 in "eEtT" and not portable):
        return True
    if c0 in "nN0" or (c0 in "dDfF" and not portable):
        return False
    if c0 in "oO" and c1:
        if c1 in "nN":
            return True
        if c1 in "fF":
            return False
    return None


# Boolean words whose meaning no reader can dispute (review policy-3 follow-up): every kernel since v4.6 reads them so
# through kstrtobool() (portable=True above), and so does a person. kstrtobool() looks at one or two characters only,
# so the kernel also reads '0x1', '01', 'nonsense' or 'off,pt' as false - such values are malformed, not accepted.
BOOL_WORDS = {"0": False, "n": False, "no": False, "off": False, "1": True, "y": True, "yes": True, "on": True}


def bool_word(v: str | None) -> bool | None:
    """True/False for a canonical boolean word (case-insensitive, as kstrtobool), None for anything else (no value,
    an empty one, a version-dependent spelling such as 'true'/'false'/'enable'/'disable', or a malformed one)."""
    return None if v is None else BOOL_WORDS.get(v.lower())


def _is_sysctl_word(name: str) -> bool:
    return name.startswith("sysctl") and len(name) > 6 and name[6] in "./"


def sysctl_path(name: str) -> str | None:
    """fs/proc/proc_sysctl.c process_sysctl_arg(): "sysctl" then '.' or '/'; the kernel opens "sys/<rest>" with every
    '.' replaced by '/' BELOW ITS OWN proc mount, by exact name. Path lookup skips repeated '/', so 'sysctl..kernel.x'
    and 'sysctl//kernel/x' reach kernel/x, and '..' cannot occur (it became '//'); a trailing separator or an empty
    rest names a directory, which the kernel cannot open for writing, so nothing is applied.

    Returns the RELATIVE path the kernel writes ("kernel/yama/ptrace_scope"), never an absolute one, or None if the
    kernel does not apply `name` as a sysctl. Review IMG-3: this used to return '/a/b' for 'sysctl..a.b', and
    tgos-protected-sysctl's Path('/proc/sys') / '/a/b' then named /a/b, outside /proc/sys."""
    if not _is_sysctl_word(name):
        return None
    parts = name[7:].replace(".", "/").split("/")
    if parts[-1] == "":                                # empty rest or trailing separator: a directory, never applied
        return None
    return "/".join(p for p in parts if p)


def sysctl_assignments(cmd: KernelCmdline) -> dict[str, str]:
    """What process_sysctl_arg() wrote at boot: {sysctl_path(): value} for every sysctl word before any '--', in
    command-line order, the LAST occurrence of a path winning (each one is written in turn; a word without a value or
    with an empty one is refused with -EINVAL). PM-2 and K-9 compare these with the running values."""
    out: dict[str, str] = {}
    for k, v in cmd.params:
        p = sysctl_path(k)
        if p and v:
            out.pop(p, None)
            out[p] = v
    return out


def sysctl_word_problem(name: str) -> str | None:
    """Why a sysctl word is not in the one spelling TGOS writes (sysctl.a.b.c or sysctl/a/b/c: no empty component, no
    leading or trailing separator), or None. On a protected line such a word is a clean-line problem (review IMG-3):
    a reader that does not resolve paths exactly like the kernel would act on a different file."""
    if not _is_sysctl_word(name):
        return None
    rest = name[7:]
    if not rest or rest[0] in "./" or rest[-1] in "./" or re.search(r"[./]{2}", rest):
        return (f"sysctl word '{name}' is not in canonical form (an empty path component, or a leading or trailing "
                "separator): " + (f"the kernel applies it to /proc/sys/{sysctl_path(name)}" if sysctl_path(name)
                                  else "the kernel cannot apply it"))
    return None


def _normalise_key(k: str) -> str:
    """parameq(): '-' and '_' are equal in parameter names - except sysctl.* names, which process_sysctl_arg() looks up
    exactly (policy-4), so they are kept verbatim."""
    return k if k.startswith("sysctl") else k.replace("-", "_")


def next_arg(s: str, pos: int = 0) -> tuple[str, str | None, int]:
    """Exact port of lib/cmdline.c next_arg() on s[pos:], including its trailing skip_spaces().

    Returns (param, val, position of the next argument). `s` holds one character per byte and no NUL. Works on
    absolute indices (linear time: /proc/cmdline comes from the attester); `cuts` are where C writes its NULs."""
    n = len(s)
    in_quote = quoted = False
    if pos < n and s[pos] == '"':
        pos += 1
        in_quote = quoted = True
    end, equals = pos, -1                              # the token is s[pos:end]; args[i] is s[pos + i]
    while end < n:                                     # for (i = 0; args[i]; i++)
        c = s[end]
        if c in KSPACE and not in_quote:
            break
        if equals < 0 and c == "=" and end != pos:     # an '=' at index 0 is never recorded (equals stays 0)
            equals = end
        if c == '"':
            in_quote = not in_quote
        end += 1
    cuts = []
    val_at = None
    if equals >= 0:
        cuts.append(equals)                            # args[equals] = '\0'
        val_at = equals + 1
        if val_at < end and s[val_at] == '"':          # "Don't include quotes in value."
            val_at += 1
            if s[end - 1] == '"':
                cuts.append(end - 1)
    if quoted and end > pos and s[end - 1] == '"':     # (a no-op in C if the value block already cut there)
        cuts.append(end - 1)
    param = s[pos:min([end] + cuts)]
    val = None if val_at is None else s[val_at:min([end] + [c for c in cuts if c >= val_at])]
    nxt = end + 1 if end < n else end                  # args[i] = '\0'; args += i + 1;
    while nxt < n and s[nxt] in KSPACE:                # skip_spaces()
        nxt += 1
    return param, val, nxt


def parse_args(s: str) -> tuple[list[tuple[str, str | None]], str | None]:
    """kernel/params.c parse_args(): [(param, val)] in order, and the text after a bare "--" (None if there is none)."""
    pos = 0
    while pos < len(s) and s[pos] in KSPACE:
        pos += 1
    out: list[tuple[str, str | None]] = []
    while pos < len(s):
        param, val, pos = next_arg(s, pos)
        if val is None and param == "--":
            return out, s[pos:]
        out.append((param, val))
    return out, None


def parse(raw: str | bytes, strip_image: bool = True) -> KernelCmdline:
    """Read a command line exactly as the kernel does (review policy-1: never shlex).

    `raw` is GRUB's measured kernel_cmdline body - preferably the digest-bound BYTES - or a /proc/cmdline text.
    Text is converted back to its UTF-8 bytes; text that lost bytes in decoding (U+FFFD) is marked malformed.
    With strip_image (the default) `raw` is GRUB's string, which the kernel receives as "BOOT_IMAGE=" + raw: its first
    word is the kernel image whatever it looks like. Text already starting with BOOT_IMAGE= (/proc/cmdline) is
    tokenized as it is. A line longer than the kernel keeps is malformed, and only its first LINE_LIMIT bytes are read."""
    malformed: list[str] = []
    if isinstance(raw, (bytes, bytearray, memoryview)):
        data = bytes(raw)
    else:
        if "\ufffd" in raw:
            malformed.append("it contains U+FFFD: bytes were lost when the measured string was decoded as text")
        try:
            data = raw.encode("utf-8", "surrogateescape")
        except UnicodeEncodeError:
            data = raw.encode("utf-8", "replace")
            malformed.append("it contains unpaired surrogates (not decoded from bytes)")
    data = data.rstrip(b"\x00")                        # the C terminator GRUB logs after the string
    if b"\x00" in data:
        malformed.append("embedded NUL byte: GRUB measures a C string, and the kernel stops reading at the NUL")
        data = data.split(b"\x00", 1)[0]
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        malformed.append("not valid UTF-8: a loader that hands it over as UEFI LoadOptions (UTF-16) would alter it")
    image = BOOT_IMAGE.encode()
    prefix = b"" if not strip_image or data.startswith(image) else image
    size = len(prefix) + len(data)
    marked = b"tgos.mode=protected" in data            # on the whole line: the stricter rules apply wherever it stands
    if size > X86_COMMAND_LINE_SIZE - 1:
        malformed.append(f"{size} bytes with BOOT_IMAGE=: the kernel keeps only {X86_COMMAND_LINE_SIZE - 1}"
                         + (f"; only the first {LINE_LIMIT} are judged" if size > LINE_LIMIT else ""))
    cut = ""
    if size > LINE_LIMIT:
        cut = f" [cut here: {len(data)} bytes were measured]"
        data = data[:LINE_LIMIT - len(prefix)]
    tokens, rest = parse_args((prefix + data).decode("latin-1"))
    out = KernelCmdline(raw=data.decode("utf-8", "replace") + cut, data=data, malformed=malformed, marked=marked,
                        proc=prefix + data)
    if strip_image and tokens and tokens[0][0] == "BOOT_IMAGE":
        out.image = tokens.pop(0)[1] or ""
    out.words = list(tokens)
    out.params = [(_normalise_key(k), v) for k, v in tokens]
    if rest is not None:
        out.dashes = True
        out.init_args = [k if v is None else f"{k}={v}" for k, v in parse_args(rest)[0]]
    return out


def _is(*vals):
    return lambda v: v is not None and v.lower() in vals


def _tok(k: str, v: str | None) -> str:
    return k if v is None else f"{k}={v}"


# --- The line as user space reads /proc/cmdline (audit 2026-12-15, CMD-1 and CMD-2) --------------------------------------
# K-6 judged the measured line only as the kernel splits it. But several words it counts on every line (D-009) are applied by
# programs that read /proc/cmdline themselves, with their own rules and to its end (none of them stops at '--'):
#   systemd  src/basic/proc-cmdline.c proc_cmdline_strv(), proc_cmdline_parse(), proc_cmdline_get_key(): the debug shell,
#            breakpoints and systemd.wants= (src/debug-generator/debug-generator.c), and init= for the real root (systemctl
#            switch-root without an init argument, which initrd-switch-root.service runs: src/systemctl/systemctl-switch-root.c)
#   dracut   dracut-lib.sh getarg -> dracut-getarg (src/util/util.c in dracut-ng): rd.break, rd.shell (and init= in 80base's
#            init.sh without systemd). dracut 111 no longer reads the old names rdbreak and rdshell.
#   kmod     libkmod/libkmod-config.c kmod_config_parse_kcmdline(): 'module.param=value' options, which modprobe and udev's
#            built-in kmod give a module when they load it (kmod_module_get_options(): for its name or for the alias it was
#            loaded by)
# The functions below were first written FROM MEMORY of those sources (systemd 262, dracut 111 and kmod 34, the versions of the
# 0.1.8 image). The independent review of that fix read the sources (2026-12-15) and found two ports wrong (RC-1, RC-2) and
# one detail missing (RC-4); they now follow the sources. They stay THEORETICAL until a VM boot with such a line shows what
# the reader applied. Where a reading differs between versions, every candidate is taken, so that a word ANY of them sees
# counts (fail closed). On a protected line all of them read the kernel's words: the clean-line rule forbids quotes,
# backslashes, separators other than single spaces, and '--'.
SYSTEMD_WHITESPACE = " \t\n\r"             # WHITESPACE (string-util-fundamental.h): extract_first_word()'s separators
KMOD_SPACE = frozenset(" \t\n\v\f\r")      # kmod_config_parse_kcmdline(): the C space characters end an option (kmod 30 to 34)
SHELL_IFS = " \t\n"                        # the shell's default IFS
USERSPACE_READERS = {                      # how a finding names the reading it comes from
    "systemd": "systemd's reading of /proc/cmdline, where ' and \" quote and a backslash is kept",
    "systemd-escape": "an older systemd's reading of /proc/cmdline, where ' and \" quote and a backslash escapes",
    "dracut": "dracut-getarg's reading of /proc/cmdline, with the kernel's quoting and no stop at '--'",
    "shell": "a shell's word splitting of /proc/cmdline (dracut's older getarg), where quotes are ordinary characters",
}
KMOD_READER = "modprobe's reading of /proc/cmdline, which does not stop at '--'"


def systemd_split(line: str, retain_escape: bool = True) -> list[str]:
    """systemd's words of `line`. A port (THEORETICAL; checked against systemd 262's source by the review) of proc_cmdline_strv():
    strv_split_full(&args, cmdline, NULL, EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE), i.e. src/basic/extract-word.c
    extract_first_word() in a loop. systemd gives it the whole file, so /proc/cmdline is read as `line` + "\n":
      - separators are WHITESPACE (space, tab, newline, return), several count as one, leading ones are skipped;
      - outside a quote, ' or " anywhere in a word opens a quote that only the same character closes; both are removed
        (EXTRACT_UNQUOTE), and separators inside the quote belong to the word;
      - EXTRACT_RETAIN_ESCAPE: a backslash is an ordinary character and is kept, inside quotes too. retain_escape=False reads
        the line as a systemd without that flag does (versions differ): a backslash makes the next character literal and
        goes, and a trailing one goes too (EXTRACT_RELAX);
      - EXTRACT_RELAX: an unclosed quote ends at the end of the line, its text kept;
      - '' or "" alone is an empty word, and strv_split_full() keeps it."""
    out: list[str] = []
    i, n = 0, len(line)
    while True:
        while i < n and line[i] in SYSTEMD_WHITESPACE:
            i += 1
        if i >= n:
            return out
        word: list[str] = []
        quote = ""
        while i < n:
            c = line[i]
            if c == "\\" and not retain_escape:
                if i + 1 < n:
                    word.append(line[i + 1])
                i += 2
                continue
            if quote:
                if c == quote:
                    quote = ""
                else:
                    word.append(c)
            elif c in "'\"":
                quote = c
            elif c in SYSTEMD_WHITESPACE:
                break
            else:
                word.append(c)
            i += 1
        out.append("".join(word))


def dracut_getarg_split(line: str) -> list[tuple[str, str | None]]:
    """dracut's arguments of /proc/cmdline. A port (THEORETICAL; checked against dracut-ng 111's source by the review): getarg in
    dracut-lib.sh calls dracut-getarg (src/util/util.c), which walks $CMDLINE with a copy of the kernel's next_arg() and compares
    each name with strcmp(). The copy has the kernel's quoting (only '"', no escape) and the kernel's own isspace()
    (kernel_isspace(), from lib/ctype.c: 0xA0 included; review RC-2, which reports the same in dracut 055, 059 and 105), but
    no '--' stop: it is parse_args() without the stop. $CMDLINE is /etc/cmdline.d/*.conf, /etc/cmdline, /proc/cmdline and
    /run/initramfs/cmdline.d/*.conf joined by getcmdline() in dracut-lib.sh: each line of a file read with 'read -r' (leading
    and trailing spaces and tabs go), each put after a space, and the four parts joined with spaces, so /proc/cmdline's lines
    stand between spaces and a space follows the last one. That changes only what stands inside a quote: an unclosed quote at
    the end takes the space into its word (rd.shell="0 reads as rd.shell=0<SPACE>, which getargbool() takes as true). The files
    are in the initramfs, which nothing here can read: they are taken as empty."""
    cmdline = " ".join(part.strip(" \t") for part in line.split("\n")) + " "
    out: list[tuple[str, str | None]] = []
    pos, n = 0, len(cmdline)
    while pos < n and cmdline[pos] in KSPACE:
        pos += 1
    while pos < n:
        param, val, pos = next_arg(cmdline, pos)
        out.append((param, val))
    return out


def shell_split(line: str) -> list[str]:
    """A shell's words of /proc/cmdline: field splitting at IFS (space, tab, newline), quote characters ordinary. dracut's
    getarg did this ('for _o in $CMDLINE') before dracut-getarg, and any script that splits $CMDLINE itself still does.
    Taken as one more reading (fail closed): which dracut scripts still split this way is not shown."""
    return [w for w in re.split(f"[{SHELL_IFS}]+", line) if w]


def _kmod_underscores(name: str) -> str | None:
    """kmod's underscores() (shared/util.c): '-' becomes '_', except inside [...]; a ']' outside one, or a '[' without its
    ']', makes the name invalid (None: kcmdline_parse_result() logs and ignores the option)."""
    out, i = [], 0
    while i < len(name):
        c = name[i]
        if c == "]":
            return None
        if c == "[":
            j = name.find("]", i)
            if j < 0:
                return None
            out.append(name[i:j + 1])
            i = j + 1
            continue
        out.append("_" if c == "-" else c)
        i += 1
    return "".join(out)


def kmod_kcmdline(line: str) -> list[tuple[str, str]]:
    """The module options modprobe takes from /proc/cmdline, as (module name as kmod keeps it, option text), in order."""
    return [(name, text) for _, name, text in _kmod_kcmdline(line)]


def _kmod_kcmdline(line: str) -> list[tuple[str, str, str]]:
    """kmod_kcmdline(), with the module name as the line spells it in front (for the findings). A port (THEORETICAL; checked
    against kmod 34's source by the review) of kmod_config_parse_kcmdline() (libkmod/libkmod-config.c), a state machine over the
    whole line with no '--' stop:
      - a word ends at a C space character (' ', tab, newline, vertical tab, form feed, return: KMOD_SPACE; review RC-1, the
        same since kmod 30) or at the end of the line. 0xA0 is an ordinary character. /proc/cmdline's trailing newline ends the
        last word as the end of the line does. kmod before 30 (only ' ' separated, other quote rules) is not modeled;
      - every '"' toggles quoting. One as the first character of a word is skipped and put back before the value
        ("m.p=a b" becomes p="a b"); one anywhere else before the value makes the word ignored; in the value it stays,
        and a space in a quoted value belongs to it, while a quoted space before the value makes the word ignored;
      - the module name ends at the first '.', the parameter at the first '=' after it. An '=' in the name or a second '.'
        in the parameter makes the word ignored. A word with a module and a parameter but no '=' is a flag;
      - kcmdline_parse_result(): 'modprobe.blacklist=' is a blacklist, not an option, and the module name goes through
        underscores()."""
    out: list[tuple[str, str, str]] = []
    MOD, PARAM, VALUE, IGNORE = range(4)                  # noqa: N806 - kmod's STATE_MODNAME, _PARAM, _VALUE, _IGNORE
    state, start, quote_start, quoted, dot, eq = MOD, 0, -1, False, -1, -1
    s = line + "\0"
    for p, c in enumerate(s):
        if c == '"':
            quoted = not quoted
            if quoted and state == MOD and p == start:
                quote_start, start = p, p + 1
            elif state != VALUE:
                state = IGNORE
        elif c in KMOD_SPACE or c == "\0":
            if quoted:
                if state != VALUE:
                    state = IGNORE                        # a quoted space outside the value
                continue
            if state in (PARAM, VALUE):                   # STATE_COMPLETE
                module, text = s[start:dot], s[dot + 1:p]
                if quote_start >= 0 and state == VALUE:   # put the skipped quote back before the value
                    text = s[dot + 1:eq + 1] + '"' + s[eq + 1:p]
                name = _kmod_underscores(module)
                if name is not None and not (module == "modprobe" and text.startswith("blacklist=")):
                    out.append((module, name, text))
            state, start, quote_start = MOD, p + 1, -1
        elif c == ".":
            if state == MOD:
                state, dot = PARAM, p
            elif state == PARAM:
                state = IGNORE
        elif c == "=":
            if state == PARAM:
                state, eq = VALUE, p
            elif state == MOD:
                state = IGNORE
    return out


def as_written(cmd: KernelCmdline | None, token: str) -> str:
    """`token` ("name=value" with the normalized name a finding shows) as the line spells it: only that spelling deletes
    it with `rpm-ostree kargs --delete=` (the kernel takes initcall-blacklist=x for initcall_blacklist=x, rpm-ostree does
    not). `token` itself if the line has no such parameter. One lookup in a map built once per line (review S4B-1: a search
    through the whole line for every token made a crafted line cost quadratic time)."""
    return token if cmd is None else cmd.spelling.get(token, token)


def kargs_delete_command(token: str) -> str:
    """The command that removes one parameter from the default boot entry, as text to paste into a shell. The word comes from the
    measured line, so it can hold anything: an honest memmap=64K$0x1000 would lose its '$0x1000' to the shell, and a hostile
    'x;reboot' would run. Plain words stay as they are (shlex.quote)."""
    return "sudo rpm-ostree kargs --delete=" + shlex.quote(token)


CHARP_LIMIT = 1024                            # kernel/params.c param_set_charp(): a longer value is refused, and the parameter stays what it was

# The words of data/protected-kargs.conf that came after 0.1.6, the oldest release a verifier knows, with the release that brought them: a start is only
# asked for the words that its own release has (KI-552, D-472). A new word gets its line here (tests/test_missing_words.py).
SINCE = {"systemd.import_credentials=no": (0, 1, 9), "ima_policy=critical_data": (0, 1, 9),
         "proc_mem.force_override=ptrace": (0, 9, 0), "module_blacklist=ryzen_smu": (0, 9, 0)}


# The words whose value is a list for the kernel, and what it splits it at (Linux 7.3.9: the EFI stub's parse_option_str(), blacklisted(), lsm_order_parse(),
# intel_iommu_setup(), parse_amd_iommu_options(), policy_setup()). It compares every other value as a whole, so proc_mem.force_override=ptrace,x does nothing.
# A yes or no has several spellings (YES_OR_NO).
LISTS = {"efi": ",", "module_blacklist": ",", "lsm": ",", "intel_iommu": ",", "amd_iommu": ",", "ima_policy": r"[ |\n]"}
STRICTER = {"proc_mem.force_override=ptrace": "proc_mem.force_override=never"}          # not even a debugger writes to read-only memory: nothing is missing
# The words of which only yes or no counts, whatever the spelling: the kernel's kstrtobool() (a bare module.sig_enforce is yes, a bare iommu.strict nothing) and systemd's
# parse_boolean() (a bare word is yes).
YES_OR_NO = {"module.sig_enforce": lambda v: v is None or kstrtobool(v), "iommu.strict": lambda v: kstrtobool(v), "iommu.passthrough": lambda v: kstrtobool(v),
             "systemd.import_credentials": lambda v: v is None or (False if v.lower() in SYSTEMD_FALSE else True if v.lower() in SYSTEMD_TRUE else None)}
# The sysctls that a later word can lower again: the kernel writes each word in turn. (lowest, highest) number that it takes; it refuses another one, and the value stays. A higher
# number is stricter. ptrace_scope=3 stays for good. The other two, kexec_load_disabled=1 and unprivileged_bpf_disabled=1, no later word can take back.
LOWERED_AGAIN = {"kernel/yama/ptrace_scope": (0, 3), "kernel/kptr_restrict": (0, 2), "kernel/dmesg_restrict": (0, 1), "kernel/perf_event_paranoid": (-2**31, 2**31 - 1)}


def taken_back(line: list[str], word: str) -> list[str]:
    """The parameters of `line`, each named once, that take `word` (sysctl.NAME=NUMBER) back: later ones that lower the number again after one that set it as high as `word` or higher, and for
    Yama's ptrace_scope a last lsm= without yama behind one that has it. [] when nothing does."""
    path = sysctl_path(word.partition("=")[0])
    if path not in LOWERED_AGAIN:
        return []
    (low, high), least, reached, later = LOWERED_AGAIN[path], int(word.partition("=")[2]), False, []
    for w in line:
        name, _, value = w.partition("=")
        if sysctl_path(name) != path:
            continue
        number = _number(value)
        if number is None or not low <= number <= high:                                   # the kernel refuses it
            continue
        if number >= least:
            reached, later = True, []
            if number == high == 3:
                break
        else:
            later.append(w)
    lists = [w for w in line if w.startswith("lsm=")] if path == "kernel/yama/ptrace_scope" and reached else []
    if any(map(_has_yama, lists)) and not _has_yama(lists[-1]):
        later += [w for w in lists if not _has_yama(w)]
    return list(dict.fromkeys(later)) if reached else []


def _has_yama(word: str) -> bool:
    return "yama" in word.partition("=")[2].split(",")


def removals(line: list[str], words: list[str]) -> list[str]:
    """The commands that take `words` off the boot entry: one for each time that a word stands on the line, because `rpm-ostree kargs --delete=` takes away the first one only."""
    return [kargs_delete_command(w) for w in words for _ in range(max(1, line.count(w)))]


NUMBER = re.compile(r"(-?)(0[xX][0-9A-Fa-f]+|0[0-7]*|[1-9][0-9]*)")


def _number(value: str) -> int | None:
    """What a sysctl word sets: fs/proc/proc_sysctl.c proc_get_long(). White space, then a number with a base of its own in at most 21 characters; behind it a space, a tab, a new line or the end.
    A number that fills all 21 characters is refused, and so is one of more than 64 bits."""
    text = value.lstrip("".join(KSPACE))
    found = NUMBER.match(text[:21])
    if not found or found.end() == 21 or text[found.end():found.end() + 1] not in ("", " ", "\t", "\n"):
        return None
    digits = found[2]
    number = int(digits, 16) if digits[:2] in ("0x", "0X") else int(digits, 8) if digits[0] == "0" else int(digits)
    return None if number >= 2**64 else -number if found[1] else number


def missing_words(line: list[str], wanted: list[str]) -> list[str]:
    """Those of `wanted` that are not among the parameters `line`, each value read as the kernel or systemd reads it. A list may hold more than the wanted name
    (efi=debug,disable_early_pci_dma), one that is wanted without a value (lsm=) is there with any, a yes is a yes in every spelling (YES_OR_NO), and of a sysctl
    the last number counts (LOWERED_AGAIN), of ptrace_scope only with Yama running (the last lsm=). Whether a later word takes back another kind is for K-2, K-5, K-6, IO-1 and IO-2."""
    def there(word: str) -> bool:
        name, _, value = word.partition("=")
        if _normalise_key(name) in YES_OR_NO:
            means = YES_OR_NO[_normalise_key(name)]
            return any(means(v if "=" in w else None) is means(value) for w in line for n, _, v in [w.partition("=")] if _normalise_key(n) == _normalise_key(name))
        if (path := sysctl_path(name)) is not None:
            numbers = [n for w in line if sysctl_path(w.partition("=")[0]) == path and (n := _number(w.partition("=")[2])) is not None]
            if path not in LOWERED_AGAIN:
                return int(value) in numbers
            lists = [w for w in line if w.startswith("lsm=")] if path == "kernel/yama/ptrace_scope" else []
            return any(int(value) <= n <= LOWERED_AGAIN[path][1] for n in numbers) and not taken_back(line, word) and (not lists or _has_yama(lists[-1]))
        return any(n == m and got <= v for m, got in map(split, (word, STRICTER.get(word, word))) for n, v in have)

    def split(word: str) -> tuple[str, set[str]]:
        name, _, value = word.partition("=")
        name = _normalise_key(name)
        if name == "module_blacklist" and len(value) > CHARP_LIMIT:
            value = ""
        return name, set(re.split(LISTS[name], value) if name in LISTS else [value]) - {""}
    have = [split(w) for w in line]
    return [w for w in wanted if not there(w)]


# --- Protected-boot and IOMMU policy (review policy-1, policy-3, policy-6) ------------------------------------------

BOOTCONFIG_WHY = ("'bootconfig' on the measured command line: the kernel then adds parameters from a bootconfig blob in "
                  "the initrd, which nothing verifies (it is only hashed into PCR 9) - e.g. amd_iommu=off, "
                  "intel_iommu=igfx_off, init= - so the measured command line is not the one the kernel applied")


def bootconfig_requested(cmd: KernelCmdline) -> bool:
    """'bootconfig' in any form (policy-6). A protected boot may not even mention it, anywhere."""
    return cmd.bootconfig() or (cmd.protected and b"bootconfig" in cmd.data.lower())


def clean_line_problems(cmd: KernelCmdline) -> list[str]:
    """A protected boot's measured command line must be printable ASCII words separated by single spaces, without
    quote or backslash characters and without a bare "--" (policy-1). On such a line GRUB's escaping, the kernel's
    next_arg(), the x86 early-option word parser and systemd's/dracut's unquoting all read the same words."""
    data, out = cmd.data, []
    text = data.decode("latin-1")

    def words(ch: str) -> str:
        """The arguments that hold `ch`, so that a person can find them: a whole "..." group for a double quote, else the word (review U1)."""
        hits = re.findall(r'"[^"]*"?', text) if ch == '"' else [w for w in text.split(" ") if ch in w]
        return ", ".join(ascii(w[:80]) for w in list(dict.fromkeys(hits))[:3])
    odd = sorted({b for b in data if b < 0x20 or b > 0x7E})
    if odd:
        out.append("bytes outside printable ASCII (" + " ".join(f"0x{b:02x}" for b in odd[:8]) + ")")
    for ch, name in ((b'"', "double-quote"), (b"\\", "backslash"), (b"'", "single-quote")):
        if ch in data:
            out.append(f"{name} characters in {words(ch.decode())} (GRUB escapes them; the kernel toggles quoting at every '\"' and has no "
                       "escape character)")
    if data.startswith(b" ") or data.endswith(b" ") or b"  " in data:
        out.append("separators other than single spaces")
    if cmd.dashes:
        out.append("a bare '--': the words after it are not kernel parameters but still reach init and userspace")
    out += [p for p in (sysctl_word_problem(k) for k, _ in cmd.params) if p]      # review IMG-3
    return out


def integrity_problems(cmd: KernelCmdline | None) -> list[str]:
    """Reasons the measured command line cannot be taken for the one the kernel applied (MB-2, IO-1 and K-6):
    a malformed string or 'bootconfig' on any boot, and an unclean line on a protected boot."""
    if cmd is None:
        return []
    out = [f"measured kernel command line malformed: {m}" for m in cmd.malformed]
    if bootconfig_requested(cmd):
        out.append(BOOTCONFIG_WHY)
    if cmd.protected:
        out += [f"protected boot command line not clean: {p}" for p in clean_line_problems(cmd)]
    return out


# IO-1 (policy-3): iommu=, intel_iommu= and amd_iommu= are comma lists matched with strncmp() PREFIXES (iommu=pt, and
# iommu=ptx mean passthrough, intel_iommu=offline and amd_iommu=offline switch the IOMMU off, intel_iommu=on,igfx_off
# leaves the iGPU untranslated) and several switches interact in command-line order. Instead of modeling every
# spelling, the IOMMU parameters must be exactly these (compared as the kernel does: '-' equals '_' in the name).
IOMMU_ALLOWED = (("intel_iommu", "on"), ("amd_iommu", "force_isolation"), ("iommu.passthrough", "0"), ("iommu.strict", "1"))
# iommu.passthrough and iommu.strict are plain booleans: drivers/iommu/iommu.c iommu_set_def_domain_type() and
# iommu_dma_setup() are early_params that pass the value to kstrtobool() (mainline, checked 2026-12-03; strtobool() ->
# kstrtobool() since iommu.passthrough appeared in v4.12, fccb4e3b8ab0). Every canonical word the kernel reads as false
# (passthrough off) or true (strict) is therefore as good as 0 / 1 (review policy-3 false FAIL: iommu.passthrough=off).
# Still rejected: version-dependent words ('false' is ignored before v5.19, 'disable' before v6.16 - the kernel then
# keeps its build default, which may be passthrough) and malformed values such as '0x1', '01' or 'off,pt'.
IOMMU_BOOLEANS = {"iommu.passthrough": False, "iommu.strict": True}     # the value each must have on a passing line
IOMMU_ALLOWED_TEXT = ("intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0|n|no|off (any case) "
                      "iommu.strict=1|y|yes|on (any case) and, accepted but not needed, amd_iommu=on iommu=on iommu=1 iommu=nopt")
# amd_iommu=on is accepted on every line (review FF3-7: VFIO guides add it, and rpm-ostree kargs land on the protected
# entry). It is not an option at all: parse_amd_iommu_options() matches its elements against fullflush/force_enable/
# off/force_isolation/pgtbl_v1/pgtbl_v2/irtcachedis/nohugepages/v2_pgsizes_only and logs "AMD-Vi: Unknown option -
# 'on'" otherwise (the TGOS 0.1.1 kernel carries that message: evidence/fixes/round4/verdict/kernel_facts.txt); older
# kernels compared every position of the value against fullflush/off/force_isolation, which 'on' never starts. AMD-Vi
# is enabled by default whenever firmware provides an IVRS table.
# iommu=on and iommu=1 (honest-machines review U4: VFIO guides write them, and TGOS itself tells people to leave out iommu=pt) match no element of
# iommu_setup() (arch/x86/kernel/pci-dma.c: off, force, noforce, biomerge, panic, nopanic, merge, nomerge, forcesac, allowdac, nodac, usedac, soft,
# pt, nopt); a number is only an aperture size of the K8 GART driver, which the TGOS kernel does not have (CONFIG_GART_IOMMU unset) and which is
# not VT-d or AMD-Vi. iommu=nopt is iommu_set_default_translated(true), the same effect as iommu.passthrough=0. Whole values only: a comma list
# such as iommu=on,pt stays outside the allowlist, and iommu.passthrough=0 is still required on a protected line.
IOMMU_NOOPS = (("amd_iommu", "on"), ("iommu", "on"), ("iommu", "1"), ("iommu", "nopt"))
# Outside a TGOS protected boot (another distribution configured by hand) iommu=nopt also counts as the request for translation.
IOMMU_TOLERATED = (("amd_iommu", "on"), ("iommu", "nopt"))


def iommu_params(cmd: KernelCmdline) -> list[tuple[str, str | None]]:
    """Every kernel parameter whose name mentions 'iommu' (iommu=, iommu.*, intel_iommu=, amd_iommu=, amd_iommu_*...)."""
    return [(k, v) for k, v in cmd.params if "iommu" in k.lower()]


def _iommu_allowed(k: str, v: str | None, protected: bool) -> bool:
    if k in IOMMU_BOOLEANS:
        return bool_word(v) is IOMMU_BOOLEANS[k]
    return (k, v) in IOMMU_ALLOWED or (k, v) in IOMMU_NOOPS or (not protected and (k, v) in IOMMU_TOLERATED)


def iommu_allowlist_violations(cmd: KernelCmdline) -> list[str]:
    return [_tok(k, v) for k, v in iommu_params(cmd) if not _iommu_allowed(k, v, cmd.protected)]


def passthrough_disabled(cmd: KernelCmdline) -> bool:
    """iommu.passthrough=<a canonical false word> (or, outside protected boots, iommu=nopt) is on the line. Only
    meaningful together with an empty iommu_allowlist_violations(): then nothing else can switch the default domain
    back to passthrough."""
    return (any(k == "iommu.passthrough" and bool_word(v) is False for k, v in cmd.params)
            or (not cmd.protected and ("iommu", "nopt") in cmd.params))


def amd_force_isolation(cmd: KernelCmdline | None) -> bool:
    """amd_iommu=force_isolation in any form the kernel honors: drivers/iommu/amd/init.c parse_amd_iommu_options()
    (v7.3.5) compares every comma element with strncmp(str, "force_isolation", 15), a prefix, and the flag is sticky.
    IO-1 needs it (D-333), and it withdraws IO-1's AMD iGPU exemption (DV-R08): so exactly as the kernel reads it."""
    if cmd is None:
        return False
    return any(e.startswith("force_isolation") for k, v in cmd.params if k == "amd_iommu" and v
               for e in v.split(","))


def initcall_blacklist(cmd: KernelCmdline | None) -> list[str]:
    """Every entry the kernel blacklists, in order. init/main.c (v7.3.5) initcall_blacklist(), __setup("initcall_blacklist="):
    every occurrence before any '--' adds its comma-separated entries (strsep), and initcall_blacklisted() skips an initcall
    whose kallsyms name strcmp()s equal to one."""
    return [e for k, v in (cmd.params if cmd is not None else []) if k == "initcall_blacklist" and v
            for e in v.split(",") if e]


def iommu_prevented(cmd: KernelCmdline | None) -> list[str]:
    """Measured words that keep the IOMMU from starting whatever the IOMMU parameters request (IO-1; review DV-R02, case
    pci_iommu_init): without them the request alone would look like a pass.
      acpi=off            arch/x86/kernel/acpi/boot.c parse_acpi(): no ACPI table is read, so there is no DMAR/IVRS table and
                          neither intel_iommu_init() nor amd_iommu_init() finds a unit. Any occurrence counts: only
                          acpi=force undoes it, acpi=strict and others do not.
      initcall_blacklist= an IOMMU initcall, e.g. pci_iommu_init (arch/x86/kernel/pci-dma.c, rootfs_initcall), which calls
                          x86_init.iommu.iommu_init = intel_iommu_init / amd_iommu_init (they are not initcalls).
      nolapic             arch/x86/kernel/apic/apic.c setup_nolapic() (early_param, ignores a value): no local APIC, so there is
                          no interrupt vector for the IOMMU's fault reports and the driver gives up ('DMAR: No free IRQ vectors',
                          'DMAR: Initialization failed', 0 IOMMU groups). Found by booting the TGOS kernel with every parameter it
                          knows (round 4c: evidence/fixes/round4c/lead/param_sweep.py and its results).
      disableapic         the older name of nolapic: setup_nolapic() called setup_disableapic() up to Linux 6.13. Later kernels, TGOS's
                          among them, do not know it, but no decision here may depend on the kernel version (final review, FR-1)."""
    out = []
    for k, v, tok in (cmd.tokens if cmd is not None else ()):
        if k == "acpi" and v == "off":
            out.append(f"{tok}: the kernel reads no ACPI tables, finds no DMAR/IVRS table and starts no IOMMU")
        elif k in ("nolapic", "disableapic"):
            out.append(f"{tok}: without the CPU's local APIC the IOMMU driver gets no interrupt and does not start")
        elif k == "initcall_blacklist":
            hit = [e for e in (v or "").split(",") if any(h in e.lower() for h in ("iommu", "dmar", "ivrs"))]
            if hit:
                out.append(f"{tok}: the kernel skips {', '.join(hit)}, i.e. (part of) its IOMMU initialization "
                           "does not run, so the DMA remapping the line requests is not set up")
    return out


def maxcpus_zero(v: str | None) -> bool:
    """Whether maxcpus=v sets setup_max_cpus to 0. kernel/smp.c maxcpus() (v7.3.5) calls lib/cmdline.c get_option(): an
    optional '-', then simple_strtoull(base 0: '0x' and a hex digit hex, a leading '0' octal, else decimal) up to the first
    character that is no digit, cut to a C int. No digit at all gives 0 as well ('maxcpus=x'); only a missing or empty value
    leaves the variable alone."""
    if not v:
        return False
    t = v[1:] if v[0] == "-" else v
    base, t = (16, t[2:]) if re.match("0[xX][0-9a-fA-F]", t) else (8 if t[:1] == "0" else 10, t)
    n = 0
    for c in re.match({8: "[0-7]*", 10: "[0-9]*", 16: "[0-9a-fA-F]*"}[base], t).group():
        n = (n * base + int(c, 16)) & 0xFFFFFFFF
    return n == 0


def iommu_weakening(cmd: KernelCmdline) -> list[str]:
    """What the IOMMU switches do with kernel semantics, for K-6's report (IO-1 applies the allowlist above). One finding per
    parameter and effect: each quotes the whole parameter, so one per comma element made the text quadratic in its length
    (review S4B-1: intel_iommu=off,off,... with 20,000 elements, a 0.3 MiB body, took 2 GiB)."""
    out: list[str] = [p for p in iommu_prevented(cmd) if not p.startswith("initcall")]   # K-6 counts those separately
    default, default_src, strict, strict_src = None, "", None, ""
    for k, v, tok in cmd.tokens:
        if k == "iommu" and v:                         # arch/x86/kernel/pci-dma.c iommu_setup(), early_param
            off = False
            for el in v.split(","):
                if el.startswith("off") and not off:
                    off = True
                    out.append(f"{tok}: element '{el}' sets no_iommu - DMA remapping disabled")
                if el.startswith("pt"):
                    default, default_src = "identity", tok
                if el.startswith("nopt"):
                    default, default_src = "translated", tok
                if el.startswith("usedac"):            # iommu_setup() returns here: later elements are ignored
                    break
        elif k == "iommu.passthrough":                 # drivers/iommu/iommu.c, early_param + kstrtobool()
            b = kstrtobool(v)
            if b is not None:
                default, default_src = ("identity" if b else "translated"), tok
        elif k == "iommu.strict":
            b = kstrtobool(v)
            if b is not None:
                strict, strict_src = b, tok
        elif k == "intel_iommu" and v:                 # drivers/iommu/intel/iommu.c intel_iommu_setup(), __setup
            first: dict[str, str] = {}                 # effect -> the first element that has it
            for el in v.split(","):
                if el.startswith("off"):
                    first.setdefault("disables Intel VT-d", el)
                elif el.startswith("igfx_off"):
                    first.setdefault("leaves the integrated GPU untranslated (DMA to all memory)", el)
                elif el.startswith("tboot_noforce"):
                    first.setdefault("stops tboot from forcing VT-d on", el)
            out += [f"{tok}: element '{el}' {effect}" for effect, el in first.items()]
        elif k == "amd_iommu" and v:                   # drivers/iommu/amd/init.c parse_amd_iommu_options(), __setup
            el = next((e for e in v.split(",") if e.startswith("off")), None)
            if el is not None:
                out.append(f"{tok}: element '{el}' disables the AMD IOMMU (sticky: no later amd_iommu= undoes it)")
        elif k == "nointremap" or (k == "intremap" and v):
            # drivers/iommu/irq_remapping.c (early_param): setup_nointremap() ignores its value; setup_irqremap() matches
            # comma elements by prefix. Without interrupt remapping (or its source-id check) a device's DMA writes to the
            # MSI window raise any interrupt, which the IOMMU's DMA translation does not filter. Any occurrence counts.
            els = ["off"] if k == "nointremap" else [e for e in v.split(",") if e.startswith(("off", "nosid"))]
            if els:
                out.append(f"{tok}: " + ("switches interrupt remapping off" if any(e.startswith("off") for e in els) else
                                         "switches interrupt remapping's source-id check off")
                           + " - a device can inject arbitrary interrupts although its DMA is translated")
        elif k in ("noapic", "nosmp") or (k == "maxcpus" and maxcpus_zero(v)):
            # Review D4BP-7, the same loss (v7.3.5): noapic (io_apic.c parse_noapic()), nosmp and a setup_max_cpus of 0
            # (kernel/smp.c, smpboot.c arch_disable_smp_support()) all call disable_ioapic_support(), and enable_IR_x2apic()
            # (apic.c) then returns with "Not enabling interrupt remapping due to skipped IO-APIC setup". early_param()s: noapic
            # and nosmp ignore a value.
            out.append(f"{tok}: switches the IO-APIC off, and without it the kernel does not enable interrupt remapping - a "
                       "device can inject arbitrary interrupts although its DMA is translated")
    if default == "identity":
        out.append(f"{default_src}: the IOMMU default domain is passthrough (identity) - devices can DMA to all memory")
    if strict is False:
        out.append(f"{strict_src}: lazy IOTLB invalidation leaves a DMA window")
    return out


def mem_encrypt_requested(cmd: KernelCmdline | None) -> bool:
    """mem_encrypt= other than 'off' (arch/x86/mm/mem_encrypt_identity.c sme_enable() reads it as an x86 word)."""
    if cmd is None:
        return False
    words = [w.split("=", 1)[1] if "=" in w else "" for w in cmd.x86_words() if w.split("=", 1)[0] == "mem_encrypt"]
    return any(v != "off" for v in words) or any(k == "mem_encrypt" and v != "off" for k, v in cmd.params)


# --- K-6 ---------------------------------------------------------------------------------------------------------
# D-009 (round 4): K-6 counts in the 'EAC Linux v2 platform requirements' verdict. Every finding below counts unless it
# is listed as advisory: then it is still reported (K-6 WARN) with the reason it cannot weaken this boot.
#
# Parameters that undermine platform integrity when present (key -> (predicate on a value, why)). lockdown=,
# module.sig_enforce=, the IOMMU switches, sysctl kexec_load_disabled, efi=, mitigations= and bootconfig are evaluated with
# kernel semantics in k6_findings() instead. Predicates read values the way the parameter's own parser does (checked
# against the TGOS 0.1.1 kernel, systemd 262 and dracut 111: evidence/fixes/round4/verdict/{kernel_facts,
# systemd_dracut_facts}.txt; round 4b: the v7.3.5 sources in evidence/fixes/round4b/verdict/fetch_sources*.log).
# EVERY occurrence is judged, not the last one (round 4b): a value the parser rejects leaves the previous one in force, so
# 'rodata=off rodata=x' (init/main.c set_debug_rodata() only warns), 'init_on_alloc=0 init_on_alloc=x' (kstrtobool() fails)
# or 'proc_mem.force_override=always proc_mem.force_override=x' (lookup_constant() keeps the old value) are off/0/always.
_PREFIX_SETUP = ("nosmep", "nosmap")           # __setup() names without '=': obsolete_checksetup() matches a prefix
# Words the x86 parser (arch/x86/lib/cmdline.c) looks up: arch/x86/kernel/cpu/common.c cpu_parse_early_param() and the
# decompressor (nokaslr). The microcode loader's are in microcode_findings(), the uncounted ones in K6_REVIEWED.
_X86_WORDS = {"nokaslr": "nokaslr", "nousershstk": "nousershstk", "noxsave": "noxsave", "noxsaves": "noxsaves",
              "clearcpuid": "clearcpuid=", "setcpuid": "setcpuid="}
SYSTEMD_FALSE = ("0", "no", "n", "false", "f", "off")   # systemd parse_boolean(): case-insensitive
SYSTEMD_TRUE = ("1", "yes", "y", "true", "t", "on")
DRACUT_FALSE = ("0", "no", "off")                        # dracut-lib.sh getargbool(): exact, case-sensitive


def _kul0(v: str | None) -> int | None:
    """kstrtoul(v, 0): '0x' hex, a leading '0' octal, else decimal (selinux=, enforcing=)."""
    if not v:
        return None
    try:
        return int(v[2:], 16) if v[:2].lower() == "0x" else int(v[1:] or "0", 8) if v[0] == "0" else int(v, 10)
    except ValueError:
        return None


def _systemd_on(v: str | None) -> bool:     # bare flag, a true word, or (debug_shell) a tty name: enabled
    return v is not None and v.lower() not in SYSTEMD_FALSE


def _module_bool_on(v: str | None) -> bool:  # param_set_bool(): no value sets it; kstrtobool() as the newest kernel
    return v is not None and (v == "" or kstrtobool(v) is True)


# Independent review of the CMD-1/CMD-2 fix (found before it): systemd 262 src/debug-generator/debug-generator.c turns
# systemd.debug_shell into "the boot wants debug-shell.service" and systemd.break=<name> into "wants breakpoint-<name>.service",
# and it does the same for every systemd.wants=<unit> (rd.systemd.wants= in the initrd; one unit per word, the key compared
# with streq(), the value put through unit_name_mangle(), which adds ".service" to a name without a unit type). systemd.unit=
# (rd.systemd.unit= in the initrd) makes a unit the boot's default unit: src/core/main.c takes it if it is a valid unit name
# and starts it (isolated, or only started where the unit refuses isolation), and the generator hangs the wanted units on it.
# So these words name the same root shells as the debug words K-6 counts on every line, by another name. Only the units of
# those debug words count here; every other unit word is judged only on the protected entry (UNIT_CONTROL).
DEBUG_UNITS = ("debug-shell.service", "breakpoint-pre-udev.service", "breakpoint-pre-basic.service",
               "breakpoint-pre-mount.service", "breakpoint-pre-switch-root.service")
DEBUG_UNIT_WHY = "a root debug shell (what systemd.debug_shell or systemd.break starts)"


def _debug_unit(v: str | None) -> bool:
    """The value names one of DEBUG_UNITS, as written or as unit_name_mangle() completes it (debug-shell -> debug-shell.service).
    Unit names are compared exactly, as systemd loads them. (PID 1 ignores systemd.unit=debug-shell, an invalid unit name; it
    counts anyway, fail closed.)"""
    return v is not None and (v in DEBUG_UNITS or v + ".service" in DEBUG_UNITS)


DANGEROUS = {
    "selinux": (lambda v: _kul0(v) == 0, "disables SELinux"),
    "enforcing": (lambda v: _kul0(v) == 0, "puts SELinux in permissive mode"),
    "nokaslr": (lambda v: v is not None, "disables kernel address space randomization"),
    "init": (lambda v: v is not None, "replaces the init process"),
    "rdinit": (lambda v: v is not None, "replaces the initramfs init process"),
    "rd.break": (lambda v: v is not None, "drops to an initramfs shell"),
    "systemd.debug_shell": (_systemd_on, "starts a root debug shell"),
    "rd.systemd.debug_shell": (_systemd_on, "starts a root debug shell in the initrd"),
    "systemd.break": (lambda v: v is not None, "pauses the boot at a breakpoint with a root debug shell"),
    "rd.systemd.break": (lambda v: v is not None, "pauses the boot in the initrd with a root debug shell"),
    "rd.shell": (lambda v: v is not None and v not in DRACUT_FALSE, "allows an initramfs root shell"),
    "systemd.wants": (_debug_unit, "adds to the boot " + DEBUG_UNIT_WHY),
    "rd.systemd.wants": (_debug_unit, "adds to the initrd's boot " + DEBUG_UNIT_WHY),
    "systemd.unit": (_debug_unit, "boots into " + DEBUG_UNIT_WHY),
    "rd.systemd.unit": (_debug_unit, "boots the initrd into " + DEBUG_UNIT_WHY),
    "kgdboc": (lambda v: v is not None, "enables the kernel debugger"),
    "kgdbwait": (lambda v: v is not None, "enables the kernel debugger"),
    "ima_appraise": (_is("off", "fix", "log"), "disables IMA appraisal"),
    "nosmep": (lambda v: v is not None, "disables SMEP"),
    "nosmap": (lambda v: v is not None, "disables SMAP"),
    "rodata": (lambda v: v is not None and (v.lower() == "off" or kstrtobool(v) is False),
               "makes kernel read-only data writable"),
    "memmap": (lambda v: v is not None, "hides physical memory from the kernel"),
    "mem": (lambda v: v is not None, "limits/hides physical memory from the kernel"),
    "vfio_pci.ids": (lambda v: v is not None, "hands devices to VFIO (DMA from userspace/VMs)"),
    "vfio.enable_unsafe_noiommu_mode": (_module_bool_on, "lets VFIO hand out devices without an IOMMU: no DMA "
                                                         "isolation at all for them"),
    "vfio_pci.disable_denylist": (_module_bool_on, "lets VFIO bind devices with known errata that may be exploitable"),
    # Added from the requirements matrix (TGOS-K-6 gaps)
    "proc_mem.force_override": (_is("always"), "lets processes write other processes' memory through /proc/<pid>/mem"),
    # mitigations= and its per-mitigation equivalents: cpu_mitigation_findings(); user-space ASLR: user_aslr_findings()
    # (review DV-R04b)
    "clearcpuid": (lambda v: v is not None, "clears CPU feature bits (can remove SMEP/SMAP/UMIP/CET)"),
    # Round 4b (DV-R04b): the counterpart of clearcpuid= in the same parser (common.c parse_set_clear_cpuid(); "for TESTING
    # ONLY"), and the switches that remove XSAVES, which shadow stacks depend on (cpuid-deps.c: SHSTK -> XSAVES -> XSAVE)
    "setcpuid": (lambda v: v is not None, "forces CPU feature bits on (the kernel can then choose a protection the CPU does "
                                          "not have)"),
    # E-644: since Linux 7.3 (6.18 has no such line) vsyscall_setup() clears X86_FEATURE_LASS for "emulate", at every occurrence
    "vsyscall": (_is("emulate"), "maps the deprecated readable vsyscall page and switches LASS off, the processor's separation of "
                                 "kernel and program addresses (like clearcpuid=lass)"),
    "nousershstk": (lambda v: v is not None, "disables user-space shadow stacks (CET)"),
    "noxsave": (lambda v: v is not None, "removes XSAVE, which user-space shadow stacks (CET) depend on"),
    "noxsaves": (lambda v: v is not None, "removes XSAVES, which user-space shadow stacks (CET) depend on"),
    # Round 4b: early DMA like efi=no_disable_early_pci_dma (drivers/firewire/init_ohci1394_dma.c: strcmp "early")
    "ohci1394_dma": (lambda v: v is not None and v.lower() in ("", "early"),
                     "lets every FireWire peer read and write memory by DMA from early boot on (a debugging aid)"),
    "hardened_usercopy": (lambda v: v is not None and (v.lower() == "off" or kstrtobool(v) is False),
                          "disables hardened usercopy checks"),
    # page_poison=1 also ends init_on_alloc, but is a protection of its own and does not count: K6_REVIEWED (D4BP-7)
    "init_on_alloc": (lambda v: v is not None and (v.lower() == "off" or kstrtobool(v) is False),
                      "disables zeroing of new kernel allocations"),
    "debugfs": (_is("on"), "exposes debugfs, a large kernel attack and inspection surface"),
}

# K-6 entries that are reported but do NOT count in the verdict (D-009 review, round 4). Each says why it cannot
# weaken a boot whose other gating checks pass; everything not listed here counts.
K6_ADVISORY = {
    "vfio_pci.ids": "not counted: with the IOMMU translating DMA (IO-1, which counts) a device bound to vfio-pci reaches "
                    "only memory its VFIO user mapped into the device's own IOMMU domain, never another process's "
                    "memory; without an IOMMU, VFIO refuses the device unless vfio.enable_unsafe_noiommu_mode is set "
                    "(which counts). Honest GPU passthrough to a VM uses it",
    "ima_appraise": "not counted: nothing in the verdict relies on IMA appraisal (module signatures: K-2 and lockdown; "
                    "kexec: K-4), and a kernel booted with Secure Boot (SB-1) ignores ima_appraise= "
                    "(security/integrity/ima/ima_appraise.c; the TGOS kernel logs 'Secure boot enabled: ignoring "
                    "ima_appraise=')",
    "selinux": "not counted: SELinux is not one of Epic's requirements and does not take part in lockdown, module "
               "signing, kexec, the IOMMU or the BPF LSM (K-7 reports the SELinux state)",
    "enforcing": "not counted: SELinux is not one of Epic's requirements and does not take part in lockdown, module "
                 "signing, kexec, the IOMMU or the BPF LSM (K-7 reports the SELinux state)",
}
# Reviewed in round 4c and not counted, each with its reason.
#  * page_poison (review D4BP-7): a counted word has part of its effect.
#  * The others (COVER) are the words the kernel looks up outside its __setup and kernel_param tables, which are all that
#    round 4b's review read (that is how microcode.amd_sha_check= was missed): with the x86 word parser in vmlinux and in the
#    decompressor, in the decompressor's KASLR code and in the EFI stub. tests/fixtures/kernel/early-words-*.tsv lists every
#    one of the TGOS kernel, read from its machine code; tests/test_round4c.py fails if K-6 does not count a word there and
#    this table does not name it.
K6_REVIEWED = {
    "page_poison": "page_poison=1 ends init_on_alloc (mm/mm_init.c mem_debugging_and_hardening_init(): poisoning 'will take "
                   "precedence'), but leaves no old data behind: the page allocator then overwrites every freed page with 0xaa "
                   "and checks the pattern before it hands the page out (mm/page_poison.c). Only the zeroing of single slab "
                   "objects is lost, no check rests on it, and the word is a hardening recommendation for older kernels: "
                   "counting it would tell users to delete a protection",
    "microcode": "selects the microcode container, or microcode=force_minrev refuses updates without a minimum revision; only "
                 "its dis_ucode_ldr element disables loading, which microcode_findings() counts",
    "fred": "fred=off goes back to IDT event delivery, what every CPU without FRED uses; no counted protection needs FRED",
    "noxsaveopt": "only the XSAVEOPT instruction (a faster XSAVE); shadow stacks need XSAVES and XSAVE, and noxsaves and "
                  "noxsave count",
    "split_lock_detect": "whether split and bus locks are trapped, a denial of service between processes; honest gaming "
                         "configurations switch it off",
    "no5lvl": "4-level page tables, as on every CPU without 5-level paging",
    "mem_encrypt": "memory encryption (SME) is off by default and no check rests on it; 'on' withdraws IO-1's iGPU exemption",
    "acpi_rsdp": "the kernel ignores it under lockdown=integrity (LOCKDOWN_ACPI_TABLES), which K-3 requires; the decompressor "
                 "only looks for hot-pluggable memory with it",
    "hugepages": "reserves huge pages (virtual machines use it); the EFI stub then does not randomize the PHYSICAL load address "
                 "of the kernel, the virtual one stays random",
    "hugepagesz": "the size of the pages hugepages= reserves",
    "nopentium": "not a parameter: a value of mem=, which counts whatever its value",
    "quiet": "fewer messages",
    "noinitrd": "the EFI stub loads no initrd: without it TGOS finds no root file system and does not start",
    "video": "a display mode (a value that moves or enlarges efifb's frame buffer counts: log_address_findings())",
    "efi=disable_early_pci_dma": "a protection: no DMA from PCI devices until the IOMMU runs (its counterpart "
                                 "efi=no_disable_early_pci_dma counts)",
    "efi=debug": "more messages of the EFI stub",
    "efi=nochunk": "how the EFI stub reads files",
    "efi=novamap": "the EFI stub does not call SetVirtualAddressMap(); the runtime services stay available (efi=noruntime counts)",
    "efi=nosoftreserve": "memory the firmware marks as special-purpose is used like ordinary memory",
}
_KGDB_WHY = ("enables or configures the kernel debugger (kgdb can read all memory under lockdown=integrity: "
             "LOCKDOWN_DBG_READ_KERNEL is a confidentiality-level restriction)")


def _kgdb_param(k: str) -> bool:
    """kgdboc=, kgdboc.kgdboc=, kgdbwait, kgdbcon, kgdbdbgp=, kgdboc_earlycon=, kgdbts=, ekgdboc=, kdb.*, debug_core.kgdb* -
    every kgdb/kdb switch the TGOS kernel (CONFIG_KGDB=y, KGDB_SERIAL_CONSOLE=y, KGDB_TESTS=y) or another one may know."""
    return k.startswith(("kgdb", "kdb.", "debug_core.")) or k == "ekgdboc"


# --- Review DV-R04b: the equivalents of mitigations=off, efi=noruntime and nokaslr -----------------------------------
# Every CPU-vulnerability switch the TGOS 0.1.1 kernel (7.3.5-ogc3.1.fc45) registers, read from its own __setup table
# (evidence/fixes/round4b/verdict/kernel_params.txt), with the value each handler compares in its machine code
# (handler_strings.txt): every one below is an early_param() whose handler disables its mitigation on strcmp(str, "off")
# (retbleed= on any element of its comma list: a strchr(',') loop). Every occurrence is applied in command-line order;
# a disabling one counts even if a later one re-enables it (no honest line carries both), and values are compared
# case-insensitively although strcmp() is not ('OFF' is a no-op on this kernel: counted anyway, fail closed).
CPU_MITIGATION_OFF = {
    "spectre_v2": "Spectre v2 (branch target injection) mitigations",
    "spectre_v2_user": "Spectre v2 mitigations between user processes (IBPB/STIBP)",
    "spec_store_bypass_disable": "Speculative Store Bypass (Spectre v4) mitigation",
    "spectre_bhi": "Branch History Injection mitigation",
    "l1tf": "L1 Terminal Fault mitigations (including KVM's L1D flush)",
    "mds": "Microarchitectural Data Sampling mitigation",
    "tsx_async_abort": "TSX Asynchronous Abort mitigation",
    "mmio_stale_data": "Processor MMIO Stale Data mitigation",
    "reg_file_data_sampling": "Register File Data Sampling mitigation",
    "srbds": "Special Register Buffer Data Sampling mitigation",
    "gather_data_sampling": "Gather Data Sampling (Downfall) mitigation",
    "retbleed": "Retbleed mitigation",
    "spec_rstack_overflow": "Speculative Return Stack Overflow (Inception) mitigation",
    "indirect_target_selection": "Indirect Target Selection mitigation",
    "tsa": "Transient Scheduler Attacks mitigation",
    "vmscape": "VMSCAPE mitigation (a guest against host user space)",
    "pti": "kernel page-table isolation (on Meltdown-affected CPUs any process can then read kernel memory)",
}
_LIST_VALUED = ("retbleed",)
# Values that keep part of a mitigation but leave an attack vector open - what mitigations=auto,no_* (counted) does for
# that one vulnerability - in the words of the kernel's own state strings (bugs.c: spectre_v2_strings, its_strings,
# srso_strings, tsa_strings, spectre_bhi_state()).
CPU_MITIGATION_PARTIAL = {
    ("spectre_v2", "retpoline,lfence"): "the kernel reports 'Vulnerable: LFENCE'",
    ("spectre_v2", "retpoline,amd"): "the older spelling of retpoline,lfence: the kernel reports 'Vulnerable: LFENCE'",
    ("spectre_bhi", "vmexit"): "the kernel reports 'BHI: Vulnerable, KVM: SW loop'",
    ("indirect_target_selection", "vmexit"): "the kernel reports 'Vulnerable, KVM: Not affected'",
    ("spec_rstack_overflow", "microcode"): "the kernel reports 'Vulnerable: Microcode, no safe RET'",
    ("spec_rstack_overflow", "ibpb-vmexit"): "the kernel reports 'IBPB on VMEXIT only'",
    ("tsa", "user"): "the kernel clears the CPU buffers at the user/kernel boundary only, not for VMs",
    ("tsa", "vm"): "the kernel clears the CPU buffers for VMs only, not at the user/kernel boundary",
}
# early_param() flags: the handler ignores its argument, so any occurrence (with or without a value) disables.
CPU_MITIGATION_FLAGS = {
    "nopti": "kernel page-table isolation (on Meltdown-affected CPUs any process can then read kernel memory)",
    "nospectre_v1": "Spectre v1 mitigations (usercopy and swapgs barriers)",
    "nospectre_v2": "Spectre v2 (branch target injection) mitigations",
    "nospec_store_bypass_disable": "Speculative Store Bypass (Spectre v4) mitigation",
}
# Kernels that read these with the x86 word parser (arch/x86/lib/cmdline.c cmdline_find_option[_bool](), as bugs.c and
# pti.c did before they became early_param()s) find them as whole words anywhere: quoting and '--' do not hide them.
_X86_MITIGATION_FLAGS = ("nopti", "nospectre_v2", "nospec_store_bypass_disable")
_X86_MITIGATION_OPTIONS = ("pti", "spectre_v2", "spectre_v2_user", "spec_store_bypass_disable")
# kernel/cpu.c attack-vector controls (mitigations=<global>,<vector>,...; match_token() names in the TGOS kernel).
ATTACK_VECTORS = {"no_user_kernel": "user -> kernel", "no_user_user": "user -> user (between processes)",
                  "no_guest_host": "guest -> host", "no_guest_guest": "guest -> guest",
                  "no_cross_thread": "cross-thread (SMT siblings)"}


def _nx_huge_pages_off(v: str | None) -> bool:
    """arch/x86/kvm/mmu/mmu.c set_nx_huge_pages() (v7.3.5) compares its own keywords - 'off', 'force' (the mitigation is
    always on), 'auto', 'never' - exactly, and calls kstrtobool() only for anything else. Review D4BP-4: kstrtobool() alone
    reads 'force' as false, so the hardening value counted as 'off'. 'Force' or 'FORCE' is no keyword: there the kernel itself
    reads the 'f' as false, and it counts."""
    if v is None or v in ("force", "auto"):
        return False
    return v.lower() in ("off", "never") or kstrtobool(v) is False


# Other switches with the same effect as a counted word: ibt=off is clearcpuid=ibt (which counts); ibt=warn keeps IBT
# but makes its violations non-fatal (arch/x86 ibt_setup(): strcmp "off" -> setup_clear_cpu_cap(X86_FEATURE_IBT),
# "warn" -> ibt_fatal = false; non-early __setup("ibt=")). KVM's own switches for the same vulnerabilities are module
# parameters (kvm.ko, kvm-intel.ko of the TGOS kernel; modprobe applies them from /proc/cmdline): the kernel documents
# kvm.nx_huge_pages=off as part of mitigations=off, and l1tf=off (counted) as including vmentry_l1d_flush=never.
_OTHER_OFF = {
    "ibt": (lambda v: v is not None and v.lower() in ("off", "warn"),
            "switches the kernel's CET indirect branch tracking off or makes its violations non-fatal (like "
            "clearcpuid=ibt)"),
    "kvm.nx_huge_pages": (_nx_huge_pages_off, "switches KVM's iTLB multihit mitigation off (part of mitigations=off)"),
    "kvm_intel.vmentry_l1d_flush": (lambda v: v is not None and v.lower() == "never",
                                    "switches KVM's L1D flush on VM entry off: a guest can read host memory through "
                                    "L1TF (part of l1tf=off)"),
}


def _proc_int(v: str) -> int | None:
    """proc_dointvec() input: an optional '-', then strtoul(base 0): '0x' hex, a leading '0' octal, else decimal."""
    neg = v.startswith("-")
    t = v[1:] if neg else v
    try:
        n = int(t[2:], 16) if t[:2].lower() == "0x" else int(t[1:] or "0", 8) if t[:1] == "0" else int(t, 10)
    except ValueError:
        return None
    return -n if neg else n


def cpu_mitigation_findings(cmd: KernelCmdline) -> list[str]:
    """K-6 (review DV-R04b): measured switches that turn CPU side-channel mitigations (or an exploit mitigation a counted
    word also turns off) off, each read with its own parser. One finding per word."""
    out: list[str] = []
    leak = "cross-process data leakage; part of mitigations=off"
    for k, v, tok in cmd.tokens:
        low = (v or "").lower()
        if k == "mitigations" and v is not None:
            # kernel/cpu.c mitigations_parse_cmdline(): mitigations_parse_global_opt() matches the table 'auto,nosmt',
            # 'auto', 'off' with strncmp(arg, name, strlen(name)) - a PREFIX - and applies 'off' (every mitigation off,
            # every attack vector cleared) before it looks at the rest; after the prefix (which may be empty) and a ',' each
            # element is an attack vector (match_token, strsep(',')) whose no_* form switches that class of mitigations
            # off. No later 'auto' restores a cleared vector, so every occurrence counts.
            whys = []
            if low.startswith("off"):
                whys.append("disables CPU side-channel mitigations (cross-process data leakage)"
                            + ("" if low == "off" else ": the kernel matches 'off' as a prefix and applies it before it "
                               "reads the rest of the value"))
            vectors = [ATTACK_VECTORS[e] for e in dict.fromkeys(low.split(",")) if e in ATTACK_VECTORS]
            if vectors:
                whys.append("switches off the CPU side-channel mitigations for the attack vector(s) "
                            + ", ".join(vectors))
            if whys:
                out.append(f"{tok}: " + "; ".join(whys))
        elif k in CPU_MITIGATION_OFF and v is not None and (
                "off" in low.split(",") if k in _LIST_VALUED else low == "off"):
            out.append(f"{tok}: disables the {CPU_MITIGATION_OFF[k]} ({leak})")
        elif (k, low) in CPU_MITIGATION_PARTIAL:
            out.append(f"{tok}: weakens the {CPU_MITIGATION_OFF[k]} - {CPU_MITIGATION_PARTIAL[k, low]} (like "
                       "mitigations=auto,no_*)")
        elif k in CPU_MITIGATION_FLAGS:
            out.append(f"{tok}: disables the {CPU_MITIGATION_FLAGS[k]} ({leak})")
        elif k in _OTHER_OFF and _OTHER_OFF[k][0](v):
            out.append(f"{tok}: {_OTHER_OFF[k][1]}")
    seen = {f.split(": ", 1)[0] for f in out}
    for w in cmd.x86_words():
        name, eq, value = w.partition("=")
        if w in seen:
            continue
        if (not eq and name in _X86_MITIGATION_FLAGS) or (
                eq and name in _X86_MITIGATION_OPTIONS and value.lower() == "off"):
            what = CPU_MITIGATION_FLAGS.get(name) or CPU_MITIGATION_OFF[name]
            out.append(f"{w}: disables the {what} (an x86 early option on kernels that read it with the x86 word "
                       "parser: quoting and '--' do not hide it)")
            seen.add(w)
    return list(dict.fromkeys(out))


def user_aslr_findings(cmd: KernelCmdline | None) -> list[str]:
    """K-6 and K-8 (review DV-R04b): measured words that switch user-space address space randomization off, the counterpart
    of nokaslr. mm/memory.c (v7.3.5): __setup("norandmaps", disable_randmaps) - a name without '=', so obsolete_checksetup()
    matches it as a PREFIX of "name=value" - sets randomize_va_space = 0; kernel.randomize_va_space is a proc_dointvec sysctl
    (an optional '-', then base-0 digits). The kernel writes every sysctl occurrence in turn; one that is not a plain integer
    >= 2 (full randomization) counts, whatever comes after it (fail closed)."""
    out = []
    for k, v, tok in (cmd.tokens if cmd is not None else ()):
        off = "disables user-space address space randomization (randomize_va_space 0)"
        if k.startswith("norandmaps"):
            out.append(f"{tok}: {off}")
        elif sysctl_path(k) == "kernel/randomize_va_space" and v:
            n = _proc_int(v)
            if n is None or n < 2:
                out.append(f"{tok}: " + (off if n == 0 else "leaves user-space address space randomization partial "
                                                  "or unproven (only 2 randomizes everything)"))
    return list(dict.fromkeys(out))


# --- Round 4c: words that let data nobody verified into the CPU or into kernel memory ---------------------------------
_MICROCODE_BUFFER = 64             # microcode/core.c early_parse_cmdline(): char cmd_buf[64], i.e. 63 characters of the value
_X86_NOTE = "(an x86 early option: quoting and '--' do not hide it)"


def microcode_findings(cmd: KernelCmdline) -> list[str]:
    """K-6, every line and every occurrence: the CPU microcode loader's words (reviews D4BP-1 and D4BP-5). The kernel takes
    microcode from the initrd, which is only hashed into PCR 9 and compared with nothing (the TGOS kernel has no built-in
    firmware and no late loading). arch/x86/kernel/cpu/microcode (v7.3.5) looks the words up with the x86 word parser only, so
    they are in none of the kernel's parameter tables:
      microcode.amd_sha_check=off   amd.c load_ucode_amd_bsp(), strncmp(buf, "off", 3), a prefix: an AMD patch whose SHA-256 is
                                    not on the kernel's built-in list is loaded as well. The CPU's own signature check of
                                    Zen 1 to Zen 5 is broken without a firmware update (EntrySign, CVE-2024-36347 and CVE-2024-56161).
      dis_ucode_ldr, or microcode= with the element dis_ucode_ldr   core.c early_parse_cmdline(): no update is loaded, and the
                                    mitigations that need one stay 'Vulnerable: No microcode' (bugs.c). microcode=force_minrev
                                    only refuses updates without a minimum revision: not counted."""
    out = []
    for w in cmd.x86_words():
        name, _, value = w.partition("=")
        if name == "microcode.amd_sha_check" and value.lower().startswith("off"):
            out.append(f"{w}: switches the kernel's SHA-256 check of AMD CPU microcode off, so microcode from the unverified "
                       f"initrd that AMD never published can be loaded {_X86_NOTE}")
        elif w == "dis_ucode_ldr" or (name == "microcode" and "dis_ucode_ldr" in value[:_MICROCODE_BUFFER - 1].split(",")):
            out.append(f"{w}: keeps the kernel from loading CPU microcode updates, so CPU vulnerabilities whose mitigation needs "
                       f"one stay open {_X86_NOTE}")
    return list(dict.fromkeys(out))


def _log_console_mmio(key: str, v: str) -> bool:
    """Whether earlyprintk=/earlycon=/console=<v> makes the kernel map a physical address and write its log there (an MMIO
    console) rather than drive an I/O-port UART or a named tty. Read from the TGOS kernel v7.3.5 sources
    (evidence/fixes/round4c/engineer/correction/log_console_proof.txt; provenance fetch_sources.log there):
      earlyprintk=   setup_early_printk() (arch/x86/kernel/early_printk.c) tests its words at EVERY byte of the value, not per
                     comma element: 'mmio32' anywhere reaches early_mmio_serial_init() -> early_ioremap(), so xmmio32,0x... and
                     keepmmio32,0x... map memory as well (review NEW-1 of round 4c's second proof; booted:
                     evidence/fixes/round4c/lead/words_boot.txt). 'pciserial,force,<device>' does the same with the memory
                     behind BAR 0 of ANY PCI device; without 'force' only a serial port is accepted. After 'serial'/'ttyS', or
                     a bare '0x', early_serial_init() programs an I/O PORT (outb): no memory. (The decompressor's
                     console=uart8250,io, path is a port too.)
      earlycon= and its console= alias   uart_parse_earlycon() (drivers/tty/serial/serial_core.c) returns UPIO_MEM for
                     mmio/mmio16/mmio32/mmio32be/mmio32native AND for a bare '0x<addr>' in the field right after '<name>,'
                     - its own comment: '<addr> ... the returned iotype will be UPIO_MEM'. parse_options() then sets
                     port->mapbase and register_earlycon() earlycon_map()s it. Only 'io,' is an I/O port, and a bare
                     '<name>' (no field) uses the firmware SPCR/devicetree table. Review (round 4c correction, COVER
                     residual 1): the first pass counted only 'mmio' and called a bare '0x' the COM1 I/O port; that is true
                     for earlyprintk/the decompressor, NOT for an earlycon/console UART, where a bare 0x is MMIO - the same
                     /dev/kmsg -> kernel-memory write primitive, so it must count too."""
    els = v.split(",")
    if key == "earlyprintk":
        return "mmio" in v or ("pciserial" in v and "force" in v)      # anywhere in the value, like the kernel's own scan
    # earlycon= and its console= alias: uart_parse_earlycon() reads ONLY the field right after '<name>,' (els[1]) for the
    # iotype - mmio/mmio16/mmio32/mmio32be/mmio32native, OR a bare '0x<addr>' (UPIO_MEM), both early_ioremap()ped. 'io' is an
    # I/O port and a bare '<name>' (no field) uses the firmware SPCR table. els[1] is never a bare 0x in an honest serial
    # console (console=ttyS0,115200n8 -> '115200n8'; console=uart8250,io,0x3f8 -> 'io').
    return len(els) >= 2 and (els[1].startswith("mmio") or els[1].startswith("0x"))


_EFIFB_MODEL = re.compile(r"(i17|i20|i24|imac\d*|mini\d*|macbook\d*|mba\d*|mbp\d*)\Z")     # efifb_dmi_list[].optname
# virtio_mmio.device=<size>@<baseaddr>:<irq>[:<id>] - drivers/virtio/virtio_mmio.c vm_cmdline_set() maps <baseaddr>. '@' then an address then the
# irq ':' is what makes the kernel map memory; a value without them is rejected and maps nothing.
_VIRTIO_MMIO = re.compile(r"[^@]*@[^:]+:")


def _efifb_address(v: str) -> bool:
    """Whether video=<v> gives efifb another memory range than the firmware's frame buffer (drivers/video/cmdline.c video_get_options(),
    efifb.c efifb_setup(), arch/x86/kernel/sysfb_efi.c efifb_setup_from_dmi())."""
    options = v[6:] if v.startswith("efifb:") else "" if ":" in v else v
    return any(e.startswith(("base:", "stride:", "height:")) or _EFIFB_MODEL.match(e) for e in options.split(","))


def log_address_findings(cmd: KernelCmdline) -> list[str]:
    """K-6, every line: words that make the kernel map a physical memory address given on the command line and write there.
    Nothing checks what is at that address, so the word is a way to change kernel memory, whatever lockdown= says.
      earlyprintk=, earlycon=, console=   a kernel log console (found while completing the early words, COVER). The kernel
                        early_ioremap()s the address and writes each character of its log to it: /dev/kmsg is the pen. The
                        MMIO forms are judged by _log_console_mmio(); an I/O-port UART ('io,' or an earlyprintk/decompressor
                        bare 0x), a named tty (console=ttyS0) and a bare earlycon (firmware SPCR) map no memory and are not
                        counted, so an honest serial console does not fail.
      trace_instance=<name>@<address>:<size>   kernel/trace/trace.c enable_instances() (v7.3.5): an address that starts with a
                        digit is mapped writable (map_pages()) as the instance's ring buffer, and trace_marker_raw writes
                        binary data of root's choice into it. tracefs is closed by lockdown=confidentiality only. @<name> is
                        memory the kernel itself reserved (reserve_mem=): not counted. Any '@<digit>' counts, because the value
                        is split at tabs once more. Booted: evidence/fixes/round4c/lead/words_boot.txt.
      video=efifb:...base:<address>   drivers/video/fbdev/efifb.c efifb_setup(): the frame buffer the console draws on, where
                        efifb drives the screen (simpledrm normally does). stride: and height: enlarge it beyond the real one, and the
                        names of old Macs (efifb:macbook, or video=macbook, because a value without ':' goes to every driver) set
                        a fixed address (final review, FR-2). efifb:off, :nobgrt, :nowc, vesafb:off and modes are not counted.
      virtio_mmio.device=<size>@<address>:<irq>   drivers/virtio/virtio_mmio.c vm_cmdline_set() (CONFIG_VIRTIO_MMIO_CMDLINE_DEVICES=y): the kernel
                        registers a platform device at <address>, maps it (ioremap), reads the magic and sets up a DMA-capable virtio device there.
                        Shown live: evidence/fixes/real-pc/kernel/virtio_mmio.sh. Three things make it count where the HW-flagged module parameters
                        (ramoops.mem_address) do not: the value's own parser is NOT module_param_hw, so lockdown=integrity does not refuse it
                        (LOCKDOWN_MODULE_PARAMETERS is only for HWPARAM); the new base's systemd (262.2, has_virtio_mmio -> kmod_table) loads the
                        driver by itself when the word is on the line, so it acts during the measured boot (262.1 did not); and it is a DMA-capable
                        device at an address root chose. request_mem_region refuses System RAM and reserved ranges (so not kernel RAM), but the
                        protected entry carries no such word and K-6 reads the measured line, like every other word here."""
    out = []
    for k, v, tok in cmd.tokens:
        if not v:
            continue
        if k == "virtio_mmio.device" and _VIRTIO_MMIO.match(v):
            out.append(f"{tok}: maps a physical memory address given on the command line and puts a DMA-capable virtio device there - the kernel "
                       "reads and writes its registers, and the 0.1.8 base's systemd (262.2) loads the driver for this word on its own, although "
                       "lockdown is on")
            continue
        if k in ("earlyprintk", "earlycon", "console") and _log_console_mmio(k, v):
            what = "a kernel log console - whoever writes to /dev/kmsg"
        elif k == "trace_instance" and re.search("@[0-9]", v):
            what = "a trace buffer - whoever writes to its trace_marker_raw file"
        elif k == "video" and _efifb_address(v):
            what = "the frame buffer - whoever draws on the console"
        else:
            continue
        out.append(f"{tok}: maps a physical memory address given on the command line as {what} can change kernel memory with it, "
                   "although lockdown is on")
    return list(dict.fromkeys(out))


# --- Review DV-R02: the initcall that registers /proc/sys/kernel/kexec_load_disabled ----------------------------------
# kernel/kexec_core.c (v7.3.5) registers it (and kexec_load_limit_*) in kexec_core_sysctl_init(), a late_initcall (TGOS kernel
# System.map: __initcall__kmod_kexec_core__664_1105_kexec_core_sysctl_init7), and do_sysctl_args() runs after every initcall:
# with it blacklisted the measured sysctl.kernel.kexec_load_disabled=1 is "not found" and kexec stays enabled
# (evidence/fixes/round4/review/diff-verdict/live/live-fix4-dv.txt step K).
KEXEC_SYSCTL_INITCALLS = ("kexec_core_sysctl_init",)


def kexec_sysctl_blocked(cmd: KernelCmdline | None) -> list[str]:
    """The initcall_blacklist= entries that keep /proc/sys/kernel/kexec_load_disabled from being registered. Compared
    case-insensitively and with compiler suffixes ('.isra.0', '.cold') - broader than the kernel's strcmp(), so a
    spelling that merely might match counts too."""
    return [e for e in initcall_blacklist(cmd)
            if any(e.lower() == n or e.lower().startswith(n + ".") for n in KEXEC_SYSCTL_INITCALLS)]


# Protected Gaming Mode only (review IMG-1): words that steer systemd or dracut - which units run, what they run with,
# which /usr they run from, or a root shell without login - checked against systemd 262 and dracut 111 as shipped in
# TGOS 0.1.1 (evidence/fixes/round4/verdict/systemd_dracut_facts.txt). Round 4c (review D4BP-6) took the keys from the programs
# themselves - every systemd binary, generator and unit of the image and everything in its initramfs - instead of the man
# pages; tests/fixtures/kernel/userspace-keys-*.tsv lists them with the reason for each one that does not count. Not counted by
# decision, because they name the deployment to boot: ostree=, roothash=, usrhash= and systemd.verity_*. systemd
# compares names with '-' equal to '_'
# (proc_cmdline_key_streq; _normalise_key does the same) and honors the 'rd.' form in the initrd, so every spelling
# counts, whatever the value: the protected entry carries none of them. On other lines they are not judged (a
# distribution may boot with systemd.unit=multi-user.target or systemd.mask= of its own units), except systemd.wants= and
# systemd.unit= naming a debug unit (DEBUG_UNITS), which DANGEROUS counts on every line: the same shells as the debug words
# that D-009 counts everywhere. emergency.target and rescue.target (systemd.unit=, the runlevel words) stay protected-only, as
# IMG-1 decided, although on a locked root account coreos-sulogin-force-generator makes them password-less root shells too
# (evidence/fixes/round4/verdict/systemd_dracut_facts.txt): counting them on every line would change D-009, an open question.
UNIT_CONTROL = {
    "systemd.unit": "selects the boot target (emergency.target: a password-less root shell on Fedora's locked root via "
                    "coreos-sulogin-force-generator, without sysinit.target, i.e. without the IOMMU type lock)",
    "systemd.mask": "masks a unit for this boot (tgos-protected-hardening.service: no IOMMU type lock)",
    "systemd.wants": "adds a unit to the boot transaction (e.g. debug-shell.service)",
    "systemd.run": "runs a command line as a root service at boot",
    "systemd.run_success_action": "sets what happens when the systemd.run= command ends",
    "systemd.run_failure_action": "sets what happens when the systemd.run= command fails",
    "systemd.setenv": "sets environment variables for every process PID 1 starts (LD_PRELOAD, SYSTEMD_SULOGIN_FORCE=1...)",
    "systemd.confirm_spawn": "makes PID 1 ask on the console before starting each process, so units can be skipped",
    "systemd.service_watchdogs": "switches service watchdogs and their emergency actions off",
    "systemd.crash_shell": "spawns a root shell without password when PID 1 crashes",
    "systemd.crash_chvt": "switches the console when PID 1 crashes",
    "systemd.crash_reboot": "reboots when PID 1 crashes",
    "systemd.crash_action": "sets what PID 1 does when it crashes",
    "systemd.set_credential": "injects a system credential (systemd.unit-dropin.*, systemd.extra-unit.* define units "
                              "and drop-ins; sysctl.extra overrides sysctls)",
    "systemd.set_credential_binary": "injects a system credential (systemd.unit-dropin.*, systemd.extra-unit.* define "
                                     "units and drop-ins; sysctl.extra overrides sysctls)",
    "systemd.default_debug_tty": "selects the debug shell's terminal",
    "systemd.mount_extra": "mounts an extra file system at boot (it can cover /usr or /etc paths)",
    # Review D4BP-6: systemd-import-generator. The same directive as a credential (systemd.set_credential=import.pull:...)
    # counted already.
    "systemd.pull": "downloads an image at boot, without verifying it if it says verify=no, where systemd-sysext or "
                    "systemd-confext merges it over /usr or /etc",
    "systemd.pull.success_action": "sets what happens when a systemd.pull= download ends",
    "systemd.pull.failure_action": "sets what happens when a systemd.pull= download fails",
    "mount.usr": "mounts another /usr (TGOS's enforcement units and scripts live in /usr)",
    "mount.usrfstype": "selects the file system type of another /usr",
    "mount.usrflags": "sets the mount options of another /usr",
    "rd.cmdline": "makes dracut prompt on the console for more command-line parameters, which are not measured",
    # bootc-root-setup.service in the initramfs, also when ostree= is on the line (composefs_word.txt, round 4c). TGOS boots
    # ostree deployments and never has these words.
    "composefs": "makes bootc's initramfs-setup mount the composefs image with this digest as the root file system (another "
                 "/usr, like mount.usr=)",
    "composefs.digest": "makes bootc's initramfs-setup mount the composefs image with this digest as the root file system "
                        "(another /usr, like mount.usr=)",
}
# KI-146, D-122: systemd imports system credentials from the SMBIOS type 11 OEM strings (on every PC: only confidential VMs
# refuse them), from qemu's fw_cfg, from the kernel command line and from the initrd (src/core/import-creds.c
# import_credentials() of upstream v262.1, the version TGOS ships; Fedora's patches were not read:
# evidence/fixes/import-credentials/systemd-source.txt), and the credentials systemd.extra-unit.* and systemd.unit-dropin.* define
# units and drop-ins. The protected entry turns all of it off with systemd.import_credentials=no (data/protected-kargs.conf).
# systemd reads the word with proc_cmdline_get_bool() and PROC_CMDLINE_STRIP_RD_PREFIX: '-' equals '_', the rd. form counts
# in the initrd, a bare word is true, and a value parse_boolean() refuses is ignored, so the import goes on. Which of several
# words wins is not modeled: on the protected entry every spelling whose value is not one of SYSTEMD_FALSE counts (fail
# closed). The absence of the word does not count here, because entries of 0.1.8 and before do not have it (D-122);
# a record that the initrd wrote counts only with it (checks.pcr11_reading(), D-331).
CREDENTIAL_IMPORT = "systemd.import_credentials"
CREDENTIAL_IMPORT_WHY = ("switches systemd's import of system credentials back on (the SMBIOS type 11 OEM strings that "
                         "firmware or a virtual machine's host sets, qemu fw_cfg, the initrd): systemd.extra-unit.* and "
                         "systemd.unit-dropin.* credentials define units and drop-ins (KI-146)")


# systemd(1) SysV compatibility words (bare, no value): emergency.target or rescue.target. coreos-sulogin-force-
# generator gives both a password-less root shell on a locked root account; emergency.target skips sysinit.target.
# '-b' and '-s' appear as '_b' and '_s' after _normalise_key(). (2, 3, 4 and 5 select ordinary targets.)
RUNLEVEL_WORDS = ("emergency", "rescue", "single", "s", "S", "1", "_s", "_b", "rd.emergency", "rd.rescue")
# Review DV-R04: what the kernel hands to init. init/main.c (v7.3.5) unknown_bootoption() gives init every word the kernel
# does not know and whose NAME has no '.': without a value as an argv word, with one as an environment variable; and
# set_init_arg() gives it every word after a bare '--' as argv.
#  * argv: no kernel parameter of the TGOS kernel starts with '-' or '_' (its __setup and kernel_param tables:
#    evidence/fixes/round4b/verdict/kernel_params.txt), so a dotless word starting with '-' always reaches init. systemd 262
#    parses PID 1's argv as options (--unit X, --confirm-spawn, --crash-shell, --crash-action, --service-watchdogs, unique
#    prefixes such as --un or --confirm, and the separate-argument form: evidence/fixes/round4/skeptic/diff-verdict/
#    sk_r04_systemd_argv.txt), so EVERY such word counts on the protected entry, which needs none of them.
#  * environment: SYSTEMD_* and LD_* (below) and the names in INIT_ENVIRONMENT steer PID 1 (systemd v262 sources:
#    evidence/fixes/round4b/verdict/fetch_sources_2.log). Live, container=x on the measured protected entry hid root= from the
#    initrd's systemd and ended in dracut's password-less emergency shell (evidence/fixes/round4b/verdict/live/).
PID1_OPTION_WHY = ("a PID 1 option: the kernel hands this unknown word to init (init/main.c unknown_bootoption), and "
                   "systemd parses its argv as options (--unit X selects the boot target, --confirm-spawn lets units be "
                   "skipped, --crash-shell gives a root shell; unique prefixes and the separate-argument form included)")
INIT_ENVIRONMENT = {
    "container": "becomes PID 1's $container, so systemd believes it runs in a container (src/basic/virt.c "
                 "detect_container()) and reads PID 1's arguments instead of /proc/cmdline: the initrd does not find root= "
                 "and opens a password-less emergency shell, and ConditionKernelCommandLine=tgos.mode=protected, the "
                 "condition of the enforcement units, is false",
    "CREDENTIALS_DIRECTORY": "hands PID 1 a directory of system credentials (src/core/import-creds.c), like "
                             "systemd.set_credential=",
    "ENCRYPTED_CREDENTIALS_DIRECTORY": "hands PID 1 a directory of system credentials (src/core/import-creds.c), like "
                                       "systemd.set_credential=",
}


def init_option_words(cmd: KernelCmdline) -> list[str]:
    """Every word starting with '-' that the kernel hands to init, as init receives it: before a bare '--' the dotless ones
    (a name with '.' is an unused module parameter: dropped), after it all."""
    return ([_tok(raw, v) for _, v, raw in cmd.spelled() if raw.startswith("-") and "." not in raw]
            + [t for t in cmd.init_args if t.startswith("-")])


# systemd 262 as PID 1 takes its default unit from its argv too: --unit=X or --unit X (src/core/main.c, OPTION_LONG("unit")),
# and it takes a unique prefix (--un and --uni; '--u' is also --user). The lab saw '--unit x' and '--un rescue.target'
# accepted (evidence/fixes/round4/skeptic/diff-verdict/sk_r04_systemd_argv.txt).
UNIT_OPTIONS = ("--un", "--uni", "--unit")


def init_argv_debug_units(cmd: KernelCmdline) -> list[str]:
    """K-6, every line (review of the CMD-1/CMD-2 fix): an option of PID 1 that makes one of DEBUG_UNITS the default unit. Init's
    argv is every word after a bare '--' and, before it, every dotless word the kernel does not know without a value; a dotless
    word with a value goes into init's environment, and it is read as argv here as well (fail closed)."""
    argv = [_tok(raw, v) for _, v, raw in cmd.spelled() if "." not in raw and (v is None or raw.startswith("-"))]
    argv += cmd.init_args
    out = []
    for i, word in enumerate(argv):
        name, eq, value = word.partition("=")
        unit = value if eq else (argv[i + 1] if i + 1 < len(argv) else None)
        if name in UNIT_OPTIONS and _debug_unit(unit):
            out.append(f"{word if eq else word + ' ' + unit} (in init's argv: systemd's --unit): boots into {DEBUG_UNIT_WHY}")
    return list(dict.fromkeys(out))


def unit_control_params(cmd: KernelCmdline) -> list[str]:
    """IMG-1: unit-control, debug and init-environment words on a PROTECTED line (empty for other lines); DV-R04: and
    every option word for PID 1 (init_option_words)."""
    if not cmd.protected:
        return []
    out: list[str] = []
    options = set(init_option_words(cmd))
    tokens = list(cmd.tokens)
    tokens += [(t.partition("=")[0].replace("-", "_"), t.partition("=")[2] if "=" in t else None, t) for t in cmd.init_args]
    # Audit CMD-1: and every word as systemd and dracut read /proc/cmdline. On a clean protected line these are the kernel's
    # words (the same findings); on any other protected line the clean-line rule fails already, and these name what is hidden.
    tokens += [(k, v, word) for k, v, word, _ in cmd.userspace_tokens]
    for k, v, word in tokens:
        base = k[3:] if k.startswith("rd.") else k
        if base in UNIT_CONTROL or k in UNIT_CONTROL:
            why = UNIT_CONTROL.get(k) or UNIT_CONTROL[base] + (" (initrd form)" if k != base else "")
        elif v is None and k in RUNLEVEL_WORDS:
            why = "boots into emergency or rescue mode (a password-less root shell on Fedora's locked root)"
        elif base == CREDENTIAL_IMPORT and (v is None or v.lower() not in SYSTEMD_FALSE):
            why = CREDENTIAL_IMPORT_WHY + (" (initrd form)" if k != base else "")
        elif k.startswith("SYSTEMD_"):
            why = ("sets an environment variable of PID 1 and dracut (SYSTEMD_SULOGIN_FORCE=1: a password-less root "
                   "shell; SYSTEMD_UNIT_PATH replaces the unit search path)")
        elif k.startswith("LD_"):
            why = "puts a dynamic-loader variable into PID 1's environment (LD_PRELOAD loads a library into init)"
        elif v is not None and k in INIT_ENVIRONMENT:
            why = INIT_ENVIRONMENT[k]
        elif word in options:
            why = PID1_OPTION_WHY
        else:
            continue
        out.append(f"{word}: {why} - not allowed on the protected entry")
    return list(dict.fromkeys(out))


@dataclass
class K6Findings:
    gating: list[str] = field(default_factory=list)     # count in the verdict (D-009)
    advisory: list[str] = field(default_factory=list)   # reported, not counted; each says why

    def all(self) -> list[str]:
        return self.gating + self.advisory


# Counted words that are parameters of modules a kernel may build as loadable modules (vfio, vfio_pci, kvm, kvm_intel; the
# TGOS kernel does). The kernel then ignores them as boot parameters, and modprobe applies them from /proc/cmdline when it
# loads the module (audit CMD-2). tests/test_audit_cmdline.py keeps this in step with DANGEROUS and _OTHER_OFF.
_MODULE_OPTIONS = ("vfio.enable_unsafe_noiommu_mode", "vfio_pci.disable_denylist", "vfio_pci.ids", "kvm.nx_huge_pages",
                   "kvm_intel.vmentry_l1d_flush")


def userspace_findings(cmd: KernelCmdline) -> list[str]:
    """K-6, every line (audit CMD-1): the words that user space applies (_USERSPACE) in every user-space reading of
    /proc/cmdline (KernelCmdline.userspace_tokens), unless the kernel's reading already judged the same word: as a kernel
    parameter, or as init's argument after '--' (k6_findings()). Which program applies which word is not modeled: each word
    is judged in every reading (fail closed)."""
    judged = set(cmd.params)
    for tok in cmd.init_args:
        name, eq, value = tok.partition("=")
        judged.add((name.replace("-", "_"), value if eq else None))
    out = []
    for k, v, word, reader in cmd.userspace_tokens:
        if k in _USERSPACE and (k, v) not in judged and DANGEROUS[k][0]("" if v is None else v):
            out.append(f"{word} (in {USERSPACE_READERS[reader]}): {DANGEROUS[k][1]}")
    return list(dict.fromkeys(out))


def module_option_findings(cmd: KernelCmdline) -> K6Findings:
    """K-6, every line (audit CMD-2): counted module parameters as modprobe takes them from /proc/cmdline
    (KernelCmdline.kmod_tokens), unless the kernel's reading already judged the same parameter with the same rule (before
    '--'). That leaves the options after '--' and those given for an alias:
      - _MODULE_OPTIONS (with DANGEROUS' and _OTHER_OFF's rules), kgdb's switches (_kgdb_param) and virtio_mmio.device
        (log_address_findings());
      - an option for ANOTHER module name with a counted parameter's name counts too (the advisory vfio_pci.ids excepted):
        modprobe gives a module the options of its name and of the alias it was loaded by (kmod_module_get_options(), from
        memory: THEORETICAL), udev loads modules by modalias and the kernel asks for char-major-* names. TGOS does not have the
        alias table, so the parameter's name decides; no other module is known to have such a parameter."""
    out = K6Findings()
    kernel = set(cmd.params)
    where = f"a module option in {KMOD_READER}"
    alias = "if modprobe loads {} by an alias of this name, the option applies to it"
    for key, v, word in cmd.kmod_tokens:
        module, _, param = key.partition(".")
        val = "" if v is None else v
        own = (key, v) in kernel
        for rule in _MODULE_OPTIONS:
            rmod, _, rparam = rule.partition(".")
            pred, why = DANGEROUS.get(rule) or _OTHER_OFF[rule]
            if rparam != param or not pred(val):
                continue
            if rmod == module:
                if not own and rule in K6_ADVISORY:
                    out.advisory.append(f"{word} ({where}): {why} - {K6_ADVISORY[rule]}")
                elif not own:
                    out.gating.append(f"{word} ({where}): {why}")
            elif rule not in K6_ADVISORY:
                out.gating.append(f"{word} ({where}): {why} - {alias.format(rmod)}")
        if _kgdb_param(key) and not own:
            out.gating.append(f"{word} ({where}): {_KGDB_WHY}")
        elif _kgdb_param(param) and not _kgdb_param(key):
            out.gating.append(f"{word} ({where}): {_KGDB_WHY} - {alias.format('a kgdb module')}")
        if param == "device" and v and _VIRTIO_MMIO.match(v) and (module != "virtio_mmio" or not own):
            out.gating.append(f"{word} ({where}): maps a physical memory address given on the command line and puts a DMA-capable "
                              "virtio device there" + ("" if module == "virtio_mmio" else " - " + alias.format("virtio_mmio")))
    out.gating = list(dict.fromkeys(out.gating))
    out.advisory = list(dict.fromkeys(out.advisory))
    return out


def module_blacklists(cmd: KernelCmdline) -> list[tuple[str, list[str]]]:
    """(the word, its names) of every module_blacklist= that the kernel takes. kernel/module/main.c: core_param(module_blacklist, ..., charp): each
    word takes the place of the one before it. A bare word and one of more than 1,024 characters are refused (parse_one(), param_set_charp()) and
    change nothing (D-243). The kernel compares the name inside the driver's file, which has only these characters: another one names no driver."""
    return [(word, re.findall(r"(?<![^,])[A-Za-z0-9_]+(?![^,])", v)) for k, v, word in cmd.tokens
            if k == "module_blacklist" and v is not None and len(v) <= CHARP_LIMIT]


def unread_blacklist(cmd: KernelCmdline) -> list[str]:
    """The names that only an earlier module_blacklist= has: the kernel does not refuse them."""
    lists = module_blacklists(cmd)
    return sorted({m for _, names in lists[:-1] for m in names} - set(lists[-1][1] if lists else ()))


def own_blacklist(own: list[str]) -> list[str]:
    """The names in TGOS's own module_blacklist= (one of the parameters `own`). They are meant for root, whom only the kernel stops."""
    return [n for w in own if w.startswith("module_blacklist=") for n in w.partition("=")[2].split(",")]


def one_blacklist_command(cmd: KernelCmdline, own: list[str]) -> str:
    """The command after which the kernel refuses every name, for root too and in General Mode as well: one more word at the end of the line, with TGOS's own
    names (from `own`) and all others (KI-553). It takes nothing away, and TGOS's own word stays as it is. Not modprobe.blacklist=: that only keeps a
    device from bringing the driver, and whatever asks for it by its name still gets it."""
    names = own_blacklist(own) + [n for _, found in module_blacklists(cmd) for n in found]
    return "sudo rpm-ostree kargs --append=module_blacklist=" + ",".join(dict.fromkeys(names))


def k6_findings(cmd: KernelCmdline) -> K6Findings:
    """K-6: everything on the measured command line that weakens platform integrity or controls the boot, read with
    kernel semantics and as systemd, dracut and kmod read /proc/cmdline (audit CMD-1/CMD-2), split into what counts in the
    verdict and what not."""
    out = K6Findings()
    gate, note = out.gating.append, out.advisory.append
    out.gating += integrity_problems(cmd)
    for v in cmd.all("lockdown"):
        if v not in LOCKDOWN_RANK:
            note(f"lockdown={v}: not a lockdown level - the kernel ignores it (lockdown can only be raised); remove it "
                 "- not counted: K-3 judges the effective level")
    if not cmd.sig_enforce():
        values = [v for k, v in cmd.params if k == "module.sig_enforce" and v is not None]
        if values:
            note(f"module.sig_enforce={values[-1]}: " + (
                "enables module signature enforcement only on kernels new enough to accept that spelling ('true' since "
                "v5.19, 'enabled' since v6.16); use module.sig_enforce=1" if kstrtobool(values[-1]) else
                "does not enable module signature enforcement") + " - not counted: module.sig_enforce can only be "
                "switched on, and K-2 judges whether signatures are enforced")
    for v in cmd.sysctl("kernel/kexec_load_disabled"):
        if v != "1":
            note(f"{_tok('sysctl.kernel.kexec_load_disabled', v)}: does not disable kexec (only 1 is accepted) - not "
                 "counted here: K-4 judges kexec")
    for tok in cmd.sysctl_lookalikes("kernel/kexec_load_disabled"):
        note(f"{tok}: not applied - the kernel matches sysctl names exactly, so it does not disable kexec - not "
             "counted here: K-4 judges kexec")
    lists = module_blacklists(cmd)
    if lost := unread_blacklist(cmd):
        note(f"{' '.join(w for w, _ in lists[:-1])}: the kernel keeps only the last module_blacklist= of its line ({lists[-1][0]}), so it does not "
             f"refuse {', '.join(lost)} - not counted: no check takes this word as proof that a module stays away")
    out.gating += iommu_weakening(cmd)
    words = cmd.tokens
    for k, v, word in words:
        els = v.split(",") if k == "efi" and v else []                # parse_option_str(): exact comma elements
        # early_param setup_noefi() sets disable_runtime whatever its value (review DV-R04b)
        if "noruntime" in els or k == "noefi":
            gate(f"{word}: disables EFI runtime services" + (" (the same as efi=noruntime)" if k == "noefi" else ""))
        # Round 4b: any occurrence. The EFI stub (libstub/efi-stub-helper.c efi_parse_options()) tests 'no_...' after
        # 'disable_...' for each efi= value, so inside one value it wins wherever it stands
        # (efi=no_disable_early_pci_dma,disable_early_pci_dma leaves early DMA open).
        if "no_disable_early_pci_dma" in els:
            gate(f"{word}: devices may DMA freely until the kernel enables the IOMMU")
    for key, (pred, why) in DANGEROUS.items():
        add = (lambda text, key=key: note(f"{text} - {K6_ADVISORY[key]}")) if key in K6_ADVISORY else gate
        hits = [word for k, v, word in words
                if (k.startswith(key) if key in _PREFIX_SETUP else k == key and pred("" if v is None else v))]
        for word in dict.fromkeys(hits):
            add(f"{word}: {why}")
        if not hits and key in _X86_WORDS:
            w = _X86_WORDS[key]
            word = next((x for x in cmd.x86_words() if x == w or (w.endswith("=") and x.startswith(w))), None)
            if word is not None:
                add(f"{word}: {why} (an x86 early option: quoting and '--' do not hide it)")
    out.gating += cpu_mitigation_findings(cmd) + user_aslr_findings(cmd)     # review DV-R04b
    out.gating += microcode_findings(cmd) + log_address_findings(cmd)         # round 4c
    for word in dict.fromkeys(word for k, _, word in words if _kgdb_param(k) and k not in DANGEROUS):
        gate(f"{word}: {_KGDB_WHY}")
    for tok in cmd.init_args:                          # the kernel ignores them; dracut/systemd read /proc/cmdline
        name, _, value = tok.partition("=")
        name = name.replace("-", "_")
        if name in _USERSPACE and DANGEROUS[name][0](value if "=" in tok else ""):
            gate(f"{tok} (after '--'): {DANGEROUS[name][1]}")
    out.gating += userspace_findings(cmd)                                     # audit CMD-1
    out.gating += init_argv_debug_units(cmd)                                  # review of the CMD-1/CMD-2 fix
    modules = module_option_findings(cmd)                                     # audit CMD-2
    out.gating += modules.gating
    out.advisory += modules.advisory
    out.gating += unit_control_params(cmd)
    return out


def dangerous_params(cmd: KernelCmdline) -> list[str]:
    """K-6: every finding, counted (gating) first, then the advisory ones (k6_findings() keeps them apart)."""
    return k6_findings(cmd).all()


# The DANGEROUS words that user space applies, read from /proc/cmdline to its end (userspace_findings(), and after '--' above):
# dracut's rd.break and rd.shell, systemd-debug-generator's debug shell, breakpoints and wanted units, systemd's default unit,
# and init=, which systemctl switch-root takes from /proc/cmdline when initrd-switch-root.service gives it no init (audit CMD-1
# and its review; checked against the sources of systemd 262 and dracut-ng 111, THEORETICAL).
_USERSPACE = ("rd.break", "rd.shell", "systemd.debug_shell", "rd.systemd.debug_shell", "systemd.break",
              "rd.systemd.break", "init", "systemd.wants", "rd.systemd.wants", "systemd.unit", "rd.systemd.unit")
