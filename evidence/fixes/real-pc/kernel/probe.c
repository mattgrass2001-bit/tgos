/* probe.c: PID 1 of the kernel parameter sweep (param_sweep.py). It prints what the booted kernel protects, then restarts the VM.
 *
 * No C library and no busybox on purpose: the lab has neither a static libc nor busybox, one small static program starts in
 * milliseconds, and no other program's messages mix with the results.
 *
 * Two ways out, because the word under test can break either one:
 *   /dev/ttyS0 (the VM's serial port)   the protection states, lines "S:name=value"; the last one is S:END=1
 *   /dev/vport*p1 (a virtio port)       the same lines, then everything else that could show an effect of a word:
 *                                       C: sysctls, M: module parameters, F: CPU flags, D: devices and IOMMU groups, I: the memory map, K: kernel keys,
 *                                       U: files of securityfs, L: the kernel log. A last line "E:END" says that it is complete.
 * Built by param_sweep.py: gcc -O2 -static -nostdlib -ffreestanding -fno-stack-protector -fno-builtin -no-pie */
typedef unsigned long ul;
typedef unsigned char u8;

static inline long sc(long n, long a, long b, long c, long d, long e, long f) {
    register long r10 __asm__("r10") = d, r8 __asm__("r8") = e, r9 __asm__("r9") = f;
    long ret;
    __asm__ volatile("syscall" : "=a"(ret) : "a"(n), "D"(a), "S"(b), "d"(c), "r"(r10), "r"(r8), "r"(r9) : "rcx", "r11", "memory");
    return ret;
}
#define S1(n, a) sc(n, (long)(a), 0, 0, 0, 0, 0)
#define S2(n, a, b) sc(n, (long)(a), (long)(b), 0, 0, 0, 0)
#define S3(n, a, b, c) sc(n, (long)(a), (long)(b), (long)(c), 0, 0, 0)
#define S5(n, a, b, c, d, e) sc(n, (long)(a), (long)(b), (long)(c), (long)(d), (long)(e), 0)
enum { READ = 0, WRITE = 1, OPEN = 2, CLOSE = 3, LSEEK = 8, MMAP = 9, NANOSLEEP = 35, FORK = 57, EXIT = 60, WAIT4 = 61, MKDIR = 83, READLINK = 89, SYSLOG = 103, SETUID = 105,
       MOUNT = 165, UMOUNT2 = 166, REBOOT = 169, IOPL = 172, INIT_MODULE = 175, SCHED_GETAFFINITY = 204, GETDENTS64 = 217, KEXEC_LOAD = 246, KEXEC_FILE_LOAD = 320, BPF = 321 };

static long len(const char *s) { long n = 0; while (s[n]) n++; return n; }
static void put(char *d, long max, const char *s) { long n = len(d), i = 0; while (s[i] && n < max - 1) d[n++] = s[i++]; d[n] = 0; }
static void set(char *d, long max, const char *s) { d[0] = 0; put(d, max, s); }
static int starts(const char *s, const char *p) { while (*p) if (*s++ != *p++) return 0; return 1; }
static const char *find(const char *s, const char *end, const char *w) { long n = len(w); for (; s + n <= end; s++) { long i = 0; while (i < n && s[i] == w[i]) i++; if (i == n) return s; } return 0; }
static void num(char *d, long max, long v) { char b[24]; int i = 23; int neg = v < 0; b[i] = 0; if (neg) v = -v; do { b[--i] = '0' + v % 10; v /= 10; } while (v); if (neg) b[--i] = '-'; put(d, max, b + i); }
void *memcpy(void *d, const void *s, ul n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, ul n) { u8 *a = d; while (n--) *a++ = (u8)c; return d; }

static int serial = -1, port = -1;
static char out[1 << 16];
static long outn;
static void write_all(int fd, const char *b, long n) { while (n > 0) { long w = S3(WRITE, fd, b, n); if (w <= 0) return; b += w; n -= w; } }
static void flush(void) { if (port >= 0) write_all(port, out, outn); outn = 0; }
static void big(const char *b, long n) { while (n > 0) { long k = n < (long)sizeof out - outn ? n : (long)sizeof out - outn; memcpy(out + outn, b, k); outn += k; b += k; n -= k; if (outn == sizeof out) flush(); } }
static void bigs(const char *s) { big(s, len(s)); }
static void state(const char *k, const char *v) {                /* one protection state, on both ways out */
    static char l[8192];
    set(l, sizeof l, "S:"); put(l, sizeof l, k); put(l, sizeof l, "="); put(l, sizeof l, v); put(l, sizeof l, "\n");
    write_all(serial, l, len(l));
    bigs(l);
}

static long slurp(const char *path, char *b, long max) {          /* whole file; -errno if it cannot be opened or read */
    long fd = S3(OPEN, path, 0, 0), n = 0, r = 0;
    if (fd < 0) { b[0] = 0; return fd; }
    while (n < max - 1 && (r = S3(READ, fd, b + n, max - 1 - n)) > 0) n += r;
    S1(CLOSE, fd);
    b[n] = 0;
    return n || r >= 0 ? n : r;
}
static char val[1 << 16];
static const char *first(const char *path) {                      /* first line of a file, "-" if there is none */
    long n = slurp(path, val, sizeof val), i = 0;
    while (i < n && val[i] != '\n') i++;
    val[i] = 0;
    return i ? val : "-";
}
static const char *errname(long r) {
    static char b[32];
    static const struct { long e; const char *n; } t[] = {{1, "EPERM"}, {2, "ENOENT"}, {5, "EIO"}, {6, "ENXIO"}, {8, "ENOEXEC"}, {9, "EBADF"}, {13, "EACCES"}, {14, "EFAULT"}, {16, "EBUSY"}, {19, "ENODEV"}, {22, "EINVAL"},
        {38, "ENOSYS"}, {61, "ENODATA"}, {74, "EBADMSG"}, {126, "ENOKEY"}, {129, "EKEYREJECTED"}, {95, "EOPNOTSUPP"}, {524, "ENOTSUPP"}};
    if (r >= 0) return "allowed";
    for (ul i = 0; i < sizeof t / sizeof *t; i++) if (t[i].e == -r) return t[i].n;
    set(b, sizeof b, "errno "); num(b, sizeof b, -r);
    return b;
}

struct dent { ul ino, off; unsigned short reclen; u8 type; char name[]; };
typedef void (*visit)(const char *dir, const char *name, int type);
static void each(const char *dir, visit fn) {                      /* every entry of a directory (the caller may go deeper) */
    char b[4096];
    long fd = S3(OPEN, dir, 0200000, 0), n;
    if (fd < 0) return;
    while ((n = S3(GETDENTS64, fd, b, sizeof b)) > 0)
        for (long i = 0; i < n;) { struct dent *d = (void *)(b + i); if (!(d->name[0] == '.' && (!d->name[1] || (d->name[1] == '.' && !d->name[2])))) fn(dir, d->name, d->type); i += d->reclen; }
    S1(CLOSE, fd);
}
static void join(char *p, long max, const char *a, const char *b, const char *c) { set(p, max, a); if (b) { put(p, max, "/"); put(p, max, b); } if (c) { put(p, max, "/"); put(p, max, c); } }

/* --- protection states -------------------------------------------------------------------------------------------------------- */
static char klog[16 << 20];
static long klogn;
static int has(const char *w) { return find(klog, klog + klogn, w) != 0; }

static void vuln(const char *dir, const char *name, int t) { char p[256], k[96]; (void)t; join(p, sizeof p, dir, name, 0); set(k, sizeof k, "vuln_"); put(k, sizeof k, name); state(k, first(p)); }
static char list[4096];
static void collect(const char *dir, const char *name, int t) { (void)dir; (void)t; if (list[0]) put(list, sizeof list, " "); put(list, sizeof list, name); }
static void sort_words(char *s) {                                  /* directory order is not stable between boots */
    char *w[256]; int n = 0;
    static char copy[4096];
    set(copy, sizeof copy, s);
    for (char *p = copy; *p && n < 256;) { while (*p == ' ') *p++ = 0; if (*p) w[n++] = p; while (*p && *p != ' ') p++; }
    for (int i = 1; i < n; i++) for (int j = i; j > 0; j--) { char *a = w[j - 1], *b = w[j]; while (*a && *a == *b) a++, b++; if (*a <= *b) break; char *x = w[j]; w[j] = w[j - 1]; w[j - 1] = x; }
    s[0] = 0;
    for (int i = 0; i < n; i++) { if (i) put(s, 4096, " "); put(s, 4096, w[i]); }
}
static int groups;
static char types[256];
static void group(const char *dir, const char *name, int t) {
    char p[256], s[300];
    (void)t;
    join(p, sizeof p, dir, name, "type");
    const char *v = first(p);
    if (v[0] == '-') return;
    groups++;
    set(s, sizeof s, " "); put(s, sizeof s, v); put(s, sizeof s, " ");
    char have[300]; set(have, sizeof have, " "); put(have, sizeof have, types); put(have, sizeof have, " ");
    if (!find(have, have + len(have), s)) { if (types[0]) put(types, sizeof types, " "); put(types, sizeof types, v); }
}
static char policies[1024];
static void ipe_policy(const char *dir, const char *name, int t) { char p[256]; (void)t; join(p, sizeof p, dir, name, "active"); put(policies, sizeof policies, name); put(policies, sizeof policies, ":active="); put(policies, sizeof policies, first(p)); put(policies, sizeof policies, " "); }

static void kaslr(void) {                                          /* where _text is: 0xffffffff81000000 without KASLR */
    static char b[1 << 16];
    long fd = S3(OPEN, "/proc/kallsyms", 0, 0), n, keep = 0;
    const char *at = 0;
    while (fd >= 0 && (n = S3(READ, fd, b + keep, sizeof b - 1 - keep)) > 0) {
        n += keep; b[n] = 0;
        if ((at = find(b, b + n, " _text\n"))) break;
        keep = n < 64 ? n : 64;
        memcpy(b, b + n - keep, keep);
    }
    if (fd >= 0) S1(CLOSE, fd);
    if (!at || at - b < 18) { state("kaslr", "?"); return; }
    const char *a = at - 18;                                       /* "ffffffff81000000 T _text" */
    state("kaslr", starts(a, "ffffffff81000000") ? "off" : starts(a, "ffffffff") ? "on" : starts(a, "0000000000000000") ? "hidden" : "?");
}
static void kaslr_phys(void) {                                     /* where the kernel lies in memory: 16 MiB without physical KASLR */
    static char b[1 << 17];
    long n = slurp("/proc/iomem", b, sizeof b);
    const char *at = n > 0 ? find(b, b + n, " : Kernel code") : 0, *a = at;
    while (a && a > b && a[-1] != '\n') a--;
    while (a && *a == ' ') a++;
    state("kaslr_phys", !a ? "?" : starts(a, "01000000-") ? "off" : starts(a, "00000000-") ? "hidden" : "on");
}
static int child(int (*fn)(void)) {                                /* exit status of fn in a child of its own, 1000 + signal if it was killed */
    int st = 0;
    long pid = S1(FORK, 0);
    if (pid == 0) S1(EXIT, fn());
    if (pid < 0 || S5(WAIT4, pid, &st, 0, 0, 0) != pid) return -1;
    return (st & 0x7f) ? 1000 + (st & 0x7f) : (st >> 8) & 0xff;
}
static u8 code[4096] __attribute__((aligned(4096)));
static int run_data(void) { code[0] = 0xc3; ((void (*)(void))(ul)code)(); return 0; }      /* a 'ret' on a page that is not executable */
static int bpf_as_user(void) {
    static const ul prog[2] = {0x00000000000000b7UL, 0x0000000000000095UL};                /* r0 = 0; exit */
    static struct { unsigned type, cnt; ul insns, license; unsigned log_level, log_size; ul log_buf; unsigned kern, flags; } a;
    a.type = 1; a.cnt = 2; a.insns = (ul)prog; a.license = (ul)"GPL";                      /* a socket filter, the only kind a user may load */
    if (S1(SETUID, 1000)) return 99;
    long r = S3(BPF, 5, &a, 48);
    return r >= 0 ? 0 : (int)-r;
}
static void open_state(const char *key, const char *path) {
    char b[16];
    long fd = S3(OPEN, path, 0, 0);
    if (fd < 0) { state(key, errname(fd)); return; }
    long r = S3(READ, fd, b, sizeof b);
    S1(CLOSE, fd);
    state(key, r > 0 ? "OPEN" : errname(r < 0 ? r : -61));
}

static void states(void) {
    static char b[1 << 20], f[8192];
    char t[512];
    state("lockdown", first("/sys/kernel/security/lockdown"));
    state("sig_enforce", first("/sys/module/module/parameters/sig_enforce"));
    state("kexec_load_disabled", first("/proc/sys/kernel/kexec_load_disabled"));
    state("lsm", first("/sys/kernel/security/lsm"));
    state("user_aslr", first("/proc/sys/kernel/randomize_va_space"));
    state("ptrace_scope", first("/proc/sys/kernel/yama/ptrace_scope"));
    static const char *const sys[] = {"kptr_restrict", "dmesg_restrict", "unprivileged_bpf_disabled", "perf_event_paranoid"};
    for (ul i = 0; i < 4; i++) { join(t, sizeof t, "/proc/sys/kernel", sys[i], 0); state(sys[i], first(t)); }
    list[0] = 0; each("/sys/kernel/security/ipe", collect); sort_words(list); state("ipe_fs", list[0] ? list : "absent");
    state("ipe_enforce", first("/sys/kernel/security/ipe/enforce"));
    state("ipe_success_audit", first("/sys/kernel/security/ipe/success_audit"));
    each("/sys/kernel/security/ipe/policies", ipe_policy); state("ipe_policies", policies[0] ? policies : "none");
    state("evm", first("/sys/kernel/security/evm"));
    state("ima_count", first("/sys/kernel/security/ima/runtime_measurements_count"));
    S5(MOUNT, "selinuxfs", "/sys/fs/selinux", "selinuxfs", 0, 0); state("selinux_enforce", first("/sys/fs/selinux/enforce"));
    each("/sys/kernel/iommu_groups", group);
    t[0] = 0; num(t, sizeof t, groups); state("iommu_groups", t); sort_words(types); state("iommu_types", types);
    list[0] = 0; each("/sys/class/iommu", collect); sort_words(list); state("iommu_units", list[0] ? list : "none");
    kaslr(); kaslr_phys();
    state("irq_remapping", has("DMAR-IR: Enabled IRQ remapping") || has("AMD-Vi: Interrupt remapping enabled") ? "yes" : "no");
    slurp("/proc/interrupts", b, sizeof b); state("irq_chips", find(b, b + len(b), "IR-") ? "remapped" : "not remapped");
    static const char *const dma[] = {"DMAR: Intel(R) Virtualization Technology for Directed", "AMD-Vi: Virtual APIC", "AMD-Vi: Completion-Wait", "AMD-Vi: Found IOMMU", "AMD-Vi: Extended features", "AMD-Vi: Force to disable", "AMD-Vi: Enabling", "perf/amd_iommu"};
    int d = 0; for (ul i = 0; i < sizeof dma / sizeof *dma; i++) d |= has(dma[i]);
    state("dma_remapping", d ? "yes" : "no");
    state("rodata", has("Write protecting the kernel read-only data") ? "yes" : "no");
    state("nx", has("NX (Execute Disable) protection: active") ? "yes" : "no");
    const char *h = find(klog, klog + klogn, "heap alloc:"), *e = klog + klogn;
    set(t, sizeof t, "heap alloc:"); if (h) { h += 11; long n = len(t); while (h < e && *h >= 'a' && *h <= 'z' && n < 60) t[n++] = *h++; t[n] = 0; }
    state("autoinit", h ? t : "-");
    slurp("/proc/cpuinfo", b, sizeof b);
    const char *fl = find(b, b + len(b), "\nflags"), *le = fl ? find(fl + 1, b + len(b), "\n") : 0;
    set(f, sizeof f, " ");
    if (fl && le) { while (fl < le && *fl != ':') fl++; long n = 1; for (fl += 2; fl < le && n < (long)sizeof f - 2; fl++) f[n++] = *fl; f[n++] = ' '; f[n] = 0; }
    static const char *const cpu[] = {"smep", "smap", "umip", "user_shstk", "pku", "xsaves", "nx"};
    for (ul i = 0; i < sizeof cpu / sizeof *cpu; i++) { char w[32], k[32]; set(w, 32, " "); put(w, 32, cpu[i]); put(w, 32, " "); set(k, 32, "cpu_"); put(k, 32, cpu[i]); state(k, find(f, f + len(f), w) ? "yes" : "no"); }
    bigs("F:"); bigs(f); bigs("\n");
    each("/sys/devices/system/cpu/vulnerabilities", vuln);
    long r = S5(MOUNT, "d", "/d", "debugfs", 0, 0); state("debugfs", r ? "refused" : "mounts"); if (!r) S2(UMOUNT2, "/d", 0);
    long fd = S3(OPEN, "/dev/mem", 0, 0);
    if (fd >= 0) { S3(LSEEK, fd, 1 << 20, 0); r = S3(READ, fd, b, 4096); S1(CLOSE, fd); state("devmem", r > 0 ? "OPEN" : "refused"); } else state("devmem", "refused");
    long n = slurp("/sys/kernel/security/ima/ascii_runtime_measurements", b, sizeof b);     /* "10 <template hash> ima-ng sha256:<digest> boot_aggregate" */
    t[0] = 0; long sp = 0, i = 0; for (; i < n && b[i] != '\n'; i++) { if (b[i] == ' ') sp++; if (sp != 1 && sp < 3) { char c[2] = {b[i], 0}; put(t, sizeof t, c); } }
    state("ima", t[0] ? t : "-");
    const char *agg = n > 0 ? find(b, b + i, "ima-ng ") : 0; int zero = 1;                  /* "ima-ng <hash>:<digest> boot_aggregate" */
    t[0] = 0; if (agg) for (agg += 7; agg < b + i && *agg != ':'; agg++) { char c[2] = {*agg, 0}; put(t, sizeof t, c); }
    if (agg) for (; agg < b + i && *agg != ' '; agg++) if (*agg != '0' && *agg != ':') zero = 0;
    state("ima_hash", t[0] ? t : "-"); state("ima_boot_aggregate", !agg ? "-" : zero ? "zero" : "from the TPM");
    ul mask[32] = {0}; r = S3(SCHED_GETAFFINITY, 0, sizeof mask, mask); int c = 0; for (int x = 0; x < 32; x++) for (ul m = mask[x]; m; m &= m - 1) c++;
    t[0] = 0; num(t, sizeof t, c); state("cpus", t);
    /* what the protections do, not only what they say: the kernel's answer when root tries */
    set(b, 64, "\177ELF, but not a module and not signed"); state("try_unsigned_module", errname(S3(INIT_MODULE, b, 4096, "")));  /* EKEYREJECTED: module.sig_enforce; EPERM: only lockdown; ENOEXEC: neither */
    state("try_kexec_load", errname(S5(KEXEC_LOAD, 0, 0, 0, 0, 0)));
    state("try_kexec_file_load", errname(S5(KEXEC_FILE_LOAD, -1, -1, 0, 0, 0)));
    state("try_iopl", errname(S1(IOPL, 3)));
    open_state("try_devport", "/dev/port"); open_state("try_kcore", "/proc/kcore");
    fd = S3(OPEN, "/dev/cpu/0/msr", 2, 0); ul msr = 0;                                      /* IA32_TSC_AUX gets the value that it has: nothing changes if this is allowed */
    if (fd >= 0) { S3(LSEEK, fd, 0xc0000103, 0); r = S3(READ, fd, &msr, 8); S3(LSEEK, fd, 0xc0000103, 0); if (r == 8) r = S3(WRITE, fd, &msr, 8); S1(CLOSE, fd); } else r = fd;
    state("try_msr_write", errname(r));
    r = child(bpf_as_user); t[0] = 0; state("try_user_bpf", r < 0 ? "?" : errname(-r));
    r = child(run_data); state("try_run_data", r == 1011 ? "SIGSEGV" : r == 0 ? "EXECUTED" : "?");
    n = slurp("/sys/kernel/btf/vmlinux", b, 64); state("btf", n > 0 ? "yes" : "no");
    /* only under UEFI and with a TPM (param_sweep.py --firmware efi) */
    r = S3(OPEN, "/sys/firmware/efi", 0200000, 0); state("efi", r >= 0 ? "yes" : "no"); if (r >= 0) S1(CLOSE, r);
    S5(MOUNT, "efivarfs", "/sys/firmware/efi/efivars", "efivarfs", 1, 0);                   /* read-only */
    n = slurp("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c", b, 64); state("efi_secureboot", n == 5 ? (b[4] ? "1" : "0") : "-");
    state("log_secureboot", has("Secure boot enabled") ? "enabled" : has("Secure boot disabled") ? "disabled" : "-");
    state("tpm", first("/sys/class/tpm/tpm0/tpm_version_major"));
    n = slurp("/sys/kernel/security/tpm0/binary_bios_measurements", b, sizeof b); state("tpm_eventlog", n > 0 ? "yes" : "no");
    const char *pcr = first("/sys/class/tpm/tpm0/pcr-sha256/10"); for (zero = 1, i = 0; pcr[i]; i++) if (pcr[i] != '0') zero = 0;
    state("ima_pcr10", pcr[0] == '-' ? "-" : zero ? "zero" : "extended");
    state("END", "1");
}

/* --- everything else, only on the virtio port --------------------------------------------------------------------------------- */
static void file_line(const char *tag, const char *path) {          /* "<tag><path>=<value>", newlines shown as | */
    static char v[2048];
    long n = slurp(path, v, sizeof v);
    if (n < 0) { if (n == -13 || n == -1) { bigs(tag); bigs(path); bigs("=!"); bigs(errname(n)); bigs("\n"); } return; }
    while (n > 0 && v[n - 1] == '\n') v[--n] = 0;
    for (long i = 0; i < n; i++) if (v[i] == '\n' || !v[i]) v[i] = '|';
    bigs(tag); bigs(path); bigs("="); big(v, n); bigs("\n");
}
static void tree(const char *dir, const char *name, int type) {
    char p[512];
    join(p, sizeof p, dir, name, 0);
    if (find(p, p + len(p), "stat_refresh") || find(p, p + len(p), "_measurements")) return;      /* the first makes the kernel work; the others hold the hash of the boot itself */
    if (type == 4) each(p, tree); else if (type == 8) file_line(starts(p, "/proc/sys/") ? "C:" : "U:", p);
}
static void param(const char *dir, const char *name, int t) { char p[512]; (void)t; join(p, sizeof p, dir, name, 0); file_line("M:", p); }
static void module(const char *dir, const char *name, int t) { char p[512]; (void)t; join(p, sizeof p, dir, name, "parameters"); each(p, param); }
static void device(const char *dir, const char *name, int t) {
    char p[512], l[512];
    static const char *const what[] = {"iommu_group", "driver"};
    (void)t;
    bigs("D:"); bigs(name);
    for (ul i = 0; i < 2; i++) { join(p, sizeof p, dir, name, what[i]); long n = S3(READLINK, p, l, sizeof l - 1); bigs(" "); bigs(what[i]); bigs("="); if (n > 0) { l[n] = 0; const char *b = l; for (long k = 0; k < n; k++) if (l[k] == '/') b = l + k + 1; bigs(b); } else bigs("-"); }
    join(p, sizeof p, dir, name, "iommu_group/type"); bigs(" type="); bigs(first(p)); bigs("\n");
}
static void lines(const char *tag, const char *path, const char *only) {
    static char b[4 << 20];
    long n = slurp(path, b, sizeof b), s = 0;
    for (long i = 0; i < n; i++) if (b[i] == '\n') { if (!only || find(b + s, b + i, only)) { bigs(tag); big(b + s, i + 1 - s); } s = i + 1; }
}
static void everything(void) {
    each("/proc/sys", tree);
    each("/sys/module", module);
    each("/sys/bus/pci/devices", device);
    each("/sys/kernel/security", tree);
    each("/sys/kernel/mm", tree);
    lines("I:", "/proc/iomem", 0); lines("K:", "/proc/keys", 0); lines("P:", "/proc/self/status", 0);
    lines("U:vsyscall=", "/proc/self/maps", "[vsyscall]");
    file_line("U:", "/proc/cmdline"); file_line("U:", "/sys/devices/system/cpu/smt/control"); file_line("U:", "/sys/devices/system/clocksource/clocksource0/current_clocksource");
    for (long i = 0, s = 0; i < klogn; i++) if (klog[i] == '\n') { bigs("L:"); big(klog + s, i + 1 - s); s = i + 1; }
    bigs("E:END\n");
    flush();
}

static void find_port(const char *dir, const char *name, int t) { char p[64]; (void)t; if (port >= 0 || !starts(name, "vport")) return; join(p, sizeof p, dir, name, 0); port = (int)S3(OPEN, p, 1, 0); }

__attribute__((force_align_arg_pointer, used)) void cmain(void) {
    static const char *const dirs[] = {"/proc", "/sys", "/dev", "/d"};
    for (ul i = 0; i < 4; i++) S2(MKDIR, dirs[i], 0755);
    S5(MOUNT, "proc", "/proc", "proc", 0, 0);
    S5(MOUNT, "sysfs", "/sys", "sysfs", 0, 0);
    S5(MOUNT, "securityfs", "/sys/kernel/security", "securityfs", 0, 0);
    S5(MOUNT, "devtmpfs", "/dev", "devtmpfs", 0, 0);
    serial = (int)S3(OPEN, "/dev/ttyS0", 01, 0);
    each("/dev", find_port);
    klogn = S3(SYSLOG, 3, klog, sizeof klog);
    if (klogn < 0) klogn = 0;
    write_all(serial, "\n", 1);
    states();
    flush();
    if (port >= 0) everything();
    long ts[2] = {0, 20000000};                                     /* let the serial port and the virtio port empty */
    S2(NANOSLEEP, ts, 0);
    sc(REBOOT, (long)0xfee1dead, 672274793, 0x01234567, 0, 0, 0);    /* restart; QEMU runs with -no-reboot */
    for (;;) S2(NANOSLEEP, ts, 0);
}
__asm__(".globl _start\n_start:\n xor %rbp,%rbp\n and $-16,%rsp\n call cmain\n");
