"""K-13: the security state that TGOS's initrd measured into PCR 11 on a Protected Gaming Mode start (TGOS-MB-4, D-180,
E-377).

tgos-measure-deployment (image/files/usr/lib/dracut/modules.d/99tgos-pin) measures one more word before the deployment
word, between systemd's `enter-initrd` and `leave-initrd`:

  tgos-posture:v3;lockdown=<level>;lsm=<list>;sig_enforce=<Y|N>;kexec_load_disabled=<0|1>;iommus=<n>;
                  groups=<type>:<n>,...;no_group=<class>:<n>,...;kernel=<release>;mem_encrypt=<0|1>;
                  identity=<device>+...,...;guard=<on|off>                                (one word)

(Version 1, which the initrd of E-377 measured, ends after no_group, and version 2 after identity. This verifier reads all three.)

- lockdown: the bracketed level of /sys/kernel/security/lockdown (none, integrity, confidentiality);
- lsm: /sys/kernel/security/lsm, the security modules the kernel started (bpf among them when the BPF LSM runs);
- sig_enforce: /sys/module/module/parameters/sig_enforce, whether module.sig_enforce asks for signed modules. Under
  lockdown the kernel refuses an unsigned module even when it is N (kernel/module/signing.c, module_sig_check() asks
  security_locked_down(LOCKDOWN_MODULE_SIGNATURE)), so signatures count as enforced with Y or with lockdown;
- kexec_load_disabled: /proc/sys/kernel/kexec_load_disabled, the latch that refuses kexec_load and kexec_file_load
  (kernel/kexec_core.c: only a change from 0 to 1 is taken). Missing when the sysctl was never registered (K-4's
  initcall_blacklist case, review DV-R02), so `?`;
- iommus: the IOMMUs in /sys/class/iommu;
- groups: how many IOMMU groups have each default domain type (/sys/kernel/iommu_groups/*/type: DMA, DMA-FQ, identity,
  blocked, unmanaged, unknown), or `none`;
- no_group: the PCI devices without an IOMMU group (/sys/bus/pci/devices/*/iommu_group missing), counted by the class
  they report (base class and subclass, four hex digits), or `none`. On AMD PCs the IOMMU's own PCI function (0806) and
  often the host bridge (0600) have no group (review RP77-1); neither is a device whose DMA the IOMMU could translate,
  so those two are accepted. A device reports its class itself: one that reports a false class is not caught here.
- kernel (v2): /proc/sys/kernel/osrelease, the running kernel's release;
- mem_encrypt (v2): 1 when the first `flags` line of /proc/cpuinfo names sme or sev, else 0. IO-1 takes either flag as
  memory encryption, and so does this reading;
- identity (v2, E-471, D-216, KI-210): the devices of each identity group, groups separated by `,` and a group's devices
  by `+`, `none` without such a group. Each device is <vendor>.<class>.<bridge>.<iommu>.<removable>.<driver>.<drm>: four
  hex digits each for the vendor and the class, the upstream bridge's vendor or `root`, `ivhd`/`dmar`/`-` for the IOMMU
  unit, f/r/u/`-` for the removable file, the bound driver or `-`, and 1 when the device has a drm directory (its GPU
  driver registered a card at the end of a probe that went through). Since Linux 7.4 (commit bf5bdfd1f8d4) the AMD IOMMU
  driver puts the GPU in an APU into an identity domain whatever amd_iommu=force_isolation says; IO-1 exempts that group
  (checks.RuntimeState.amd_apu_igpu_identity_groups), and with these fields K-13 takes the same exemption (judge()).
- guard (v3, E-670, D-345, KI-385): on when no program reached the memory of another one that it did not start, root's
  neither, and nobody could take that guard out of the kernel again (image/build/memory-guard.c tries both just before). It
  is no request on the command line: the initrd of version 3 always asks for it. `off` fails PM-2 (the runtime enforcement
  that Protected Gaming Mode promises) where K-13 reads the word, which it does for the initrds that boot-files.json marks.
A field the initrd could not read is `?`, and so is one whose directory is missing. The initrd writes `?` too for more
than six classes without a group, more than two devices in identity groups, a count over 9999, a list of security
modules over 96 characters and a kernel release over 48, so that the word stays under the 512 characters that the
verifier reads of a PCR 11 word (eventlog/systemd_log.py MAX_WORD).

These are states, not requests: the command line (K-3, K-5, IO-1) says what was asked for, and until now a verifier
learned the states only from the attester's report, which can add a failure and never prove a pass (D-023, KI-30). The
word is what the published initrd read, once, after D-129's check found no process with CAP_SYS_RAWIO and before the
system's root took over. Each stays true for the rest of the
start: the lockdown level can only rise and the list of security modules is fixed at boot (Linux v7.3); sig_enforce
and kexec_load_disabled cannot be switched off once on; the memory guard refuses to be taken out;
and a group's type can be changed only with CAP_SYS_ADMIN and CAP_SYS_RAWIO
(drivers/iommu/iommu.c, iommu_group_store_type), which D-129's lock takes from every process, as the deployment word
after the posture proves (AFTER_LOCK). A device that appears later (hot plug) gets a group
of the type the kernel chooses then (iommu_get_default_domain_type(): the command line's default, unless the IOMMU
driver asks for another, identity included, or the device is untrusted): the word says nothing about it (review RP77-2).

The word proves something only where K-11's word does: the same initrd, measuring from the start (checks.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

PREFIX = "tgos-posture:"
_V1_FIELDS = (
    r";lockdown=(none|integrity|confidentiality|\?)"
    r";lsm=([a-z0-9_]{1,32}(?:,[a-z0-9_]{1,32}){0,31}|\?)"
    r";sig_enforce=(Y|N|\?)"
    r";kexec_load_disabled=(0|1|\?)"
    r";iommus=([0-9]{1,4}|\?)"
    r";groups=((?:[A-Za-z-]{1,16}:[0-9]{1,5})(?:,[A-Za-z-]{1,16}:[0-9]{1,5}){0,7}|none|\?)"
    r";no_group=((?:[0-9a-f]{4}:[0-9]{1,5})(?:,[0-9a-f]{4}:[0-9]{1,5}){0,5}|none|\?)")
WORD = re.compile(r"tgos-posture:v1" + _V1_FIELDS)
# One device of an identity group (v2): vendor, class, bridge, IOMMU unit, removable, driver, drm.
DEVICE = re.compile(r"([0-9a-f]{4}|\?)\.([0-9a-f]{4}|\?)\.(root|[0-9a-f]{4}|\?)\.(ivhd|dmar|-|\?)\.([fru?-])"
                    r"\.([a-z0-9_-]{1,16}|\?)\.([01])")
_DEV = r"(?:[0-9a-f]{4}|\?)\.(?:[0-9a-f]{4}|\?)\.(?:root|[0-9a-f]{4}|\?)\.(?:ivhd|dmar|-|\?)\.[fru?-]\.(?:[a-z0-9_-]{1,16}|\?)\.[01]"
MAX_IDENTITY = 2                    # devices of identity groups that the initrd names (MAX_IDENTITY in the script)
_V2_FIELDS = (
    _V1_FIELDS +
    r";kernel=([0-9A-Za-z._+-]{1,48}|\?)"
    r";mem_encrypt=(0|1|\?)"
    rf";identity=(none|\?|{_DEV}(?:\+{_DEV}){{0,1}}(?:,{_DEV}(?:\+{_DEV}){{0,1}}){{0,1}})")
WORD_V2 = re.compile(r"tgos-posture:v2" + _V2_FIELDS)
WORD_V3 = re.compile(r"tgos-posture:v3" + _V2_FIELDS + r";guard=(on|off)")
# The checks that ask for a state which the word holds (D-219): module signatures, lockdown, kexec, the BPF LSM, the IOMMU,
# its strict flushing.
STATE_CHECKS = ("K-2", "K-3", "K-4", "K-5", "IO-1", "IO-2")
NO_IOMMU = "no IOMMU was running"
NO_GUARD = ("the guard that keeps every program, an administrator's too, from the memory of a game that it did not start "
            "was not in the kernel")
SAFE_GROUPS = ("DMA", "blocked")                # every device's DMA goes through the IOMMU's tables, or nowhere
# DMA-FQ is translated too, but flushed lazily: the kernel picks it only when iommu.strict is off (drivers/iommu/iommu.c,
# iommu_subsys_init), and the protected entry sets iommu.strict=1, so a device can reach memory freed a moment ago.
LAZY_GROUPS = ("DMA-FQ",)
LOCKED_DOWN = ("integrity", "confidentiality")
# PCI classes (base class, subclass) that may have no IOMMU group: the IOMMU's own function and the host bridge.
UNGROUPED_ACCEPTED = {"0806": "the IOMMU itself", "0600": "host bridge"}
# The unpinned deployment words that tgos-measure-deployment measures after D-129's check and the posture word: only they,
# and the pinned words, say that the lock held. The ones before (cmdline, rawio, rawio-holder) come without a posture
# word; an unknown reason (another initrd version) proves nothing either (tests/test_posture.py reads the script's order).
AFTER_LOCK = ("no-ostree", "ostree-path", "composefs-karg", "no-deployment", "deployment-path", "no-composefs-image",
              "not-composefs", "usr-covered", "init", "digest")
LOCK_MISSING = ("rawio", "rawio-holder")          # D-129's check found a process that has or can get CAP_SYS_RAWIO


@dataclass(frozen=True)
class Device:
    """One device of an identity group, as the v2 word names it (`?`: unread, `-`: none)."""
    vendor: str
    klass: str
    bridge: str                          # the upstream bridge's vendor, `root`, or `?`
    iommu: str                           # ivhd, dmar, `-` or `?`
    removable: str                       # f, r, u, `-` or `?`
    driver: str
    drm: bool

    def text(self) -> str:
        return ".".join((self.vendor, self.klass, self.bridge, self.iommu, self.removable, self.driver,
                         "1" if self.drm else "0"))


@dataclass
class Posture:
    lockdown: str
    lsm: tuple[str, ...] | None          # None: unreadable
    sig_enforce: str
    kexec_load_disabled: str
    iommus: int | None
    groups: dict[str, int] | None        # None: unreadable; {} for `none`
    no_group: dict[str, int] | None      # PCI class -> devices without a group; None: unreadable; {} for `none`
    version: int = 1
    kernel: str | None = None            # v2: the running kernel's release; None: unreadable or v1
    mem_encrypt: str = "?"               # v2: 0, 1 or `?`
    identity: list[list[Device]] | None = None   # v2: the devices of each identity group; None: unreadable or v1
    memory_guard: bool | None = None     # v3; None: an older initrd, which knows no such guard


def parse(word: str) -> Posture | None:
    """The posture word as the initrd writes it, version 1, 2 or 3, or None for anything else (another version, a field out
    of place, a word from version 2 on whose identity devices do not fit its count of identity groups)."""
    later = WORD_V3.fullmatch(word) or WORD_V2.fullmatch(word)
    m = WORD.fullmatch(word) or later
    if not m:
        return None
    lockdown, lsm, sig, kexec, iommus, groups, no_group = m.groups()[:7]
    table, classes = _counts(groups), _counts(no_group)
    if table is False or classes is False:
        return None
    p = Posture(lockdown, None if lsm == "?" else tuple(lsm.split(",")), sig, kexec,
                None if iommus == "?" else int(iommus), table, classes)
    if later is None:
        return p
    kernel, mem, identity, *guard = later.groups()[7:]
    p.version, p.kernel, p.mem_encrypt = 2 + len(guard), None if kernel == "?" else kernel, mem
    p.memory_guard = guard[0] == "on" if guard else None
    if identity not in ("none", "?"):
        p.identity = [[Device(*d.groups()[:6], d.group(7) == "1") for d in map(DEVICE.fullmatch, g.split("+"))]
                      for g in identity.split(",")]
    elif identity == "none":
        p.identity = []
    wanted = None if table is None else table.get("identity", 0)
    # The initrd names identity devices in the loop that counts the groups: `?` there means `?` here, no identity group
    # means `none`, and otherwise every identity group is named unless the devices were too many to name (`?`).
    if wanted is None:
        return p if identity == "?" else None
    if identity == "?":
        return p if wanted else None
    return p if len(p.identity) == wanted and sum(map(len, p.identity)) <= MAX_IDENTITY else None


def _counts(field: str) -> dict[str, int] | None | bool:
    """`name:n,...` as a table, `none` as {}, `?` as None; False when a name comes twice (the initrd names each once)."""
    if field == "?":
        return None
    table: dict[str, int] = {}
    for part in () if field == "none" else field.split(","):
        name, n = part.rsplit(":", 1)
        if name in table:
            return False
        table[name] = int(n)
    return table


@dataclass
class PostureFinding:
    """What the posture shows. `bad`: a measured state that falls short; `unread`: a field the initrd could not read;
    `exempt`: identity groups taken as the GPU of an AMD APU (v2). `short` and `open` say the same per check that asks for
    the state (STATE_CHECKS, D-219): what contradicts that check, and why the state does not show it either way."""
    facts: dict = field(default_factory=dict)
    bad: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    exempt: list[str] = field(default_factory=list)
    short: dict[str, list[str]] = field(default_factory=dict)
    open: dict[str, list[str]] = field(default_factory=dict)

    def falls_short(self, text: str, check: str | None = None, leaves_open: tuple[str, ...] = ()) -> None:
        """A bad state. `check` fails by it; `leaves_open` are checks that it does not contradict, and does not show."""
        self.bad.append(text)
        if check:
            self.short.setdefault(check, []).append(text)
        self.does_not_show(text, *leaves_open)

    def not_read(self, text: str, *checks: str) -> None:
        self.unread.append(text)
        self.does_not_show("the initrd could not read " + text, *checks)

    def does_not_show(self, why: str, *checks: str) -> None:
        for check in checks:
            self.open.setdefault(check, []).append(why)

    def shows(self, check: str) -> bool:
        """The state that `check` asks for was in effect."""
        return check in STATE_CHECKS and not self.short.get(check) and not self.open.get(check)


GPU_CLASSES = ("0300", "0380")                  # VGA and other display controllers (PCI base class 03)
GPU_DRIVERS = ("amdgpu", "radeon")


def apu_gpu_shape(d: Device) -> bool:
    """IO-1's test of the GPU in an AMD APU (checks.RuntimeState._is_amd_apu_igpu) on the device as the initrd named it,
    without the driver: vendor 0x1002 (ATI/AMD), a display class, not behind an ATI bridge (a discrete card sits behind
    its own switch), behind an AMD-Vi unit, not removable (untrusted devices always get DMA domains)."""
    return (d.vendor == "1002" and d.klass in GPU_CLASSES and d.bridge not in ("1002", "?")    # `root` passes
            and d.iommu == "ivhd" and d.removable != "r")


def kernel_forces_apu_identity(kernel: str | None, force_isolation: bool) -> bool:
    """Whether the AMD IOMMU driver of this kernel puts an APU's GPU into an identity domain on a line with (or without)
    amd_iommu=force_isolation: always without it, and with it only from Linux 7.4 (checks.igpu_exemption_applies, the
    same rule; an unread release counts as older than 7.4)."""
    m = re.match(r"(\d{1,4})\.(\d{1,4})", kernel) if kernel else None
    return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))


def _identity(p: Posture, f: PostureFinding, force_isolation: bool, mem_encrypt_requested: bool) -> int:
    """How many of the identity groups are the GPU of an AMD APU that the kernel itself put there (v2), as IO-1 decides
    it (checks.py, policy-8, DV-R08), with one rule more: the GPU's driver must have registered a card (drm 1). The
    initrd reads the state once, possibly while the driver is still probing, and the driver link stands from the start
    of a probe (drivers/base/dd.c really_probe()): a device that the GPU driver refuses has one for a moment. A group
    that has the APU's shape but no driver or no registered card yet cannot be told from such a device, so it is unread,
    not bad; one that another driver took (vfio-pci, say) is not exempted, as in IO-1. What rules the exemption out
    whatever is unread (memory encryption, another driver) is decided first (review RV471-4)."""
    n = (p.groups or {}).get("identity", 0)
    if p.version < 2 or not n:
        return 0
    if mem_encrypt_requested or p.mem_encrypt == "1":
        f.facts["identity_exemption"] = "memory encryption"
        return 0                        # the kernel then gives the GPU a DMA domain: an identity group stays bad
    forced = kernel_forces_apu_identity(p.kernel, force_isolation)
    shaped = [g for g in p.identity or [] if all(apu_gpu_shape(d) for d in g)
              and all(d.driver in GPU_DRIVERS + ("-",) for d in g)]      # another driver is no GPU's: not exempted
    if not forced and p.kernel is not None:
        if shaped:
            f.facts["identity_exemption"] = "not on this kernel"
            f.falls_short("an identity group has the shape of an AMD APU's GPU, but with amd_iommu=force_isolation on the "
                          "measured line a kernel before Linux 7.4 translates that GPU, so its identity domain was not the "
                          "IOMMU driver's choice", "IO-1")
        return 0
    if p.identity is None:
        # More devices than the word names (review RV471-1). A PC has one integrated GPU, so at most one of the groups
        # can be the one the IOMMU driver chose; the others fail, as a passthrough PC fails IO-1 and version 1.
        f.not_read("which identity group holds an AMD APU's GPU (the word names at most two devices)", "IO-1")
        return 1
    if not shaped:
        return 0
    if not forced:
        f.not_read("the kernel's release, which decides whether an identity group with the shape of an AMD APU's "
                   "GPU was the IOMMU driver's choice", "IO-1")
        return len(shaped)
    if p.mem_encrypt == "?":
        f.not_read("whether memory encryption is active (the CPU flags), which rules out the identity domain of an "
                   "AMD APU's GPU", "IO-1")
        return len(shaped)
    pending = 0
    for g in shaped:
        if all(d.driver in GPU_DRIVERS and d.drm for d in g):
            f.exempt.append("+".join(d.text() for d in g))
        else:
            pending += 1                # no driver yet, or the GPU driver still probing
    if pending:
        f.not_read(f"whether {pending} identity group(s) with the shape of an AMD APU's GPU hold that GPU: its driver "
                   "had not registered a card when the initrd read the state", "IO-1")
    f.facts["identity_exempt"] = list(f.exempt)
    return len(shaped)


def judge(p: Posture, rawio_locked: bool, force_isolation: bool = True,
          mem_encrypt_requested: bool = False) -> PostureFinding:
    """Measured lockdown at least integrity, the BPF LSM among the running security modules, module signatures enforced
    (sig_enforce Y, or lockdown, which refuses unsigned modules as well), kexec disabled,
    at least one IOMMU, every IOMMU group translated with strict flushing (DMA) or blocked, no PCI device without a group
    but the IOMMU's own function and a host bridge, and the
    groups' types locked for the rest of the start (D-129; `rawio_locked`). From a v2 word, an identity group that holds
    the GPU of an AMD APU is exempted as IO-1 exempts it (_identity()); `force_isolation` and `mem_encrypt_requested`
    are what the measured command line asks for (cmdline.amd_force_isolation, cmdline.mem_encrypt_requested)."""
    f = PostureFinding()
    f.facts = {"lockdown": p.lockdown, "lsm": list(p.lsm) if p.lsm is not None else None,
               "sig_enforce": p.sig_enforce, "kexec_load_disabled": p.kexec_load_disabled, "iommus": p.iommus, "groups": p.groups, "no_group": p.no_group,
               "group_types_locked": rawio_locked}
    if p.version >= 2:
        f.facts.update({"version": p.version, "kernel": p.kernel, "mem_encrypt": p.mem_encrypt,
                        "identity": None if p.identity is None else [[d.text() for d in g] for g in p.identity]})
    if p.version >= 3:
        f.facts["memory_guard"] = p.memory_guard
        if not p.memory_guard:
            f.falls_short(NO_GUARD, "PM-2")
    if p.lockdown == "?":
        f.not_read("the lockdown level", "K-3")
    elif p.lockdown not in LOCKED_DOWN:
        f.falls_short(f"the kernel was not locked down (lockdown {p.lockdown})", "K-3")
    elif p.lockdown == "confidentiality":              # K-3 asks for integrity mode and says unknown to this one (policy-10)
        f.does_not_show("the kernel was in confidentiality mode, which K-3 cannot confirm", "K-3")
    if p.lsm is None:
        f.not_read("the security modules", "K-5")
    elif "bpf" not in p.lsm:
        f.falls_short("the BPF LSM was not among the running security modules", "K-5")
    if p.sig_enforce == "Y" or p.lockdown in LOCKED_DOWN:
        pass                                       # module_sig_check(): sig_enforce, else lockdown refuses unsigned ones
    elif p.sig_enforce == "?" or p.lockdown == "?":
        f.not_read("whether module signatures are enforced", "K-2")
    else:
        f.falls_short("module signatures were not enforced (sig_enforce N and no lockdown)", "K-2")
    if p.kexec_load_disabled == "?":
        f.not_read("whether kexec is disabled", "K-4")
    elif p.kexec_load_disabled != "1":
        f.falls_short("kexec was not disabled (kernel.kexec_load_disabled 0)", "K-4")
    if p.iommus is None:
        f.not_read("the IOMMUs", "IO-1")
    elif p.iommus == 0:
        f.falls_short(NO_IOMMU, "IO-1")
        f.short.setdefault("IO-2", []).append(NO_IOMMU)      # nothing flushes strictly there either
    if p.groups is None:
        f.not_read("the IOMMU groups", "IO-1", "IO-2")
    else:
        f.facts["group_types_known"] = all(k in SAFE_GROUPS + LAZY_GROUPS + ("identity",) for k, n in p.groups.items() if n)
        lazy = {k: n for k, n in sorted(p.groups.items()) if k in LAZY_GROUPS and n}
        loose = {k: n for k, n in sorted(p.groups.items()) if k not in SAFE_GROUPS + LAZY_GROUPS and n}
        taken = _identity(p, f, force_isolation, mem_encrypt_requested)
        if taken:
            loose["identity"] -= taken
            loose = {k: n for k, n in loose.items() if n}
        if not sum(p.groups.values()):
            f.does_not_show("no device was in an IOMMU group", "IO-2")
        if lazy:       # translated, so no passthrough: IO-2 asks for iommu.strict, IO-1 does not
            f.falls_short("IOMMU groups that the IOMMU flushes lazily, so iommu.strict=1 was not in effect and a device can "
                          "reach memory for a moment after it was freed: " + ", ".join(f"{n} {k}" for k, n in lazy.items()), "IO-2")
        # IO-1's words for passthrough are identity groups; a type this verifier does not know shows neither.
        for kinds, how in (({k: n for k, n in loose.items() if k == "identity"}, {"check": "IO-1"}),
                           ({k: n for k, n in loose.items() if k != "identity"}, {"leaves_open": ("IO-1",)})):
            if kinds:
                f.falls_short("IOMMU groups whose devices' DMA is not translated: " +
                              ", ".join(f"{n} {k}" for k, n in kinds.items()), **how)
        if not sum(p.groups.values()) and p.iommus:
            f.falls_short("the IOMMUs had no group", "IO-1")
    if p.no_group is None:
        f.not_read("the PCI devices without an IOMMU group", "IO-1")
    else:
        loose = {k: n for k, n in sorted(p.no_group.items()) if k not in UNGROUPED_ACCEPTED and n}
        if loose:      # IO-1 fails for no such device: the agent reports none
            f.falls_short("PCI devices without an IOMMU group, so the IOMMU does not translate their DMA: " +
                          ", ".join(f"{n} of class {k}" for k, n in loose.items()), leaves_open=("IO-1",))
    if not rawio_locked:
        f.falls_short("the deployment word after the posture does not show that D-129's lock held, so a process could "
                      "have changed an IOMMU group's type", leaves_open=("IO-1", "IO-2"))
    return f
