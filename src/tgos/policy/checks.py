"""Platform-integrity requirement checks shared by the remote verifier and the local security dashboard.

Every check states its *basis*:
  measured  - derived from the TCG event log after it was bound to TPM PCRs (quote or local PCR read)
  tpm       - derived from TPM credentials (EK certificate, AK activation, quote signature)
  runtime   - reported by the running kernel (sysfs/procfs). Trustworthy only to the extent the measured boot
              established kernel integrity, and never sufficient alone where a requirement says "at boot".
  reference - derived from known properties of a measured component (e.g. a distro kernel build config)
  measured+runtime / measured+attester-reported - a pass that rests on measured boot parameters (the REQUEST) while
              the state it requested (IOMMU hardware, active LSMs, ASLR) is only reported by the running kernel - locally,
              or by the attester, not TPM-bound, in remote attestation. Those reports are not proof: they can add
              failures. Where TGOS's published initrd measured the state itself (K-13), that record decides, and the
              basis is `measured` once a lab run proved the initrd (D-219); a remote PC's report of the IOMMU or the
              BPF LSM without such a record leaves the check unknown (count_measured_state(), D-331).
  attester-reported - (remote) facts the attesting machine's software reports about its running state, not bound to
              the TPM quote (PM-2): they can add a failure; a PASS on this basis says only what the attester claims.
Requirement IDs (EAC-n, TGOS-n) refer to docs/requirements-matrix.md.

The verdict (eac_v2_verdict, decision D-009) counts VERDICT_CHECKS: Epic's published EAC Linux v2 list (12 checks),
the measured command-line integrity K-6, PM-2, Protected Gaming Mode's runtime enforcement, and K-10, the published
kernel and initrd of a TGOS release. PM-2 is n/a off TGOS protected boots; K-10 is unknown there, because nothing then says
which initrd ran (D-330). UNKNOWN, missing, or any status other than pass, warn and n/a in any of them means not_met.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import asdict, dataclass, field

from ..eventlog import uefi
from ..status import dbxlist
from . import cmdline as kcmd
from . import kernelfixes, measured, refusal, virtual
from .measured import MeasuredBoot, mok_certificates
from .wellknown import WellKnownKeys

PASS, FAIL, WARN, UNKNOWN, NA = "pass", "fail", "warn", "unknown", "n/a"
SATISFIED = (PASS, WARN, NA)        # the only states that satisfy the verdict (audit 2026-12-15, CMD-3)
SB3_LISTED = 32                     # MokListRT entries that SB-3 names; it counts the rest (audit 2026-12-15, LOG-1)


@dataclass
class Check:
    id: str
    title: str
    status: str
    basis: str
    detail: str
    remediation: str = ""
    requirement: str = ""
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RuntimeState:
    """What the running system reports. Collected by tgos.status.collectors (local) or the attestation agent."""
    kernel_release: str = ""
    os_id: str = ""
    os_version: str = ""
    proc_cmdline: str = ""
    lockdown: str | None = None
    lsm: list[str] = field(default_factory=list)
    sig_enforce: bool | None = None
    kexec_load_disabled: int | None = None
    tainted: int | None = None
    iommu_groups: int | None = None
    iommu_domain_types: list[str] = field(default_factory=list)
    # Per-group device identity for IO-1 (review policy-8): [{"group": "13", "type": "identity", "devices":
    # [{"address": "0000:c4:00.0", "vendor": "0x1002", "device": "0x15bf", "class": "0x030000", "bridge": "0000:00:08.1",
    #   "bridge_vendor": "0x1022", "driver": "amdgpu", "iommu": "ivhd0", "removable": "fixed"}]}]
    iommu_group_devices: list = field(default_factory=list)
    dmar_or_ivrs_present: bool | None = None
    selinux: str | None = None
    ptrace_scope: int | None = None
    unprivileged_bpf_disabled: int | None = None
    kptr_restrict: int | None = None
    perf_event_paranoid: int | None = None
    randomize_va_space: int | None = None
    secure_boot_efivar: int | None = None
    setup_mode_efivar: int | None = None
    tpm_present: bool | None = None
    tpm_version: int | None = None
    tpm_silent: bool | None = None                       # the firmware names a TPM 2.0 (ACPI table), and Linux has none that programs can use (mode.chip_silent, KI-535)
    eventlog_present: bool | None = None
    virtualization: str = "unknown"
    # D-355: signs of a virtual machine besides systemd-detect-virt's word (status/virtsigns.py), such as "pci-device:1b36:000d";
    # None: not looked for (an older agent)
    virtual_signs: list | None = None
    cpu_vendor: str = ""
    cpu_flags: list[str] = field(default_factory=list)
    chassis_type: int | None = None
    errors: list[str] = field(default_factory=list)
    # Round 4 (IMG-1/IMG-2, D-009). Every field defaults to None = "not reported", so older agents keep working; the
    # verifier keeps the fields RuntimeState knows (attester JSON: any type - the policy checks each one).
    dmesg_restrict: int | None = None              # /proc/sys/kernel/dmesg_restrict
    ldisc_autoload: int | None = None              # /proc/sys/dev/tty/ldisc_autoload (Protected Gaming Mode sets 0)
    # Running values of sysctls: {"kernel/yama/ptrace_scope": "1", ...} keyed by kcmd.sysctl_path(), the value as
    # /proc/sys shows it (stripped), None if unreadable. The collector reads every sysctl.* key of /proc/cmdline plus
    # TGOS's measured set (kexec_load_disabled, yama.ptrace_scope, kptr_restrict, dmesg_restrict,
    # unprivileged_bpf_disabled, perf_event_paranoid) and dev/tty/ldisc_autoload.
    sysctl_values: dict | None = None
    # PM-2 facts, collected when /proc/cmdline claims tgos.mode=protected (status/collectors.py
    # collect_protected_enforcement(); schema "tgos-pm2-facts/1"): boot_id, the hardening and sysctl result files,
    # PID 1's CapBnd, usermodehelper/bset, live CAP_SYS_RAWIO holders, unit mask/failure state.
    protected_enforcement: dict | None = None

    @property
    def handheld(self) -> bool:
        # SMBIOS chassis types: 0x1E tablet, 0x1F convertible, 0x20 detachable, 0x0B hand held
        return self.chassis_type in (0x0B, 0x1E, 0x1F, 0x20)

    def _group_records(self) -> list[dict]:
        groups = self.iommu_group_devices if isinstance(self.iommu_group_devices, list) else []
        return [g for g in groups if isinstance(g, dict)]

    def identity_group_count(self) -> int:
        return sum(1 for g in self._group_records() if str(g.get("type", "")).lower() == "identity")

    def amd_apu_igpu_identity_groups(self) -> list[dict]:
        """Identity-domain IOMMU groups that the AMD IOMMU driver itself gives an AMD APU's integrated GPU (review policy-8;
        premise corrected in round 4b, review DV-R08). drivers/iommu/amd/iommu.c amd_iommu_def_domain_type():
          up to Linux 7.3 (the TGOS kernel is 7.3.6-ogc4.1; linux-7.3.y unchanged at 7.3.8): IOMMU_DOMAIN_IDENTITY for every
            PASID-capable device that is not untrusted, without memory encryption and SNP. iommu_init_device() records the
            PASID capability only if (iommu_default_passthrough() || !amd_iommu_force_isolation), so
            amd_iommu=force_isolation - on TGOS's protected line - suppresses it and the iGPU is translated. There is no
            quirks_force_identity_mapping() in these kernels.
          since Linux 7.4 (v7.4-rc1, commit bf5bdfd1f8d4 "iommu/amd: Force identity mode for selected GPUs only": "Certain
            AMD GPUs must always operate in IOMMU identity mode"): only for the GPU in an APU, by the new
            quirks_force_identity_mapping() (vendor 0x1002, class 0x0300/0x0380, not behind an ATI bridge), and WHATEVER
            amd_iommu=force_isolation says; memory encryption still rules it out.
        IO-1 therefore applies the exemption on a line with force_isolation only to kernels since 7.4 (igpu_exemption_applies).
        TGOS's exemption is narrower than both: a group qualifies only if it is 'identity' and EVERY device in it is an
        ATI/AMD (0x1002) display-class device (0x0300/0x0380) not behind an ATI bridge (the GPU in an APU, not a discrete card
        behind its own switch), sits behind an AMD-Vi unit (sysfs iommu link ivhdN), is not removable (untrusted devices
        always get DMA domains), memory encryption is inactive ('sme'/'sev' CPU flags), and it is bound to its GPU driver
        (amdgpu, or radeon on old APUs): a DMA card in an internal slot can claim vendor 0x1002 / class 0x0300 and be
        PASID-capable, but it cannot pass the GPU driver's initialization."""
        flags = self.cpu_flags if self.cpu_flags is not None else []
        if not isinstance(flags, (list, tuple)) or {"sme", "sev"} & {str(f) for f in flags}:
            return []
        out = []
        for g in self._group_records():
            devices = g.get("devices")
            if (str(g.get("type", "")).lower() == "identity" and isinstance(devices, list) and devices
                    and all(self._is_amd_apu_igpu(d) for d in devices)):
                out.append(g)
        return out

    def igpu_exemption_applies(self, force_isolation: bool) -> bool:
        """Whether the AMD IOMMU driver of the running kernel gives an APU's iGPU an identity domain by itself on a line with
        (or without) amd_iommu=force_isolation - see amd_apu_igpu_identity_groups(). The kernel release is the running
        kernel's own (remotely attester-reported, like the groups it explains: it can avoid a false failure, never make a
        pass). An unknown release counts as older than 7.4."""
        m = re.match(r"(\d{1,4})\.(\d{1,4})", self.kernel_release) if isinstance(self.kernel_release, str) else None
        return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))

    @staticmethod
    def _is_amd_apu_igpu(d) -> bool:
        def hexval(v):
            try:
                return int(str(v), 16)
            except ValueError:
                return None
        if not isinstance(d, dict):
            return False
        cls = hexval(d.get("class"))
        bridge_ok = (d.get("bridge") is None and d.get("bridge_vendor") is None) or \
            hexval(d.get("bridge_vendor")) not in (None, 0x1002)
        return (hexval(d.get("vendor")) == 0x1002 and cls is not None and (cls >> 8) in (0x0300, 0x0380) and bridge_ok
                and str(d.get("iommu") or "").startswith("ivhd") and d.get("removable") != "removable"
                and d.get("driver") in ("amdgpu", "radeon"))


@dataclass
class EvalContext:
    mode: str = "local"                          # local | remote
    tpm_trust: str | None = None                 # physical | virtual | untrusted | None (not attested)
    tpm_detail: str = ""
    ek_ok: bool | None = None
    ak_bound: bool | None = None
    quote_ok: bool | None = None
    # Whether the TPM itself certified the AK (remote only, tpm/keyproof.py, D-365): certified | missing | failed | "". ak_bound
    # already takes it into account; this only picks the advice.
    key_proof: str = ""
    log_bound: bool | None = None                # event log replay equals quoted/local PCRs
    log_detail: str = ""
    # D-107: the PCRs whose replay differs from the TPM when every PCR the policy reads (measured.POLICY_PCRS) replays;
    # empty otherwise. Set by the collector and the verifier; gap_excused() decides what it changes.
    log_gap: tuple[int, ...] = ()
    mok_binding: dict[str, str] = field(default_factory=dict)
    mok_variables: dict[str, bytes] = field(default_factory=dict)
    minimum_sbat: str = "2024040900"
    treat_as_handheld: bool | None = None
    # IMA boot_aggregate seal (eventlog/ima.py): ok | mismatch | missing | no-ima-evidence | None (not evaluated,
    # which remote mode treats like no-ima-evidence). Replay binds what PCRs 0-9 hold, the seal binds when.
    boot_seal: str | None = None
    boot_seal_detail: str = ""
    # K-11 (D-115, D-121): the TPM's SHA-256 PCR 11 (local: read from the TPM; remote: only when a verified quote covers
    # it), why it is None, and PCR 11's records of systemd's measurement log (eventlog.systemd_log.Pcr11Log) read after it.
    pcr11: bytes | None = None
    pcr11_detail: str = ""
    pcr11_log: object | None = None
    # K-12 (D-133): the IMA entries the TPM's PCR 10 binds (eventlog.ima.ImaEntry, boot_aggregate first). Set only with
    # an `ok` boot_aggregate seal (BootSeal.entries); None otherwise.
    ima_entries: list | None = None
    # K-14 (D-335), local only: the names of the changed settings that the initrd left on this PC (settings.names()); a
    # verifier never gets them.
    changed_settings: list | None = None
    # PM-1 (KI-552), local only: the parameters that the running version's own protected start has (its kargs.d); None: not read
    own_words: list | None = None
    # K-6 (KI-553), local only: the drivers that this start's tgos-keep-blacklist keeps blocked (collectors.kept_drivers()); a verifier never gets them
    kept_drivers: list | None = None
    # K-6 (KI-553), local only: the drivers that are part of the running kernel itself (collectors.built_in_drivers()); None: not read
    built_in: list | None = None
    # Local only, for the dashboard's words about K-11: files without fs-verity are sealed since this start, or will be soon (collectors.seal_is_coming, D-383)
    seal_coming: bool = False
    # The judge's day, which a refusal with a first day is compared with (refusal.py, D-331, D-332). None: today, UTC.
    today: _dt.date | None = None

    def day(self) -> _dt.date:
        return self.today if self.today is not None else refusal.utc_today()


# Changing a setting in firmware setup can make Windows ask for its BitLocker recovery key at its next start, and many
# PCs have that encryption on without their owner knowing (Windows Home calls it "Device encryption"). The guide says so
# before its firmware steps (docs/install-and-recovery.md section 1); every advice of a check that names firmware setup
# says it too, once, at its end (with_bitlocker_note, applied by evaluate(); E-134). An advice that names it only to say
# "not through firmware setup" gets it as well: a precaution, and none of TGOS's texts says only that.
BITLOCKER_NOTE = "With BitLocker or an encrypted disk, have the recovery key or passphrase ready first."


def with_bitlocker_note(text: str) -> str:
    """`text` with BITLOCKER_NOTE at its end if it names firmware setup (in any case) and does not warn about BitLocker yet."""
    if "firmware setup" in text.lower() and "bitlocker" not in text.lower():
        return f"{text.rstrip()} {BITLOCKER_NOTE}"
    return text


REMEDIATION = {
    # TGOS has no boot menu entry called "Protected Gaming Mode": it is the default entry. The texts must not send anybody looking for it.
    "lockdown": "Restart into Protected Gaming Mode, the default start of TGOS (adds lockdown=integrity), or add lockdown=integrity to the kernel command line.",
    "kexec": "Restart into Protected Gaming Mode, the default start of TGOS (adds sysctl.kernel.kexec_load_disabled=1).",
    "iommu": "Enable VT-d / AMD-Vi (IOMMU) in firmware setup and restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).",
    "iommu_restart": "Restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).",
    "iommu_fw": "Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart.",
    # Honest-machines review HW-1, HW-2, U2: what helps depends on the cause, and a restart that cannot help must not be advised.
    "no_cmdline": "The measured kernel command line is not available, so this cannot be judged here: solve MB-1 and MB-2 first.",
    "sha256_bank": "The TPM works, but the firmware's measurement log has no SHA-256 values. Enable the SHA-256 PCR bank in firmware setup (under TPM, Security Device or Trusted Computing) or update the firmware. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.",
    # The kexec comes first: since 7.3.8 a kernel that is started by kexec ignores the log (E-502, KI-282), and no firmware setting changes that.
    "no_log": "The system has no measurement log of this start (without root it cannot be read: run tgos status with sudo). If this kernel was started by kexec, a fast restart that leaves the firmware out, restart the PC fully. Otherwise the firmware hands over no log: check that the TPM is enabled in firmware setup and that the PC starts in UEFI mode, not CSM or legacy, then update the firmware.",
    "log_mismatch": "Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every restart, the log of this PC's own firmware is incomplete, which is a firmware bug: update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.",
    "log_gap": "Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every "
               "restart, this PC's firmware most likely leaves measurements out of the log it hands to the system. "
               "Update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton in firmware "
               "setup; report it to the PC's maker. MB-1 cannot pass while the log does not replay, because Epic's "
               "requirement asks for a log that replays against the TPM (D-107).",
    "pcrs_unreadable": "The TPM's SHA-256 PCR values cannot be read: check in firmware setup that the TPM is enabled and that its SHA-256 PCR bank is active, then restart. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.",
    "unsigned_module": "A kernel module without a valid signature was loaded since this start. Remove the driver or program that loads it, then restart.",
    "secureboot": "Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS starts with Secure Boot on only if the key of its kernel is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. "
                  # Without Secure Boot the kernel does not read shim's list of enrolled keys, and module.sig_enforce=1 then refuses every module that Universal Blue signed (KI-554).
                  "Until Secure Boot is on, Protected Gaming Mode does not load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.",
    # IN-12: only without_uefi() gives these two, on the PC itself. A BIOS installation has a BIOS boot partition and no EFI partition, so no setting makes it start by UEFI. It also takes the
    # place of Windows' start code on a disk that both share, and mbr2gpt refuses partitions of a kind that Windows does not know: a person cannot convert that Windows (evidence/fixes/bios-start-advice).
    "bios_start": "This PC started the old BIOS way (CSM, also called Legacy). Secure Boot needs a start by UEFI, and a TGOS that was installed the old way cannot start by UEFI: it has to be installed again. "
                  "First save your files on another disk, those of Windows too. If a Windows on this PC was installed the old way as well, leave CSM on for now: that Windows does not start without it. "
                  "On a disk of its own, convert it with Microsoft's mbr2gpt: https://learn.microsoft.com/windows/deployment/mbr-to-gpt. On the same disk as TGOS, mbr2gpt refuses: change nothing, and ask the "
                  "TGOS project for help first. If there is no such Windows, or once it is converted, turn CSM off in firmware setup, start the PC from the TGOS stick through the entry with UEFI in its name, "
                  "and install TGOS again.",
    "bios_start_too": "This PC started the old BIOS way (CSM, also called Legacy): see SB-1.",
    "pk_test_key": ("The firmware's platform key is a test key (PKfail). The private key of such test keys has been "
                    "published, so anyone with administrator rights on any system on this PC could enroll new Secure "
                    "Boot keys with it. Install the board maker's firmware update that replaces the platform key "
                    "(fwupd may offer one), or ask the maker for one. The verdict does not count this warning: a boot "
                    "component verified by a key enrolled that way fails SB-2 and K-1. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first."),
    "tpm": "Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup.",
    # KI-535: the firmware names one, so "enable it" alone may send a person to a switch that is on
    "tpm_silent": "The firmware names a TPM 2.0 that gives no answer. Shut the PC down completely and start it again. If that does not help, check in firmware "
                  "setup that the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) is enabled, and install the newest firmware of the board or PC. If the TPM worked before "
                  "the last update of TGOS, go back to the version before it (on the dashboard's page Updates). If the PC has no TPM 2.0 chip, General mode is "
                  "the way to use TGOS on it.",
    "sbat": "Apply shim/SBAT updates (fwupd / distro updates). With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.",      # SB-4
    # D-330: K-10 without TGOS's mark
    "no_mark_general": "Restart into Protected Gaming Mode, the default start of TGOS.",
    "no_mark": "Restart into Protected Gaming Mode, the default start of TGOS. If this was the default start of TGOS, its boot entry has lost "
               "the protected parameters: run ujust tgos-restore-parameters, then restart. On another system this verifier has no list to "
               "compare with, so it cannot say that the start is known.",
    # D-466, D-467: K-10 where the start files are not the ones of an accepted release, by the cause
    "files_withdrawn": "This version of TGOS was withdrawn. Install the TGOS update and restart. If this PC went back to this version from a "
                       "newer one, `ujust tgos-updates status` names the command that loads the newer one again.",
    "files_unreadable": "The start files were not compared: the list of published versions (data/reference/boot-files.json) is missing or has a part "
                        "that cannot be read. Install the TGOS update and restart. If this stays, the damaged list is the previous version's, and the "
                        "update after that one replaces it, or a pinned version's: `ostree admin status` shows that one, and with "
                        "`sudo ostree admin pin --unpin NUMBER` the next update removes it.",
    "files_part_unreadable": "The list of published versions (data/reference/boot-files.json) has a part that cannot be read, and it may be the one "
                             "for this start. Install the TGOS update and restart. If this stays, the PC's own files are the reason:",
    "files_not_reached": "The start files were not compared, because the way this PC started is not the one that TGOS accepts: MB-2 and K-1 say what stood "
                         "in the way and what to do. This says nothing about the start files themselves.",
    # The same two at a verifier, whose list the player cannot repair.
    "verifier_files_unreadable": "The start files were not compared: the verifier's list of published versions (data/reference/boot-files.json) is "
                                 "missing or has a part that cannot be read. Whoever runs the verifier has to put a whole copy from the TGOS package "
                                 "there. Check again after that.",
    "verifier_files_part_unreadable": "The verifier's list of published versions (data/reference/boot-files.json) has a part that cannot be read, and "
                                      "it may be the one for this start. Whoever runs the verifier has to put a whole copy from the TGOS package there "
                                      "first. If this stays after that, the PC's own files are the reason:",
    "files_not_listed": "A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/boot-files.json) first. "
                        "If its list names the release that the PC runs, the PC's own files are the reason:",
    "grub_not_listed": "A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/grub-allowlist.json) first. "
                       "If its list names the GRUB of the release that the PC runs, the PC is the reason:",
    "shim_not_listed": "A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/shim-allowlist.json) and start the "
                       "verifier again first. If its list names the shim of the release that the PC runs, the PC is the reason:",
    "shim_newer": "After a return to an older version the EFI partition can hold a newer shim that the older version's list (data/reference/shim-allowlist.json) "
                  "does not name: boot the newest deployment, or update TGOS. If this PC did not go back, `sudo bootupctl status` shows which build is there, and "
                  "`sudo bootupctl update` copies the running version's shim and GRUB to it. If this stays after that:",
    # D-331: IO-1 and K-5 without a record of the start
    "no_record": "Update TGOS to the newest version, restart into Protected Gaming Mode and attest again: the start of version 0.1.9 and later "
                 "writes this state into the TPM's record. If this stays, report it to TGOS.",
    "no_import_word": "The default boot entry has lost systemd.import_credentials=no: run ujust tgos-restore-parameters, restart into Protected Gaming Mode and attest again.",
    # D-332: K-1 on a start with a listed GRUB that the list refuses by now (grub_update_remedy)
    "old_grub": "Make sure the EFI partition holds that GRUB: `sudo bootupctl status` shows the build there, and `sudo bootupctl update` "
                "copies the running version's GRUB to it. On another distribution, install its GRUB update and update the EFI "
                "partition's copy the same way.",
    "mok": "Remove Machine Owner Keys that are not on the well-known list (mokutil --export writes the enrolled keys as files; sudo mokutil --delete FILE, restart, confirm on the blue screen), or move personal keys to the firmware db. If this PC's disk is encrypted, have its passphrase ready first.",
    "mok_unread": "The list of the enrolled Machine Owner Keys could not be read or checked, so nothing shows that all of them are well-known. Delete no key because of this. "
                  "Restart once in the normal way; if this comes back, report it to TGOS with the output of sudo tgos status --json.",
    "bpf": "Use a kernel built with CONFIG_BPF_LSM=y and include 'bpf' in CONFIG_LSM or lsm=.",
    # Review FF3-9: no 'or systemd-boot' - K-1 accepts only shim -> an allowlisted GRUB build -> one kernel.
    "measured": "Boot through the distribution's Microsoft-signed shim and an allowlisted GRUB build, with TPM "
                "measurements enabled (TGOS accepts only shim -> GRUB -> kernel); the detail says what failed.",
    "tamper": "Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering.",
    # Review FF3-2: the TPM answered (AK bound, quote verified) but its EK certificate could not be validated.
    "ek_chain": "Not a firmware setting: the TPM is enabled and works (the AK is bound to it and the quote verified), but "
                "this verifier could not complete its EK certificate chain - a gap in the verifier's trust store. "
                "Report the TPM model and the chain problem shown in the detail to the verifier's operator.",
    "ek_mismatch": "The EK certificate presented does not belong to this TPM, so the TPM's identity cannot be established; "
                   "no firmware setting changes that. Present the TPM's own EK certificate (tpm2_getekcertificate) or "
                   "report the TPM model to the verifier's operator.",
    # KI-405, D-365: the credential was opened and the quote verified, but nothing shows that the key is inside the TPM.
    "key_proof_missing": "Update TGOS on the PC being checked to version 0.9 or newer: only then does it send the proof that this "
                         "verifier asks for. No firmware setting is needed.",
    "key_proof_failed": "Check this PC again. If it fails again, update TGOS and install the newest BIOS from the maker of the board or "
                        "PC. If it still fails, report the TPM model and the detail to the verifier's operator. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.",
    # Review FF3-5: the firmware's own PCR 7 event, not the kernel parameters.
    "fw_dma": "The firmware reports its DMA protection disabled or lowered on this boot: enable 'Kernel DMA Protection' / "
              "'Pre-boot DMA Protection' (and VT-d / AMD-Vi) in firmware setup. The kernel parameters are not the cause.",
}


def _restore(cmd: kcmd.KernelCmdline | None, key: str, params: list[str]) -> str:
    """What helps when a protected parameter is missing from the measured line depends on the entry that was started (honest-machines review U2,
    HW-2). General mode never has it: restart. A default entry that has lost it needs it back: nothing restores a removed parameter, so every
    restart gives the same result. Without a measured line nobody can say more than MB-1 does."""
    if cmd is None:
        return REMEDIATION["no_cmdline"]
    if cmd.last("tgos.mode") == "general" or not params:
        return REMEDIATION[key]
    what = " ".join(params)
    by_hand = "" if any(p.endswith("=") for p in params) else " (or sudo rpm-ostree kargs " + " ".join(f"--append-if-missing={p}" for p in params) + ")"
    how = f"run ujust tgos-restore-parameters{by_hand}, then restart."
    if cmd.protected:
        return f"The default boot entry has lost {what}, and a restart does not bring it back: {how}"
    return (f"The boot entry that was started does not have {what}. If it was the default start of TGOS: {how} On another distribution, add "
            f"{what} to the kernel command line.")


def _restore_protected(cmd: kcmd.KernelCmdline, missing: list[str], later: dict[str, list[str]]) -> str:
    """What PM-1 asks for: `later` has the words that take one of `missing` back. Those have to go; the recipe adds only what is not on the line."""
    away, lost = list(dict.fromkeys(t for w in missing for t in later[w])), [w for w in missing if not later[w]]
    return " ".join(([f"Remove {', '.join(away)} from the default boot entry: {'; '.join(kcmd.removals([t for _, _, t in cmd.tokens], away))}, then reboot."] if away else [])
                    + ([_restore(cmd, "no_mark", lost)] if lost else []))


def missing_protected_words(cmd: kcmd.KernelCmdline, ctx: EvalContext, k10: Check | None) -> list[str] | None:
    """The parameters of Protected Gaming Mode that this start lacks although its own version's start has them (KI-552, D-472). None: nobody knows which
    version it is. On this PC the running version's list says what it has. A verifier goes by the release whose kernel and initrd K-10 found in the
    TPM's record, and never by what the PC says; of several releases that shipped the same files the oldest counts."""
    wanted = ctx.own_words
    if ctx.mode != "local":
        names = (k10.evidence.get("matched") or {}).get("releases") if k10 is not None and k10.status == PASS else None
        if not names or not all(re.fullmatch(r"[0-9]{1,4}(\.[0-9]{1,4}){2}", n) for n in names):
            return None
        release = min(tuple(map(int, n.split("."))) for n in names)
        wanted = [w for w in protected_words() if kcmd.SINCE.get(w, release) <= release]
    return None if wanted is None else kcmd.missing_words([w for _, _, w in cmd.tokens], wanted)


def protected_words() -> list[str]:
    """data/protected-kargs.conf's words; `lsm=`, whose value is the kernel's own list, without one."""
    from ..bootentries import load_canonical
    own = load_canonical()
    return own.tokens + [f"{k}=" for k in own.any_value_keys]


def _iommu_remedy(cmd: kcmd.KernelCmdline | None, missing: list[str], table: object) -> str:
    """`table`: the firmware's DMAR/IVRS table is there (True), absent (False) or unknown. The firmware setup is left out only if the table is there
    and the missing parameters explain the failure."""
    if cmd is None:
        return (REMEDIATION["iommu_fw"] + " " if table is not True else "") + REMEDIATION["no_cmdline"]
    if cmd.last("tgos.mode") == "general":
        return REMEDIATION["iommu_restart" if table is True else "iommu"]
    parts = [_restore(cmd, "iommu_restart", missing)] if missing else []
    if table is not True or not missing:
        parts.append(REMEDIATION["iommu_fw"])
    return " ".join(parts)


# The checks that read measured.MeasuredBoot's separator_errors, anomalies or unbound_events, which come from every PCR
# (review RG-1). tests/test_firmware_log_gap.py checks that no other check reads them.
GAP_UNPROVABLE = ("MB-2", "K-1")


def gap_excused(mb, ctx: EvalContext) -> bool:
    """D-107 (roadmap task 7, review HW-1): the firmware's log does not replay every one of PCR 0-9 and 14, but it does
    replay every PCR the policy reads (measured.POLICY_PCRS), and IMA's boot_aggregate equals the TPM's own PCR 0-9 (so
    nothing was extended after the kernel started). MB-1 still fails; the other checks are judged instead of being
    marked unverified, because every fact they read is bound to the TPM."""
    from ..evidence import REQUIRED_BOUND_PCRS
    from .measured import POLICY_PCRS
    gap, policy = set(ctx.log_gap or ()), set(POLICY_PCRS)
    return bool(ctx.log_bound is False and gap and ctx.boot_seal == "ok" and mb is not None
                and mb.bound_pcrs is not None and policy <= mb.bound_pcrs
                and gap <= set(REQUIRED_BOUND_PCRS) - policy and not gap & mb.bound_pcrs)


def _log_remedy(detail: str, parsed: bool) -> str:
    """MB-1: the cause is in the collector's or the verifier's text (status/collectors.py, eventlog/tcg.py, tpm/quote.py)."""
    if parsed:
        if "mismatch in PCR []" in detail or "gave no PCR value" in detail:      # nothing differs, but the TPM's values are not there to compare with
            return REMEDIATION["pcrs_unreadable"]
        return REMEDIATION["log_mismatch" if "replay mismatch" in detail.lower() or "does not match the supplied/replayed PCR values" in detail else "measured"]
    if any(t in detail for t in ("not present in event log", "SHA1-only", "not a crypto-agile log", "lacks a sha256 digest")):
        return REMEDIATION["sha256_bank"]
    return REMEDIATION["no_log" if "unreadable" in detail or not detail or "too short" in detail else "measured"]


def _kargs_delete(tokens: list[str]) -> str:
    """Remediation for parameters that must leave the default (Protected Gaming Mode) entry (FF3-3/FF3-7/FF3-9)."""
    toks = list(dict.fromkeys(t for t in tokens if t))
    return ("Remove " + ", ".join(toks) + " from the default boot entry: "
            + "; ".join(kcmd.kargs_delete_command(t) for t in toks) + ", then reboot.")


REMOVE_OTHERS = (" Remove the other listed parameters from the default (Protected Gaming Mode) boot entry with sudo rpm-ostree kargs --delete=<parameter>, "
                 "then reboot.")


KEPT_BLOCKED = "TGOS keeps these drivers blocked through modprobe, so nothing needs to be done about them."
PART_OF_THE_KERNEL = "No list of blocked drivers stops a driver that is part of the kernel itself, so nothing can be done about that with this parameter."
KEPT_BESIDE = "TGOS keeps the other ones blocked through modprobe, so nothing needs to be done about them."                   # behind PART_OF_THE_KERNEL


def _one_blacklist(cmd: kcmd.KernelCmdline, kept: bool) -> str:
    return KEPT_BLOCKED if kept else ("The kernel reads only the last list of blocked drivers. Add one that names them all: "
                                      f"{kcmd.one_blacklist_command(cmd, protected_words())}, then reboot.")


def _first_token(problem: str) -> str:
    """The parameter a policy problem string starts with ('initcall_blacklist=x: ...' -> 'initcall_blacklist=x')."""
    head = problem.split(": ", 1)[0].strip()
    return head if head and " " not in head else ""


def _boot_remediation(problem: str, mode: str) -> str | None:
    """measured.boot_problem_remediation (review FF3-9) when it exists. A GRUB that a verifier's list does not name can be newer than that list (D-467)."""
    from . import measured
    fn = getattr(measured, "boot_problem_remediation", None)
    if fn is None or not isinstance(problem, str):
        return None
    try:
        text = fn(problem)
    except Exception:  # noqa: BLE001 - a remediation lookup must never break the evaluation
        return None
    if text == measured._R_GRUB_UNLISTED and mode != "local":
        text = f"{REMEDIATION['grub_not_listed']} {text}"
    return text if isinstance(text, str) and text else None


def _device_authority_warning(mb, wk) -> str | None:
    """SB-2's disclosure of SPDM device authorities (review FF3-8): measured.device_authority_warning().
    Should it be missing or fail while the log has device authorities, a generic text still discloses them -
    a lookup problem must never hide them."""
    from . import measured
    auths = list(getattr(mb, "device_authorities", None) or [])
    fn = getattr(measured, "device_authority_warning", None)
    text = None
    if callable(fn):
        try:
            text = fn(mb, wk)
        except Exception:  # noqa: BLE001 - a disclosure text must never break the evaluation
            text = None
    if isinstance(text, str) and text:
        return text
    if auths:
        return (f"{len(auths)} SPDM device authorit{'y' if len(auths) == 1 else 'ies'} in PCR 7 (TCG PFP 1.06): they "
                "verified a device's SPDM identity, not the boot chain, and are not counted as boot authorities; Epic "
                "has not said whether it accepts them.")
    return None


def _boot_path_summary(bp) -> str:
    """The accepted boot path with its PCR 4 event numbers, from the places measured.tgos_boot_path() found (review P-MM:
    never mb.boot_apps[1], which is MokManager when a MOK request was pending). BootPath.summary
    when it has one, else built from shim_app/mokmanager/grub_app/kernel; '' if the path is incomplete."""
    s = getattr(bp, "summary", None)
    if isinstance(s, str) and s:
        return s
    shim, mm, grub_app, kernel, grub = (getattr(bp, n, None) for n in ("shim_app", "mokmanager", "grub_app", "kernel",
                                                                       "grub"))
    if not (shim and grub_app and kernel and grub):
        return ""
    return (f"shim (PCR 4 #{shim.index}) -> " + (f"MokManager (#{mm.index}) -> " if mm else "")
            + f"{grub.label} (#{grub_app.index}) -> kernel (#{kernel.index})")


def _k6_seal_findings(cmd: kcmd.KernelCmdline) -> list[str]:
    """The measured.ima_seal_params() findings that count in K-6.

    On every line: what keeps IMA from extending PCR 10 or weakens its seal (disables, weakens), and - review DV-R02 - every
    initcall_blacklist= finding of protected_only:
      * initcalls known to be security-relevant (IOMMU, LSMs, keyrings, BPF, sysctl registration). Blacklisting one can
        switch a gating property off while K-4, IO-1 or K-5 pass on the measured request: live, blacklisting
        kexec_core_sysctl_init left kexec enabled with K-4 PASS;
      * every name TGOS does not know to be harmless (an allowlist: measured.HARMLESS_INITCALLS is no finding at all). A name
        does not show what depends on it - without crypto_sha256_mod_init or ecdh_init IMA never extends PCR 10
        (measured.IMA_DEPENDENCY_INITCALLS) - and a distribution is judged by the same K-6 rule as TGOS.
    On the protected entry every finding counts (e.g. driver_async_probe= as well). Read defensively: a finding list the
    other side has not got is empty, and seal.all(), which carries any list it adds, is used when there is one."""
    from . import measured
    seal = measured.ima_seal_params(cmd)
    lists = {n: [f for f in (getattr(seal, n, None) or []) if isinstance(f, str)]
             for n in ("disables", "weakens", "protected_only", "security_initcalls")}
    every = (list(seal.all()) if callable(getattr(seal, "all", None)) else []) + [f for fs in lists.values() for f in fs]
    always = set(lists["disables"]) | set(lists["weakens"]) | set(lists["security_initcalls"])
    return [f for f in dict.fromkeys(f for f in every if isinstance(f, str))
            if cmd.protected or f in always or "initcall_blacklist" in f]


def _kexec_sysctl_blocked(cmd: kcmd.KernelCmdline | None) -> list[str]:
    """Review DV-R02: the measured initcall_blacklist= entries that keep /proc/sys/kernel/kexec_load_disabled from being
    registered: kcmd.kexec_sysctl_blocked() and whatever measured.blocked_sysctls() (the table of
    measured sysctls and the initcalls that register them) names. The table can only add: K-4 does not depend on it."""
    from . import measured
    fn = getattr(measured, "blocked_sysctls", None)
    table = fn(cmd) if callable(fn) and cmd is not None else {}
    more = table.get("kernel.kexec_load_disabled") if isinstance(table, dict) else None
    return list(dict.fromkeys(kcmd.kexec_sysctl_blocked(cmd) + [str(e) for e in (more or [])]))


def _cmdline_remediation(problem: str) -> str | None:
    """Remediation for kcmd.integrity_problems() strings (owned here)."""
    if "bootconfig" in problem:
        return _kargs_delete(["bootconfig"])
    if problem.startswith("protected boot command line not clean:"):
        m = re.search(r"sysctl word '([^']+)'", problem)
        if m:
            return _kargs_delete([m.group(1)])
        m = re.search(r"""double-quote characters in '"([\w.-]+)=([^"']*)"'""", problem)      # GRUB writes key="a b" as "key=a b" (review U1)
        if m:
            return (f"The parameter {m[1]}=\"{m[2]}\" needs quotes, and a protected start must not have any: whether the kernel, systemd and "
                    f"dracut read the same words could not be shown otherwise. Remove it with {kcmd.kargs_delete_command(f'{m[1]}="{m[2]}"')}, then "
                    "reboot. What it was for, such as a laptop workaround, then does not work in Protected Gaming Mode.")
        return ("Boot the default (Protected Gaming Mode) entry with printable ASCII parameters separated by single "
                "spaces, without quote or backslash characters and without '--': remove the offending parameter with "
                "sudo rpm-ostree kargs --delete=<parameter>, then reboot.")
    if problem.startswith("measured kernel command line malformed:"):
        return ("The measured kernel command line cannot be read unambiguously: boot the unmodified default entry "
                "(remove non-ASCII or over-long parameters with sudo rpm-ostree kargs --delete=<parameter>).")
    return None


def _cmd(mb: MeasuredBoot | None) -> kcmd.KernelCmdline | None:
    return mb.kernel_cmdline if mb else None


def _sbat_date(level: str) -> str:
    m = re.search(r"sbat,1,(\d{10})", level or "")
    return m.group(1) if m else ""


def _num(v):
    """An integer runtime value (attester JSON may hold any type; booleans are not integers here)."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


# --- sysctl values: measured vs running (IMG-2) ---------------------------------------------------------------------
_SYSCTL_FIELDS = {"kernel/yama/ptrace_scope": "ptrace_scope", "kernel/kptr_restrict": "kptr_restrict",
                  "kernel/dmesg_restrict": "dmesg_restrict", "kernel/unprivileged_bpf_disabled": "unprivileged_bpf_disabled",
                  "kernel/perf_event_paranoid": "perf_event_paranoid", "kernel/kexec_load_disabled": "kexec_load_disabled",
                  "kernel/randomize_va_space": "randomize_va_space", "dev/tty/ldisc_autoload": "ldisc_autoload"}


def _kernel_int(tok: str) -> int | None:
    """proc_dointvec / proc_doulongvec input: an optional '-', then simple_strtoul(base 0): '0x' hex, a leading '0'
    octal, else decimal."""
    neg = tok.startswith("-")
    t = tok[1:] if neg else tok
    try:
        v = int(t[2:], 16) if t[:2].lower() == "0x" else int(t[1:], 8) if len(t) > 1 and t[0] == "0" else int(t, 10)
    except ValueError:
        return None
    return -v if neg else v


def sysctl_value_matches(measured: str, running: str) -> bool:
    """Whether the running /proc/sys value is the measured one: the same whitespace-separated fields, each equal as
    text or as the integer the kernel's parser made of it (sysctl.kernel.perf_event_paranoid=02 reads back as 2)."""
    m, r = str(measured).split(), str(running).split()
    if m == r:
        return True
    if len(m) != len(r):
        return False
    return all(a == b or (_kernel_int(a) is not None and _kernel_int(a) == _kernel_int(b)) for a, b in zip(m, r))


def running_sysctl_values(rt: "RuntimeState", path: str) -> list[str]:
    """Every reported running value of /proc/sys/<path>: rt.sysctl_values and the dedicated RuntimeState field (the
    collector fills both from the same file; attester data may not agree with itself, and any value counts)."""
    out = []
    vals = rt.sysctl_values if isinstance(rt.sysctl_values, dict) else {}
    v = vals.get(path)
    if isinstance(v, str):
        out.append(v.strip())
    elif _num(v) is not None:
        out.append(str(v))
    field_name = _SYSCTL_FIELDS.get(path)
    n = _num(getattr(rt, field_name, None)) if field_name else None
    if n is not None:
        out.append(str(n))
    return out


def sysctl_drift(cmd: kcmd.KernelCmdline | None, rt: "RuntimeState") -> list[tuple[str, str, str | None]]:
    """(path, measured value, a differing running value - or None if none is reported) for every measured sysctl that
    is not shown in force. Fail closed: any reported running value that differs from the measured one is drift."""
    if cmd is None:
        return []
    out = []
    for path, want in kcmd.sysctl_assignments(cmd).items():
        haves = running_sysctl_values(rt, path)
        bad = [h for h in haves if not sysctl_value_matches(want, h)]
        if not haves or bad:
            out.append((path, want, bad[0] if bad else None))
    return out


# --- PM-2: Protected Gaming Mode runtime enforcement (D-009, reviews IMG-1, IMG-2, L4) --------------------------------
CAP_SYS_RAWIO = 17
PM2_UNITS = ("tgos-protected-hardening.service", "tgos-protected-sysctl.service")
HARDENING_FILE = "/run/tgos/protected-hardening.json"
SYSCTL_FILE = "/run/tgos/protected-sysctl.json"


def _cap_bit(mask, bit: int = CAP_SYS_RAWIO) -> bool | None:
    """Bit `bit` of a /proc/<pid>/status capability mask (hex text); None if unreadable."""
    try:
        return bool((int(str(mask).strip(), 16) >> bit) & 1)
    except (TypeError, ValueError):
        return None


def _holder_key(h) -> tuple | None:
    """(pid, starttime) of a CAP_SYS_RAWIO holder record, or None if the record is malformed. Only an int (or text, from
    an older writer) is used as a pid, and an int, text or nothing as a starttime: a JSON list or object from the
    attester (or a tampered result file) never reaches a set or a lookup (review DV-R05: it used to raise TypeError)."""
    if not isinstance(h, dict):
        return None
    pid, start = h.get("pid"), h.get("starttime")

    def usable(x) -> bool:
        return isinstance(x, (int, str)) and not isinstance(x, bool)
    if not usable(pid) or not (start is None or usable(start)):
        return None
    return pid, start


def _umh_bit(text, bit: int = CAP_SYS_RAWIO) -> bool | None:
    """/proc/sys/kernel/usermodehelper/bset prints the set as two decimal u32 words, low word first."""
    try:
        return bool((int(str(text).split()[0]) >> bit) & 1)
    except (TypeError, ValueError, IndexError):
        return None


def _result_file_problems(name: str, doc, error, boot_id: str | None, unit: str) -> list[str]:
    """A TGOS result file in /run/tgos must exist, be from this boot (boot_id) and say result ok."""
    if error:
        return [f"{name} unreadable: {error}"]
    if not isinstance(doc, dict):
        return [f"{name} is missing: {unit} did not run on this boot (masked, removed or never started)"]
    out = []
    fb = doc.get("boot_id")
    if not isinstance(fb, str) or not fb:
        out.append(f"{name} carries no boot_id: it was written by an older tgos (before 0.1.2) and cannot be tied to "
                   "this boot")
    elif boot_id and fb != boot_id:
        out.append(f"{name} is from another boot (boot_id {fb}; this boot {boot_id})")
    if doc.get("result") != "ok":
        probs = doc.get("problems") if isinstance(doc.get("problems"), list) else doc.get("errors")
        out.append(f"{name} reports result '{doc.get('result')}'"
                   + (": " + "; ".join(str(p) for p in probs[:3]) if isinstance(probs, list) and probs else ""))
    return out


def pm2_findings(cmd: kcmd.KernelCmdline, rt: "RuntimeState") -> tuple[list[str], list[str], list[str]]:
    """(failures, facts not reported, notes) for a measured protected boot, from rt.protected_enforcement (the
    collector's raw facts, or the attester's report) and the running sysctl values."""
    rec = rt.protected_enforcement if isinstance(rt.protected_enforcement, dict) else {}
    fails, missing, notes = [], [], []
    boot_id = rec.get("boot_id") if isinstance(rec.get("boot_id"), str) and rec.get("boot_id") else None
    if boot_id is None:
        missing.append("this boot's boot_id")
    # 1. The IOMMU domain type lock of THIS boot: the hardening's result, and the bounding sets as they are now.
    hf = rec.get("hardening")
    fails += _result_file_problems(HARDENING_FILE, hf, rec.get("hardening_error"), boot_id, PM2_UNITS[0])
    if isinstance(hf, dict) and not rec.get("hardening_error"):
        lock = hf.get("iommu_type_lock")
        if not (isinstance(lock, dict) and lock.get("active") is True):
            fails.append(f"{HARDENING_FILE} does not report the IOMMU domain type lock active")
    pid1 = _cap_bit(rec.get("pid1_capbnd"))
    if pid1 is None:
        missing.append("PID 1's capability bounding set")
    elif pid1:
        fails.append(f"PID 1's capability bounding set still contains CAP_SYS_RAWIO (CapBnd {rec.get('pid1_capbnd')}): "
                     "every process it starts can change an IOMMU group's domain type")
    umh = _umh_bit(rec.get("usermodehelper_bset"))
    if umh is None:
        missing.append("the kernel's usermode-helper bounding set")
    elif umh:
        fails.append(f"the kernel's usermode-helper bounding set still contains CAP_SYS_RAWIO "
                     f"({rec.get('usermodehelper_bset')})")
    # L4: processes that predate the drop keep their own bounding set. Only LIVE holders matter: one that has exited
    # since does not fail the check, one still running does (it can still write an IOMMU group's type).
    holders = rec.get("rawio_holders")
    # (pid, starttime) identifies a process across PID reuse; a record without starttime matches on the pid only.
    # Review DV-R05: attester (or file) junk must never raise - only an int (or text, from older writers) is used as a pid
    # or starttime (_holder_key); any other record is malformed: a recorded one cannot be read (UNKNOWN remotely, FAIL
    # locally), a live one is still a holder (FAIL).
    listed = hf.get("rawio_holders") if isinstance(hf, dict) and isinstance(hf.get("rawio_holders"), list) else []
    recorded = {k for k in (_holder_key(h) for h in listed) if k is not None}
    if any(_holder_key(h) is None for h in listed):
        missing.append(f"a well-formed list of the CAP_SYS_RAWIO holders at the drop in {HARDENING_FILE} (a malformed "
                       "holder record: no integer pid)")
    if rec.get("rawio_scan_error"):
        missing.append(f"the live CAP_SYS_RAWIO holders (scan failed: {rec.get('rawio_scan_error')})")
    elif not isinstance(holders, list):
        missing.append("the live CAP_SYS_RAWIO holders")
    elif holders:
        shown = []
        for h in holders[:8]:
            key = _holder_key(h)
            if key is None:
                comm = h.get("comm") if isinstance(h, dict) else None
                shown.append(f"?:{comm if isinstance(comm, str) else '?'} (malformed holder record)")
                continue
            seen = key in recorded or (key[0], None) in recorded
            shown.append(f"{key[0]}:{h.get('comm')}" + (" (recorded at the drop)" if seen else ""))
        total = rec.get("rawio_holders_total") if _num(rec.get("rawio_holders_total")) else len(holders)
        fails.append(f"{total} live process(es) in the initial user namespace can still use CAP_SYS_RAWIO: "
                     f"{', '.join(shown)}" + (" ..." if total > len(shown) else "")
                     + " - each can change an IOMMU group's domain type until it exits (after the drop only processes "
                     "started before it keep the capability)")
    # 2. Neither unit masked nor failed (a mask in /etc is never measured; remotely it is only what the attester says).
    units = rec.get("units") if isinstance(rec.get("units"), dict) else {}
    for unit in PM2_UNITS:
        st = units.get(unit) if isinstance(units.get(unit), dict) else {}
        if not isinstance(st.get("mask_files"), list):      # the collector always lists them: without it, nothing is known
            missing.append(f"the state of {unit}")
        masks = [str(m) for m in st.get("mask_files")] if isinstance(st.get("mask_files"), list) else []
        if masks or st.get("load_state") == "masked" or st.get("unit_file_state") in ("masked", "masked-runtime"):
            fails.append(f"{unit} is masked ({', '.join(masks) or 'systemctl reports it masked'})")
        if st.get("active_state") == "failed" or st.get("result") not in (None, "", "success"):
            fails.append(f"{unit} failed (ActiveState={st.get('active_state')}, Result={st.get('result')})")
    # 3. Every measured sysctl.* value still in force (the sysctl unit ran this boot; no drift since).
    fails += _result_file_problems(SYSCTL_FILE, rec.get("sysctl"), rec.get("sysctl_error"), boot_id, PM2_UNITS[1])
    for path, want, have in sysctl_drift(cmd, rt):
        name = "sysctl." + path.replace("/", ".")
        if have is None:
            missing.append(f"the running value of {name}")
        else:
            fails.append(f"{name}: measured {want}, running {have} - changed after boot (e.g. `systemctl restart "
                         "systemd-sysctl` re-applies sysctl.d over it)")
    if (isinstance(hf, dict) and isinstance(hf.get("rawio_holders"), list) and hf["rawio_holders"]
            and holders == [] and not rec.get("rawio_scan_error")):
        notes.append("processes that held CAP_SYS_RAWIO when the capability was dropped have exited since: "
                     + ", ".join(f"{h.get('pid')}:{h.get('comm')}" for h in hf["rawio_holders"][:8] if isinstance(h, dict)))
    return fails, missing, notes


def _pm2_remediation(fails: list[str]) -> str:
    text = " ".join(fails)
    out = []
    if " is masked (" in text:                              # "(masked, removed or never started)" is only what a missing result can mean
        out.append("Unmask the units (sudo systemctl unmask " + " ".join(PM2_UNITS) + "; remove any systemd.mask= from "
                   "the kernel command line) and reboot into Protected Gaming Mode.")
    if "plymouthd" in text:
        out.append("plymouthd (the boot splash) started before the capability drop and normally exits when the login "
                   "screen appears: run tgos status again after logging in.")
    if "measured " in text and "running " in text:
        out.append("Restore the measured sysctl values: sudo systemctl restart tgos-protected-sysctl.service, or reboot.")
    if "older tgos" in text:
        out.append("Update TGOS: tgos 0.1.2 or later writes the boot_id this check needs, then reboot.")
    if not out or any(w in text for w in ("missing", "did not run", "reports result", "lock active", "bounding set",
                                          "unreadable", "another boot", "failed")):
        out.append("Reboot into Protected Gaming Mode and check `systemctl status " + " ".join(PM2_UNITS)
                   + "` and `journalctl -b -u tgos-protected-hardening.service`.")
    return " ".join(dict.fromkeys(out))


def protected_enforcement_check(cmd: kcmd.KernelCmdline | None, rt: "RuntimeState", ctx: "EvalContext") -> Check:
    """PM-2 (D-009): on a measured TGOS protected boot, the runtime enforcement Protected Gaming Mode promises is in
    force - the IOMMU domain type lock of this boot (CAP_SYS_RAWIO gone from PID 1's and the usermode helper's bounding
    sets, no live process from before the drop still holding it), neither enforcement unit masked or failed, and every
    measured sysctl.* value still in force. n/a on every other system, so a distribution that meets Epic's list is
    judged by the same rules as TGOS.

    Locally (basis runtime: tgos status runs as root on the machine) a fact that was not collected fails. Remotely the
    same facts are attester-reported and can only add a failure: reported failing FAIL, reported OK PASS (basis
    attester-reported), not reported n/a ("cannot be proven remotely"), reported incompletely UNKNOWN. A remote verifier
    cannot see an /etc mask itself; it relies on the attester's report (documented limit)."""
    title, req = "Protected Gaming Mode runtime enforcement", "TGOS-PM-2"
    if cmd is None:
        return Check("PM-2", title, NA, "measured", "No measured kernel command line, so this is not a measured TGOS "
                     "Protected Gaming Mode boot: TGOS's runtime enforcement does not apply.", "", req,
                     {"applies": False})
    if not cmd.protected:
        return Check("PM-2", title, NA, "measured", "Not a TGOS Protected Gaming Mode boot (the measured command line "
                     "does not carry tgos.mode=protected): TGOS's runtime enforcement does not apply, and the verdict "
                     "rests on Epic's checks and K-6 as for any distribution.", "", req, {"applies": False})
    remote = ctx.mode == "remote"
    basis = "attester-reported" if remote else "runtime"
    rec = rt.protected_enforcement
    if rec is None or (remote and not isinstance(rec, dict)):
        if remote and rec is None:
            return Check("PM-2", title, NA, basis, "Protected Gaming Mode runtime enforcement not reported; cannot be "
                         "proven remotely (an agent older than tgos 0.1.2, or not a TGOS agent). What a remote verifier "
                         "could learn is attester-reported in any case: it never sees an /etc mask itself.", "", req,
                         {"applies": True, "reported": False})
        if remote:
            return Check("PM-2", title, UNKNOWN, basis, "The attester's Protected Gaming Mode enforcement report is not "
                         "an object: nothing can be read from it.", "", req, {"applies": True, "reported": False})
        return Check("PM-2", title, FAIL, basis, "The runtime enforcement facts were not collected on this protected "
                     "boot (the collector gathers them when /proc/cmdline carries tgos.mode=protected; does the running "
                     "kernel's command line differ from the measured one?).",
                     "Run tgos status as root on the machine itself.", req, {"applies": True, "reported": False})
    fails, missing, notes = pm2_findings(cmd, rt)
    source = "attester-reported, not TPM-bound" if remote else "read from this machine's running kernel and /run/tgos"
    if fails:
        status = FAIL
    elif missing:
        status = UNKNOWN if remote else FAIL
    else:
        status = PASS
    if status == PASS:
        detail = (f"Enforcement in force ({source}): the IOMMU domain type lock of this boot is active (CAP_SYS_RAWIO is "
                  "not in PID 1's or the usermode helper's bounding set, and no live process from before the drop holds "
                  "it), " + " and ".join(PM2_UNITS) + " are neither masked nor failed, and the measured sysctl values "
                  "are unchanged since boot (as measured; see K-9 for TGOS's baseline).")
    else:
        detail = "; ".join(fails + [f"not {'reported' if remote else 'collected'}: {m}" for m in missing]) + "."
        detail = f"Protected Gaming Mode enforcement not proven in force ({source}): " + detail
    if notes:
        detail += " " + " ".join(n[0].upper() + n[1:] + "." for n in notes)
    if remote and status in (PASS, FAIL):
        detail += (" Attester-reported facts can only add a failure: a remote verifier cannot see the running system "
                   "itself (e.g. an /etc mask).")
    return Check("PM-2", title, status, basis, detail,
                 "" if status == PASS else (_pm2_remediation(fails) if fails else
                                            "Run tgos status as root on the machine; for remote attestation update the "
                                            "agent (tgos 0.1.2 or later) so that it reports every fact."),
                 req, {"applies": True, "reported": True, "failures": fails, "not_reported": missing})


def boot_files_check(mb: MeasuredBoot | None, cmd: kcmd.KernelCmdline | None, wk: WellKnownKeys, local: bool = False) -> Check:
    """K-10 (D-106, threat-model R10): on a measured TGOS Protected Gaming Mode boot, the kernel and the initrd are those
    of a published TGOS release (data/reference/boot-files.json; bootfiles.boot_files_finding() for the rule). On every
    other boot it is UNKNOWN, so the verdict is not met (D-330): without the mark on the measured line the lists are not
    compared, an exchanged initrd or an old signed kernel would look like any other, and whoever wants to hide one only
    has to leave the mark out. Up to 0.1.10 it was n/a there (D-106), which counted as satisfied. Only digests that
    replay binds are read: the kernel's Authenticode digest in PCR 4 and PCR 9's sequence of digests. `local`: the PC judges itself
    with its own lists; a verifier's list may be older than the PC's release, and the result then says so (D-467)."""
    from .bootfiles import boot_files_finding, boot_files_for
    title, req = "Kernel and initrd of a published TGOS release", "TGOS-K-10"
    if mb is None or cmd is None:
        return Check("K-10", title, UNKNOWN, "measured", "No measured kernel command line, so nothing shows which kernel "
                     "and initrd started.", REMEDIATION["no_cmdline"], req, {"applies": False})
    if not cmd.protected:
        general = cmd.last("tgos.mode") == "general"
        return Check("K-10", title, UNKNOWN, "measured", ("General mode: " if general else "") + "The measured command "
                     "line does not carry TGOS's mark (tgos.mode=protected), so the kernel and the initrd of this start "
                     "are not compared with TGOS's published lists. Which initrd ran, and whether the kernel is an old "
                     "one with known holes, is not known here, and what is not known does not count as met (D-330).",
                     REMEDIATION["no_mark_general"] if general else REMEDIATION["no_mark"], req, {"applies": False})
    path = measured.tgos_boot_path(mb, wk.shims, measured.grub_allowlist_for(wk))
    on_path = path.kernel is not None and mb.bootloader == "grub" and mb.kernel_loads == 1
    reference = boot_files_for(wk)
    unbound = sorted({4, 8, 9} - mb.bound_pcrs) if mb.bound_pcrs is not None else []
    f = boot_files_finding(mb.pcr9_digests, path.kernel.sha256 if on_path else None, reference,
                           list(mb.after_kernel_commands) if on_path else None,
                           list(mb.unmeasured_paths), mb.kernel_image if on_path else None, kernel_cmdline=cmd, own_list=local)
    if unbound:                  # review RB-12: the kernel (PCR 4), GRUB's commands (PCR 8), the files (PCR 9)
        f.cause = ""             # what this log shows is no reason for an advice either
        f.ok, f.problems = False, [f"PCR {', '.join(map(str, unbound))} of this log is not bound to the TPM, so the "
                                   "kernel and the initrd it shows prove nothing"] + f.problems
    evidence = {"applies": True, "kernel_authenticode_sha256": f.kernel_authenticode or None,
                "pcr9_kernel_event": f.pcr9_kernel_index, "pcr9_after_kernel": f.pcr9_initrd[:4],
                "reference": reference.label, "newest_release": reference.newest_release, "unreadable": reference.skipped[:5],
                "cause": f.cause, "matched": None, "problems": f.problems}
    if f.ok:
        e = f.entry
        evidence["matched"] = {"image": e.image, "kernel_version": e.kernel_version, "releases": list(e.releases),
                               "pins_deployment": e.pins_deployment, "records_state": e.records_state,
                               "report_refusal": e.report_refusal.as_dict() if e.report_refusal else None}
        return Check("K-10", title, PASS, "measured",
                     f"The kernel (PCR 4 Authenticode {f.kernel_authenticode[:16]}...) and its initrd (PCR 9, directly "
                     f"after the kernel file #{f.pcr9_kernel_index}, nothing after them) are those of {e.label}, as "
                     f"published in {reference.label}.", "", req, evidence)
    whose = "" if local else "verifier_"
    fixed = {"withdrawn": REMEDIATION["files_withdrawn"], "list unreadable": REMEDIATION[f"{whose}files_unreadable"],
             "no kernel": REMEDIATION["files_not_reached"]}.get(f.cause, "")
    first = "" if f.cause != "not listed" else REMEDIATION[f"{whose}files_part_unreadable"] + " " if reference.skipped else \
        REMEDIATION["files_not_listed"] + " " if not local else ""
    return Check("K-10", title, FAIL, "measured", "; ".join(f.problems) + ".", fixed or first +
                 "Boot an unchanged TGOS release in Protected Gaming Mode. An initramfs built on this PC is not the "
                 "release's: `rpm-ostree initramfs --disable` (and `rpm-ostree initramfs-etc --untrack-all`), then "
                 "reboot. An encrypted disk that opens with the TPM needs none (KI-135); have its passphrase ready all the "
                 "same. Name the root file system by UUID "
                 "(root=UUID=..., as TGOS's installer does) and leave out initrd=, initrdmem= and a rootfstype= other "
                 "than btrfs, xfs or ext4 (D-125). A verifier must know the release: "
                 "update its TGOS package (data/reference/boot-files.json).", req, evidence)


PROTECTED_WORD = "tgos.mode=protected"


def systemd_reads_protected(cmd: kcmd.KernelCmdline, word: str = PROTECTED_WORD) -> bool:
    """Whether systemd finds this whole word on the line. D-115 (review B1): systemd's PCR 11 barriers and tgos-measure-deployment run only under
    ConditionKernelCommandLine=tgos.mode=protected (TGOS's drop-ins; systemd's measured-OS mode stays off). systemd
    compares every word of its own reading of /proc/cmdline with the whole word (src/shared/condition.c
    condition_test_kernel_command_line(): streq(); proc_cmdline_strv(): unquoted, escapes kept, newline included). The
    word must stand in both of systemd's readings, with and without escapes kept."""
    line = cmd.proc.decode("latin-1") + "\n"
    return all(word in kcmd.systemd_split(line, retain_escape=keep) for keep in (True, False))


# KI-146: K-6 does not count that the word is missing, because 0.1.8 and before do not have it. Every initrd that writes the record came with it.
NO_IMPORT_WORD = f"{kcmd.CREDENTIAL_IMPORT}=no"
IMPORTS_UNITS = (f"systemd's own reading of the measured command line lacks the word {NO_IMPORT_WORD}, so systemd could take units from the "
                 "firmware's strings in the initrd too (KI-146), and the published initrd alone does not say who wrote PCR 11")
# The problem that every protected start of a version has until a lab run showed that its initrd measures the deployment (review RV40-1).
UNPROVEN_INITRD = ("the published initrd that K-10 matched is not marked as one that measures the deployment (boot-files.json "
                   "'pins_deployment'), so PCR 11 proves nothing: an initrd that measures nothing leaves PCR 11 to whoever gets root")


# The same for the security state (K-13): what the initrd's own file must show for it (D-331).
NO_STATE_RECORD = ("the published initrd that K-10 matched is not one that records the security state (boot-files.json 'records_state'), "
                   "so PCR 11 proves nothing: an initrd that measures nothing leaves PCR 11 to whoever gets root")


def pcr11_reading(cmd: kcmd.KernelCmdline, ctx: EvalContext, earlier: list[Check], reference, *, state: bool = False):
    """What K-11, K-13 and K-14 need before PCR 11's words prove anything, and deployment.judge()'s reading of them: (problems,
    finding). The order in PCR 11 proves something only if the initrd measured from the start: so K-10 must match an
    initrd that a lab run showed to measure the deployment (boot-files.json `pins_deployment`, review RV40-1), K-6 must
    pass (no word that stops the measuring, such as a masked pcrphase unit, RV40-2), and systemd's own reading of the line
    must hold the word tgos.mode=protected (review B1). The finding's own problems are not in the list.

    `state`: for the words about the kernel's state, which the initrd measures before the system starts (K-13). `pins_deployment`
    waits for a repair of what the system's files are afterward (KI-314), and that does not touch them: an initrd whose own file
    holds the measuring program is enough (`records_state`, D-331). A protected start stops when that program cannot measure."""
    from .deployment import judge
    by = {c.id: c for c in earlier}
    k6, k10 = by.get("K-6"), by.get("K-10")
    problems: list[str] = []
    matched = (k10.evidence.get("matched") or {}) if k10 is not None and k10.status == PASS else None
    if matched is None:
        problems.append("K-10 does not pass, so nothing shows that the initrd is a published release's, and PCR 11 proves nothing: an "
                        "initrd that measures nothing leaves PCR 11 to whoever gets root")
    elif matched.get("pins_deployment") is not True and not (state and matched.get("records_state") is True):
        problems.append(NO_STATE_RECORD if state else UNPROVEN_INITRD)
    if k6 is None or k6.status not in (PASS, WARN):
        problems.append("K-6 does not pass: a word on the measured command line can switch systemd's measuring off "
                        "(SYSTEMD_FORCE_MEASURE=0, a masked pcrphase unit), so PCR 11 proves nothing")
    if not systemd_reads_protected(cmd):
        problems.append("systemd's own reading of the measured command line does not hold the word tgos.mode=protected, "
                        "so the initrd's barriers and measurement did not run (ConditionKernelCommandLine=) and root could "
                        "have extended the whole sequence")
    if not systemd_reads_protected(cmd, NO_IMPORT_WORD):
        problems.append(IMPORTS_UNITS)
    finding = None
    if ctx.pcr11 is None:
        problems.append("PCR 11 is not TPM-bound" + (f": {ctx.pcr11_detail}" if ctx.pcr11_detail else ""))
    elif ctx.pcr11_log is None:
        problems.append("no PCR 11 log: " + ("the agent sent none (agents before 0.1.9 send none)" if ctx.mode == "remote"
                                             else "systemd's measurement log was not read"))
    else:
        finding = judge(ctx.pcr11, ctx.pcr11_log, reference)
    return problems, finding


def deployment_check(mb: MeasuredBoot | None, cmd: kcmd.KernelCmdline | None, wk: WellKnownKeys, ctx: EvalContext,
                     earlier: list[Check]) -> Check:
    """K-11 (D-115, D-121, E-240): on a measured TGOS Protected Gaming Mode boot, PCR 11 shows which deployment the
    initrd reported it mounted, with fs-verity (deployment.judge() for the rule). n/a on every other boot, as K-10 is.
    The order in PCR 11 proves something only if the initrd measured from the start: so K-10 must match an initrd that
    a lab run showed to measure the deployment (boot-files.json `pins_deployment`, review RV40-1), K-6 must pass (no
    word that stops the measuring, such as a masked pcrphase unit, RV40-2), and systemd's own reading of the line must
    hold the word tgos.mode=protected, the condition of the barriers and the measurement (review B1: systemd's
    measured-OS mode, systemd.tpm2_measured_os, stays off). Shown and NOT counted in the verdict (D-121): it has not run on a real PC, and
    no release measures it yet. `earlier` are the checks evaluate() made before it (K-6 and K-10 are read by id)."""
    from .deployment import deployments_for
    title, req = "Deployment pinned in PCR 11 (shown, not counted)", "TGOS-K-11"
    if mb is None or cmd is None or not cmd.protected:
        return Check("K-11", title, NA, "measured", "Not a measured TGOS Protected Gaming Mode boot: TGOS's deployment "
                     "pin does not apply.", "", req, {"applies": False, "counted": False})
    reference = deployments_for(wk)
    problems, finding = pcr11_reading(cmd, ctx, earlier, reference)
    problems = problems + (finding.problems if finding else [])
    evidence = {"applies": True, "counted": False, "reference": reference.label, "problems": problems,
                "words": finding.words if finding else [], "mode": finding.mode if finding else None,
                "cfs_sha256": finding.cfs_sha256 if finding else None, "matched": None}
    # For the reader only, they change no status (D-258): the check stands open for nothing but the missing mark (KI-314; a release cannot list
    # its own deployment either), or for nothing but that and files without fs-verity, which every first start of a new version has.
    others = [p for p in problems if p != UNPROVEN_INITRD]
    unlisted = len(others) == 1 and finding is not None and finding.unlisted
    evidence["only_unproven"] = len(others) < len(problems) and (not others or unlisted)
    evidence["only_unsealed"] = len(others) == 1 and finding is not None and finding.mode == "composefs"
    evidence["seal_coming"] = evidence["only_unsealed"] and ctx.mode == "local" and ctx.seal_coming is True
    if finding is not None and finding.ok and not problems:
        e = finding.entry
        evidence["matched"] = {"image": e.image, "releases": list(e.releases)}
        local = (" Read from this PC's own lists, which root can change, as every local check trusts root."
                 if ctx.mode == "local" else "")
        return Check("K-11", title, PASS, "measured",
                     f"Between enter-initrd and leave-initrd in PCR 11, the published initrd reported that it mounted the "
                     f"deployment {finding.cfs_sha256[:16]}... (SHA-256 of its .ostree.cfs) with fs-verity required; "
                     f"{reference.label} names it as {e.label}. Nothing after the boot checks that the running root is "
                     f"still that deployment.{local} Shown, not counted (D-121).", "", req, evidence)
    # What is open because of TGOS and not because of this PC is unknown and no failure (D-380): the missing mark, and on the PC itself that a
    # release cannot name its own deployment (the list is one of the files the digest covers), which only a verifier with a later list can judge.
    own = ctx.mode == "local" and unlisted
    evidence["only_unlisted"] = own and len(problems) == 1
    damaged = len(others) == 1 and finding is not None and finding.list_unreadable       # D-466: the list is what is wrong, not the PC
    evidence["list_unreadable"] = damaged
    status = UNKNOWN if own or damaged or (problems and not others) else FAIL
    detail = "; ".join(problems) + "."
    if own:
        detail += (" A release cannot list its own deployment, because the list is one of the files the digest covers: "
                   "a verifier with a later list can judge it.")
    return Check("K-11", title, status, "measured", detail + " Shown, not counted (D-121).",
                 "" if status == UNKNOWN else
                 "Nothing to do for the verdict: K-11 is not counted. A TGOS release that pins its deployment (D-115) "
                 "is needed first.", req, evidence)


NAMES_SHOWN, NAMES_IN_EVIDENCE = 12, 500        # K-14's names of changed settings: in the text, and in the evidence of a local result

LSM_REQUEST_ONLY = ("A measured lsm= proves the request only: the kernel enables bpf only if it was built with "
                    "CONFIG_BPF_LSM=y (lsm_order_parse() silently skips names that are not built in), and kernel build "
                    "options are not measured (threat-model R14).")
# What a remote pass that rests on the request says it cannot show. Where the initrd measured the state, it is not said (D-219).
NOT_PROVEN = {
    "K-5": " - the attester's report is not proof that this kernel was built with CONFIG_BPF_LSM. " + LSM_REQUEST_ONLY,
    "IO-1": (" Not proven by this: that the hardware IOMMU is active - only firmware that implements Microsoft's Kernel "
             "DMA Protection requirement logs that PCR 7 event, and only the record of TGOS's initrd (K-13) holds the IOMMU's state."),
}
STATE_NOT_IN_EFFECT = ("The measured command line asks for this state, and the kernel did not have it when TGOS's initrd "
                       "looked. No setting of yours does that: restart, and report it to TGOS if it stays.")


GUARD_MISSING = ("TGOS's initrd could not put its guard of the memory of games into the kernel. No setting of yours does that: "
                 "restart, and report it to TGOS if it stays.")


def posture_check(mb: MeasuredBoot | None, cmd: kcmd.KernelCmdline | None, wk: WellKnownKeys, ctx: EvalContext,
                  earlier: list[Check]) -> Check:
    """K-13 (TGOS-MB-4, D-180, E-377): on a measured TGOS Protected Gaming Mode boot, the security state that the
    published initrd read and measured into PCR 11 (posture.py): lockdown, the running security modules (the BPF LSM),
    enforced module signatures and the IOMMU's groups. States, where K-3, K-5 and IO-1 see what the command line asked
    for. The word proves something only on K-11's conditions (pcr11_reading()), with one difference: the initrd's own file must show
    that it records the state (`records_state`, D-331); whether the deployment is proven or listed does not matter.
    From word version 2 (E-471, D-216) an identity group that holds an AMD APU's GPU is exempted as IO-1 exempts it, on
    the measured line's amd_iommu=force_isolation and mem_encrypt= (posture.judge). K-13 itself is shown and NOT counted
    in the verdict (D-180); count_measured_state() counts what a word of version 2 says of the states that K-2 to K-5,
    IO-1 and IO-2 ask for (D-219)."""
    from .deployment import deployments_for
    from . import posture as ps
    from .posture import AFTER_LOCK, LOCK_MISSING, judge, parse
    title, req = "Security state measured by the initrd (shown, not counted)", "TGOS-MB-4"
    if mb is None or cmd is None or not cmd.protected:
        return Check("K-13", title, NA, "measured", "Not a measured TGOS Protected Gaming Mode boot: TGOS's initrd does "
                     "not measure its state.", "", req, {"applies": False, "counted": False})
    problems, finding = pcr11_reading(cmd, ctx, earlier, deployments_for(wk), state=True)
    evidence: dict = {"applies": True, "counted": False, "problems": problems, "word": None, "facts": None, "only_unproven": False}
    reason = finding.unpinned_reason if finding is not None and finding.mode == "unpinned" else None
    if finding is not None and not finding.sequence_ok:
        problems = problems + finding.problems
    elif not problems and reason in LOCK_MISSING and finding.posture is None:
        evidence["problems"] = [f"the initrd measured the deployment as unpinned ({reason})"]
        return Check("K-13", title, FAIL, "measured", f"The initrd measured the deployment as unpinned ({reason}): a "
                     "process still had or could get CAP_SYS_RAWIO (D-129), so it measured no security state, and a "
                     "process could change an IOMMU group's type. Shown, not counted (D-180).",
                     "Nothing to do for the verdict: K-13 is not counted. K-11 names the same word.", req, evidence)
    elif finding is not None and finding.posture is None:
        problems = problems + (
            [f"the initrd measured the deployment as unpinned ({reason}) before D-129's check, so it measured no "
             "security state"] if reason is not None and reason not in AFTER_LOCK else
            ["PCR 11 holds no posture word after enter-initrd: the initrd is older than E-377"])
    if problems:
        evidence["problems"], evidence["only_unproven"] = problems, problems == [NO_STATE_RECORD]      # D-258, as in K-11
        return Check("K-13", title, UNKNOWN, "measured", "; ".join(problems) + ". Shown, not counted (D-180).", "", req,
                     evidence)
    evidence["word"] = finding.posture
    p = parse(finding.posture)
    if p is None:
        evidence["problems"] = ["the posture word in PCR 11 is not one this verifier reads (tgos-posture:v1 to v3)"]
        return Check("K-13", title, UNKNOWN, "measured", evidence["problems"][0] + ". Shown, not counted (D-180).", "", req, evidence)
    f = judge(p, rawio_locked=reason is None or reason in AFTER_LOCK, force_isolation=kcmd.amd_force_isolation(cmd),
              mem_encrypt_requested=kcmd.mem_encrypt_requested(cmd))
    evidence["facts"] = f.facts
    closing = "Shown, not counted (D-180)."
    if p.version >= 2:                                 # version 1 names no device: no exemption of an AMD APU's GPU (D-216)
        evidence["requirements"] = {c: [FAIL, f.short[c]] if f.short.get(c) else [PASS, []] if f.shows(c)
                                    else [UNKNOWN, f.open.get(c, [])] for c in ps.STATE_CHECKS}
        if f.short.get("PM-2"):                        # D-345: only a missing guard says something about PM-2, which asks for more than it
            evidence["requirements"]["PM-2"] = [FAIL, f.short["PM-2"]]
        closing = "K-13 itself is shown, not counted (D-180); what it says of a state counts in K-2 to K-5, IO-1 and IO-2 (D-219)."
    groups = ", ".join(f"{n} {k}" for k, n in sorted((p.groups or {}).items())) or "none"
    ungrouped = ("?" if p.no_group is None else ", ".join(
        f"{n} of class {k}" + (f" ({ps.UNGROUPED_ACCEPTED[k]})" if k in ps.UNGROUPED_ACCEPTED else "")
        for k, n in sorted(p.no_group.items())) or "none")
    seen = (f"In PCR 11, before leave-initrd, the published initrd measured lockdown {p.lockdown}, security modules "
            f"{','.join(p.lsm) if p.lsm else '?'}, sig_enforce {p.sig_enforce}, kexec_load_disabled {p.kexec_load_disabled}, "
            f"{p.iommus if p.iommus is not None else '?'} IOMMU(s) with groups {groups if p.groups is not None else '?'}, "
            f"and PCI devices without a group: {ungrouped}")
    if p.version >= 2:
        identity = ("?" if p.identity is None else
                    "; ".join("+".join(d.text() for d in g) for g in p.identity) or "none")
        seen += (f"; kernel {p.kernel or '?'}, memory encryption flags {p.mem_encrypt}, identity groups' devices "
                 f"(vendor.class.bridge.iommu.removable.driver.drm): {identity}")
    if p.memory_guard is not None:
        seen += f"; the guard of the memory of programs {'in' if p.memory_guard else 'missing'}"
    if f.exempt:
        seen += ("; exempted as an AMD APU's GPU, which the AMD IOMMU driver puts into an identity domain itself (" +
                 ("Linux 7.4 and later, whatever amd_iommu=force_isolation says" if kcmd.amd_force_isolation(cmd) else
                  "a PASID-capable device without amd_iommu=force_isolation on the measured line") +
                 "; IO-1's exemption): " + ", ".join(f.exempt))
    if f.bad:
        return Check("K-13", title, FAIL, "measured", f"{seen}; " + "; ".join(f.bad) + ". " + closing,
                     "Nothing to do for K-13 itself: it is not counted. Compare with K-2 to K-5 and IO-1.", req, evidence)
    if f.unread:
        return Check("K-13", title, UNKNOWN, "measured", f"{seen}; the initrd could not read " + ", ".join(f.unread) +
                     ". " + closing, "", req, evidence)
    return Check("K-13", title, PASS, "measured", f"{seen}. These states hold for the rest of the start: lockdown only "
                 "rises, the security modules are fixed at boot, signatures stay enforced, kexec stays disabled, "
                 + ("the guard of the memory stays in, " if p.memory_guard else "") + "and "
                 "D-129's lock keeps every process from changing a group's type. A device that appears later is not "
                 "covered: its group gets the type the kernel and the IOMMU driver choose then. " + closing, "", req, evidence)


def settings_check(mb: MeasuredBoot | None, cmd: kcmd.KernelCmdline | None, wk: WellKnownKeys, ctx: EvalContext,
                   earlier: list[Check]) -> Check:
    """K-14 (TGOS-MB-5, D-335, E-650): on a measured TGOS Protected Gaming Mode boot, how many of the system's local settings (services
    and their drop-ins, device rules, libraries for every program and the rest of settings.KINDS) the published initrd found different
    from the ones the mounted deployment came with. The word proves something only where K-11's words do (pcr11_reading()). A change is
    a WARN, never a FAIL: the numbers do not say who made it or whether it is bad. PASS needs a deployment that a list names, because the
    comparison is with that deployment's own files (locally, one that only the release's own list cannot name will do, as in K-11).
    Shown and NOT counted in the verdict. evidence["kinds"] has each number, evidence["names"] the names, on the PC itself only."""
    from .deployment import deployments_for
    from . import settings as st
    title, req = "Local settings unchanged at the start (shown, not counted)", "TGOS-MB-5"
    if mb is None or cmd is None or not cmd.protected:
        return Check("K-14", title, NA, "measured", "Not a measured TGOS Protected Gaming Mode boot: TGOS's initrd does "
                     "not compare its settings.", "", req, {"applies": False, "counted": False})
    problems, finding = pcr11_reading(cmd, ctx, earlier, deployments_for(wk))
    evidence: dict = {"applies": True, "counted": False, "problems": problems, "word": None, "kinds": None, "names": None,
                      "only_unproven": False}
    kinds = None
    if finding is not None:
        evidence["word"] = finding.settings
        if not finding.sequence_ok:
            problems = problems + finding.problems
        elif finding.settings is None:
            problems = problems + ["PCR 11 holds no settings word after the posture word: the initrd is older than E-650, or it measured "
                                   "the deployment before it could compare the settings"]
        elif finding.settings == st.UNREADABLE:
            problems = problems + ["the initrd could not compare the settings (or it took too long)"]
        else:
            kinds = st.parse(finding.settings)
            if kinds is None:
                problems = problems + ["the settings word in PCR 11 is not one this verifier reads (tgos-settings:v1)"]
    evidence["problems"], evidence["only_unproven"] = problems, problems == [UNPROVEN_INITRD]          # D-258, as in K-11
    evidence["kinds"] = kinds
    closing = " Shown, not counted (D-335)."
    if problems:
        said = f" The word itself says: {st.in_words(st.changed(kinds)) or 'no change'}. Here nothing proves it." if kinds is not None else ""
        return Check("K-14", title, UNKNOWN, "measured", "; ".join(problems) + "." + said + closing, "", req, evidence)
    changes, unread = st.changed(kinds), [st.KINDS[k] for k, n in kinds.items() if n == st.UNREAD]
    seen = ("In PCR 11, before leave-initrd, the published initrd measured how the system's settings (/etc, and what a start reads in "
            "/var) differ from the ones this version came with: ")
    not_read = f" Not read: {', '.join(unread)}." if unread else ""
    if changes:
        listed = ctx.changed_settings if ctx.mode == "local" else None
        where = ""
        if listed is not None and st.fits(listed, kinds):
            evidence["names"] = [list(x) for x in listed[:NAMES_IN_EVIDENCE]]
            where = (" On this PC (root can change this list): " + ", ".join(f"{name} ({how})" for _, how, name in listed[:NAMES_SHOWN])
                     + (f" and {len(listed) - NAMES_SHOWN} more" if len(listed) > NAMES_SHOWN else "") + ".")
        elif listed is not None:
            where = " The list of names on this PC does not fit the measured numbers, so it is not shown."
        elif ctx.mode == "local":
            where = " The names are in /run/tgos-settings/changed, which only root can read."
        return Check("K-14", title, WARN, "measured", seen + st.in_words(changes) + "." + not_read + where +
                     " A change is not a fault: drivers, launchers and a game's own anti-cheat add services too. But the numbers do not say "
                     "who made it, and what a changed setting starts is not covered by any other check." + closing,
                     "Nothing to do for the verdict: K-14 is not counted. If you did not make these changes, look at the names (sudo tgos "
                     "status).", req, evidence)
    if unread:
        return Check("K-14", title, UNKNOWN, "measured", seen + "no difference in what it could read." + not_read + closing, "", req, evidence)
    if not (finding.ok or (ctx.mode == "local" and finding.unlisted) or (finding.list_unreadable and not finding.unlisted)):      # named, beside a damaged part
        return Check("K-14", title, UNKNOWN, "measured", seen + "none. But which version that is, is not shown (K-11: "
                     + "; ".join(finding.problems) + "), so its own settings are not known." + closing, "", req, evidence)
    return Check("K-14", title, PASS, "measured", seen + "none. Later changes show at the next protected start. Programs that a person's own "
                 "account starts are not covered." + closing, "", req, evidence)


# D-331: the states that count and that, without a record, only the PC's own report shows: check -> the fields of the record
# (posture.judge()'s facts) without which the record does not say that the state was there.
REPORTED_STATES = {"IO-1": ("iommus", "groups", "group_types_known", "group_types_locked", "no_group"), "K-5": ("lsm",)}


def count_measured_state(checks: list[Check], ctx: EvalContext) -> None:
    """The start's own record of the security state decides the checks that ask for it (posture.STATE_CHECKS: K-2 to K-5, IO-1 and
    IO-2), and a remote PC's bare report of it does not count (D-219, D-331). The record is what K-13 reads of a word of version 2 in
    PCR 11, and it decides only while K-10 and K-6 hold at the end (without them the verdict is not met anyway).

    - A record that contradicts a check fails it, whatever the attester reports (IO-2, whose own shortfall is a warning, warns).
    - A record that meets it takes the attester's report out of a remote pass, whose basis is then "measured".
    - Without a record, a remote pass that rests on the report (REPORTED_STATES) becomes unknown (D-331). The one exception is an
      initrd of an older release that records nothing, until the first day of its `report_refusal`.
    It never turns a failure, a warning or an unknown into a pass."""
    from .posture import NO_IOMMU
    by = {c.id: c for c in checks}
    k13, k10, k6 = by.get("K-13"), by.get("K-10"), by.get("K-6")
    if k13 is None or k10 is None or k10.status != PASS or k6 is None or k6.status not in (PASS, WARN):
        return
    record = k13.evidence.get("requirements", {})
    for name, (verdict, why) in record.items():
        c = by.get(name)
        if c is None:
            continue
        c.evidence["measured_state"] = {PASS: "shown", FAIL: "contradicted"}.get(verdict, "not shown")
        met = verdict == PASS and ctx.mode == "remote" and c.status == PASS
        if verdict == FAIL or met:
            c.detail = c.detail.replace(NOT_PROVEN.get(name, "\0"), "." if name == "K-5" else "")
            if "hardware_state_basis" in c.evidence:
                c.evidence["hardware_state_basis"] = "measured"
        if met:
            c.basis = "measured"
            c.detail += (" The published initrd measured this state into PCR 11 (K-13): the pass does not rest on the "
                         "attester's report.")
            if name == "IO-1":
                c.detail += (" It holds for the devices that were there when the initrd looked: one that appears later (behind "
                             "Thunderbolt or USB4, or an Intel VMD whose driver loads later) is only in the attester's report.")
        elif verdict == FAIL:
            c.detail += f" [measured by the initrd, K-13] {'; '.join(why)}."
            if name == "IO-1" and c.evidence.get("handheld"):          # exempted whatever is reported (review RS476-2)
                if c.status == PASS:
                    c.status, c.detail = NA, "Handheld exemption applied (Epic exempts handhelds from the IOMMU rule): " + c.detail
                continue
            if c.status in (PASS, UNKNOWN) or name == "PM-2" and c.status == NA:       # n/a: the attester reported nothing of it
                c.status = WARN if name == "IO-2" else FAIL
                c.remediation = (REMEDIATION["bpf"] if name == "K-5" else GUARD_MISSING if name == "PM-2" else
                                 REMEDIATION["iommu_fw"] if NO_IOMMU in why else STATE_NOT_IN_EFFECT)
            c.basis = "measured"
    matched = k10.evidence.get("matched") or {}
    records = matched.get("records_state") is True or matched.get("pins_deployment") is True
    old = refusal.parse_refusal(matched.get("report_refusal"))
    facts = (k13.evidence.get("facts") or {}) if record else {}
    for name, fields in REPORTED_STATES.items():
        c = by.get(name)
        if c is None or c.status != PASS or c.basis != "measured+attester-reported":          # the basis of a remote pass alone
            continue
        why = "; ".join(record.get(name, ("", []))[1])
        if not any(facts.get(k) is None or facts.get(k) is False for k in fields):     # an open point beside the state (D-219): the pass stays, and says it
            c.detail = c.detail.replace(NOT_PROVEN[name], "") + f" The published initrd's record of this start (K-13) leaves open: {why}. There the pass rests on the attester's report."
            continue
        if old is not None and not old.in_force(ctx.day()):
            c.detail += (f" From {old.first_day} on this report alone no longer counts, and the verdict is then not met (D-331): the "
                         f"initrd of this release records no such state, {old.why_then}, and its initrd does. Update before that day.")
            continue
        problems = k13.evidence.get("problems", [])
        c.status, c.evidence["measured_state"] = UNKNOWN, "no record"
        c.remediation = REMEDIATION["no_import_word" if IMPORTS_UNITS in problems else "no_record"]
        c.detail = c.detail.replace(NOT_PROVEN[name] if record else "", "") + " Not counted (D-331): this is the PC's own report, and the TPM's proof does not hold it. " + (
            f"The initrd of this release writes the state into PCR 11, and its record does not show it: {why}." if record else
            "The initrd of this release writes the state into PCR 11, and no such record could be read: "
            + "; ".join(problems) + "." if records else
            "The published initrd that this PC started with records no such state" +
            (f"; since {old.first_day} that is no longer accepted: {old.why_then}." if old is not None else "."))


MAX_SHOWN_K12 = 20


def kernel_modules_check(mb: MeasuredBoot | None, cmd: kcmd.KernelCmdline | None, wk: WellKnownKeys, ctx: EvalContext,
                         earlier: list[Check]) -> Check:
    """K-12 (D-133, E-374): on a measured TGOS Protected Gaming Mode boot, whether the kernel modules that IMA recorded
    in PCR 10 are modules a TGOS release published for the kernel that K-10 matched (kernelmodules.judge() for the rule).
    n/a on every other boot, as K-10 is. Shown and NOT counted in the verdict (D-133): it has not run on a real PC, and
    a module loaded from memory is recorded only when the start measures critical data. `earlier` are the checks
    evaluate() made before it (K-10 is read by id)."""
    from ..eventlog import ima as imamod
    from .kernelmodules import ima_words, judge, kernel_modules_for
    title, req = "Kernel modules are a release's own (shown, not counted)", "TGOS-IMA-1"
    if mb is None or cmd is None or not cmd.protected:
        return Check("K-12", title, NA, "measured", "Not a measured TGOS Protected Gaming Mode boot: TGOS's list of "
                     "kernel modules does not apply.", "", req, {"applies": False, "counted": False})
    reference = kernel_modules_for(wk)
    k10 = next((c for c in earlier if c.id == "K-10"), None)
    matched = (k10.evidence.get("matched") or {}) if k10 is not None and k10.status == PASS else None
    kver = matched.get("kernel_version") if matched else None
    evidence: dict = {"applies": True, "counted": False, "reference": reference.label, "kernel_version": kver,
                      "skipped": reference.skipped[:MAX_SHOWN_K12], "problems": []}
    problems: list[str] = evidence["problems"]
    kernel, withdrawn = reference.for_kernel(kver) if isinstance(kver, str) else (None, "")
    if not isinstance(kver, str):
        problems.append("K-10 does not pass, so nothing shows that the kernel is a published release's, and there is no list to "
                        "compare its modules with")
    elif kernel is None:
        problems.append(f"{reference.label} has no list for the kernel {kver}")
    if reference.skipped:
        # a skipped entry may have carried a withdrawal (review RK12-3): nothing is judged against a partial list
        problems.append(f"the module lists hold {len(reference.skipped)} part(s) this verifier could not read "
                        f"({'; '.join(reference.skipped[:2])}), which may withdraw a kernel's list")
    if not mb.secure_boot:
        # Without Secure Boot the kernel loads no IMA architecture policy, so no rule records module files (review RV75-1)
        problems.append("the firmware did not measure Secure Boot as on, and the kernel records module files only under "
                        "Secure Boot (its IMA architecture policy)")
    if not ctx.ima_entries or ctx.boot_seal != imamod.SEAL_OK:
        problems.append("the IMA measurement list is not bound to the TPM with an intact boot_aggregate seal" +
                        (f": {ctx.boot_seal_detail}" if ctx.boot_seal_detail else ""))
    local = (" Read from this PC's own lists, which root can change, as every local check trusts root."
             if ctx.mode == "local" else "")
    if problems:
        return Check("K-12", title, UNKNOWN, "measured", "; ".join(problems) + "." + local + " Shown, not counted "
                     "(D-133).", "", req, evidence)
    f = judge(ctx.ima_entries, kernel)
    words = ima_words(cmd)
    # With an IMA word on the measured line the kernel's rules are not its own from the start: no unknown entry is firm.
    firm = 0 if words else f.unknown_firm
    firm_withdrawn = 0 if words else f.withdrawn_firm           # D-134: the same rule for a withdrawn module
    opened = ([f"the measured command line sets what IMA measures ({', '.join(words)}): which files leave an entry "
               "may differ from the kernel's own policy"] if words else []) + f.open
    evidence.update({"list": kernel.label, "judged": f.judged, "files_known": f.files_known,
                     "buffers_known": f.buffers_known, "unknown": f.unknown, "unknown_count": f.unknown_count,
                     "unknown_firm": firm, "critical_data": f.critical_data, "kernel_version_seen": f.kernel_version_seen,
                     "other_buffers": f.other_buffers, "open": opened, "open_count": f.open_count + bool(words),
                     "ima_words": words, "wrong": f.wrong, "withdrawn_modules": f.withdrawn,
                     "withdrawn_count": f.withdrawn_count, "withdrawn_firm": firm_withdrawn})
    counts = (f"Of the {f.judged} IMA entries after boot_aggregate that the TPM binds, {f.files_known} are module "
              f"files and {f.buffers_known} modules loaded from memory that TGOS published for {kver}" +
              (" and has not withdrawn" if f.withdrawn_count else ""))
    n_open = f.open_count + bool(words)
    open_text = "; ".join(opened[:3]) + (f"; and {n_open - 3} more" if n_open > 3 else "")

    # The firm entries come first in each list, so the first n of them are the ones counted (review RW76-3).
    def unknown_text(n: int, which: str) -> str:
        first = ", ".join(f"entry {u['index']} {u['name']!r} {u['sha256'][:16]}..." for u in f.unknown[:min(3, n)])
        return (f"{n} measured {'entry is' if n == 1 else 'entries are'} none of the modules TGOS published for "
                f"{kver}{which} ({first}{', ...' if n > 3 else ''})")

    def withdrawn_text(n: int, which: str, skip: int = 0) -> str:
        """The n withdrawn entries after the first `skip` (those already named)."""
        first = "; ".join(f"entry {w['index']} {w['module']!r}: {w['reason']}" for w in f.withdrawn[skip:skip + min(3, n)])
        return (f"{n} measured {'entry is a module' if n == 1 else 'entries are modules'} that TGOS withdrew for {kver} "
                f"after publishing {'it' if n == 1 else 'them'}{which} ({first or 'not listed'}{'; ...' if n > 3 else ''})")

    if withdrawn or f.wrong or firm or firm_withdrawn:
        why = ([f"the list for {kver} is withdrawn: {withdrawn}"] if withdrawn else []) + f.wrong
        if firm_withdrawn:
            why.append(withdrawn_text(firm_withdrawn, ", read for loading under the kernel's own IMA rules"))
        if firm:
            why.append(unknown_text(firm, " under the kernel's own IMA rules"))
        if f.withdrawn_count > firm_withdrawn:          # also named when the check fails for another reason (RW76-4)
            why.append(withdrawn_text(f.withdrawn_count - firm_withdrawn, ", after the first entry that leaves the result "
                                      "open" if not words else ", with an IMA word on the measured line",
                                      skip=firm_withdrawn))
        return Check("K-12", title, FAIL, "measured", f"{counts}; " + "; ".join(why) + "." + local +
                     " Shown, not counted (D-133).",
                     "Nothing to do for the verdict: K-12 is not counted. An unlisted entry is a module that is not "
                     "the release's (for example one built on this PC) or a module of a release whose list this "
                     "verifier lacks." + (" A withdrawn module is one of a release's own that has a known flaw (the "
                     "reason says which): update to a release that replaces it, or keep user space from loading it "
                     "(D-134)." if f.withdrawn_count else ""), req, evidence)
    if n_open:
        extra = f"; {unknown_text(f.unknown_count, ', after the first of these')}" if f.unknown_count else ""
        if f.withdrawn_count:
            extra += f"; {withdrawn_text(f.withdrawn_count, ', after the first of these')}"
        return Check("K-12", title, UNKNOWN, "measured", f"{counts}; {open_text}{extra}." + local +
                     " Shown, not counted (D-133).", "", req, evidence)
    if not f.files_known:
        # A start whose kernel did not run its module rule (shim's validation off: the kernel then sees Secure Boot as off)
        # records no module file at all; an empty or critical-data-only list shows nothing about modules (review RV75-1).
        return Check("K-12", title, UNKNOWN, "measured", f"{counts}: IMA recorded no module file, so the kernel's rule "
                     "that records them was not in force and nothing shows which modules were loaded." + local +
                     " Shown, not counted (D-133).", "", req, evidence)
    if not f.critical_data:
        return Check("K-12", title, WARN, "measured", f"{counts}, and no entry is of another module. This start did not "
                     "measure critical data (its entry 1 is not the kernel's version), so a module loaded from memory "
                     "(init_module) left no entry: only modules loaded from files are covered." + local +
                     " Shown, not counted (D-133).",
                     "Nothing to do for the verdict: K-12 is not counted. A start with ima_policy=critical_data on its "
                     "command line also records modules loaded from memory (D-133).", req, evidence)
    return Check("K-12", title, PASS, "measured", f"{counts}, and no entry is of another module. The start measured "
                 "critical data (entry 1 is the kernel's version), so modules loaded from memory left entries too, under "
                 "the kernel's own IMA rules. An entry means a module was read for loading; a module loaded before IMA "
                 "started is not recorded, and nor is one loaded after a signed IMA policy replaced those rules without "
                 "recording itself (D-133)." + local + " Shown, not counted (D-133).", "", req, evidence)


CALM = ("only_unproven", "only_unlisted", "seal_coming", "overdue", "list_unreadable")          # evidence that lets the dashboard say a row calmly (dashboard/plain.py, D-258, D-380, D-381, D-383)


def take_back(checks, why: str) -> None:
    """The record that these rows were read from proves nothing, because of `why`: what they passed, warned about or left out is unknown. No row keeps the words that say
    it is open for a harmless reason only: here it is open for `why` too. A row that failed keeps its status and its text."""
    for c in checks:
        calm = [k for k in CALM if k in c.evidence]
        if c.status in (PASS, WARN, NA) or (c.status == UNKNOWN and calm):
            c.status = UNKNOWN
            c.detail = f"UNVERIFIED: {why}. " + c.detail
        for k in calm:
            del c.evidence[k]


def evaluate(mb: MeasuredBoot | None, rt: RuntimeState | None, wk: WellKnownKeys, ctx: EvalContext) -> list[Check]:
    rt = rt or RuntimeState()
    checks: list[Check] = []
    cmd = _cmd(mb)
    add = checks.append
    # D-355: known to be a virtual machine, by the attester's word (which may only take away) or by the bound start-up log
    vm = virtual.find(mb, rt, bool(ctx.log_bound) and ctx.boot_seal == "ok")

    # --- TPM -----------------------------------------------------------------------------------------------------
    if ctx.mode == "remote":
        if ctx.ek_ok and ctx.ak_bound and ctx.quote_ok:
            physical = ctx.tpm_trust == "physical"
            handed = bool(vm) and not vm.container
            st = PASS if physical and not handed else WARN
            anchor = "physical" if physical else f"{str(ctx.tpm_trust).upper()} (not physical)"
            # D-355: a real chip that a virtual machine uses signs what that machine started, not what the PC around it did
            detail = f"EK certificate chains to a {anchor} trust anchor; the TPM opened the credential for this AK; quote verified. {ctx.tpm_detail}".strip()
            if physical and handed:
                detail = detail.rstrip(".") + (". The chip is a real one, but there are signs that a virtual machine used it (VIRT-1). Then the quote is "
                                               "about that machine and not about the PC the chip is in.")
            add(Check("TPM-1", "TPM 2.0 present and genuine", st, "tpm", detail,
                      "" if st == PASS else "Repeat on a PC that is no virtual machine." if physical else
                      "VIRTUAL TPM: validates the software path only. Repeat on physical hardware.", "EAC-2"))
        else:
            # Review FF3-2: 'enable the TPM' is wrong for a TPM that answered - AK bound and quote verified - whose EK
            # certificate chain this verifier could not complete (e.g. Intel's first On-Die CA generation).
            tpm_works = bool(ctx.ak_bound and ctx.quote_ok and not ctx.ek_ok)
            remedy = (REMEDIATION["ek_mismatch"] if tpm_works and "does not match" in (ctx.tpm_detail or "") else
                      REMEDIATION["ek_chain"] if tpm_works else
                      REMEDIATION[f"key_proof_{ctx.key_proof}"] if ctx.quote_ok and ctx.key_proof in ("missing", "failed") else REMEDIATION["tpm"])
            add(Check("TPM-1", "TPM 2.0 present and genuine", FAIL, "tpm",
                      f"EK chain ok={ctx.ek_ok}, AK bound={ctx.ak_bound}, quote ok={ctx.quote_ok}. {ctx.tpm_detail}".strip(),
                      remedy, "EAC-2"))
    else:
        ok = rt.tpm_present and rt.tpm_version == 2
        st = (WARN if vm else PASS) if ok else FAIL  # a VM's TPM is not this PC's: never a full local pass (agent-4)
        add(Check("TPM-1", "TPM 2.0 present", st, "runtime",
                  f"/dev/tpm0 present={rt.tpm_present}, TPM major version={rt.tpm_version}"
                  + ("; the firmware names a TPM 2.0 (ACPI table TPM2), but Linux has none that programs can use" if rt.tpm_silent else "")
                  + ("; there are signs of a virtual machine (VIRT-1), whose TPM is emulated or handed on to it" if vm else "")
                  + ". Genuineness is only established by remote attestation (EK certificate).",
                  "" if st == PASS else ("Virtual TPM or virtual machine: validates the software path only." if ok else
                                             REMEDIATION["tpm_silent" if rt.tpm_silent else "tpm"]), "EAC-2"))

    # --- Measured boot ---------------------------------------------------------------------------------------------
    if mb is None:  # no log, or one the parser rejected (review eventlog-2): say why
        add(Check("MB-1", "Measured boot log bound to TPM", FAIL, "measured",
                  f"No usable TCG event log: {ctx.log_detail}" if ctx.log_detail and not ctx.log_bound else
                  "No TCG event log available.", _log_remedy(ctx.log_detail or "", False), "EAC-4"))
    else:
        if gap_excused(mb, ctx):
            from .measured import POLICY_PCRS
            add(Check("MB-1", "Measured boot log bound to TPM", FAIL, "measured",
                      (ctx.log_detail + " " if ctx.log_detail else "") +
                      f"The log does not replay PCR {sorted(ctx.log_gap)}. Every PCR the policy reads "
                      f"({', '.join(map(str, POLICY_PCRS))}) replays, and IMA's boot_aggregate equals the TPM's own "
                      "PCR 0-9, so PCR 0-9 did not change after the kernel started: the difference was made before. "
                      "The most likely cause is a firmware that leaves measurements out of its log (review HW-1)"
                      + ("; this log came from the attester, so who left them out cannot be shown" if ctx.mode == "remote"
                         else "") +
                      ". The other checks are judged on the PCRs that replay; MB-2 and K-1 stay unverified, because "
                      "an error event in the PCRs that do not replay cannot be excluded. MB-1 still fails, because "
                      "Epic's requirement asks for a log that replays against the TPM (D-107).",
                      REMEDIATION["log_gap"], "EAC-4", {"log_gap": sorted(ctx.log_gap)}))
        else:
            add(Check("MB-1", "Measured boot log bound to TPM", PASS if ctx.log_bound else FAIL, "measured",
                      ctx.log_detail or ("Event log replay equals the TPM PCR values." if ctx.log_bound else "Event log replay does NOT match TPM PCRs (log forged, truncated, or PCRs extended out of band)."),
                      "" if ctx.log_bound else _log_remedy(ctx.log_detail or "Event log replay mismatch", True), "EAC-4"))
        problems = []
        # Review FF3-9: the remediation follows the first failing problem that has a specific answer, in the order the
        # problems are listed: measured.boot_problem_remediation() for strings measured.py produced (boot path,
        # anomalies, IMA seal parameters), this module's texts for the command line, else a generic one.
        queue: list[tuple[str, str]] = []
        if len(mb.boot_apps) < 2:
            problems.append("fewer than two boot applications measured in PCR 4")
        if mb.secure_boot is None:
            problems.append("SecureBoot variable not measured in PCR 7")
        if mb.bootloader == "unknown":
            problems.append("no boot-loader measurements of the kernel command line (PCR 8) or UKI (PCR 11)")
        if mb.unbound_events:
            problems.append(f"event data contradicts digests: {', '.join(mb.unbound_events[:5])}")
            queue += [("boot", e) for e in mb.unbound_events]
        if mb.separator_errors:
            problems.append(f"measurement error separators in PCR {sorted(set(mb.separator_errors))}")
        if mb.anomalies:
            problems.append("event-log structure shows post-boot PCR extension or an ambiguous boot: "
                            + "; ".join(measured.named(mb.anomalies, "anomalies", limit=4)))
            queue += [("anomaly", a) for a in mb.anomalies]
        cmdline_problems = kcmd.integrity_problems(mb.kernel_cmdline)  # policy-1/6: malformed, bootconfig, unclean line
        problems += cmdline_problems
        queue += [("cmdline", p) for p in cmdline_problems]
        # Round 3 (tester residual "IMA never extended PCR 10"): anchors that hold without the IMA seal. A GRUB kernel
        # load in PCR 8 must be backed by the TPM-bound PCR 4 path shim -> allowlisted GRUB -> one kernel (and by GRUB's
        # PCR 9 file measurements: labels only), and the measured line must not keep IMA from extending PCR 10.
        from .measured import grub_allowlist_for, ima_seal_params, tgos_boot_path
        boot_path = tgos_boot_path(mb, wk.shims, grub_allowlist_for(wk))
        if mb.bootloader == "grub" and not boot_path.ok:
            # Review FF3-6: a neutral prefix - the problems that follow say what happened (applications before shim,
            # MokManager, an unlisted GRUB after a rollback, post-boot extension...); the prefix must not frame them.
            problems.append("the boot path is not the one TGOS accepts for PCR 8's GRUB kernel load (shim -> [a listed "
                            "MokManager] -> an allowlisted GRUB -> one kernel): "
                            + "; ".join(measured.named(boot_path.problems + boot_path.consistency, "problems", limit=3)))
            queue += [("boot", p) for p in boot_path.problems + boot_path.consistency]
        seal_params = ima_seal_params(mb.kernel_cmdline)
        if seal_params.disables:
            problems.append("the measured kernel command line keeps IMA from extending PCR 10 at boot, so an IMA "
                            "boot_aggregate seal could be fabricated after boot: " + "; ".join(seal_params.disables[:3]))
            queue += [("seal", p) for p in seal_params.disables]
        if mb.kernel_cmdline is not None and mb.kernel_cmdline.protected:
            problems += [f"protected boot command line not clean: {p}" for p in seal_params.weakens + seal_params.protected_only]
            queue += [("seal", p) for p in seal_params.weakens + seal_params.protected_only]
        unsealed = ctx.boot_seal in ("mismatch", "missing")  # review eventlog-1/policy-2
        if unsealed:
            problems.append(f"IMA boot_aggregate seal {ctx.boot_seal} - post-boot PCR extension or substituted log "
                            f"cannot be excluded: {ctx.boot_seal_detail or 'PCRs 0-9 at kernel start are unproven'}")
            queue.append(("unsealed", ""))
        tamper = REMEDIATION["tamper"] + (IMA_NEEDED if ctx.boot_seal == "missing" else "")

        def remedy_for(kind: str, raw: str) -> str | None:
            if kind in ("boot", "anomaly", "seal"):
                specific = _boot_remediation(raw, ctx.mode)
                if specific:
                    return specific
            if kind in ("anomaly", "unsealed"):
                return tamper
            if kind == "seal":
                return _kargs_delete([_first_token(raw)]) if _first_token(raw) else None
            return _cmdline_remediation(raw) if kind == "cmdline" else None

        mb2_remedy = (next((r for r in (remedy_for(k, raw) for k, raw in queue) if r), REMEDIATION["measured"])
                      if problems else "")
        sealed = {"ok": " IMA boot_aggregate seal verified: PCRs 0-9 were not extended after the kernel started.",
                  "no-ima-evidence": " No IMA boot_aggregate seal: post-boot PCR extension cannot be excluded."}
        path_summary = _boot_path_summary(boot_path) if boot_path.ok else ""      # review P-MM
        path_note = f" Boot path: {path_summary}." if path_summary else ""
        add(Check("MB-2", "Boot chain measurements present and consistent", PASS if not problems else FAIL, "measured",
                  "; ".join(problems) or (f"{len(mb.boot_apps)} boot applications measured; boot loader: {mb.bootloader}."
                                          + path_note + sealed.get(ctx.boot_seal or "", "")),
                  mb2_remedy,
                  "EAC-4", {"boot_apps": [measured.cut(a.path) for a in mb.boot_apps[:measured.LISTED_NAMED]],
                            "boot_apps_total": len(mb.boot_apps),          # KI-112: the first LISTED_NAMED paths, cut
                            "bootloader": mb.bootloader, "anomalies": measured.named(mb.anomalies, "anomalies"),
                            "boot_seal": ctx.boot_seal,
                            "boot_path": {"grub": boot_path.grub.label if boot_path.grub else None,
                                          "kernel_pcr4_event": boot_path.kernel.index if boot_path.kernel else None,
                                          "problems": measured.named(boot_path.problems, "problems"),
                                          "pcr9_consistency (event labels, not digest-bound)":
                                              measured.named(boot_path.consistency, "labels")},
                            "ima_seal_parameters": seal_params.all()}))

    # --- Secure Boot ---------------------------------------------------------------------------------------------
    if mb is not None and mb.secure_boot is not None:
        ok = mb.secure_boot and mb.pk_present and mb.kek_present and mb.db_present
        # E-235, D-117: a known test platform key (PKfail) is a WARN, never a FAIL: whatever its holder enrolls shows in
        # the authorities of the boot that uses it (SB-2, K-1), and a revoked program fails K-1 whatever dbx holds (D-078).
        st = (WARN if mb.pk_test_key else PASS) if ok else FAIL
        pk_note = (f" The platform key is a known test key (PKfail): {mb.pk_test_key}." if mb.pk_test_key else
                   f" The platform key was not checked for a test key: {mb.pk_unread}." if mb.pk_unread else "")
        add(Check("SB-1", "UEFI Secure Boot enabled", st, "measured",
                  f"SecureBoot={int(bool(mb.secure_boot))}, PK={'set' if mb.pk_present else 'empty'}, KEK={'set' if mb.kek_present else 'empty'}, db={'set' if mb.db_present else 'empty'}, dbx={'set' if mb.dbx_present else 'empty'} (PCR 7)." +
                  (f" Runtime efivar SecureBoot={rt.secure_boot_efivar}." if rt.secure_boot_efivar is not None else "") + pk_note,
                  {PASS: "", WARN: REMEDIATION["pk_test_key"]}.get(st, REMEDIATION["secureboot"]), "EAC-3",
                  {"platform_key": {"test_key": mb.pk_test_key, "not_read": mb.pk_unread}}
                  if (mb.pk_test_key or mb.pk_unread) else {}))
    else:
        st = PASS if rt.secure_boot_efivar == 1 and rt.setup_mode_efivar == 0 else FAIL
        add(Check("SB-1", "UEFI Secure Boot enabled", st, "runtime",
                  f"efivar SecureBoot={rt.secure_boot_efivar}, SetupMode={rt.setup_mode_efivar} (not measured).",
                  "" if st == PASS else REMEDIATION["secureboot"], "EAC-3"))

    certs = [a for a in (mb.authorities if mb else []) if a.is_certificate]
    # A CA whose only role is option-ROM/driver signing (Microsoft Option ROM UEFI CA 2023) verified a device's option
    # ROM, never the Linux boot path: SB-2 names it with a WARN and K-1 ignores it (policy-9). Identity decides, not log
    # position: neither PCR 4 order nor the PCR 7 separator separates option ROMs from boot applications.
    option_rom = [a for a in certs if wk.is_option_rom_only(a.spki_sha256)]
    boot_certs = [a for a in certs if not wk.is_option_rom_only(a.spki_sha256)]
    if mb is not None:
        # Fail closed: an authority that is not a recognizable certificate (unparseable payload, or a db image hash)
        # cannot be "a well-known key", so it can never be silently ignored. Unknown certificates fail too: the log
        # cannot prove they did not verify the boot path.
        non_cert = [a for a in mb.authorities if a.kind not in ("x509", "sbat")]
        unknown = [a for a in boot_certs if not wk.is_well_known(a.spki_sha256)]
        vendor_leaf = [a for a in unknown if wk.is_shim_vendor_db(a.spki_sha256)]
        names = [f"{a.variable}: {(wk.match(a.spki_sha256).name if wk.match(a.spki_sha256) else a.subject)}"
                 + (" (option-ROM signing CA)" if a in option_rom else "") for a in certs]
        names += [f"{a.variable}: {a.subject or 'unparseable authority (' + str(len(a.raw_data)) + ' bytes)'}" for a in non_cert]
        # Review FF3-8: SPDM device authorities (TCG PFP 1.06, 'devdb') verified a device, not the boot chain - never a
        # boot authority and never a failure, but disclosed like option-ROM authorities (WARN).
        device_warn = _device_authority_warning(mb, wk)
        st = (FAIL if (unknown or non_cert or not boot_certs or mb.pcr7_unexplained)
              else (WARN if option_rom or device_warn else PASS))
        detail = (("Authorities used (PCR 7): " + "; ".join(measured.named(names, "authorities")))      # KI-112 review RB112-1
                  if (certs or non_cert) else "No certificate authorities measured in PCR 7.")
        if certs and not boot_certs:
            detail += ". No boot-path authority: only option-ROM authorities are logged."
        if mb.pcr7_unexplained:
            detail += (f". PCR 7 events the policy cannot evaluate ({', '.join(mb.pcr7_unexplained[:4])}): an authority "
                       "may be hidden behind a relabeled event type.")
        if vendor_leaf:
            detail += (". A certificate built into a shim's vendor_db verified part of the boot chain; such leaves are "
                       "recognized in MokListRT but are never accepted as boot authorities.")
        if option_rom and st == WARN:
            detail += (". Option-ROM authorities verified a device option ROM (e.g. a GPU GOP driver), not the boot chain, "
                       "and are not counted; Epic has not said whether it accepts them (research/R1, open question 8).")
        if device_warn:
            detail += (" " if detail.endswith(".") else ". ") + device_warn
        concerns = [w for w, on in (("a device option ROM", bool(option_rom)),
                                    ("a device's SPDM authentication", bool(device_warn))) if on]
        add(Check("SB-2", "Boot chain verified only by well-known keys", st, "measured", detail,
                  "" if st == PASS else ("No action needed for the boot chain; the warning concerns "
                                         + " and ".join(concerns) + "." if st == WARN else
                                         "Boot only components signed by well-known keys (see Epic's list); custom-signed boot paths are fine for the general boot entry but not for protected play."),
                  "EAC-3", {"unknown": measured.named([a.subject for a in unknown] + [a.subject or a.variable for a in non_cert],
                                                      "authorities"),
                            "option_rom": measured.named([a.subject for a in option_rom], "authorities"),
                            "authorities_total": len(certs) + len(non_cert),
                            "spdm_device_authorities": measured.named(
                                [str(getattr(a, "subject", "") or getattr(a, "kind", "") or a)
                                 for a in (getattr(mb, "device_authorities", None) or [])], "authorities")}))

    first_app = mb.boot_apps[0] if mb is not None and mb.boot_apps else None
    first_shim = wk.shims.match(first_app.sha256) if first_app else None
    if mb is not None:
        shim_in_chain = (first_shim is not None
                         or any(a.variable in ("MokListRT", "MokList", "Shim", "vendor_db") for a in mb.authorities)
                         or any("shim" in a.path.lower() for a in mb.boot_apps))
        if not mb.mok_event_digests and shim_in_chain:
            # shim always measures its MOK lists; their absence with shim in the chain means stripped events (tpm-3)
            add(Check("SB-3", "All enrolled MOKs are well-known", FAIL, "measured",
                      "shim verified part of the boot chain but no PCR 14 MOK measurements are present.", REMEDIATION["mok_unread"], "EAC-1/EAC-3"))
        elif not mb.mok_event_digests:
            add(Check("SB-3", "All enrolled MOKs are well-known", NA, "measured", "No shim MOK measurements (boot path without shim)."))
        else:
            binding = ctx.mok_binding.get("MokList", "missing")
            raw = ctx.mok_variables.get("MokListRT")
            if binding != "bound" or raw is None:
                add(Check("SB-3", "All enrolled MOKs are well-known", FAIL, "measured",
                          f"MokListRT contents not bound to the PCR 14 measurement (status: {binding}).", REMEDIATION["mok_unread"], "EAC-1/EAC-3"))
            else:
                try:
                    moks = mok_certificates(raw)
                except uefi.UEFIParseError as exc:
                    # Audit SB-3 and LOG-1: a bound list that the parser refuses (trailing bytes, a bad header, more
                    # entries than TGOS reads) cannot show that its entries are well-known: FAIL with the reason.
                    moks = None
                    too_long = isinstance(exc, uefi.SignatureListTooLong) and exc.entries is not None
                    what = (f"{exc.entries} entries in MokListRT (bound to PCR 14): more than the "
                            f"{uefi.MAX_SIGNATURE_ENTRIES} that TGOS reads" if too_long else
                            f"MokListRT is bound to PCR 14 but cannot be read as EFI_SIGNATURE_LISTs: {exc}")
                    add(Check("SB-3", "All enrolled MOKs are well-known", FAIL, "measured",
                              what + ". Its entries cannot be judged, so they are not shown to be well-known.",
                              REMEDIATION["mok" if too_long else "mok_unread"], "EAC-1/EAC-3", {"unreadable": str(exc)}))
                if moks is not None:
                    # shim mirrors its built-in vendor_db/vendor_cert into MokListRT (mok.c: an ESL vendor_db is used
                    # "wholesale"), so those entries are not user-enrolled MOKs (policy-7). A leaf with role
                    # shim-vendor-db is accepted here only when the shim that ran, the first PCR 4 application, carries
                    # it (audit SB-4): any other copy was enrolled as a MOK. SB-2/K-1 never count such leaves.
                    leaves = [a for a in moks if a.is_certificate and not wk.is_well_known(a.spki_sha256)
                              and wk.is_shim_vendor_db(a.spki_sha256)]
                    vendor_db = [a for a in leaves if first_shim is not None and first_shim.carries(a.spki_sha256)]
                    accepted, foreign = {id(a) for a in vendor_db}, {id(a) for a in leaves} - {id(a) for a in vendor_db}
                    why = ("a vendor_db entry of a shim build, but the first boot application is not an allowlisted "
                           "shim, so nothing shows that the shim that ran carries it" if first_shim is None else
                           f"a vendor_db entry of a shim build, but data/reference/shim-allowlist.json records no vendor "
                           f"certificates for the {first_shim.label} shim that ran, so nothing shows that it carries it"
                           if not first_shim.vendor_spki else
                           f"a vendor_db entry of another shim build: the {first_shim.label} shim that ran does not carry "
                           "it, so it was enrolled as a MOK")
                    bad = [a for a in moks if not a.is_certificate
                           or not (wk.is_well_known(a.spki_sha256) or id(a) in accepted)]

                    def named(a) -> str:
                        k = wk.match(a.spki_sha256) if a.is_certificate else None
                        return ((k.name if k else (a.subject or a.variable))
                                + (" (shim built-in vendor_db entry, not a boot authority)" if id(a) in accepted else
                                   f" ({why})" if id(a) in foreign else ""))
                    listing = "; ".join(named(a) for a in moks[:SB3_LISTED]) + (
                        f"; and {len(moks) - SB3_LISTED} more" if len(moks) > SB3_LISTED else "")
                    add(Check("SB-3", "All enrolled MOKs are well-known", FAIL if bad else PASS, "measured",
                              f"{len(moks)} entries in MokListRT (bound to PCR 14): {listing}",
                              REMEDIATION["mok"] if bad else "", "EAC-1/EAC-3",
                              {"not_well_known": [a.subject or a.variable for a in bad[:SB3_LISTED]],
                               "not_well_known_count": len(bad),
                               "shim_vendor_db": [a.subject for a in vendor_db[:SB3_LISTED]]}))
        level = _sbat_date(mb.sbat_level)
        if mb.sbat_level:
            st = PASS if level >= ctx.minimum_sbat else WARN
            add(Check("SB-4", "SBAT revocation level current", st, "measured",
                      f"SbatLevel {mb.sbat_level.splitlines()[0] if mb.sbat_level else ''} (minimum {ctx.minimum_sbat}).",
                      "" if st == PASS else REMEDIATION["sbat"], "TGOS-SB-4"))
        add(grub_fixes_check(mb, boot_path, ctx.day()))
        add(kernelfixes.kernel_fixes_check(mb, boot_path, wk, ctx.day()))

    # --- Kernel ------------------------------------------------------------------------------------------------------
    if mb is not None:
        # policy-5: firmware that reports SecureBoot=1 but does not enforce image verification logs no 'db' authority,
        # and an unverified pre-loader can chain the genuine shim. So the FIRST PCR 4 application (TPM-bound order,
        # identified by its Authenticode digest, never by its logged path) must be a Microsoft-signed shim build from
        # data/reference/shim-allowlist.json, and a well-known boot CA must appear as a firmware 'db' authority
        # anywhere in PCR 7 (firmware logs each authority once, so an option ROM verified first by the same CA
        # carries it). Option-ROM-only authorities are not boot-path authorities (policy-9).
        #
        # Round 3 (tester residual "IMA never extended PCR 10"): both anchors below are TPM-bound without IMA.
        #  * PCR 4: TGOS accepts exactly one path, shim -> allowlisted GRUB build -> one kernel (measured.tgos_boot_path):
        #    a kernel or UKI that shim started directly is the second application, and root can only append after it.
        #  * PCR 7 order: firmware logs its 'db' authority when it verifies shim (LoadImage, before shim runs); shim's
        #    first PCR 7 measurement is SbatLevel (shim 16.1 mok.c import_mok_state, before init_grub starts GRUB). A 'db'
        #    authority that only follows SbatLevel did not verify shim - e.g. one root extended after boot on firmware
        #    that verifies nothing ('Always Execute'), which the IMA seal alone used to catch.
        from .measured import grub_allowlist_for, tgos_boot_path
        k1_path = tgos_boot_path(mb, wk.shims, grub_allowlist_for(wk))
        non_cert = [a for a in mb.authorities if a.kind not in ("x509", "sbat")]
        boot_ca = [a for a in boot_certs if a.variable == "db" and wk.is_boot_ca(a.spki_sha256)]
        shim_start = next((a.index for a in mb.authorities if a.variable == "SbatLevel"), None)
        boot_ca_first = [a for a in boot_ca if shim_start is not None and a.index < shim_start]
        all_known = bool(boot_certs) and all(wk.is_well_known(a.spki_sha256) for a in boot_certs)
        # Audit SB-2: what shim logs after its SbatLevel verified GRUB, MokManager or the kernel. Only a shim vendor
        # certificate, an enrolled MOK or a kernel signer does that; a 'db' CA or an option-ROM CA there (shim also
        # checks the firmware's db) means a kernel signed by a key that signs shims, UEFI programs or option ROMs.
        wrong_role = [a for a in certs if shim_start is not None and a.index > shim_start
                      and wk.match(a.spki_sha256) is not None and not wk.is_kernel_path_key(a.spki_sha256)]
        later_shim = (next((a for a in mb.boot_apps[1:] if wk.shims.match(a.sha256)), None)
                      if first_app is not None and first_shim is None else None)
        reasons = []
        if not mb.secure_boot:
            reasons.append("Secure Boot off")
        if first_app is None:
            reasons.append("no boot application measured in PCR 4")
        elif first_shim is None:
            reasons.append(f"unknown first-stage boot application (PCR 4 #{first_app.index}: Authenticode SHA-256 "
                           f"{first_app.sha256[:16]}..., {measured.logged(first_app)}) - not a "
                           f"Microsoft-signed shim build in the reference allowlist ({len(wk.shims)} builds"
                           + (f"; {measured.P_NO_LIST}: {measured.list_name(wk.shims.source)}" if not len(wk.shims) else "") + ")"
                           + (f"; it ran before the allowlisted {wk.shims.match(later_shim.sha256).label} shim "
                              f"(#{later_shim.index}), which nothing may precede" if later_shim else ""))
        if not boot_ca:
            reasons.append("no well-known boot CA (Microsoft UEFI CA) logged as a firmware 'db' authority in PCR 7 - the "
                           "firmware did not verify the first-stage loader")
        elif shim_start is None:
            reasons.append("shim's SbatLevel measurement is missing from PCR 7 - every allowlisted shim makes it at startup "
                           "in Secure Boot mode (shim 16.1 mok.c), so the firmware's verification of shim cannot be "
                           "ordered before shim ran")
        elif not boot_ca_first:
            reasons.append(f"the well-known boot CA 'db' authority (PCR 7 #{boot_ca[0].index}) is logged only after shim's "
                           f"SbatLevel measurement (#{shim_start}), i.e. once shim was already running: the firmware did "
                           "not verify shim with it (an authority extended after boot always lands there)")
        if non_cert:
            reasons.append("non-certificate authority (db image hash or unparseable) in PCR 7")
        if not all_known:
            reasons.append("not every boot-path verifying authority is well-known")
        if wrong_role:
            keys = [wk.match(a.spki_sha256) for a in wrong_role[:3]]
            wrong_names = [f"'{k.name}' (PCR 7 #{a.index}, logged as '{a.variable}', role {', '.join(k.roles) or 'none'})"
                           for a, k in zip(wrong_role, keys)]
            firmware_ca = any({"db", "option-rom"} & set(k.roles) for k in keys)
            reasons.append(f"{'; '.join(wrong_names)} verified an image after shim started (after its SbatLevel "
                           f"#{shim_start}): after shim only a shim vendor certificate, an enrolled MOK or a kernel signer "
                           "verifies GRUB and the kernel"
                           + (" (Microsoft's UEFI CAs sign shims and other UEFI programs, its Option ROM CA option ROMs, "
                              "never a Linux kernel)" if firmware_ca else ""))
        if mb.pcr7_unexplained:
            reasons.append(f"PCR 7 events that cannot be evaluated ({', '.join(mb.pcr7_unexplained[:3])})")
        if mb.anomalies:
            reasons.append("event-log anomalies (see MB-2)")
        if mb.bootloader == "unknown":
            reasons.append("no bound kernel load (GRUB command line or UKI)")
        reasons += [f"boot path: {p}" for p in k1_path.problems
                    if not (mb.bootloader == "unknown" and p.startswith("the kernel was not loaded by GRUB"))]
        reasons += [f"boot path (PCR 9 event labels, not digest-bound): {p}" for p in k1_path.consistency]
        only_old_grub, old_grub = False, k1_path.grub.refusal if k1_path.grub is not None else None
        if old_grub is not None and old_grub.in_force(ctx.day()):          # D-332
            only_old_grub = not reasons
            reasons.append(f"the boot loader {k1_path.grub.label} lacks published security fixes (SB-5 names them) and is refused "
                           f"since {old_grub.first_day}: {old_grub.why_then}")
        ok = not reasons
        detail = (f"Secure Boot on; first-stage loader {first_shim.label} shim (PCR 4 #{first_app.index}, Authenticode "
                  f"{first_app.sha256[:16]}..., Microsoft-signed); firmware 'db' authority: "
                  f"{', '.join(sorted({wk.match(a.spki_sha256).name for a in boot_ca_first}))} (PCR 7 "
                  f"#{boot_ca_first[0].index}, before shim's SbatLevel #{shim_start}); boot path "
                  f"{_boot_path_summary(k1_path) or 'shim -> ' + k1_path.grub.label + ' -> kernel'}, loaded by GRUB (kernel "
                  f"Authenticode {k1_path.kernel.sha256[:16]}...); "
                  "every boot-path verifying authority is well-known"
                  + (f" ({len(option_rom)} option-ROM authority not counted)" if option_rom else "") + "."
                  + f" No PCR 2 or PCR 4 measurement is on Microsoft's dbx list for 64-bit x86 PCs (as of "
                    f"{dbxlist.LIST_DATE})."
                  if ok else "; ".join(measured.named(reasons, "reasons")) + ".")
        lead = (REMEDIATION["shim_newer" if ctx.mode == "local" else "shim_not_listed"] + " "
                if len(reasons) == 1 and first_app is not None and first_shim is None else "")
        # Review FF3-9/FF3-1: a boot-path problem measured.py can explain (an unlisted GRUB build after a rollback,
        # MokManager, firmware applications before shim) gets its own remediation; else the generic one.
        k1_remedy = "" if ok else measured._R_NO_LIST if not len(wk.shims) else grub_update_remedy(k1_path.grub, mb) if only_old_grub else next(
            (r for r in (_boot_remediation(p, ctx.mode) for p in k1_path.problems + k1_path.consistency + list(mb.anomalies)) if r),
            lead + "Boot the distribution-signed kernel through the distribution's Microsoft-signed shim and TGOS's GRUB (the "
            "boot menu entries) with Secure Boot enabled and enforced by the firmware; a kernel or UKI started from a "
            "firmware boot entry is not accepted.")
        add(Check("K-1", "Kernel signed with a well-known key", PASS if ok else FAIL, "measured", detail,
                  k1_remedy, "EAC-1",
                  {"first_stage": {"sha256": first_app.sha256 if first_app else None,
                                   "allowlisted": first_shim.label if first_shim else None},
                   "db_authorities": measured.named([a.subject for a in boot_ca], "authorities"),
                   "db_authority_before_shim": bool(boot_ca_first),
                   "boot_path": {"grub": k1_path.grub.label if k1_path.grub else None,
                                 "kernel_sha256": k1_path.kernel.sha256 if k1_path.kernel else None,
                                 "problems": measured.named(k1_path.problems, "problems"),
                                 "pcr9_consistency": measured.named(k1_path.consistency, "labels")},
                   "grub_refusal": old_grub.as_dict() if old_grub is not None else None,
                   # D-078: the list this appraiser judged PCR 2 and PCR 4 against (in a signed result: the verifier's)
                   "dbx_list": measured.dbx_evidence(mb)}))

    # The measured command line is read exactly as the kernel reads it (cmdline.py; review policy-1/4/10). A malformed
    # one (lost or non-UTF-8 bytes, embedded NUL, over-long) has no certain kernel view: nothing may pass from it.
    cmd_malformed = "; ".join(cmd.malformed) if cmd is not None else ""
    lockdown_measured = cmd.lockdown_level() if cmd else None    # highest valid lockdown= (the kernel only raises it)
    lockdown_values = cmd.all("lockdown") if cmd else []
    sig_measured = bool(cmd and cmd.sig_enforce())                # any enabling module.sig_enforce (enable-only bool)
    enforced_measured = (lockdown_measured in kcmd.LOCKDOWN_RANK or sig_measured) and not cmd_malformed
    # Attester JSON may hold any type (review DV-R05): a taint mask that is not an integer cannot show "clear" and fails, and
    # a lockdown state that is not text ranks below every level (K-3).
    taint = _num(rt.tainted)
    taint_unsigned = rt.tainted is not None and (taint is None or bool(taint & (1 << 13)))
    taint_text = "clear" if not taint_unsigned else "SET" if taint is not None else "unreadable (not an integer)"
    rt_lockdown = (rt.lockdown if rt.lockdown is None or isinstance(rt.lockdown, str)
                   else f"unreadable ({type(rt.lockdown).__name__})")
    if cmd is not None or rt.sig_enforce is not None:
        # EAC-1 does not demand an explicit boot parameter for module signatures. Distribution kernels force
        # enforcement when booted with Secure Boot (lockdown-on-SB patch; module.sig_enforce is enable-only),
        # so measured SecureBoot=1 plus the kernel's own report is acceptable; an explicit parameter is better.
        # The implied path relies on the kernel's runtime report, which a remote verifier cannot trust (verifier-5).
        implied = bool(mb and mb.secure_boot) and rt.sig_enforce is True and ctx.mode != "remote"
        st = PASS if (enforced_measured or implied) and not taint_unsigned else FAIL
        basis = "measured" if enforced_measured else "measured+runtime"
        sig_values = [v for k, v in cmd.params if k == "module.sig_enforce"] if cmd else []
        version_dependent = [v for v in sig_values if v is not None and kcmd.kstrtobool(v) is True
                             and kcmd.kstrtobool(v, portable=True) is None]
        add(Check("K-2", "Kernel module signatures enforced", st, basis,
                  f"Measured command line: effective lockdown={lockdown_measured}, module.sig_enforce "
                  f"{'enabled' if sig_measured else 'not enabled'} (values {['(bare)' if v is None else v for v in sig_values]}; "
                  f"enable-only, kstrtobool); measured SecureBoot={int(bool(mb and mb.secure_boot))}; runtime sig_enforce={rt.sig_enforce}; unsigned-module taint={taint_text}." +
                  (f" Not counted: module.sig_enforce={', '.join(version_dependent)} is read as true only by newer kernels "
                   "(kstrtobool: 'true' since v5.19, 'enabled' since v6.16) and the kernel version is not measured."
                   if version_dependent else "") +
                  (f" The measured command line is malformed ({cmd_malformed})." if cmd_malformed else "") +
                  ("" if enforced_measured else " Enforcement is implied by Secure Boot (not an explicit boot parameter)."),
                  "" if st == PASS else REMEDIATION["unsigned_module"] if taint_unsigned and (enforced_measured or implied) else
                  (REMEDIATION["unsigned_module"] + " " if taint_unsigned else "") + _restore(cmd, "lockdown", [p for p, there in (("lockdown=integrity", lockdown_measured in kcmd.LOCKDOWN_RANK), ("module.sig_enforce=1", sig_measured)) if not there]),
                  "EAC-1"))

    if cmd is not None or rt_lockdown is not None:
        # policy-10: lockdown_param() accepts only "integrity"/"confidentiality" and lock_kernel_down() never lowers the
        # level, so the effective level is the highest valid lockdown= anywhere on the line. Epic's requirement is
        # integrity mode; confidentiality also withdraws bpf_probe_read_kernel from BPF programs, which BPF-LSM
        # anti-cheat may rely on (research R1 row 10), so it cannot be confirmed as compliant: UNKNOWN.
        level = lockdown_measured or "none"
        rank = kcmd.LOCKDOWN_RANK
        ignored = [v for v in lockdown_values if v not in rank]
        if cmd is None or level == "none" or cmd_malformed:
            st = FAIL
        elif rt_lockdown is not None and rank.get(rt_lockdown, 0) < rank[level]:
            st = FAIL                                  # the running kernel is below what was measured: kexec/tampering
        elif level == "confidentiality" or rt_lockdown == "confidentiality":
            st = UNKNOWN
        else:
            st = PASS
        detail = (f"Measured command line: effective lockdown={level} (values {lockdown_values}; the kernel takes the "
                  f"highest valid level and ignores others); runtime /sys/kernel/security/lockdown=[{rt_lockdown}].")
        if ignored:
            detail += f" Ignored by the kernel: {', '.join('lockdown=' + v for v in ignored)}."
        if cmd_malformed:
            detail += f" The measured command line is malformed ({cmd_malformed})."
        elif level == "none" and rt_lockdown in rank:
            detail += (" Lockdown is active only implicitly (no valid lockdown= value on the measured command line, "
                       "e.g. Secure Boot auto-lockdown), which EAC v2 does not accept.")
        if st == UNKNOWN:
            detail += (" Confidentiality mode is stricter than the integrity mode Epic requires and blocks "
                       "bpf_probe_read_kernel for BPF programs, so compliance cannot be confirmed.")
        add(Check("K-3", "Kernel lockdown (integrity) explicitly enabled at boot", st, "measured", detail,
                  "" if st == PASS else ("Use exactly lockdown=integrity (not confidentiality) on the protected entry."
                                         if st == UNKNOWN else _restore(cmd, "lockdown", ["lockdown=integrity"] if level == "none" else [])), "EAC-6",
                  {"effective": level, "values": lockdown_values}))

    if cmd is not None or rt.kexec_load_disabled is not None:
        # policy-4: process_sysctl_arg() opens /proc/sys/<name with '.' -> '/'> by its EXACT name ('-' is not '_'), and
        # kexec_load_disabled only accepts 1 (min = max = 1), so every occurrence must be exactly "1".
        kx = cmd.sysctl("kernel/kexec_load_disabled") if cmd else []
        lookalikes = cmd.sysctl_lookalikes("kernel/kexec_load_disabled") if cmd else []
        # Review DV-R02: a measured initcall_blacklist= naming kexec_core_sysctl_init keeps the sysctl from being
        # registered (it is a late initcall, do_sysctl_args() runs after the initcalls), so the measured value "1" is
        # never applied - "parameter not found" - and kexec stays enabled while the runtime file is simply absent.
        blocked = _kexec_sysctl_blocked(cmd)
        blockers = set(blocked)                        # once, not once per initcall_blacklist= word (review S4B-1)
        measured_ok = bool(kx) and all(v == "1" for v in kx) and not cmd_malformed and not blocked
        st = PASS if measured_ok and rt.kexec_load_disabled in (1, None) else FAIL
        add(Check("K-4", "kexec explicitly disabled at boot", st, "measured",
                  f"Measured sysctl kernel.kexec_load_disabled values {kx} (sysctl.kernel.kexec_load_disabled or the "
                  f"'/' form, exact name); runtime kernel.kexec_load_disabled={rt.kexec_load_disabled}." +
                  (f" Not applied by the kernel (sysctl names are matched exactly): {', '.join(lookalikes)}." if lookalikes else "") +
                  (f" The measured command line blacklists {', '.join(blocked)} (initcall_blacklist=), the initcall that "
                   "registers /proc/sys/kernel/kexec_load_disabled (kernel/kexec_core.c, a late initcall; the measured "
                   "sysctls are applied after every initcall): the kernel cannot apply the measured value ('parameter "
                   "not found') and kexec stays enabled." if blocked else "") +
                  (f" The measured command line is malformed ({cmd_malformed})." if cmd_malformed else ""),
                  "" if st == PASS else
                  ((_kargs_delete([word for k, v, word in cmd.tokens
                                   if k == "initcall_blacklist" and not blockers.isdisjoint((v or "").split(","))]) + " "
                    if blocked else "") + _restore(cmd, "kexec", [] if kx else ["sysctl.kernel.kexec_load_disabled=1"])), "EAC-7",
                  {"measured": kx, "initcall_blacklisted": blocked}))

    if rt.lsm or cmd is not None:
        # The kernel keeps the LAST lsm= (security/lsm_init.c lsm_choose_lsm() stores one pointer) and enables each
        # listed name that is BUILT IN: lsm_order_parse() compares the names with the registered LSMs and silently skips
        # the rest (mainline, checked 2026-12-03). A measured lsm=...,bpf therefore proves the REQUEST only. Whether the
        # kernel has CONFIG_BPF_LSM=y is a build option no measurement shows (threat-model R14), so activation comes from
        # the running kernel - in remote attestation from the attester, not TPM-bound (review verifier-5) - or, on a start
        # whose published initrd measured it, from PCR 11 (count_measured_state(), D-219).
        remote = ctx.mode == "remote"
        lsms = [str(x) for x in rt.lsm] if isinstance(rt.lsm, (list, tuple)) else []   # attester JSON: any type
        lsm_param = cmd.last("lsm") if cmd is not None and not cmd_malformed else None
        runtime_bpf = "bpf" in lsms
        active = ",".join(lsms) or "not reported"
        source = "attester-reported, not TPM-bound" if remote else "reported by the running kernel"
        unused = f" The measured command line is malformed ({cmd_malformed}): its lsm= is not used." if cmd_malformed else ""
        if lsm_param is not None and "bpf" not in lsm_param.split(","):
            st, basis, why = FAIL, "measured", f"lsm={lsm_param} on the measured command line omits bpf."
        elif remote and lsm_param is None:
            # Without a measured lsm= the active LSM set is only attester-reported (verifier-5): cannot be a pass.
            st, basis = UNKNOWN, "runtime"
            why = (f"No lsm= on the measured command line; active LSMs {active} ({source}). Protected Gaming Mode "
                   "measures lsm=...,bpf explicitly." + unused)
        elif runtime_bpf and lsm_param is not None:
            st, basis = PASS, ("measured+attester-reported" if remote else "measured+runtime")
            why = (f"Measured (TPM-bound): lsm={lsm_param} requests bpf. Active LSMs {active} ({source})"
                   + (NOT_PROVEN["K-5"] if remote
                      else " - the running kernel confirms the BPF LSM is active. " + LSM_REQUEST_ONLY))
        elif runtime_bpf:      # local only: the kernel's default CONFIG_LSM list includes bpf
            st, basis = PASS, "runtime"
            why = f"Active LSMs {active} ({source}; kernel default CONFIG_LSM, no lsm= measured)." + unused
        else:
            st, basis = (FAIL if lsms else UNKNOWN), "runtime"
            why = f"Active LSMs {active} ({source})" + (
                "." if lsm_param is None else
                f"; the measured lsm={lsm_param} requests bpf, but the kernel did not enable it (built without "
                "CONFIG_BPF_LSM?)." if lsms else
                f"; the measured lsm={lsm_param} requests bpf, but whether the kernel enabled it is unknown. "
                + LSM_REQUEST_ONLY) + unused
        add(Check("K-5", "BPF LSM loaded and active", st, basis, why, "" if st == PASS else REMEDIATION["bpf"], "EAC-8"))

    # --- IOMMU ---------------------------------------------------------------------------------------------------
    # IO-1 weighs three kinds of evidence, and its result names the basis of each (review verifier-1):
    #  * the measured kernel command line (PCR 8, TPM-bound): what the kernel was told to do;
    #  * the firmware's own PCR 7 statement. Microsoft's Kernel DMA Protection OEM requirement: "On every boot where the
    #    IOMMU (VT-D or AMD-Vi) or Kernel DMA Protection are disabled, will be disabled, or configured to a lower
    #    security state", firmware MUST extend EV_EFI_ACTION "DMA Protection Disabled" into PCR 7 (repeated by the
    #    EDK2 trusted boot chain guide). TCG PFP 1.06 r52 defines no DMA event: its Table 30 lists every EV_EFI_ACTION
    #    string, and its other PCR 7 events are the Secure Boot variables and authorities, "UEFI Debug Mode" and SPDM
    #    device authentication. measured.py keeps the digest-bound event as a note (relabeled, it is an anomaly); here
    #    it fails IO-1;
    #  * the IOMMU hardware state (groups, domain types, DMAR/IVRS): reported by the running kernel. In remote
    #    attestation it is attester-reported, not TPM-bound: it can add failures but never make a pass.
    # A remote PASS therefore rests on the measured request and on the absence of the firmware event, which only firmware
    # implementing Microsoft's requirement logs. No measurement of the firmware's or the kernel's shows that the hardware
    # IOMMU is active, so the basis and detail say exactly that. TGOS's published initrd measures it (K-13): there
    # count_measured_state() puts that in their place (D-219).
    # The SMBIOS chassis type is attester-reported: in remote attestation it must not grant the handheld exemption
    # (only an explicit verifier-side policy can). (M6 N-09j)
    remote = ctx.mode == "remote"
    claimed_handheld = rt.handheld
    handheld = ctx.treat_as_handheld if ctx.treat_as_handheld is not None else (claimed_handheld and not remote)
    fw_dma_off = [n for n in (mb.notes if mb is not None else []) if "'DMA Protection Disabled'" in n]
    if cmd is not None or rt.iommu_groups is not None or fw_dma_off:
        measured_r, runtime_r, notes, exempt, iommu_missing = [], [], [], [], []
        vendor = rt.cpu_vendor
        domain_types = [str(t) for t in rt.iommu_domain_types] if isinstance(rt.iommu_domain_types, (list, tuple)) else []
        for n in fw_dma_off:
            measured_r.append(f"the firmware measured 'DMA Protection Disabled' into PCR 7 ({n.split(':', 1)[0]}): "
                              "VT-d/AMD-Vi or its DMA protection is disabled or lowered in firmware on this boot")
        if cmd is not None:
            # policy-1/6: a malformed line has no certain kernel view, and with 'bootconfig' the kernel adds parameters
            # from the unverified initrd (an amd_iommu=off from there sticks despite a measured force_isolation).
            measured_r += [f"measured kernel command line malformed: {m}" for m in cmd.malformed]
            if kcmd.bootconfig_requested(cmd):
                measured_r.append(kcmd.BOOTCONFIG_WHY)
            # policy-3: iommu=/intel_iommu=/amd_iommu= are comma lists matched by strncmp() prefix and several switches
            # interact in order, so every IOMMU parameter must be one of the allowlisted spellings.
            bad = kcmd.iommu_allowlist_violations(cmd)
            if bad:
                measured_r.append("IOMMU parameters other than " + kcmd.IOMMU_ALLOWED_TEXT + f": {', '.join(bad)} "
                                  "(the kernel matches comma-list elements by prefix: 'iommu=pt,' is passthrough, "
                                  "'intel_iommu=offline' is off; booleans must be plain words that every kernel version "
                                  "reads the same way)")
            # The CPU vendor is attester-reported (runtime data). In remote attestation it must not relax a measured
            # requirement, so intel_iommu=on is required whatever vendor is claimed (harmless on AMD). (M6 N-09i)
            if (vendor == "GenuineIntel" or remote) and ("intel_iommu", "on") not in cmd.params:
                iommu_missing.append("intel_iommu=on")
                measured_r.append("intel_iommu=on missing from measured command line" +
                                  ("" if vendor == "GenuineIntel" else
                                   f" (required in remote attestation whatever CPU vendor the attester reports - '{vendor}' "
                                   "is not TPM-bound)"))
            if not kcmd.passthrough_disabled(cmd):
                iommu_missing.append("iommu.passthrough=0")
                measured_r.append("passthrough not explicitly disabled (iommu.passthrough=0) on measured command line")
            # D-333: with ATS a card sends ready-made addresses, which the IOMMU does not check. On AMD this word refuses it, and every
            # version of TGOS has it. Which processor a remote PC has is only its own word. Intel's half stays open (KI-374).
            if (vendor != "GenuineIntel" or remote) and not kcmd.amd_force_isolation(cmd):
                iommu_missing.append("amd_iommu=force_isolation")
                measured_r.append("amd_iommu=force_isolation missing from measured command line: on an AMD PC a card may then send "
                                  "ready-made addresses, which the IOMMU does not check (ATS)")
            elif vendor != "AuthenticAMD" or remote:
                notes.append("Open on Intel PCs: ready-made addresses from a card, which the IOMMU does not check (ATS, KI-374).")
            # Review DV-R02 (case pci_iommu_init): the request alone is no pass when the same line keeps the IOMMU from starting
            measured_r += kcmd.iommu_prevented(cmd)
        if rt.iommu_groups is not None:
            if rt.iommu_groups == 0:
                runtime_r.append("no IOMMU groups: DMA remapping inactive")
            ident = max(sum(1 for t in domain_types if t.lower() == "identity"), rt.identity_group_count())
            # policy-8: the AMD IOMMU driver itself gives an APU's integrated GPU an identity domain (see
            # RuntimeState.amd_apu_igpu_identity_groups). Exempting it only removes this runtime-derived reason; the
            # measured reasons above stay, so attester data can avoid a false failure but never create a pass. Review
            # DV-R08: not on a line with amd_iommu=force_isolation before Linux 7.4 - the driver then ignores the PASID
            # capability and translates the iGPU, so an identity iGPU group contradicts the measured line. From 7.4 on the
            # driver forces the iGPU's identity domain whatever force_isolation says (igpu_exemption_applies).
            isolated = kcmd.amd_force_isolation(cmd)
            applies = rt.igpu_exemption_applies(isolated)
            candidates = [] if kcmd.mem_encrypt_requested(cmd) else rt.amd_apu_igpu_identity_groups()
            exempt = candidates if applies else []
            if len(exempt) > ident:                    # inconsistent attester data: no exemption at all
                exempt = []
            if ident - len(exempt):
                runtime_r.append(f"{ident - len(exempt)} IOMMU groups in identity (passthrough) domains"
                                 + (" (an AMD APU iGPU group is not exempted: with amd_iommu=force_isolation on the "
                                    "measured line, Linux before 7.4 translates the iGPU too)"
                                    if candidates and not applies else ""))
            if exempt:
                notes.append("Exempted: identity group(s) " + ", ".join(
                    f"{g.get('group')} ({', '.join(str(d.get('address')) for d in g.get('devices', []))})" for g in exempt)
                    + " - an AMD APU's integrated GPU bound to its GPU driver, which the AMD IOMMU driver itself puts into an "
                    "identity domain (drivers/iommu/amd/iommu.c amd_iommu_def_domain_type(): "
                    + ("since Linux 7.4 whatever amd_iommu=force_isolation says)." if isolated else
                       "up to Linux 7.3 because it is PASID-capable and amd_iommu=force_isolation is not set, since 7.4 "
                       "always)."))
        if rt.dmar_or_ivrs_present is False:
            runtime_r.append("firmware exposes no DMAR/IVRS table (IOMMU disabled in BIOS?)")
        rt_kind = "attester-reported, not TPM-bound" if remote else "runtime"
        reasons = [f"[measured] {r}" for r in measured_r] + [f"[{rt_kind}] {r}" for r in runtime_r]
        st = (NA if handheld and reasons else (PASS if not reasons else FAIL))
        if st in (PASS, NA) and cmd is None and remote:
            st = UNKNOWN  # no measured command line: only attester-reported IOMMU state remains
            reasons.append("no measured kernel command line; IOMMU state is attester-reported only")
        if st == PASS and not remote and rt.iommu_groups is None:
            st = UNKNOWN  # the line only asks for it
            reasons.append("this PC's IOMMU groups could not be read, so nothing shows that the IOMMU runs")
        if reasons and claimed_handheld and not handheld:
            reasons.append("handheld exemption not applied: the chassis type is attester-reported, not TPM-bound")
        hw_reported = rt.iommu_groups is not None or rt.dmar_or_ivrs_present is not None
        if st == FAIL:
            basis = "measured" if measured_r else "runtime"     # runtime facts may add a failure, in any mode
        elif cmd is None:
            basis = "runtime"
        elif remote:
            basis = "measured+attester-reported"
        else:
            basis = "measured+runtime" if hw_reported else "measured"
        hw = (f"{rt.iommu_groups} IOMMU groups, domain types {sorted(set(domain_types))}" if rt.iommu_groups is not None
              else "IOMMU groups not reported")
        dmar = rt.dmar_or_ivrs_present                     # attester JSON in remote mode: any type
        hw += (", DMAR/IVRS table present" if dmar is True else ", no DMAR/IVRS table" if dmar is False else
               ", DMAR/IVRS presence not reported" if dmar is None else ", DMAR/IVRS value unrecognized")
        if reasons:
            detail = ("Handheld exemption applied (Epic exempts handhelds from the IOMMU rule): " if st == NA else "") \
                + "; ".join(reasons) + "."
        elif cmd is None:      # local only (remote without a measured command line is UNKNOWN above)
            detail = (f"No measured kernel command line, so no IOMMU parameters were checked; IOMMU state reported by "
                      f"this machine's running kernel: {hw}.")
        else:
            requested = " ".join(k if v is None else f"{k}={v}" for k, v in kcmd.iommu_params(cmd))
            detail = (f"Measured (TPM-bound): the kernel command line requests DMA remapping with translation "
                      f"({requested}) and the firmware logged no 'DMA Protection Disabled' event in PCR 7. "
                      + (f"IOMMU hardware state, attester-reported and not TPM-bound (it can only add failures): {hw}."
                         + NOT_PROVEN["IO-1"] if remote else
                         f"IOMMU state reported by this machine's running kernel: {hw}."))
        # Remediation by cause (reviews FF3-5, FF3-7): the firmware's own 'DMA Protection Disabled' event is fixed in
        # firmware setup; IOMMU parameters outside the allowlist are removed from the default entry; everything else
        # (a missing request, no DMAR/IVRS table, no groups, identity groups) is the generic IOMMU advice.
        io_remedies = []
        if fw_dma_off:
            io_remedies.append(REMEDIATION["fw_dma"])
        bad_iommu = kcmd.iommu_allowlist_violations(cmd) if cmd is not None else []
        prevented = kcmd.iommu_prevented(cmd)
        if bad_iommu or prevented:
            io_remedies.append(_kargs_delete([kcmd.as_written(cmd, t) for t in bad_iommu]
                                             + [_first_token(p) for p in prevented]))
        if len(measured_r) > len(fw_dma_off) + (1 if bad_iommu else 0) + len(prevented) or runtime_r:
            io_remedies.append(_iommu_remedy(cmd, iommu_missing, rt.dmar_or_ivrs_present))
        add(Check("IO-1", "IOMMU enabled with passthrough disabled", st, basis,
                  detail + "".join(" " + n for n in notes),
                  "" if st != FAIL else " ".join(io_remedies) or REMEDIATION["iommu"], "EAC-5",
                  {"handheld": handheld, "amd_apu_igpu_exempt": [g.get("group") for g in exempt],
                   "firmware_dma_protection_disabled": bool(fw_dma_off),
                   "hardware_state_basis": "attester-reported" if remote else "runtime"}))
        if cmd is not None:
            # iommu.strict is an early_param read with kstrtobool(); each occurrence the kernel accepts overrides the
            # previous one, and one it rejects leaves the previous value. A value only newer kernels accept ('true'/
            # 'false' since v5.19, 'enabled'/'disabled' since v6.16) therefore leaves strict mode unproven.
            strict_values = [v for k, v in cmd.params if k == "iommu.strict"]
            strict, unproven = None, False
            for v in strict_values:
                if kcmd.kstrtobool(v) is not None:
                    strict = kcmd.kstrtobool(v, portable=True)
                    unproven = strict is None
            state = ("strict" if strict is True else "unproven (a value newer kernels accept and older ones ignore)"
                     if unproven else "lazy or kernel default")
            add(Check("IO-2", "Strict IOTLB invalidation", PASS if strict is True else WARN, "measured",
                      f"iommu.strict values {strict_values}: {state} invalidation (lazy invalidation leaves a short "
                      "window for stale DMA mappings).",
                      "" if strict is True else "Add iommu.strict=1 (Protected Gaming Mode sets it).", "TGOS-IO-2"))

    # --- Hardening --------------------------------------------------------------------------------------------------
    # K-6 counts in the verdict (D-009, review F1/IMG-1): Epic's requirements presuppose that the measured boot is the
    # one whose properties are reported, and a measured parameter that replaces PID 1, enables a kernel debugger,
    # re-opens early DMA or masks the enforcement units defeats EAC-1/5/6/7/8 although each literal check passes.
    # kcmd.k6_findings() keeps apart what is only reported (advisory: K-6 WARN, each with the reason it cannot weaken
    # this boot). Never absent: without a measured command line nothing can be shown, which is UNKNOWN.
    if cmd is not None:
        k6 = kcmd.k6_findings(cmd)
        # Round 3: parameters that keep IMA from extending PCR 10 at boot or weaken its boot_aggregate seal
        # (measured.ima_seal_params, checked against Linux v7.3.5, the kernel of 0.1.7; for 0.1.8's 7.3.6 see there); the
        # protected entry needs none of them. Round 4b
        # (review DV-R02): its initcall_blacklist= findings count on EVERY line (_k6_seal_findings).
        known = set(k6.gating)
        k6.gating += [f for f in _k6_seal_findings(cmd) if f not in known]
        k6_status = FAIL if k6.gating else WARN if k6.advisory else PASS
        k6_detail = ("; ".join(k6.gating) + "." if k6.gating else "None of the known weakening or boot-control "
                     "parameters that count in the verdict are present.")
        if k6.advisory:
            k6_detail += " Reported, not counted: " + "; ".join(k6.advisory) + "."
        k6_tokens = [kcmd.as_written(cmd, _first_token(f)) for f in k6.gating]
        # A command is shown only for words that stand on the line exactly like this and are plain printable text. _first_token() cuts
        # a word that holds ': ' itself, and a non-ASCII word is shown misread: the command would name another word (FR-5).
        on_line = {w for _, _, w in cmd.tokens} | set(cmd.x86_words()) | set(cmd.init_args)
        exact = all(t in on_line and t.isascii() and t.isprintable() for t in k6_tokens)
        # KI-553: where this PC shows that TGOS keeps a person's drivers blocked, there is nothing to do. modprobe's refusal is not enough for TGOS's own name.
        lost = set(kcmd.unread_blacklist(cmd)) if k6_status == WARN else set()
        fixed = lost & set(ctx.built_in or ()) if ctx.mode == "local" else set()
        modules = lost - fixed
        kept = bool(modules) and ctx.mode == "local" and modules <= set(ctx.kept_drivers or ()) and not modules & set(kcmd.own_blacklist(protected_words()))
        blacklist = f"{PART_OF_THE_KERNEL} {KEPT_BESIDE}" if fixed and kept else " ".join(([_one_blacklist(cmd, kept)] if modules else []) + ([PART_OF_THE_KERNEL] if fixed else []))
        if fixed:
            k6_detail += f" Part of the kernel itself, which no list of blocked drivers stops: {', '.join(sorted(fixed))}."
        add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", k6_status, "measured", k6_detail,
                  "" if k6_status == PASS else blacklist + ("" if len(k6.advisory) == 1 else REMOVE_OTHERS) if blacklist else
                  (_kargs_delete(k6_tokens) if k6.gating and exact else
                   next((r for r in (_cmdline_remediation(f) for f in k6.gating if "double-quote characters in" in f) if r),
                        "Remove the listed parameters from the default (Protected Gaming Mode) boot entry with "
                        "sudo rpm-ostree kargs --delete=<parameter>, then reboot.")),
                  "TGOS-K-6", {"counted": k6.gating, "not_counted": k6.advisory} | ({"unread_blacklist": sorted(lost)} if lost else {}) | ({"kept_blocked": kept} if modules and ctx.mode == "local" else {}) | ({"built_in": sorted(fixed)} if fixed else {})))
    else:
        add(Check("K-6", "No integrity-weakening or boot-control kernel parameters", UNKNOWN, "measured",
                  "No measured kernel command line (no GRUB kernel_cmdline event in the event log), so whether a "
                  "weakening or boot-control parameter was passed cannot be shown.", REMEDIATION["measured" if ctx.log_bound or gap_excused(mb, ctx) else "no_cmdline"], "TGOS-K-6",
                  {"counted": [], "not_counted": []}))
    add(boot_files_check(mb, cmd, wk, local=ctx.mode == "local"))
    add(deployment_check(mb, cmd, wk, ctx, checks))
    add(kernel_modules_check(mb, cmd, wk, ctx, checks))
    add(posture_check(mb, cmd, wk, ctx, checks))
    add(settings_check(mb, cmd, wk, ctx, checks))
    if rt.selinux is not None:
        st = PASS if rt.selinux == "enforcing" else FAIL
        add(Check("K-7", "SELinux enforcing", st, "runtime", f"SELinux mode: {rt.selinux}.",
                  "" if st == PASS else "Set SELINUX=enforcing and relabel if needed.", "TGOS-K-7"))
    # The x86 decompressor finds `nokaslr` as a whole word anywhere (inside GRUB quotes, after "--"), so use that view.
    # Measured: whether KASLR was switched off (CONFIG_RANDOMIZE_BASE itself is a build option, not measured).
    # randomize_va_space is the running kernel's value: attester-reported in remote attestation.
    kaslr_off = bool(cmd and (cmd.has("nokaslr") or "nokaslr" in cmd.x86_words()))
    user_aslr = kcmd.user_aslr_findings(cmd)       # measured norandmaps / sysctl.kernel.randomize_va_space < 2 (DV-R04b)
    aslr_bad = rt.randomize_va_space not in (2, None)
    k8_basis = ("measured" if kaslr_off or user_aslr else "runtime" if aslr_bad or cmd is None else
                "measured" if rt.randomize_va_space is None else
                "measured+attester-reported" if ctx.mode == "remote" else "measured+runtime")
    add(Check("K-8", "Kernel and user address space randomization",
              FAIL if kaslr_off or user_aslr or aslr_bad else PASS, k8_basis,
              f"nokaslr on measured command line: {kaslr_off}; " + "".join(f"measured {f}; " for f in user_aslr)
              + "randomize_va_space="
              f"{'not reported' if rt.randomize_va_space is None else rt.randomize_va_space} "
              f"({'attester-reported, not TPM-bound' if ctx.mode == 'remote' else 'runtime'}).",
              "Remove nokaslr and norandmaps; set kernel.randomize_va_space=2." if kaslr_off or user_aslr or aslr_bad else "",
              "TGOS-K-8"))
    if rt.ptrace_scope is not None:
        # Yama (security/yama/yama_lsm.c, mainline): at ptrace_scope 1 a process may attach only to its descendants, to
        # a process that named it with PR_SET_PTRACER, or with CAP_SYS_PTRACE; scope 2 demands CAP_SYS_PTRACE for every
        # attach and ignores PR_SET_PTRACER. Wine's wineserver depends on those exceptions, so Protected Gaming Mode
        # measures sysctl.kernel.yama.ptrace_scope=1, not 2 (D-006), and K-9 asks for >= 1. Root may change these
        # sysctls after boot (only scope 3 is sticky), so the running values decide: runtime facts, attester-reported
        # in remote attestation. A value that is missing or not an integer cannot pass.
        values = {"ptrace_scope": (_num(rt.ptrace_scope), 1), "unprivileged_bpf_disabled": (_num(rt.unprivileged_bpf_disabled), 1),
                  "perf_event_paranoid": (_num(rt.perf_event_paranoid), 2), "kptr_restrict": (_num(rt.kptr_restrict), 1),
                  "dmesg_restrict": (_num(rt.dmesg_restrict), 1)}      # TGOS-K-9 lists dmesg_restrict=1 (IMG-2)
        why = {"ptrace_scope": "0 lets any same-user process attach to any other", "unprivileged_bpf_disabled":
               "unprivileged BPF allowed", "perf_event_paranoid": "perf events open to unprivileged users",
               "kptr_restrict": "kernel pointers not restricted", "dmesg_restrict": "kernel log open to unprivileged users"}
        mem_reasons = [f"{name} not reported" if v is None else f"{name}={v} ({why[name]})"
                       for name, (v, need) in values.items() if v is None or v < need]
        protected_boot = cmd is not None and cmd.protected
        ldisc = _num(rt.ldisc_autoload)
        if protected_boot and ldisc != 0:     # tgos-protected-hardening sets it on protected boots (not measured)
            mem_reasons.append("dev.tty.ldisc_autoload not reported" if ldisc is None else
                               f"dev.tty.ldisc_autoload={ldisc} (unprivileged users can make the kernel load TTY "
                               "line-discipline modules; Protected Gaming Mode sets 0 at boot)")
        # IMG-2: a measured sysctl whose running value differs was changed after boot (e.g. Bazzite's `ujust reisub`
        # runs `systemctl restart systemd-sysctl`, which re-applies sysctl.d over the measured value). K-9 reports it;
        # on protected boots PM-2 fails on it.
        drift = [f"sysctl.{p.replace('/', '.')}: measured {want}, running {have}"
                 for p, want, have in sysctl_drift(cmd, rt) if have is not None]
        booted = [f"sysctl.{p.replace('/', '.')}={v}" for p, v in (kcmd.sysctl_assignments(cmd) if cmd is not None
                                                                     else {}).items()]
        detail = (("; ".join(mem_reasons) + ". ") if mem_reasons else "") + (
            "Running values (" + ("attester-reported, not TPM-bound" if ctx.mode == "remote" else "runtime") + "): "
            + ", ".join(f"{name}={v}" for name, (v, _) in values.items())
            + (f", dev.tty.ldisc_autoload={ldisc}" if ldisc is not None else "") + ".")
        if drift:
            detail += (" Changed after boot (the running value is not the measured one): " + "; ".join(drift) + ".")
        if booted:
            detail += " Measured boot parameters: " + ", ".join(booted) + " (boot-time values; root can change them later)."
        if values["ptrace_scope"][0] in (1, 2, 3):
            detail += (" ptrace_scope 1 is enough: a non-root process attaches only to its own descendants or to one that named it "
                       "(PR_SET_PTRACER), which scope 2 ignores and Wine's server needs (D-006). Root, and for a game in Steam's "
                       "container any program of the account, are held back by TGOS's memory guard alone (KI-385); K-13 says "
                       "whether it was in.")
        k9_bad = bool(mem_reasons or drift)
        add(Check("K-9", "Process memory access restricted", WARN if k9_bad else PASS, "runtime", detail,
                  ("Protected Gaming Mode sets these as measured sysctl.* boot parameters (see data/protected-kargs.conf)."
                   + (" Reboot (or sudo systemctl restart tgos-protected-sysctl.service) to restore the measured values."
                      if drift else "")) if k9_bad else "", "TGOS-K-9",
                  {"drift": [{"sysctl": "sysctl." + p.replace("/", "."), "measured": want, "running": have}
                             for p, want, have in sysctl_drift(cmd, rt) if have is not None]}))
    cpu_flags = {str(f) for f in rt.cpu_flags} if isinstance(rt.cpu_flags, (list, tuple)) else set()   # any JSON type
    if cpu_flags or rt.cpu_vendor:              # KI-549: the agent sends the flags that it knows, and a processor with none of them is no missing report
        # D-469: SMEP and SMAP keep the kernel from running or reading a program's memory; every Ryzen, and every Intel Core since 2015, has them.
        # UMIP only hides the addresses of a few kernel tables from programs. AMD's before Zen 2 and Intel's desktop chips up to the 10th
        # generation never had it, so its absence alone is named and refuses nobody. A start option that clears processor features is no such chip.
        missing = [f for f in ("smep", "smap", "umip") if f not in cpu_flags]
        # The kernel reads this word on the whole line, also after "--" and inside quotes (cmdline.py), so both readings count.
        cleared = bool(missing) and cmd is not None and (cmd.has("clearcpuid") or any(w.startswith("clearcpuid=") for w in cmd.x86_words()))
        bad = cleared or bool({"smep", "smap"} & set(missing))
        extra = [f for f in ("user_shstk", "ibt") if f in cpu_flags]
        said = (f"missing: {', '.join(missing)}" + (", with clearcpuid= on the start line" if cleared else "") if bad else
                "SMEP and SMAP active; missing: umip (it hides the addresses of a few kernel tables from programs)" if missing else "SMEP, SMAP, UMIP active")
        said += " (attester-reported, not TPM-bound)" if ctx.mode == "remote" else ""
        add(Check("CPU-1", "CPU memory protections (SMEP/SMAP/UMIP)", FAIL if bad else WARN if missing else PASS, "runtime",
                  said + (f"; CET: {', '.join(extra)}" if extra else "; CET shadow stack/IBT not reported"),
                  "Use a CPU/firmware exposing SMEP and SMAP; do not pass nosmep/nosmap/clearcpuid=." if bad else "", "TGOS-CPU-1",
                  {"missing": missing}))

    # --- Mode & disclosure -------------------------------------------------------------------------------------------
    if cmd is not None:
        mode = cmd.last("tgos.mode")
        missing = missing_protected_words(cmd, ctx, next((c for c in checks if c.id == "K-10"), None)) if mode == "protected" else []
        said = ""
        later = {w: kcmd.taken_back([t for _, _, t in cmd.tokens], w) for w in missing or ()}
        if missing:
            named = [w + (f" ({', '.join(later[w])} {'takes' if len(later[w]) == 1 else 'take'} it back)" if later[w] else "") for w in missing]
            said = (f" But this start lacks {len(missing)} of the kernel parameters that its version starts with: {', '.join(named)}. So it is not fully protected. "
                    "Shown here, and counted in the verdict only where a check of its own asks for one (D-472).")
        elif missing is None:
            said = " Whether it has every kernel parameter that its version starts with is not known here: " + (
                "the running version's list could not be read." if ctx.mode == "local" else "K-10 names no release.")
        add(Check("PM-1", "Protected Gaming Mode boot entry", PASS if mode == "protected" and not missing else WARN, "measured",
                  f"Measured boot entry marker tgos.mode={mode}.{said}",
                  _restore_protected(cmd, missing, later) if missing else "" if mode == "protected" else "Restart the computer to play protected games: TGOS starts in Protected Gaming Mode unless General mode is chosen."
                  if mode == "general" else "This start carries no TGOS marker. If it was the default start of TGOS, its boot entry has lost the protected "
                  "parameters: run ujust tgos-restore-parameters, then restart.", "TGOS-PM-1",
                  {"mode": mode or "unmarked"} | ({"missing": missing} if missing else {})))
    # PM-2 (D-009): always emitted - it counts in the verdict, where missing means not met; n/a off protected boots.
    add(protected_enforcement_check(cmd, rt, ctx))
    # VIRT-1 (threat-model R7: TGOS never hides virtualization; review verifier-5 residual). In remote attestation it is
    # always emitted. A VIRTUAL EK trust anchor means a virtual TPM, i.e. a VM or an emulator, whatever the attester
    # says. The attester's 'virtualization' field (systemd-detect-virt) is not TPM-bound: 'none' is reported as its claim,
    # never as proven absence - a physical TPM can be passed through to a VM. Locally the row appears when the running
    # system reports virtualization or shows a sign of it (D-355). The dashboard treats VIRT-1 WARN or FAIL as a virtual platform; an UNKNOWN row
    # (remote, the attester claims no virtualization) means "the attester reports none - not TPM-bound, not proof of
    # bare metal", never a virtual platform (review L1).
    virt = rt.virtualization if isinstance(rt.virtualization, str) else ""
    disclosure = "Results validate software behavior only; anti-cheat vendors may legitimately refuse VMs."
    # D-355: a virtual machine also gives itself away by its signs. The basis is "measured" when only the bound start-up log says it: what the
    # PC reports itself stays a report, which a baseline counts against it.
    basis = "measured" if vm.measured and not vm.reported else "runtime"
    by_signs = f"Signs of a virtual machine: {'; '.join(vm.signs)}. " if vm.signs else ""
    evidence = {"virtual_tpm": ctx.tpm_trust == "virtual", "attester_virtualization": vm.said or virt or None, "signs": list(vm.signs)}
    if ctx.mode == "remote":
        if ctx.tpm_trust == "virtual":
            add(Check("VIRT-1", "Virtualization disclosed", WARN, "tpm",
                      "VIRTUAL TPM: the EK certificate chains to a virtual trust anchor, so the platform is virtual or "
                      f"emulated whatever the attester reports (attester-reported virtualization: '{vm.said or virt or 'not reported'}'"
                      + (", contradicted by the virtual TPM" if virt == "none" else "") + "). " + disclosure,
                      "", "TGOS-VIRT", evidence))
        elif vm:
            said = f"Running under {vm.said} (attester-reported, not TPM-bound; TPM trust: {ctx.tpm_trust}). " if vm.said else ""
            source = "" if not by_signs else "The attester reports it. " if not vm.measured else \
                "The TPM binds the start-up log that names the firmware. " + ("The attester reports the rest. " if vm.reported else "")
            add(Check("VIRT-1", "Virtualization disclosed", WARN, basis, said + by_signs + source + disclosure, "", "TGOS-VIRT", evidence))
        else:
            add(Check("VIRT-1", "Virtualization disclosed", UNKNOWN, "runtime",
                      f"The attester reports virtualization '{virt or 'not reported'}' (attester-reported, not TPM-bound): "
                      f"not proof of bare metal - a physical TPM can be passed through to a virtual machine. TPM trust: "
                      f"{ctx.tpm_trust}.", "", "TGOS-VIRT", evidence))
    elif vm:
        add(Check("VIRT-1", "Virtualization disclosed", WARN, "runtime", (f"Running under {vm.said}. " if vm.said else "") + by_signs + disclosure,
                  "", "TGOS-VIRT", evidence))
    # Facts read from an event log that is NOT bound to the TPM (quote or local PCR replay failed) are attester-supplied
    # data. MB-1 already fails; never let any other measured row claim pass/warn/n-a from that data (M6 finding N-09c).
    # D-107: unless every PCR the policy reads is bound and the seal holds against the TPM's own PCR 0-9 (gap_excused).
    if mb is not None and ctx.log_bound is False and not gap_excused(mb, ctx):
        take_back((c for c in checks if c.id != "MB-1" and c.basis.startswith("measured")), "the event log is not bound to the TPM's PCRs (see MB-1)")
    # D-107, independent review RG-1: MB-2 and K-1 fail on facts read from every PCR (an error separator, a second
    # separator, an event that contradicts its digest). The PCRs of an excused gap do not replay, so such an event there
    # cannot be excluded: those two checks may fail, but not pass.
    if gap_excused(mb, ctx):
        why = (f"the log does not replay PCR {sorted(ctx.log_gap)}, so a measurement-error separator, a second separator "
               "or an event that contradicts its digest there cannot be excluded (D-107)")
        take_back((c for c in checks if c.id in GAP_UNPROVABLE), why)
    # Remote attestation: attester-reported runtime facts may add failures but never yield a pass (agent-1/verifier-5).
    if ctx.mode == "remote":
        for c in checks:
            if c.basis == "runtime" and c.status in (PASS, NA):
                c.status = UNKNOWN
                c.detail = "ATTESTER-REPORTED (not TPM-bound; cannot pass remotely): " + c.detail
    # IMA boot_aggregate seal (review eventlog-1/policy-2): replay proves which digests PCRs 0-9 hold, not that they
    # were extended before the kernel started; root can extend them later and append matching events (also on boots
    # whose PCR 8 is genuinely empty). Every measured row other than MB-1 reads PCR 7/8/9/14 events, so without a
    # verified seal none of them may pass remotely. Locally the log comes from the kernel (user space cannot append to
    # it), so only a contradicting seal downgrades there; a missing one fails MB-2 above.
    seal = ctx.boot_seal or ("no-ima-evidence" if ctx.mode == "remote" else None)
    if mb is not None and (seal == "mismatch" or (ctx.mode == "remote" and seal != "ok")):
        why = ("cannot exclude post-boot extension without the IMA boot_aggregate seal" if seal == "no-ima-evidence"
               else f"IMA boot_aggregate seal {seal}: post-boot PCR extension or substituted log (see MB-2)")
        take_back((c for c in checks if c.id != "MB-1" and c.basis.startswith("measured")), why)
    count_measured_state(checks, ctx)              # after the rules above: it rests on K-10, which they may take back
    for c in checks:
        c.remediation = with_bitlocker_note(c.remediation)
    return checks


NEEDS_UEFI = ("MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-6")         # what a start without UEFI cannot show


def without_uefi(checks: list[Check]) -> None:
    """`tgos status` on a PC that started the old BIOS way: the advice for a UEFI start ("turn Secure Boot on") would stop this installation from starting, so these checks say what
    helps: SB-1 in full, the others in one line. Only the advice changes, never a status or a detail. evaluate() does not do it and a verifier never calls this: how a PC says it started is
    no evidence (IN-12). Where SB-1 does not fail, the PC started by UEFI, whatever hides the kernel's folder."""
    if not any(c.id == "SB-1" and c.status == FAIL for c in checks):
        return
    for c in checks:
        if c.id in NEEDS_UEFI and c.status in (FAIL, UNKNOWN) and c.remediation != REMEDIATION["no_cmdline"]:       # that one points at MB-1 already
            c.remediation = with_bitlocker_note(REMEDIATION["bios_start" if c.id == "SB-1" else "bios_start_too"])


IMA_NEEDED = " The kernel must run IMA with the TPM (its first measurement, boot_aggregate, seals PCRs 0-9)."       # after REMEDIATION["tamper"], when the seal is missing
SB5_CVES_LISTED = 20           # CVE ids SB-5's evidence lists per fix
SB5_FLAWS_LISTED = 8           # fixes (advisories) SB-5's evidence lists (review RG81-5)



# KI-260 (E-472, D-217): why `sudo bootupctl update` refuses on such a PC, and what still updates GRUB there
SB5_NO_UEFI_CA_2023 = (
    " This PC's firmware db (as the TPM measured it) lacks Microsoft UEFI CA 2023. While Secure Boot is on, bootupd 0.3.2 then "
    "refuses `bootupctl update`, because a new shim that only that certificate signed would not start here, and it writes no "
    "new GRUB either (KI-260). From TGOS 0.1.9 on (D-217), bootloader-update.service still updates GRUB at the "
    "next start when every other boot file stays the same; on older versions and on other systems nothing updates "
    "it here until db holds the certificate. Windows Update adds it on many PCs that also run Windows, a firmware update from "
    "the PC's maker may add it, and fwupd can install Microsoft's signed update of db (`fwupdmgr refresh`, then "
    "`fwupdmgr update`) where it offers one. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.")


def grub_update_remedy(grub, mb) -> str:
    """What brings a GRUB with the fixes that this listed build lacks to the EFI partition (SB-5, and K-1 since D-332)."""
    fixed_names = ", ".join(sorted({f.fixed_in for f in grub.lacks_fixes})[:3])
    return (f"Once an update of this system carries a GRUB with these fixes{f' (the list names {fixed_names})' if fixed_names else ''}, install it. "
            + REMEDIATION["old_grub"] + (SB5_NO_UEFI_CA_2023 if mb.secure_boot and mb.db_uefi_ca_2023 is False else ""))


def grub_fixes_check(mb, boot_path, day: _dt.date) -> Check:
    """SB-5 (TGOS-SB-5, D-183, E-381): whether the GRUB build in the TPM-bound PCR 4 boot path lacks security fixes that
    were published after it was built, as data/reference/grub-allowlist.json records them (`lacks_fixes`). K-1 accepts
    such a build all the same (withdrawing it at once would fail every PC that boots it) until the first day of its
    `refusal`, if the list sets one (D-332): the text names that day. SB-5 itself shows and is not counted.
    What it means: a GRUB flaw that runs code under Secure Boot lets whoever can write the files GRUB reads (root on
    the PC, or anyone with the disk) run code after GRUB measured itself, and that code could extend PCR 8 and PCR 9 as
    a published boot would while starting another kernel. MB-2 and K-10 cannot tell such a start from an honest one."""
    title, req = "Boot loader has the published security fixes (shown, not counted)", "TGOS-SB-5"
    grub = getattr(boot_path, "grub", None)
    if grub is None:
        why = ("not a GRUB boot" if mb.bootloader != "grub" else
               "the boot path holds no GRUB build of TGOS's GRUB list (K-1 and MB-2 judge the path)")
        return Check("SB-5", title, NA, "measured", f"No listed GRUB build to look up: {why}. Shown, not counted "
                     "(D-183).", "", req)
    flaws, unread = grub.lacks_fixes, getattr(grub, "fixes_unread", ())
    evidence = {"grub": grub.label,
                "lacks_fixes": [{"advisory": f.advisory, "fixed_in": f.fixed_in, "published": f.published,
                                 "cves": list(f.cves[:SB5_CVES_LISTED]), "cve_count": len(f.cves)}
                                for f in flaws[:SB5_FLAWS_LISTED]],
                "advisory_count": len(flaws)}
    if mb.secure_boot:
        # KI-260 (E-472): bootupd refuses to update the boot loader while Secure Boot is on and db lacks this certificate
        evidence["db_holds_microsoft_uefi_ca_2023"] = mb.db_uefi_ca_2023
        if mb.db_unread:
            evidence["db_not_read"] = mb.db_unread
    if unread:
        evidence["lacks_fixes_unread_in"] = [measured.cut(u) for u in unread[:SB5_FLAWS_LISTED]]
    unread_note = (f" A further GRUB list ({measured.cut(unread[0])}{' and others' if len(unread) > 1 else ''}) has a "
                   "part that this version cannot read, and it may be about this build." if unread else "")
    if not flaws:
        if unread:
            return Check("SB-5", title, UNKNOWN, "measured", f"The boot path's GRUB, {grub.label}, lacks none of the "
                         "security fixes that the GRUB lists this version can read record." + unread_note +
                         " Shown, not counted (D-183).", "", req, evidence)
        return Check("SB-5", title, PASS, "measured", f"The boot path's GRUB, {grub.label}, lacks none of the security "
                     "fixes that TGOS's GRUB list records. Shown, not counted (D-183).", "", req, evidence)
    named = "; ".join(f"{f.advisory}: {len(f.cves)} CVE(s) made public on {f.published}, fixed in {f.fixed_in}"
                      for f in flaws[:3]) + (f"; and {len(flaws) - 3} more advisories" if len(flaws) > 3 else "")
    if len(flaws) > 1:
        named = f"{sum(len(f.cves) for f in flaws)} CVE(s) in all; {named}"
    later = grub.refusal
    if later is None:
        counts, first = "Shown, not counted (D-183).", "Nothing is needed for the verdict: SB-5 is not counted. "
    else:
        evidence["refusal"], evidence["refused_now"] = later.as_dict(), later.in_force(day)
        when = f"Since {later.first_day} K-1 refuses" if later.in_force(day) else f"From {later.first_day} on K-1 will refuse"
        counts = f"{when} this build (D-332): {later.why_then}."
        first = "" if later.in_force(day) else f"Update before {later.first_day}: from then on the verdict is not met. "
    return Check("SB-5", title, WARN, "measured",
                 f"The boot path's GRUB, {grub.label}, lacks published security fixes ({named}). A GRUB flaw "
                 "that runs code under Secure Boot lets whoever can write the files GRUB reads (root on this PC, or "
                 "anyone with the disk) run code after GRUB measured itself; that code could extend PCR 8 and PCR 9 as a "
                 "published boot would and start another kernel, which MB-2 and K-10 cannot tell. " + counts + unread_note,
                 first + grub_update_remedy(grub, mb), req, evidence)


# --- The verdict (decision D-009, round 4) --------------------------------------------------------------------------
# ONE definition of what the 'eac_linux_v2_platform_requirements' verdict counts; the dashboard imports VERDICT_CHECKS
# and keeps no copy.
#  1. Epic's published EAC Linux v2 requirements, unchanged (12 checks);
#  2. K-6: no integrity-weakening or boot-control parameter on the measured kernel command line (its advisory findings
#     are a WARN and do not count);
#  3. PM-2: Protected Gaming Mode's runtime enforcement - n/a on everything but a measured TGOS protected boot, so a
#     distribution that meets Epic's list is judged by the same rules as TGOS.
#  4. K-10 (D-106): the kernel and the initrd are a published release's. Without the mark of a TGOS protected boot on the
#     measured line they are not compared, so K-10 is unknown and the verdict is not met, on every system (D-330).
# PM-1, K-7, K-8, K-9, K-11 (D-121), K-14 (D-335), IO-2, CPU-1, VIRT-1 (and the verifier's MB-3) stay informational. A FAIL, an UNKNOWN, any other
# status than pass, warn and n/a (SATISFIED), or a missing check among VERDICT_CHECKS means not_met.
EPIC_EAC_V2_CHECKS = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")
VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ("K-6", "PM-2", "K-10")
EAC_V2_CHECKS = VERDICT_CHECKS    # former name, kept for importers: now the verdict's whole check list (D-009)
VERDICT_NOTE = ("Local/development verification of Epic's published EAC Linux v2 platform requirements (TPM-1, MB-1, "
                "MB-2, SB-1..SB-3, K-1..K-5, IO-1), plus the measured kernel command-line integrity (K-6: no "
                "integrity-weakening or boot-control parameter) and, on TGOS Protected Gaming Mode boots, its runtime "
                "enforcement (PM-2; attester-reported in remote attestation, n/a elsewhere) and the published kernel and "
                "initrd of a TGOS release (K-10; unknown on a start without TGOS's mark, which is therefore not met). Not an Easy Anti-Cheat decision: Epic's service performs "
                "its own checks.")


def eac_v2_verdict(checks: list[Check]) -> dict:
    by = {c.id: c for c in checks}
    missing = [i for i in VERDICT_CHECKS if i not in by]
    failing = [i for i in VERDICT_CHECKS if i in by and by[i].status == FAIL]
    # UNKNOWN, and any status that is not a known satisfied state ("error", "", None, "Fail"...), cannot count as
    # satisfied (audit 2026-12-15, CMD-3: an allowlist, not a list of the unsatisfied states).
    unverified = [i for i in VERDICT_CHECKS if i in by and by[i].status != FAIL
                  and not (isinstance(by[i].status, str) and by[i].status in SATISFIED)]
    virtual = by.get("TPM-1") is not None and by["TPM-1"].status == WARN
    if failing or missing or unverified:
        state = "not_met"
    elif virtual:
        state = "met_on_virtual_tpm"
    else:
        state = "met"
    return {"state": state, "failing": failing, "not_evaluated": missing, "unverified": unverified,
            "counted_checks": list(VERDICT_CHECKS), "note": VERDICT_NOTE}
