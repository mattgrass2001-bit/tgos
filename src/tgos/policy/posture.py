"""K-13: the security state that TGOS's initrd measured into PCR 11 on a Protected Gaming Mode start (TGOS-MB-4, D-180,
E-377).

tgos-measure-deployment (image/files/usr/lib/dracut/modules.d/99tgos-pin) measures one more word before the deployment
word, between systemd's `enter-initrd` and `leave-initrd`:

  tgos-posture:v1;lockdown=<level>;lsm=<list>;sig_enforce=<Y|N>;kexec_load_disabled=<0|1>;iommus=<n>;
                  groups=<type>:<n>,...;no_group=<class>:<n>,...                          (one word)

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
A field the initrd could not read is `?`, and so is one whose directory is missing.

These are states, not requests: the command line (K-3, K-5, IO-1) says what was asked for, and until now a verifier
learnt the states only from the attester's report, which can add a failure and never prove a pass (D-023, KI-30). The
word is what the published initrd read, once, after D-129's check found no process with CAP_SYS_RAWIO and before the
system's root took over. Each stays true for the rest of the
start: the lockdown level can only rise and the list of security modules is fixed at boot (Linux v7.3); sig_enforce
and kexec_load_disabled cannot be switched off once on; and a group's type can be changed only with CAP_SYS_ADMIN and CAP_SYS_RAWIO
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
WORD = re.compile(
    r"tgos-posture:v1"
    r";lockdown=(none|integrity|confidentiality|\?)"
    r";lsm=([a-z0-9_]{1,32}(?:,[a-z0-9_]{1,32}){0,31}|\?)"
    r";sig_enforce=(Y|N|\?)"
    r";kexec_load_disabled=(0|1|\?)"
    r";iommus=([0-9]{1,4}|\?)"
    r";groups=((?:[A-Za-z-]{1,16}:[0-9]{1,5})(?:,[A-Za-z-]{1,16}:[0-9]{1,5}){0,7}|none|\?)"
    r";no_group=((?:[0-9a-f]{4}:[0-9]{1,5})(?:,[0-9a-f]{4}:[0-9]{1,5}){0,5}|none|\?)")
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
              "not-composefs", "init", "digest")
LOCK_MISSING = ("rawio", "rawio-holder")          # D-129's check found a process that has or can get CAP_SYS_RAWIO


@dataclass
class Posture:
    lockdown: str
    lsm: tuple[str, ...] | None          # None: unreadable
    sig_enforce: str
    kexec_load_disabled: str
    iommus: int | None
    groups: dict[str, int] | None        # None: unreadable; {} for `none`
    no_group: dict[str, int] | None      # PCI class -> devices without a group; None: unreadable; {} for `none`


def parse(word: str) -> Posture | None:
    """The posture word as the initrd writes it, or None for anything else (another version, a field out of place)."""
    m = WORD.fullmatch(word)
    if not m:
        return None
    lockdown, lsm, sig, kexec, iommus, groups, no_group = m.groups()
    table, classes = _counts(groups), _counts(no_group)
    if table is False or classes is False:
        return None
    return Posture(lockdown, None if lsm == "?" else tuple(lsm.split(",")), sig, kexec,
                   None if iommus == "?" else int(iommus), table, classes)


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
    """What the posture shows. `bad`: a measured state that falls short; `unread`: a field the initrd could not read."""
    facts: dict = field(default_factory=dict)
    bad: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)


def judge(p: Posture, rawio_locked: bool) -> PostureFinding:
    """Measured lockdown at least integrity, the BPF LSM among the running security modules, module signatures enforced
    (sig_enforce Y, or lockdown, which refuses unsigned modules as well), kexec disabled,
    at least one IOMMU, every IOMMU group translated with strict flushing (DMA) or blocked, no PCI device without a group
    but the IOMMU's own function and a host bridge, and the
    groups' types locked for the rest of the start (D-129; `rawio_locked`)."""
    f = PostureFinding()
    f.facts = {"lockdown": p.lockdown, "lsm": list(p.lsm) if p.lsm is not None else None,
               "sig_enforce": p.sig_enforce, "kexec_load_disabled": p.kexec_load_disabled, "iommus": p.iommus, "groups": p.groups, "no_group": p.no_group,
               "group_types_locked": rawio_locked}
    if p.lockdown == "?":
        f.unread.append("the lockdown level")
    elif p.lockdown not in LOCKED_DOWN:
        f.bad.append(f"the kernel was not locked down (lockdown {p.lockdown})")
    if p.lsm is None:
        f.unread.append("the security modules")
    elif "bpf" not in p.lsm:
        f.bad.append("the BPF LSM was not among the running security modules")
    if p.sig_enforce == "Y" or p.lockdown in LOCKED_DOWN:
        pass                                       # module_sig_check(): sig_enforce, else lockdown refuses unsigned ones
    elif p.sig_enforce == "?" or p.lockdown == "?":
        f.unread.append("whether module signatures are enforced")
    else:
        f.bad.append("module signatures were not enforced (sig_enforce N and no lockdown)")
    if p.kexec_load_disabled == "?":
        f.unread.append("whether kexec is disabled")
    elif p.kexec_load_disabled != "1":
        f.bad.append("kexec was not disabled (kernel.kexec_load_disabled 0)")
    if p.iommus is None:
        f.unread.append("the IOMMUs")
    elif p.iommus == 0:
        f.bad.append("no IOMMU was running")
    if p.groups is None:
        f.unread.append("the IOMMU groups")
    else:
        lazy = {k: n for k, n in sorted(p.groups.items()) if k in LAZY_GROUPS and n}
        loose = {k: n for k, n in sorted(p.groups.items()) if k not in SAFE_GROUPS + LAZY_GROUPS and n}
        if lazy:
            f.bad.append("IOMMU groups that the IOMMU flushes lazily, so iommu.strict=1 was not in effect and a device can "
                         "reach memory for a moment after it was freed: " + ", ".join(f"{n} {k}" for k, n in lazy.items()))
        if loose:
            f.bad.append("IOMMU groups whose devices' DMA is not translated: " +
                         ", ".join(f"{n} {k}" for k, n in loose.items()))
        if not sum(p.groups.values()) and p.iommus:
            f.bad.append("the IOMMUs had no group")
    if p.no_group is None:
        f.unread.append("the PCI devices without an IOMMU group")
    else:
        loose = {k: n for k, n in sorted(p.no_group.items()) if k not in UNGROUPED_ACCEPTED and n}
        if loose:
            f.bad.append("PCI devices without an IOMMU group, so the IOMMU does not translate their DMA: " +
                         ", ".join(f"{n} of class {k}" for k, n in loose.items()))
    if not rawio_locked:
        f.bad.append("the deployment word after the posture does not show that D-129's lock held, so a process could "
                     "have changed an IOMMU group's type")
    return f
