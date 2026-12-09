#!/usr/bin/env python3
"""D4BP-6, step 2: judge every command-line key that the user space of the TGOS image reads (userspace_keys.txt) for the PROTECTED boot entry.

'counted' is not written here by hand: it is what K-6 of this repository says for the key on a protected line. Every other key needs a reason in
REVIEW; a key without one stops the script. Writes the fixture tests/fixtures/kernel/userspace-keys-tgos-0.1.1.tsv (the tests check it again) and
prints the review grouped by reason.

A key counts if it can start a program or unit, skip, mask or replace one, put other files over /usr or /etc, put data into PID 1's or a unit's
environment or credentials, or give a root shell without a login (cmdline.py UNIT_CONTROL).
usage (tgos-lab): PYTHONPATH=/srv/tgos-lab/repo/src python3 -B userspace_keys_review.py [--write] > userspace_keys_review.txt"""
import collections
import re
import sys
from pathlib import Path

from tgos.policy import cmdline as kcmd

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parents[3] / "tests/fixtures/kernel/userspace-keys-tgos-0.1.1.tsv"
LINE = (HERE.parents[3] / "tests/vectors/tgos-dev-protected/runtime.txt").read_text().splitlines()[1]
REVIEW = [
    (r"BOOT_IMAGE|tgos\.mode", "what the line consists of anyway: the kernel image GRUB writes and TGOS's own marker, which K-6 reads itself"),
    (r"TERM|quiet|debug|loglevel|rd\.(debug|info|memdebug)|rd\.udev\..*|rd(net|udev)\w+|udev\.(log_level|log_priority|trace)|plymouth\.enable|"
     r"systemd\.(log_.*|show_status|status_unit_format|journald.*|default_standard_(output|error)|dump_core|early_core_pattern)",
     "messages, logs, splash screen and core files: no unit is added, skipped or changed"),
    (r"locale\..*|vconsole\..*|systemd\.(hostname|machine_id|clock_usec|firstboot|tty\..*|battery.check|restore_state|cpu_affinity|minimum_uptime_sec)",
     "settings of the running system that no enforcement unit depends on"),
    (r"ip|ifname|bond|bridge|vlan|nameserver|domain|BOOTIF|rd\.(bootif|peerdns|route)|net\..*",
     "network set-up: the TGOS initramfs has no network module, and on the host systemd-network-generator only writes files for systemd-networkd, which "
     "is disabled in TGOS (NetworkManager is used)"),
    (r"luks(\..*)?|rd\.luks(\..*)?|rd\.lvm(\..*)?|rd\.md(\..*)?|rd_\w+|no(dmraid|iswmd|ddfmd)|rd\.(auto|lunmask|timeout|retry|hostonly|fstab)|fstab|"
     r"(rd\.)?systemd\.swap.extra|fsck\..*|quotacheck\.mode|boot|dont_del_part_nodes|udev\.(blockdev.*|children_max|event_timeout|exec_delay|timeout_signal)|"
     r"systemd\.default_device_timeout_sec",
     "finding, unlocking, checking and mounting the installed disks: honest entries need these words (rd.luks.uuid=, rd.lvm.lv=); /usr comes from the "
     "ostree deployment, not from /etc/fstab, and none of them mounts over it (systemd.mount-extra= does, and counts)"),
    (r"root|rootflags|rootfstype|ro|rw|ostree|androidboot\.slot_suffix|roothash|usrhash|veritytab|systemd\.verity.*|nfsroot|rd\.live\.image|"
     r"(rd\.)?systemd\.gpt_auto|systemd\.(image_policy|image_filter|allow_userspace_verity)",
     "names the root file system or deployment to boot, or how it is found and verified; every entry needs root= and ostree=. What the named deployment "
     "contains is not measured: the documented limit that the lead decided not to judge by words (round 4c brief: ostree=, roothash=, usrhash=, "
     "systemd.verity_*). The TGOS initramfs has no verity generator, and gpt-auto does nothing while root= is on the line"),
    (r"ostree\.prepare-root\.composefs", "the same deployment, mounted with or without composefs. TGOS does not require composefs signatures or fs-verity, "
     "so root can change the deployment's files either way (the documented limit for user space)"),
    (r"systemd\.volatile", "an empty or overlaid /etc and /var above the same /usr: the enforcement units and the links that start them are in /usr/lib and "
     "still run (an /etc mask even disappears)"),
    (r"module_blacklist|modules.load|rd\.modules.load|rd\.driver\.(pre|post|blacklist)|nomodeset|hugepagesz",
     "which kernel modules are loaded early or not at all: only signed ones can be (K-2), and honest entries need it (nouveau blacklisted for NVIDIA; the "
     "TGOS initramfs itself carries rd.driver.pre=vfio_pci)"),
    (r"selinux", "reported by K-6 without counting, like enforcing= (decision D-009)"),
    (r"autorelabel", "boots selinux-autorelabel.target, which relabels the disk and reboots; no shell, and the game never runs in that boot"),
    (r"audit|fips|rd\.fips\.skipkernel", "kernel auditing and FIPS mode are no requirement, and no check rests on them"),
    (r"systemd\.tpm2_.*", "TPM-1 and MB-1 rest on the TPM's own key and quote: a software TPM, a missing wait or another measuring policy cannot make them pass"),
    (r"resume|resumeflags|resume_offset|noresume", "resuming from hibernation, which the kernel refuses under lockdown=integrity (K-3)"),
    (r"systemd\.(getty_auto|ssh_auto|ssh_listen)", "where a login prompt or an SSH socket appears: both still ask for a login"),
    (r"systemd\.(import_credentials|credentials_boot_policy)", "whether and when system credentials are accepted; the words that inject one count"),
    (r"(rd\.)?systemd\.(sysext|confext)", "can only switch the merge of extensions OFF (on by default); systemd.pull=, which brings one in, counts"),
    (r"systemd\.default_timeout_start_sec", "the enforcement units set their own TimeoutStartSec= or have none (Type=oneshot)"),
    (r"systemd\.(reload_limit|event_loop_ratelimit)_.*", "PID 1's rate limits: if they refuse the hardening unit's re-execution of PID 1, the unit fails and PM-2 "
     "reports it"),
    (r"systemd\.watchdog_.*", "the hardware watchdog"),
    (r"systemd\.condition_(first_boot|needs_update)", "overrides ConditionFirstBoot= and ConditionNeedsUpdate=, which no enforcement unit uses"),
    (r"systemd\.restrict_filesystem_access", "an additional execution policy of systemd, off by default"),
    (r"systemd\.factory_reset", "asks for a factory reset (the image has no systemd-repart definitions): it deletes, it starts nothing of the user's"),
    (r"systemd\.random_seed", "adds a seed to the random pool; the other sources stay, and no check rests on it"),
    (r"systemd\.zram", "compressed swap in memory"),
    (r"rd\.ctty", "the console of dracut's shell, which only rd.shell or rd.break open (they count)"),
]


def counted(key: str) -> bool:
    """K-6 counts the key on the genuine protected line in at least one form: bare, or with a value its parsers know."""
    return any(kcmd.k6_findings(kcmd.parse(f"{LINE} {key}{v}")).gating for v in ("", "=1", "=0", "=x", "=always"))


def main() -> None:
    keys = [ln.split("\t") for ln in (HERE / "userspace_keys.txt").read_text().splitlines() if ln and not ln.startswith("#")]
    head = [ln for ln in (HERE / "userspace_keys.txt").read_text().splitlines() if ln.startswith("#")]
    rows, groups, unexplained = [], collections.defaultdict(list), []
    for key, where in keys:
        why = "counted" if counted(key) else next((r for p, r in REVIEW if re.fullmatch(p, key)), None)
        if why is None:
            unexplained.append(key)
            continue
        rows.append((key, why, ", ".join(sorted({w.split(": ", 1)[1] for w in where.split(", ")}))))
        groups[why].append(key)
    if unexplained:
        sys.exit(f"keys without a decision: {unexplained}")
    if "--write" in sys.argv:
        FIXTURE.write_text("\n".join([
            "# D4BP-6 (round 4c): every kernel-command-line key that the user space of TGOS 0.1.1 reads, from its programs, units and initramfs",
            "# (evidence/fixes/round4c/engineer/userspace_keys.sh), with the decision for the protected entry (userspace_keys_review.py).",
            *head[1:], "# key<TAB>'counted' (K-6 counts it on a protected line) or the reason why not<TAB>who reads it"]
            + ["\t".join(r) for r in rows]) + "\n")
    print(f"{len(rows)} keys; K-6 module {Path(kcmd.__file__).resolve()}")
    for why, ks in sorted(groups.items(), key=lambda g: (g[0] != "counted", -len(g[1]))):
        print(f"\n{'COUNTED on the protected entry' if why == 'counted' else 'NOT COUNTED: ' + why}\n    {', '.join(ks)}")


if __name__ == "__main__":
    main()
